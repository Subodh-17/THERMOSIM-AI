"""Phase G test matrix: DB-backed 850 MiB storage quota enforcement, S3 413/507 mapping, and owner-scoped deletion."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import threading
from typing import Any, Iterator

from fastapi.testclient import TestClient
import httpx
import numpy as np
import psycopg
import pytest

from thermosim.backend.app import _reap_and_delete_leftovers, create_app
from thermosim.backend.artifacts import (
    LocalDirectoryArtifactStore,
    R2ArtifactStore,
    map_storage_http_error,
    serialize_npz_uncompressed_bytes,
)
from thermosim.backend.auth import AuthenticatedUser, WorkerSignatureVerifier
from thermosim.backend.core import DEFAULT_MAX_STORAGE_BYTES, BackendError, BackendSettings
from thermosim.backend.hybrid_repo import PostgresHybridRepository, SQLiteHybridRepository
from .hybrid_helpers import (
    LocalPostgresCluster,
    MutableClock,
    OIDCIssuerFixture,
    apply_all_migrations,
    expected_checkpoint_hashes_from_manifests,
    find_pg_bin,
    generate_ed25519_test_keys,
    repo_root,
    sign_test_worker_headers,
)


def _sample_npz() -> tuple[bytes, str, int, dict, dict]:
    x = np.linspace(0.0, 1.0, 11, dtype=np.float64)
    t = np.linspace(0.0, 0.1, 5, dtype=np.float64)
    T = np.full((5, 11), 300.0, dtype=np.float64)
    raw, sha, nbytes = serialize_npz_uncompressed_bytes(x=x, y=None, t=t, T_field=T)
    meta = {
        "simulation_id": "placeholder",
        "case_id": "Case-0",
        "is_canonical": True,
        "scientifically_validated": True,
        "validation_disclaimer": "test",
        "governing_equation": "dT/dt = alpha * d2T/dx2",
        "material": {"name": "Cu", "k": 1.0, "rho": 1.0, "cp": 1.0, "units": {"k": "dimensionless"}},
        "geometry": {"Lx": 1.0, "Ly": None, "units": "m"},
        "initial_conditions": {"kind": "uniform"},
        "boundary_conditions": {"left": {"kind": "dirichlet", "value": 300.0}},
        "time_interval": {"t_min": 0.0, "t_max": 0.1, "units": "s"},
        "resolution": {"nx": 11, "ny": None, "nt": 5},
        "execution_mode": "reference",
        "model_type": None,
        "checkpoint_identity": None,
        "compute_device": "cpu",
        "allow_tf32": False,
        "reference_solver": "analytical",
    }
    snap = {
        "exec_mode_resolved": "reference",
        "delta_u_final_J": 0.0,
        "e_scale_J": 1.0,
        "energy_payload": {
            "E_scale_J": 1.0,
            "max_imbalance": 0.0,
            "final_imbalance": 0.0,
            "window_note": "ok",
            "full_interval_max_imbalance": 0.0,
            "delta_U_J": [0.0] * 5,
            "Q_bdry_net_J": [0.0] * 5,
            "imbalance_ratio": [0.0] * 5,
            "boundary_flux_mismatch": None,
        },
        "timing_payload": {
            "total_elapsed_s": 0.01,
            "inference_or_solve_elapsed_s": 0.01,
            "energy_audit_elapsed_s": 0.0,
            "model_load_elapsed_s": 0.0,
        },
        "provenance_payload": {"is_prediction": False, "source_label": "reference"},
    }
    return raw, sha, nbytes, meta, snap


class _Harness:
    def __init__(
        self,
        tmp_path: Path,
        *,
        max_storage_bytes: int,
        max_user_storage_bytes: int | None = None,
        pg_dsn: str | None = None,
    ) -> None:
        self.root = repo_root()
        self.outputs_dir = self.root / "experiments" / "pinn" / "outputs"
        self.clock = MutableClock()
        self.oidc = OIDCIssuerFixture()
        if pg_dsn is not None:
            self.repo = PostgresHybridRepository(pg_dsn, now_fn=self.clock.now_dt_fn)
        else:
            self.repo = SQLiteHybridRepository(tmp_path / "hybrid_quota.db", now_fn=self.clock.now_dt_fn)
        self.store = LocalDirectoryArtifactStore(tmp_path / "artifacts")
        self.w_priv, self.w_pub = generate_ed25519_test_keys()
        self.worker_id = "w-quota-01"
        self.repo.register_worker(
            worker_id=self.worker_id,
            display_name="Quota Test Worker",
            public_key_pem=self.w_pub,
            initial_status="active",
        )
        hashes = expected_checkpoint_hashes_from_manifests(self.outputs_dir)
        self.repo.record_heartbeat(
            worker_id=self.worker_id,
            cuda_available=False,
            gpu_name=None,
            vram_total_mb=None,
            checkpoint_hashes=hashes,
            checkpoints_valid=True,
            active_job_id=None,
            active_attempt=None,
            stage="idle",
        )
        self.settings = BackendSettings(
            deployment_mode="hybrid_api",
            outputs_dir=self.outputs_dir,
            runs_dir=None,
            database_url="postgresql://test/unused",
            oidc_issuer=self.oidc.issuer,
            oidc_audience=self.oidc.audience,
            oidc_jwks_url="https://auth.example.supabase.co/.well-known/jwks.json",
            r2_endpoint_url="https://s3.example.test",
            r2_bucket="test-private",
            r2_access_key_id="ak",
            r2_secret_access_key="sk",
            max_storage_bytes=max_storage_bytes,
            max_user_storage_bytes=max_user_storage_bytes,
            max_queued_jobs=16,
            max_user_active_jobs=8,
            allow_unconfigured_hybrid_for_tests=True,
        )
        w_verifier = WorkerSignatureVerifier(
            get_worker=self.repo.get_worker,
            consume_nonce=self.repo.consume_worker_nonce,
            now_fn=self.clock.now_ts,
        )
        self.app = create_app(
            self.settings,
            hybrid_repo=self.repo,
            artifact_store=self.store,
            oidc_verifier=self.oidc.make_verifier(),
            worker_verifier=w_verifier,
        )
        self.client = TestClient(self.app)
        self.client.__enter__()
        self._nonce = 0
        self._nlock = threading.Lock()

    def close(self) -> None:
        self.client.__exit__(None, None, None)
        self.repo.close()

    def user_headers(self, sub: str, role: str = "runner") -> dict[str, str]:
        return {"Authorization": f"Bearer {self.oidc.mint(sub, role=role)}"}

    def worker_post(self, path: str, payload: dict) -> httpx.Response:
        import json

        body = json.dumps(payload).encode("utf-8")
        with self._nlock:
            self._nonce += 1
            n = f"test-nonce-{self._nonce:04d}"
        hdrs = sign_test_worker_headers(
            worker_id=self.worker_id,
            private_key=self.w_priv,
            method="POST",
            path=path,
            body=body,
            now_fn=self.clock.now_ts,
            nonce=n,
        )
        hdrs["Content-Type"] = "application/json"
        return self.client.post(path, content=body, headers=hdrs)

    def submit(self, sub: str, *, nx: int = 11, nt: int = 5) -> httpx.Response:
        return self.client.post(
            "/api/simulations/run",
            json={"case_id": "Case-0", "execution_mode": "reference", "nx": nx, "nt": nt},
            headers=self.user_headers(sub),
        )

    def claim_upload_complete(self, sim_id: str, raw: bytes, sha: str, nbytes: int, meta: dict, snap: dict) -> tuple[httpx.Response, httpx.Response, httpx.Response]:
        c = self.worker_post("/api/internal/workers/jobs/claim", {})
        assert c.status_code == 200 and c.json()["job"]["simulation_id"] == sim_id
        attempt = c.json()["job"]["attempt"]
        up = self.worker_post(
            f"/api/internal/workers/jobs/{sim_id}/upload-url",
            {"attempt": attempt, "result_bytes": nbytes, "result_sha256": sha},
        )
        if up.status_code == 200:
            self.store.write_direct(up.json()["object_key"], raw)
        comp = self.worker_post(
            f"/api/internal/workers/jobs/{sim_id}/complete",
            {
                "attempt": attempt,
                "result_sha256": sha,
                "result_bytes": nbytes,
                "execution_time_s": 0.05,
                "validation_status": "reference_only",
                "validation_label": "Reference Only",
                "scientifically_validated": False,
                "metadata_json": meta,
                "snapshot_json": snap,
            },
        )
        return c, up, comp


def test_default_quota_is_850_mib() -> None:
    assert DEFAULT_MAX_STORAGE_BYTES == 850 * 1024 * 1024 == 891_289_600
    assert BackendSettings().max_storage_bytes == 891_289_600


def test_quota_below_exact_above_and_no_silent_deletion(tmp_path: Path) -> None:
    raw, sha, nbytes, meta, snap = _sample_npz()
    # Cap equals EXACTLY 2 artifacts -> 1st below, 2nd exact, 3rd rejected with 507
    h = _Harness(tmp_path, max_storage_bytes=2 * nbytes)
    try:
        # 1. Below-quota upload
        r1 = h.submit("alice")
        assert r1.status_code == 202
        s1 = r1.json()["simulation_id"]
        _c1, up1, comp1 = h.claim_upload_complete(s1, raw, sha, nbytes, meta, snap)
        assert up1.status_code == 200
        assert comp1.status_code == 200
        assert h.repo.get_storage_usage() == {"committed_bytes": nbytes, "reserved_bytes": 0, "total_bytes": nbytes}

        # 2. Exactly-at-quota upload succeeds
        r2 = h.submit("alice")
        assert r2.status_code == 202
        s2 = r2.json()["simulation_id"]
        _c2, up2, comp2 = h.claim_upload_complete(s2, raw, sha, nbytes, meta, snap)
        assert up2.status_code == 200
        assert comp2.status_code == 200
        assert h.repo.get_storage_usage() == {"committed_bytes": 2 * nbytes, "reserved_bytes": 0, "total_bytes": 2 * nbytes}

        # 3. Above-quota submission rejected with HTTP 507 storage_quota_exceeded
        r3 = h.submit("alice")
        assert r3.status_code == 507
        assert r3.json()["error"]["code"] == "storage_quota_exceeded"

        # 4. Duplicate completion callback does NOT double-count storage
        comp2_dup = h.worker_post(
            f"/api/internal/workers/jobs/{s2}/complete",
            {
                "attempt": 1,
                "result_sha256": sha,
                "result_bytes": nbytes,
                "execution_time_s": 0.05,
                "validation_status": "reference_only",
                "validation_label": "Reference Only",
                "scientifically_validated": False,
                "metadata_json": meta,
                "snapshot_json": snap,
            },
        )
        assert comp2_dup.status_code == 200
        assert h.repo.get_storage_usage()["committed_bytes"] == 2 * nbytes

        # 5. Completed artifacts are NEVER silently deleted to make room
        assert h.client.get(f"/api/simulations/{s1}/results?encoding=json", headers=h.user_headers("alice")).status_code == 200
        assert h.client.get(f"/api/simulations/{s2}/results?encoding=json", headers=h.user_headers("alice")).status_code == 200
        assert h.repo.list_jobs_for_owner("alice")[1] == 2
    finally:
        h.close()


def test_quota_upload_above_cap_rejected_and_reservation_released_on_failure(tmp_path: Path) -> None:
    raw, sha, nbytes, _meta, _snap = _sample_npz()
    h = _Harness(tmp_path, max_storage_bytes=nbytes + 100)
    try:
        r1 = h.submit("alice")
        r2 = h.submit("bob")
        assert r1.status_code == 202 and r2.status_code == 202
        s1 = r1.json()["simulation_id"]
        s2 = r2.json()["simulation_id"]

        # Worker claims s1 and reserves nbytes
        c1 = h.worker_post("/api/internal/workers/jobs/claim", {})
        assert c1.json()["job"]["simulation_id"] == s1
        up1 = h.worker_post(
            f"/api/internal/workers/jobs/{s1}/upload-url",
            {"attempt": 1, "result_bytes": nbytes, "result_sha256": sha},
        )
        assert up1.status_code == 200
        assert h.repo.get_storage_usage()["reserved_bytes"] == nbytes

        # Worker claims s2; attempting to reserve another nbytes exceeds cap -> 507 & zero leaked reservation on s2
        c2 = h.worker_post("/api/internal/workers/jobs/claim", {})
        assert c2.json()["job"]["simulation_id"] == s2
        up2 = h.worker_post(
            f"/api/internal/workers/jobs/{s2}/upload-url",
            {"attempt": 1, "result_bytes": nbytes, "result_sha256": sha},
        )
        assert up2.status_code == 507
        assert up2.json()["error"]["code"] == "storage_quota_exceeded"
        assert h.repo.get_storage_usage()["reserved_bytes"] == nbytes

        # Reporting failure on s1 releases s1's reservation atomically
        fail1 = h.worker_post(
            f"/api/internal/workers/jobs/{s1}/fail",
            {"attempt": 1, "error_code": "upload_failed", "error_message": "Simulated upload error"},
        )
        assert fail1.status_code == 200
        assert h.repo.get_storage_usage() == {"committed_bytes": 0, "reserved_bytes": 0, "total_bytes": 0}

        # Now s2 can reserve cleanly!
        up2_retry = h.worker_post(
            f"/api/internal/workers/jobs/{s2}/upload-url",
            {"attempt": 1, "result_bytes": nbytes, "result_sha256": sha},
        )
        assert up2_retry.status_code == 200
        assert h.repo.get_storage_usage()["reserved_bytes"] == nbytes

        # Presigned PUT creation failure releases reservation immediately
        orig_put = h.store.create_presigned_put

        def _boom(*args, **kwargs):
            raise RuntimeError("s3 signer error")

        h.store.create_presigned_put = _boom  # type: ignore[method-assign]
        try:
            with pytest.raises(RuntimeError):
                h.app.state.hybrid_service.worker_upload_url(
                    type("W", (), {"worker_id": h.worker_id})(),
                    s2,
                    type("P", (), {"attempt": 1, "result_bytes": nbytes, "result_sha256": sha})(),
                )
        finally:
            h.store.create_presigned_put = orig_put  # type: ignore[method-assign]
        assert h.repo.get_storage_usage()["reserved_bytes"] == 0
    finally:
        h.close()


def test_concurrent_upload_reservations_allow_exactly_one(tmp_path: Path) -> None:
    _raw, sha, nbytes, _meta, _snap = _sample_npz()
    h = _Harness(tmp_path, max_storage_bytes=nbytes)
    try:
        sids = []
        for i in range(4):
            r = h.submit(f"user_{i}")
            assert r.status_code == 202
            sids.append(r.json()["simulation_id"])
        claimed = []
        for _ in range(4):
            c = h.worker_post("/api/internal/workers/jobs/claim", {})
            assert c.status_code == 200 and c.json()["job"] is not None
            claimed.append((c.json()["job"]["simulation_id"], c.json()["job"]["attempt"]))

        def _reserve(pair: tuple[str, int]) -> int:
            sid, att = pair
            try:
                h.repo.mark_uploading(
                    simulation_id=sid,
                    worker_id=h.worker_id,
                    attempt=att,
                    object_key=f"results/test/{sid}/attempt_{att}.npz",
                    reserved_bytes=nbytes,
                    max_storage_bytes=nbytes,
                )
                return 200
            except BackendError as exc:
                return exc.status_code

        with ThreadPoolExecutor(max_workers=4) as pool:
            codes = list(pool.map(_reserve, claimed))

        assert sorted(codes) == [200, 507, 507, 507]
        assert h.repo.get_storage_usage()["reserved_bytes"] == nbytes
    finally:
        h.close()


def test_s3_http_413_and_507_mapping() -> None:
    e413 = map_storage_http_error("PUT", 413, object_key="k1")
    assert (e413.status_code, e413.code) == (413, "artifact_too_large")
    e413_xml = map_storage_http_error("PUT", 400, object_key="k1", body_text="<Code>EntityTooLarge</Code>")
    assert (e413_xml.status_code, e413_xml.code) == (413, "artifact_too_large")
    e507 = map_storage_http_error("PUT", 507, object_key="k1")
    assert (e507.status_code, e507.code) == (507, "storage_quota_exceeded")
    e507_xml = map_storage_http_error("PUT", 503, object_key="k1", body_text="<Code>InsufficientStorage</Code>")
    assert (e507_xml.status_code, e507_xml.code) == (507, "storage_quota_exceeded")

    # Verify R2ArtifactStore maps 507 on GET and fails closed on 500 DELETE (preserves DB for retry)
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(507, text="<Error><Code>InsufficientStorage</Code></Error>")
        if request.method == "DELETE" and "fail-delete" in str(request.url):
            return httpx.Response(500, text="Internal error")
        if request.method == "DELETE":
            return httpx.Response(404, text="Not found")
        return httpx.Response(200)

    r2 = R2ArtifactStore(
        endpoint_url="https://s3.example.test",
        bucket="priv",
        access_key_id="ak",
        secret_access_key="sk",
        region="ap-south-1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    with pytest.raises(BackendError) as exc_get:
        r2.read_object_bounded("results/a/b.npz")
    assert (exc_get.value.status_code, exc_get.value.code) == (507, "storage_quota_exceeded")

    with pytest.raises(BackendError) as exc_del:
        r2.delete_object("results/fail-delete/b.npz")
    assert exc_del.value.status_code == 502

    # 404 on DELETE is idempotent success
    r2.delete_object("results/already-gone/b.npz")


def test_owner_scoped_deletion_idempotency_and_partial_retry(tmp_path: Path) -> None:
    raw, sha, nbytes, meta, snap = _sample_npz()
    h = _Harness(tmp_path, max_storage_bytes=nbytes)
    try:
        r1 = h.submit("alice")
        assert r1.status_code == 202
        s1 = r1.json()["simulation_id"]
        _c1, up1, comp1 = h.claim_upload_complete(s1, raw, sha, nbytes, meta, snap)
        assert up1.status_code == 200 and comp1.status_code == 200
        obj_key = up1.json()["object_key"]

        # Quota is full
        assert h.repo.get_storage_usage()["committed_bytes"] == nbytes
        assert h.submit("alice").status_code == 507

        # 1. Unauthorized deletion -> 401
        assert h.client.delete(f"/api/simulations/{s1}").status_code == 401

        # 2. Cross-owner deletion -> 404 (does not delete or reveal record)
        cross = h.client.delete(f"/api/simulations/{s1}", headers=h.user_headers("mallory"))
        assert cross.status_code == 404
        assert cross.json()["error"]["code"] == "simulation_not_found"
        assert h.repo.get_storage_usage()["committed_bytes"] == nbytes
        assert h.store.head_object_length(obj_key) == nbytes

        # 3. Partial deletion failure (storage error preserves DB row + quota for safe retry!)
        orig_del = h.store.delete_object

        def _fail_del(_key: str) -> None:
            raise BackendError(502, "artifact_store_error", "Transient storage failure")

        h.store.delete_object = _fail_del  # type: ignore[method-assign]
        try:
            d_fail = h.client.delete(f"/api/simulations/{s1}", headers=h.user_headers("alice"))
            assert d_fail.status_code == 502
        finally:
            h.store.delete_object = orig_del  # type: ignore[method-assign]
        # DB row still exists with deletion_requested_at set AND quota still counts it
        row_mid = h.repo.get_job_for_owner(s1, "alice")
        assert row_mid is not None and row_mid["deletion_requested_at"] is not None
        assert h.repo.get_storage_usage()["committed_bytes"] == nbytes
        assert h.client.get(f"/api/simulations/{s1}/metadata", headers=h.user_headers("alice")).status_code == 409

        # 4. Retry succeeds -> artifact deleted, DB row removed, quota freed, audit_log preserved
        d_ok = h.client.delete(f"/api/simulations/{s1}", headers=h.user_headers("alice"))
        assert d_ok.status_code == 200
        assert d_ok.json() == {
            "simulation_id": s1,
            "deleted": True,
            "already_deleted": False,
            "artifact_deleted": True,
            "freed_bytes": nbytes,
            "status": "deleted",
        }
        assert h.repo.get_storage_usage() == {"committed_bytes": 0, "reserved_bytes": 0, "total_bytes": 0}
        with pytest.raises(BackendError) as exc_gone:
            h.store.head_object_length(obj_key)
        assert exc_gone.value.status_code == 404
        audit_actions = [e["action"] for e in h.repo.list_audit_events(target_id=s1)]
        assert "deletion_requested" in audit_actions
        assert "simulation_deleted" in audit_actions

        # 5. Repeated deletion by owner is idempotent (200 already_deleted=True); non-owner still gets 404
        d_dup = h.client.delete(f"/api/simulations/{s1}", headers=h.user_headers("alice"))
        assert d_dup.status_code == 200
        assert d_dup.json()["already_deleted"] is True
        assert d_dup.json()["freed_bytes"] == 0
        assert h.client.delete(f"/api/simulations/{s1}", headers=h.user_headers("mallory")).status_code == 404

        # 6. Quota freed -> new upload now succeeds!
        r_after = h.submit("alice")
        assert r_after.status_code == 202
    finally:
        h.close()


def test_quota_and_deletion_on_disposable_local_postgres(tmp_path: Path) -> None:
    pg_bin = find_pg_bin()
    if pg_bin is None:
        pytest.skip("PostgreSQL binaries unavailable in this environment.")
    cluster = LocalPostgresCluster(pg_bin, tmp_path / "pg_quota")
    dsn = cluster.init_and_start()
    try:
        with psycopg.connect(dsn, autocommit=True) as conn:
            apply_all_migrations(conn)
        raw, sha, nbytes, meta, snap = _sample_npz()
        h = _Harness(tmp_path, max_storage_bytes=nbytes, pg_dsn=dsn)
        try:
            r1 = h.submit("alice")
            assert r1.status_code == 202
            s1 = r1.json()["simulation_id"]
            _c1, up1, comp1 = h.claim_upload_complete(s1, raw, sha, nbytes, meta, snap)
            assert up1.status_code == 200 and comp1.status_code == 200
            assert h.submit("alice").status_code == 507
            d = h.client.delete(f"/api/simulations/{s1}", headers=h.user_headers("alice"))
            assert d.status_code == 200 and d.json()["freed_bytes"] == nbytes
            assert h.repo.get_storage_usage() == {"committed_bytes": 0, "reserved_bytes": 0, "total_bytes": 0}
            assert h.submit("alice").status_code == 202
        finally:
            h.close()
    finally:
        cluster.stop()


def test_cors_preflight_allows_delete_only_for_trusted_origin(tmp_path: Path) -> None:
    h = _Harness(tmp_path, max_storage_bytes=10_000_000)
    try:
        allowed_origin = "http://127.0.0.1:5173"
        preflight_ok = h.client.options(
            "/api/simulations/sim_cors_check",
            headers={
                "Origin": allowed_origin,
                "Access-Control-Request-Method": "DELETE",
                "Access-Control-Request-Headers": "Authorization,Content-Type",
            },
        )
        assert preflight_ok.status_code == 200
        assert preflight_ok.headers.get("access-control-allow-origin") == allowed_origin
        allow_methods = {m.strip().upper() for m in (preflight_ok.headers.get("access-control-allow-methods") or "").split(",")}
        assert "DELETE" in allow_methods
        assert preflight_ok.headers.get("access-control-allow-credentials") is None

        preflight_bad = h.client.options(
            "/api/simulations/sim_cors_check",
            headers={
                "Origin": "https://untrusted.example.com",
                "Access-Control-Request-Method": "DELETE",
                "Access-Control-Request-Headers": "Authorization,Content-Type",
            },
        )
        assert preflight_bad.status_code == 400
    finally:
        h.close()


def _ask_url(h: _Harness, sid: str, attempt: int, sha: str, nbytes: int) -> Any:
    return h.worker_post(f"/api/internal/workers/jobs/{sid}/upload-url", {"attempt": attempt, "result_bytes": nbytes, "result_sha256": sha})


def _attempt_1_lost_after_its_upload(h: _Harness, sha: str, nbytes: int) -> tuple[str, str]:
    sid = h.submit("user_1").json()["simulation_id"]
    assert h.worker_post("/api/internal/workers/jobs/claim", {}).json()["job"]["attempt"] == 1
    key = _ask_url(h, sid, 1, sha, nbytes).json()["object_key"]
    h.store.write_direct(key, b"x")
    h.clock.advance(60.0)
    assert h.repo.reap_expired()["requeued"] == 1  # the clean-up itself has not run yet
    assert h.worker_post("/api/internal/workers/jobs/claim", {}).json()["job"]["attempt"] == 2
    return sid, key


@pytest.mark.parametrize("fault", [BackendError(502, "artifact_store_unreachable", "down"), TimeoutError("storage timeout")])
def test_the_next_attempt_uploads_only_once_the_lost_attempts_file_is_gone(tmp_path: Path, fault: Exception) -> None:
    _raw, sha, nbytes, _meta, _snap = _sample_npz()
    h = _Harness(tmp_path, max_storage_bytes=10 * nbytes)
    try:
        sid, first = _attempt_1_lost_after_its_upload(h, sha, nbytes)
        delete = h.store.delete_object

        def _refuse(_key: str) -> None:
            raise fault

        h.store.delete_object = _refuse
        for _ in range(3):
            refused = _ask_url(h, sid, 2, sha, nbytes)
            assert (refused.status_code, refused.json()["error"]["code"]) == (503, "earlier_upload_not_removed")
        # The worker gives up. Its report must not lose the file either: the row goes on naming it, and it still counts.
        assert h.worker_post(f"/api/internal/workers/jobs/{sid}/fail", {"attempt": 2, "error_code": "x", "error_message": "x"}).status_code == 200
        assert _stored(h, [first]) == [True]
        assert h.repo.get_job_for_owner(sid, "user_1")["result_object_key"] == first
        assert h.repo.get_storage_usage()["reserved_bytes"] == nbytes

        h.store.delete_object = delete
        _reap_and_delete_leftovers(h.repo, h.store)
        assert _stored(h, [first]) == [False] and h.repo.get_storage_usage()["total_bytes"] == 0
    finally:
        h.close()


def test_a_late_request_of_the_lost_attempt_does_not_delete_the_current_file(tmp_path: Path) -> None:
    """The same workstation can take the run again, so its worker id alone does not tell the attempts apart."""
    _raw, sha, nbytes, _meta, _snap = _sample_npz()
    h = _Harness(tmp_path, max_storage_bytes=10 * nbytes)
    try:
        sid, first = _attempt_1_lost_after_its_upload(h, sha, nbytes)
        second = _ask_url(h, sid, 2, sha, nbytes).json()["object_key"]
        assert _stored(h, [first]) == [False]
        h.store.write_direct(second, b"x")
        assert _ask_url(h, sid, 1, sha, nbytes).json()["error"]["code"] == "lease_lost"
        assert _stored(h, [second]) == [True]
    finally:
        h.close()


def test_deleting_a_run_also_removes_an_upload_that_arrived_after_the_clean_up(tmp_path: Path) -> None:
    _raw, sha, nbytes, _meta, _snap = _sample_npz()
    h = _Harness(tmp_path, max_storage_bytes=10 * nbytes)
    try:
        sid, first = _attempt_1_lost_after_its_upload(h, sha, nbytes)
        _reap_and_delete_leftovers(h.repo, h.store)
        h.store.write_direct(first, b"x")  # it was under way when the lease ran out
        h.worker_post(f"/api/internal/workers/jobs/{sid}/fail", {"attempt": 2, "error_code": "x", "error_message": "x"})
        assert h.repo.get_job_for_owner(sid, "user_1")["result_object_key"] is None
        h.app.state.hybrid_service.delete_simulation(sid, AuthenticatedUser(sub="user_1", role="runner"))
        assert _stored(h, [first]) == [False]
    finally:
        h.close()


def _stored(h: _Harness, keys: list[str]) -> list[bool]:
    return [h.store._safe_path(k).exists() for k in keys]
