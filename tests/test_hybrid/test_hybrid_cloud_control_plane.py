"""Strictly torch-free Cloud API control-plane, security, durability, and protocol tests (runs in CI without torch)."""

from __future__ import annotations

import hashlib
import io
import json
import re
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import zipfile

from fastapi.testclient import TestClient
import jwt
import numpy as np
import pytest

from thermosim.backend.artifacts import (
    MAX_ARTIFACT_BYTES,
    LocalDirectoryArtifactStore,
    R2ArtifactStore,
    build_attempt_object_key,
    hex_sha256_to_base64,
    serialize_npz_uncompressed_bytes,
    validate_and_load_npz_bytes,
)
from thermosim.backend.core import BackendSettings
from thermosim.backend.hybrid_repo import PostgresHybridRepository, SQLiteHybridRepository
from thermosim.physics import get_canonical_case
from thermosim.reference import evaluate_analytical

from .hybrid_helpers import (
    migration_sql_files,
    MutableClock,
    OIDCIssuerFixture,
    enroll_active_worker,
    expected_checkpoint_hashes_from_manifests,
    make_hybrid_harness,
    repo_root,
    sign_test_worker_headers,
)


def test_torch_free_cloud_api_startup_manifest_only_and_fail_closed_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify hybrid_api imports zero PyTorch/CUDA, reads manifest-only metadata without .pt files, and fails closed."""
    code = (
        "import sys; sys.modules['torch'] = None; "
        "from thermosim.backend import core, schemas, auth, artifacts, hybrid_repo, hybrid_service, hybrid_api, problem_resolver; "
        "assert sys.modules.get('torch') is None; "
        "print('TORCH_FREE_OK')"
    )
    res = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(repo_root()),
        env={**dict(__import__("os").environ), "PYTHONPATH": str(repo_root() / "src")},
        capture_output=True,
        text=True,
        check=True,
    )
    assert "TORCH_FREE_OK" in res.stdout

    # Copy ONLY *.json manifests (zero .pt binaries) matching infra/Dockerfile.api slim bundle
    slim_outputs = tmp_path / "slim_outputs"
    for cid in ("Case-0", "Case-1A", "Case-1B", "Case-2A", "Case-2B"):
        src_dir = repo_root() / "experiments" / "pinn" / "outputs" / cid
        dst_dir = slim_outputs / cid
        dst_dir.mkdir(parents=True)
        for fname in ("manifest.json", "metrics.json", "eval_manifest.json"):
            shutil.copy2(src_dir / fname, dst_dir / fname)

    h = make_hybrid_harness(tmp_path, outputs_dir=slim_outputs)
    with TestClient(h["app"]) as tc:
        r_cases = tc.get("/api/simulations/cases")
        assert r_cases.status_code == 200
        cases = {c["case_id"]: c for c in r_cases.json()}
        assert cases["Case-0"]["checkpoint_available"] is True
        assert cases["Case-2B"]["checkpoint_available"] is True

    monkeypatch.setenv("THERMOSIM_DEPLOYMENT_MODE", "hybrid_api")
    monkeypatch.delenv("THERMOSIM_DATABASE_URL", raising=False)
    monkeypatch.delenv("THERMOSIM_OIDC_ISSUER", raising=False)
    with pytest.raises(ValueError, match="fails closed"):
        BackendSettings.from_env()


def test_auth_failures_public_catalog_and_owner_isolation(tmp_path: Path) -> None:
    """Verify public /cases, 401 JWT rejections, 403 RBAC, 404 cross-tenant IDOR, CORS, 413, and idempotency."""
    h = make_hybrid_harness(tmp_path)
    oidc: OIDCIssuerFixture = h["oidc"]
    repo: SQLiteHybridRepository = h["repo"]
    wid, priv = enroll_active_worker(repo)
    hashes = expected_checkpoint_hashes_from_manifests(h["outputs_dir"])

    with TestClient(h["app"]) as tc:
        assert tc.get("/api/health/live").status_code == 200
        r_ready = tc.get("/api/health/ready")
        assert r_ready.status_code == 200
        assert r_ready.json()["worker_status"] == "offline"
        assert tc.get("/api/simulations/cases").status_code == 200
        assert tc.get("/api/simulations/cases/Case-0").status_code == 200
        sys_info = tc.get("/api/system/info").json()
        assert sys_info["torch_version"] is None
        assert sys_info["deployment_mode"] == "hybrid_api"

        r_cors = tc.options(
            "/api/simulations/cases",
            headers={
                "Origin": "https://thermosim-ai.pages.dev",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "Authorization, Content-Type",
            },
        )
        assert r_cors.headers.get("access-control-allow-origin") == "https://thermosim-ai.pages.dev"
        assert r_cors.headers.get("access-control-allow-credentials") is None

        hb_body = json.dumps(
            {
                "worker_id": wid,
                "cuda_available": True,
                "gpu_name": "NVIDIA GeForce RTX 5070 Laptop GPU",
                "vram_total_mb": 8151,
                "checkpoint_hashes": hashes,
                "stage": "idle",
            },
            separators=(",", ":"),
        ).encode("utf-8")
        hb_hdrs = {
            "Content-Type": "application/json",
            **sign_test_worker_headers(
                worker_id=wid,
                private_key=priv,
                method="POST",
                path="/api/internal/workers/heartbeat",
                body=hb_body,
                now_fn=h["clock"].now_ts,
                nonce="hb-init-1",
            ),
        }
        assert tc.post("/api/internal/workers/heartbeat", content=hb_body, headers=hb_hdrs).status_code == 200

        assert tc.post("/api/simulations/run", json={"case_id": "Case-0"}).status_code == 401
        assert tc.get("/api/simulations").status_code == 401
        expired = oidc.mint("user-a", ttl_s=-120)
        assert tc.get("/api/simulations", headers={"Authorization": f"Bearer {expired}"}).status_code == 401
        hs_forged = jwt.encode(
            {"sub": "attacker", "iss": oidc.issuer, "aud": oidc.audience, "exp": int(time.time()) + 300},
            "forged-hs256-attack-secret-32byt",
            algorithm="HS256",
        )
        assert tc.get("/api/simulations", headers={"Authorization": f"Bearer {hs_forged}"}).status_code == 401

        tok_viewer = oidc.mint("viewer-1", role="viewer")
        tok_a = oidc.mint("user|alpha:1", role="runner")
        tok_b = oidc.mint("user|beta:2", role="runner")
        assert tc.post("/api/simulations/run", json={"case_id": "Case-0"}, headers={"Authorization": f"Bearer {tok_viewer}"}).status_code == 403
        assert tc.post(f"/api/admin/workers/{wid}/revoked", headers={"Authorization": f"Bearer {tok_a}"}).status_code == 403

        huge = {"case_id": "Case-0", "pad": "x" * 270_000}
        assert tc.post("/api/simulations/run", json=huge, headers={"Authorization": f"Bearer {tok_a}"}).status_code == 413

        r_run = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-0", "execution_mode": "pinn_pretrained"},
            headers={"Authorization": f"Bearer {tok_a}", "Idempotency-Key": "idem-run-1"},
        )
        assert r_run.status_code == 202
        sim_id = r_run.json()["simulation_id"]
        r_run_dup = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-0", "execution_mode": "pinn_pretrained"},
            headers={"Authorization": f"Bearer {tok_a}", "Idempotency-Key": "idem-run-1"},
        )
        assert r_run_dup.status_code == 202
        assert r_run_dup.json()["simulation_id"] == sim_id

        assert tc.get("/api/simulations", headers={"Authorization": f"Bearer {tok_b}"}).json()["total"] == 0
        assert tc.get(f"/api/simulations/{sim_id}/status", headers={"Authorization": f"Bearer {tok_b}"}).status_code == 404
        assert tc.post(f"/api/simulations/{sim_id}/cancel", headers={"Authorization": f"Bearer {tok_b}"}).status_code == 404


def test_worker_auth_replay_plane_isolation_and_revocation(tmp_path: Path) -> None:
    """Verify Ed25519 signing, ±30s timestamp skew, nonce replay rejection, plane exclusion, and admin revocation."""
    h = make_hybrid_harness(tmp_path)
    repo: SQLiteHybridRepository = h["repo"]
    oidc: OIDCIssuerFixture = h["oidc"]
    wid, priv = enroll_active_worker(repo)
    tok_admin = oidc.mint("admin-1", role="admin")
    tok_user = oidc.mint("user-1", role="runner")

    with TestClient(h["app"]) as tc:
        body = b"{}"
        path = "/api/internal/workers/jobs/claim"

        assert tc.post(path, content=body, headers={"Authorization": f"Bearer {tok_user}"}).status_code == 403
        assert tc.post(path, content=body).status_code == 401

        stale_hdrs = sign_test_worker_headers(
            worker_id=wid, private_key=priv, method="POST", path=path, body=body,
            now_fn=lambda: h["clock"].now_ts() - 45.0, nonce="nonce-stale-1",
        )
        assert tc.post(path, content=body, headers=stale_hdrs).status_code == 401

        good_hdrs = sign_test_worker_headers(
            worker_id=wid, private_key=priv, method="POST", path=path, body=body,
            now_fn=h["clock"].now_ts, nonce="nonce-unique-1",
        )
        assert tc.post(path, content=b'{"tamper":true}', headers=good_hdrs).status_code == 401
        assert tc.post("/api/simulations/run", content=body, headers=good_hdrs).status_code == 403

        assert tc.post(path, content=body, headers=good_hdrs).status_code == 200
        r_replay = tc.post(path, content=body, headers=good_hdrs)
        assert r_replay.status_code == 401
        assert r_replay.json()["error"]["code"] == "worker_replay_detected"

        assert tc.post(f"/api/admin/workers/{wid}/revoked", headers={"Authorization": f"Bearer {tok_admin}"}).status_code == 200
        fresh_hdrs = sign_test_worker_headers(
            worker_id=wid, private_key=priv, method="POST", path=path, body=body,
            now_fn=h["clock"].now_ts, nonce="nonce-unique-2",
        )
        assert tc.post(path, content=body, headers=fresh_hdrs).status_code == 403


def test_atomic_claim_races_lease_expiry_and_offline_policy(tmp_path: Path) -> None:
    """Verify multi-worker claim race, lease expiry/requeue/worker_lost, Attempt-1/2 isolation, and 503 offline gate."""
    h = make_hybrid_harness(tmp_path)
    repo: SQLiteHybridRepository = h["repo"]
    clock: MutableClock = h["clock"]
    enroll_active_worker(repo, "w-1")
    enroll_active_worker(repo, "w-2")

    with TestClient(h["app"]) as tc:
        tok = h["oidc"].mint("user-race", role="runner")
        r_503 = tc.post("/api/simulations/run", json={"case_id": "Case-0"}, headers={"Authorization": f"Bearer {tok}"})
        assert r_503.status_code == 503
        assert r_503.json()["error"]["code"] == "worker_unavailable"

    hashes = expected_checkpoint_hashes_from_manifests(h["outputs_dir"])
    for wid in ("w-1", "w-2"):
        repo.record_heartbeat(
            worker_id=wid, cuda_available=True, gpu_name="RTX 5070", vram_total_mb=8151,
            checkpoint_hashes=hashes, checkpoints_valid=True, active_job_id=None, active_attempt=None, stage="idle",
        )

    repo.enqueue_job(
        simulation_id="sim-race-1", owner_sub="user-race", idempotency_key=None,
        is_canonical=True, request_json={"case_id": "Case-0", "execution_mode": "pinn_pretrained"},
        max_attempts=2,
    )
    winners: list[str] = []
    lock = threading.Lock()

    def _race(wid: str) -> None:
        claimed = repo.claim_next_job(wid, lease_s=30.0)
        if claimed is not None:
            with lock:
                winners.append(f"{wid}:{claimed['attempt']}")

    threads = [threading.Thread(target=_race, args=("w-1" if i % 2 == 0 else "w-2",)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(winners) == 1
    first_worker = winners[0].split(":")[0]
    other_worker = "w-2" if first_worker == "w-1" else "w-1"

    k1 = build_attempt_object_key("user-race", "sim-race-1", 1)
    k2 = build_attempt_object_key("user-race", "sim-race-1", 2)
    assert k1 != k2
    repo.mark_uploading(simulation_id="sim-race-1", worker_id=first_worker, attempt=1, object_key=k1, lease_s=30.0)
    clock.advance(35.0)
    assert repo.reap_expired()["requeued"] == 1
    row1 = repo.get_job_for_owner("sim-race-1", "user-race")
    assert row1 is not None and row1["status"] == "queued"

    c2 = repo.claim_next_job(other_worker, lease_s=30.0)
    assert c2 is not None and c2["attempt"] == 2
    with pytest.raises(Exception, match="lease"):
        repo.fail_job(
            simulation_id="sim-race-1", worker_id=first_worker, attempt=1,
            error_code="err", error_message="late", execution_time_s=1.0,
        )

    clock.advance(35.0)
    assert repo.reap_expired()["failed_lost"] == 1
    row_final = repo.get_job_for_owner("sim-race-1", "user-race")
    assert row_final is not None and row_final["status"] == "failed"
    assert row_final["error_json"]["code"] == "worker_lost"

    # A run nobody takes frees its owner's slot after a day, not before
    repo.enqueue_job(
        simulation_id="sim-race-2", owner_sub="user-race", idempotency_key=None,
        is_canonical=True, request_json={"case_id": "Case-0", "execution_mode": "pinn_pretrained"},
        max_attempts=2,
    )
    clock.advance(24 * 3600.0)
    assert repo.reap_expired()["failed_lost"] == 0
    clock.advance(1.0)
    assert repo.reap_expired()["failed_lost"] == 1
    stale = repo.get_job_for_owner("sim-race-2", "user-race")
    assert stale is not None and stale["status"] == "failed" and "24 hours" in stale["error_json"]["message"]

    # A workstation with other networks is told apart from a case without one
    for wid in ("w-1", "w-2"):
        repo.record_heartbeat(
            worker_id=wid, cuda_available=True, gpu_name="RTX 5070", vram_total_mb=8151,
            checkpoint_hashes={}, checkpoints_valid=False, active_job_id=None, active_attempt=None, stage="idle",
        )
    with TestClient(h["app"]) as tc:
        r_old = tc.post("/api/simulations/run", json={"case_id": "Case-0"}, headers={"Authorization": f"Bearer {h['oidc'].mint('user-race', role='runner')}"})
        assert r_old.status_code == 422 and "needs updating" in r_old.json()["error"]["message"]


def test_artifact_zip_bomb_checksum_nonfinite_and_size_caps(tmp_path: Path) -> None:
    """Enforce <=32 MiB size cap, ZIP_STORED anti-zip-bomb guard, SHA-256 check, finite values, allow_pickle=False."""
    x = np.linspace(0.0, 1.0, 5)
    t = np.linspace(0.0, 1.0, 5)
    T = np.full((5, 5), 350.0, dtype=np.float64)
    raw_ok, sha_ok, n_ok = serialize_npz_uncompressed_bytes(x=x, y=None, t=t, T_field=T)
    loaded = validate_and_load_npz_bytes(raw_ok, expected_bytes=n_ok, expected_sha256=sha_ok, expected_shape=(5, 5), require_y=False)
    assert np.array_equal(loaded["T_field"], T)

    with pytest.raises(Exception, match="SHA-256"):
        validate_and_load_npz_bytes(raw_ok, expected_bytes=n_ok, expected_sha256="0" * 64)

    buf_comp = io.BytesIO()
    np.savez_compressed(buf_comp, x=x, t=t, T_field=T)
    with pytest.raises(Exception, match="ZIP_STORED"):
        validate_and_load_npz_bytes(buf_comp.getvalue())

    buf_extra = io.BytesIO()
    with zipfile.ZipFile(buf_extra, "w", compression=zipfile.ZIP_STORED) as zf:
        with zipfile.ZipFile(io.BytesIO(raw_ok), "r") as src:
            for info in src.infolist():
                zf.writestr(info.filename, src.read(info.filename))
        zf.writestr("evil.pkl", b"pickle_payload")
    with pytest.raises(Exception, match="Unexpected entries"):
        validate_and_load_npz_bytes(buf_extra.getvalue())

    T_nan = T.copy()
    T_nan[2, 2] = np.nan
    raw_nan, _, _ = serialize_npz_uncompressed_bytes(x=x, y=None, t=t, T_field=T_nan)
    with pytest.raises(Exception, match="NaN"):
        validate_and_load_npz_bytes(raw_nan)

    art = LocalDirectoryArtifactStore(tmp_path / "r2")
    with pytest.raises(Exception, match="out of bounds"):
        art.create_presigned_put("k", content_length=MAX_ARTIFACT_BYTES + 1, sha256_hex=sha_ok)


def test_torch_free_overridden_case_and_cloud_compare_contract(tmp_path: Path) -> None:
    """Verify CRITICAL #2 & HIGH #4 cleanly on CPU without torch: overridden case_id & full CompareResponse validation."""
    h = make_hybrid_harness(tmp_path)
    repo: SQLiteHybridRepository = h["repo"]
    art: LocalDirectoryArtifactStore = h["art_store"]
    wid, priv = enroll_active_worker(repo)
    hashes = expected_checkpoint_hashes_from_manifests(h["outputs_dir"])
    tok = h["oidc"].mint("user-cmp", role="runner")

    with TestClient(h["app"]) as tc:
        def _signed_post(path: str, obj: dict, nonce: str) -> dict:
            body = json.dumps(obj, separators=(",", ":")).encode("utf-8")
            hdrs = {
                "Content-Type": "application/json",
                **sign_test_worker_headers(
                    worker_id=wid, private_key=priv, method="POST", path=path,
                    body=body, now_fn=h["clock"].now_ts, nonce=nonce,
                ),
            }
            r = tc.post(path, content=body, headers=hdrs)
            assert r.status_code == 200, r.text
            return r.json()

        _signed_post(
            "/api/internal/workers/heartbeat",
            {
                "worker_id": wid,
                "cuda_available": False,
                "gpu_name": None,
                "vram_total_mb": None,
                "checkpoint_hashes": hashes,
                "stage": "idle",
            },
            "cmp-hb-1",
        )

        # Submit an OVERRIDDEN canonical Case-0 (custom material.k=80.0, reference mode)
        r_sub = tc.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-0",
                "execution_mode": "reference",
                "nx": 11,
                "nt": 11,
                "material": {"name": "Custom", "k": 80.0, "rho": 7850.0, "cp": 460.0},
            },
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert r_sub.status_code == 202
        sim_id = r_sub.json()["simulation_id"]

        claimed = _signed_post("/api/internal/workers/jobs/claim", {}, "cmp-claim-1")["job"]
        assert claimed is not None
        # CRITICAL #2: request_json must keep "Case-0", NOT "custom-Case-0"
        assert claimed["request_json"]["case_id"] == "Case-0"

        # Solve pure NumPy analytical field for uploaded artifact (zero torch!)
        prob = get_canonical_case("Case-0")
        prob_custom = prob.model_copy(update={"case_id": "custom-Case-0"}) if hasattr(prob, "model_copy") else prob
        x = np.linspace(0.0, prob.Lx, 11)
        t = np.linspace(0.0, prob.t_max, 11)
        T_field = evaluate_analytical(prob, x, t)
        raw, sha, nbytes = serialize_npz_uncompressed_bytes(x=x, y=None, t=t, T_field=T_field)

        up = _signed_post(
            f"/api/internal/workers/jobs/{sim_id}/upload-url",
            {"attempt": 1, "result_bytes": nbytes, "result_sha256": sha},
            "cmp-up-1",
        )
        art.write_direct(up["object_key"], raw)

        meta_json = {
            "simulation_id": sim_id,
            "case_id": "custom-Case-0",
            "is_canonical": False,
            "scientifically_validated": False,
            "validation_disclaimer": "Custom Override Run",
            "governing_equation": "rho*cp*dT/dt = div(k*grad(T))",
            "material": {"name": "Custom", "k": 80.0, "rho": 7850.0, "cp": 460.0, "units": {"k": "dimensionless"}},
            "geometry": {"Lx": 1.0, "Ly": None, "units": "m"},
            "initial_conditions": {"kind": "sine"},
            "boundary_conditions": {"left": {"kind": "dirichlet", "value": 0.0}},
            "time_interval": {"t_max": 1.0, "units": "s"},
            "resolution": {"nx": 11, "ny": None, "nt": 11},
            "execution_mode": "reference",
            "model_type": None,
            "checkpoint_identity": None,
            "compute_device": "cpu",
            "allow_tf32": False,
            "reference_solver": "Crank-Nicolson",
            "reference_quality_kind": "coarse_on_grid_cn",
        }
        snap_json = {
            "energy_payload": {
                "E_scale_J": 1.0,
                "max_imbalance": 0.001,
                "final_imbalance": 0.001,
                "window_note": "full",
                "full_interval_max_imbalance": 0.001,
                "delta_U_J": [0.0],
                "Q_bdry_net_J": [0.0],
                "imbalance_ratio": [0.0],
                "boundary_flux_mismatch": None,
            },
            "timing_payload": {
                "total_elapsed_s": 0.1,
                "inference_or_solve_elapsed_s": 0.05,
                "energy_audit_elapsed_s": 0.02,
                "model_load_elapsed_s": 0.0,
            },
            "provenance_payload": {"is_prediction": False, "source_label": "Reference"},
            "delta_u_final_J": 0.0,
            "e_scale_J": 1.0,
            "exec_mode_resolved": "reference",
        }
        _signed_post(
            f"/api/internal/workers/jobs/{sim_id}/complete",
            {
                "attempt": 1,
                "result_sha256": sha,
                "result_bytes": nbytes,
                "execution_time_s": 0.1,
                "validation_status": "unvalidated",
                "validation_label": "Custom Configuration",
                "scientifically_validated": False,
                "metadata_json": meta_json,
                "snapshot_json": snap_json,
            },
            "cmp-done-1",
        )

        # Verify Cloud CPU /compare reconstructs overridden problem cleanly and populates complete reference_config
        r_cmp = tc.post(
            f"/api/simulations/{sim_id}/compare",
            json={"reference_solver": "crank_nicolson", "include_fields": True},
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert r_cmp.status_code == 200, r_cmp.text
        rc = r_cmp.json()["reference_config"]
        for req_key in ("nx", "nt", "dx", "dt", "ref_solve_nx", "ref_solve_nt", "ref_solve_dt", "rannacher_startup", "reference_kind"):
            assert req_key in rc


def test_r2_sigv4_signing_and_postgres_schema_migration_contract() -> None:
    """Verify AWS SigV4 R2 presigned PUT construction and SQL schema migration DDL consistency."""
    r2 = R2ArtifactStore(
        endpoint_url="https://1234567890.r2.cloudflarestorage.com",
        bucket="thermosim-private",
        access_key_id="test-key",
        secret_access_key="test-secret",
    )
    sha_hex = "a" * 64
    put = r2.create_presigned_put("results/owner1/sim1/attempt_1.npz", content_length=1024, sha256_hex=sha_hex)
    assert "X-Amz-Algorithm=AWS4-HMAC-SHA256" in put.url
    assert "X-Amz-Signature=" in put.url
    assert put.headers["Content-Length"] == "1024"
    assert put.headers["x-amz-checksum-sha256"] == hex_sha256_to_base64(sha_hex)

    ddl = (repo_root() / "infra" / "migrations" / "001_hybrid_schema_v2.sql").read_text(encoding="utf-8")
    for required_table in ("workers", "jobs", "worker_nonces", "audit_log", "schema_migrations"):
        assert f"CREATE TABLE IF NOT EXISTS {required_table}" in ddl
    assert "idx_jobs_owner_idempotency" in ddl
    assert "ON jobs (seq ASC)" in ddl

    # R1-SEC-1: every table any migration creates must have RLS enabled (Supabase exposes `public` via PostgREST).
    all_sql = "\n".join(p.read_text(encoding="utf-8") for p in migration_sql_files())
    created = set(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", all_sql))
    rls = set(re.findall(r"ALTER TABLE (\w+)\s+ENABLE ROW LEVEL SECURITY", all_sql))
    assert created and created <= rls, f"tables without RLS: {sorted(created - rls)}"

    with pytest.raises(ValueError, match="DATABASE_URL"):
        PostgresHybridRepository("")


def test_hardening_orphan_cleanup_idempotent_complete_and_rate_limit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Phase 4 hardening: idempotent /complete retry, corrupt/expired orphan cleanup, and 429 burst rate limit."""
    monkeypatch.setenv("THERMOSIM_RATE_LIMIT_PER_MIN", "3")
    h = make_hybrid_harness(tmp_path)
    repo: SQLiteHybridRepository = h["repo"]
    art: LocalDirectoryArtifactStore = h["art_store"]
    wid, priv = enroll_active_worker(repo)
    hashes = expected_checkpoint_hashes_from_manifests(h["outputs_dir"])
    tok = h["oidc"].mint("user-hardening", role="runner")

    with TestClient(h["app"]) as tc:
        def _signed_post(path: str, obj: dict, nonce: str):
            body = json.dumps(obj, separators=(",", ":")).encode("utf-8")
            hdrs = {
                "Content-Type": "application/json",
                **sign_test_worker_headers(
                    worker_id=wid, private_key=priv, method="POST", path=path,
                    body=body, now_fn=h["clock"].now_ts, nonce=nonce,
                ),
            }
            return tc.post(path, content=body, headers=hdrs)

        assert _signed_post(
            "/api/internal/workers/heartbeat",
            {"worker_id": wid, "cuda_available": False, "gpu_name": None, "vram_total_mb": None, "checkpoint_hashes": hashes, "stage": "idle"},
            "hrd-hb-1",
        ).status_code == 200

        # Submit 2 valid jobs cleanly, then trigger rate limit on 4th submission within 60s
        sids: list[str] = []
        for idx in range(3):
            r = tc.post(
                "/api/simulations/run",
                json={"case_id": "Case-0", "execution_mode": "reference", "nx": 11, "nt": 11},
                headers={"Authorization": f"Bearer {tok}"},
            )
            assert r.status_code == 202
            sids.append(r.json()["simulation_id"])
        r_rl = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-0", "execution_mode": "reference", "nx": 11, "nt": 11},
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert r_rl.status_code == 429
        assert r_rl.json()["error"]["code"] == "rate_limit_exceeded"

        x = np.linspace(0.0, 1.0, 11)
        t = np.linspace(0.0, 1.0, 11)
        T = np.full((11, 11), 0.5, dtype=np.float64)
        raw, sha, nbytes = serialize_npz_uncompressed_bytes(x=x, y=None, t=t, T_field=T)
        meta = {
            "simulation_id": sids[0],
            "case_id": "Case-0",
            "is_canonical": False,
            "scientifically_validated": False,
            "validation_disclaimer": "Custom test",
            "governing_equation": "rho*cp*dT/dt = div(k*grad(T))",
            "material": {"name": "Custom", "k": 80.0, "rho": 7850.0, "cp": 460.0, "units": {"k": "dimensionless"}},
            "geometry": {"Lx": 1.0, "Ly": None, "units": "m"},
            "initial_conditions": {"kind": "sine"},
            "boundary_conditions": {"left": {"kind": "dirichlet", "value": 0.0}},
            "time_interval": {"t_max": 1.0, "units": "s"},
            "resolution": {"nx": 11, "ny": None, "nt": 11},
            "execution_mode": "reference",
            "model_type": None,
            "checkpoint_identity": None,
            "compute_device": "cpu",
            "allow_tf32": False,
            "reference_solver": "Crank-Nicolson",
            "reference_quality_kind": "coarse_on_grid_cn",
        }
        snap = {
            "energy_payload": {
                "E_scale_J": 1.0, "max_imbalance": 0.001, "final_imbalance": 0.001,
                "window_note": "full", "full_interval_max_imbalance": 0.001,
                "delta_U_J": [0.0], "Q_bdry_net_J": [0.0], "imbalance_ratio": [0.0], "boundary_flux_mismatch": None,
            },
            "timing_payload": {"total_elapsed_s": 0.1, "inference_or_solve_elapsed_s": 0.05, "model_load_elapsed_s": 0.0, "energy_audit_elapsed_s": 0.05},
            "provenance_payload": {"is_prediction": False, "source_label": "Reference"},
            "exec_mode_resolved": "reference",
        }

        # Job 0: Idempotent complete replay succeeds (200)
        r_c1 = _signed_post("/api/internal/workers/jobs/claim", {}, "hrd-claim-1")
        assert r_c1.status_code == 200, r_c1.text
        up0 = _signed_post(f"/api/internal/workers/jobs/{sids[0]}/upload-url", {"attempt": 1, "result_bytes": nbytes, "result_sha256": sha}, "hrd-upload-1").json()
        art.write_direct(up0["object_key"], raw)
        comp_body = {
            "attempt": 1, "result_sha256": sha, "result_bytes": nbytes, "execution_time_s": 0.1,
            "validation_status": "unvalidated", "validation_label": "Custom", "scientifically_validated": False,
            "metadata_json": meta, "snapshot_json": snap,
        }
        assert _signed_post(f"/api/internal/workers/jobs/{sids[0]}/complete", comp_body, "hrd-done-0001").status_code == 200
        assert _signed_post(f"/api/internal/workers/jobs/{sids[0]}/complete", comp_body, "hrd-done-replay-1").status_code == 200

        # Job 1: Corrupt upload triggers 409 AND automatically deletes poisoned artifact blob
        assert _signed_post("/api/internal/workers/jobs/claim", {}, "hrd-claim-2").status_code == 200
        up1 = _signed_post(f"/api/internal/workers/jobs/{sids[1]}/upload-url", {"attempt": 1, "result_bytes": nbytes, "result_sha256": sha}, "hrd-upload-2").json()
        art.write_direct(up1["object_key"], b"X" * nbytes)
        bad_comp = _signed_post(f"/api/internal/workers/jobs/{sids[1]}/complete", {**comp_body, "metadata_json": {**meta, "simulation_id": sids[1]}}, "hrd-done-0002")
        assert bad_comp.status_code == 409
        with pytest.raises(Exception, match="not found"):
            art.head_object_length(up1["object_key"])

        # Lease expiry on Job 1 reports orphan_object_keys cleanly to reaper
        h["clock"].advance(35.0)
        reap_res = repo.reap_expired()
        assert up1["object_key"] in reap_res["orphan_object_keys"]


def test_hybrid_health_reports_real_queue_counts(tmp_path: Path) -> None:
    """R1-ARCH-5: /api/health in hybrid mode reported queued_jobs = active_jobs = 0 regardless of the queue."""
    h = make_hybrid_harness(tmp_path)
    repo: SQLiteHybridRepository = h["repo"]
    wid, _priv = enroll_active_worker(repo)
    for i in range(3):
        repo.enqueue_job(
            simulation_id=f"q{i}", owner_sub=f"u{i}", idempotency_key=None, is_canonical=True,
            request_json={"case_id": "Case-0", "execution_mode": "reference"},
        )
    assert repo.claim_next_job(wid) is not None
    with TestClient(h["app"]) as client:
        body = client.get("/api/health").json()
    assert (body["queued_jobs"], body["active_jobs"]) == (2, 1)
