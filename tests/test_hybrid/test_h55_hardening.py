"""H5.5 targeted hardening tests for M1 (artifact accounting), M3 (scientific trust), and M4 (atomic validation)."""

from __future__ import annotations

import hashlib
import math
import threading
from pathlib import Path

import numpy as np
import psycopg
import pytest

from thermosim.backend.artifacts import serialize_npz_uncompressed_bytes
from thermosim.backend.core import BackendError
from tests.test_hybrid.hybrid_helpers import LocalPostgresCluster, apply_all_migrations, find_pg_bin
from tests.test_hybrid.test_storage_quota_and_deletion import _Harness, _sample_npz


def _claim_and_upload(h: _Harness, sim_id: str, raw: bytes, sha: str, nbytes: int) -> tuple[int, str]:
    c = h.worker_post("/api/internal/workers/jobs/claim", {})
    assert c.status_code == 200 and c.json()["job"]["simulation_id"] == sim_id
    attempt = c.json()["job"]["attempt"]
    up = h.worker_post(
        f"/api/internal/workers/jobs/{sim_id}/upload-url",
        {"attempt": attempt, "result_bytes": nbytes, "result_sha256": sha},
    )
    assert up.status_code == 200
    obj_key = up.json()["object_key"]
    h.store.write_direct(obj_key, raw)
    return attempt, obj_key


def _complete_payload(attempt: int, sha: str, nbytes: int, meta: dict, snap: dict, **overrides) -> dict:
    body = {
        "attempt": attempt,
        "result_sha256": sha,
        "result_bytes": nbytes,
        "execution_time_s": 0.05,
        "validation_status": "reference_only",
        "validation_label": "Reference Only",
        "scientifically_validated": False,
        "metadata_json": meta,
        "snapshot_json": snap,
    }
    body.update(overrides)
    return body


# ---------------------------------------------------------------------------
# M1 — Artifact accounting after failed /complete & /fail
# ---------------------------------------------------------------------------


def test_m1_transient_head_502_preserves_artifact_and_allows_retry(tmp_path: Path) -> None:
    raw, sha, nbytes, meta, snap = _sample_npz()
    h = _Harness(tmp_path, max_storage_bytes=nbytes + 100)
    try:
        r = h.submit("alice")
        assert r.status_code == 202
        sid = r.json()["simulation_id"]
        attempt, obj_key = _claim_and_upload(h, sid, raw, sha, nbytes)

        orig_head = h.store.head_object_length
        h.store.head_object_length = lambda _k: (_ for _ in ()).throw(BackendError(502, "artifact_store_unreachable", "boom"))  # type: ignore[method-assign]
        try:
            fail_comp = h.worker_post(
                f"/api/internal/workers/jobs/{sid}/complete",
                _complete_payload(attempt, sha, nbytes, meta, snap),
            )
            assert fail_comp.status_code == 502
        finally:
            h.store.head_object_length = orig_head  # type: ignore[method-assign]

        # Valid artifact must still exist & stay reserved in quota
        assert h.store.head_object_length(obj_key) == nbytes
        assert h.repo.get_storage_usage() == {"committed_bytes": 0, "reserved_bytes": nbytes, "total_bytes": nbytes}

        # Retry succeeds cleanly with zero double-counting
        ok_comp = h.worker_post(
            f"/api/internal/workers/jobs/{sid}/complete",
            _complete_payload(attempt, sha, nbytes, meta, snap),
        )
        assert ok_comp.status_code == 200
        dup_comp = h.worker_post(
            f"/api/internal/workers/jobs/{sid}/complete",
            _complete_payload(attempt, sha, nbytes, meta, snap),
        )
        assert dup_comp.status_code == 200
        assert h.repo.get_storage_usage() == {"committed_bytes": nbytes, "reserved_bytes": 0, "total_bytes": nbytes}
    finally:
        h.close()


def test_m1_fail_job_deletes_object_or_keeps_quota_counted_when_delete_fails(tmp_path: Path) -> None:
    raw, sha, nbytes, _meta, _snap = _sample_npz()
    h = _Harness(tmp_path, max_storage_bytes=2 * nbytes)
    try:
        # Case A: S3 delete succeeds -> object removed, key cleared, quota released to 0
        r1 = h.submit("alice")
        sid1 = r1.json()["simulation_id"]
        att1, key1 = _claim_and_upload(h, sid1, raw, sha, nbytes)
        f1 = h.worker_post(
            f"/api/internal/workers/jobs/{sid1}/fail",
            {"attempt": att1, "error_code": "complete_failed", "error_message": "Simulated failure"},
        )
        assert f1.status_code == 200
        row1 = h.repo.get_job_for_owner(sid1, "alice")
        assert row1 is not None and row1["status"] == "failed" and row1["result_object_key"] is None
        with pytest.raises(BackendError) as exc1:
            h.store.head_object_length(key1)
        assert exc1.value.status_code == 404
        assert h.repo.get_storage_usage()["total_bytes"] == 0

        # Case B: S3 delete fails -> key AND reserved bytes remain counted until user DELETEs failed job
        r2 = h.submit("alice")
        sid2 = r2.json()["simulation_id"]
        att2, key2 = _claim_and_upload(h, sid2, raw, sha, nbytes)
        orig_del = h.store.delete_object
        h.store.delete_object = lambda _k: (_ for _ in ()).throw(BackendError(502, "artifact_store_unreachable", "s3 down"))  # type: ignore[method-assign]
        try:
            f2 = h.worker_post(
                f"/api/internal/workers/jobs/{sid2}/fail",
                {"attempt": att2, "error_code": "complete_failed", "error_message": "Simulated failure"},
            )
            assert f2.status_code == 200
        finally:
            h.store.delete_object = orig_del  # type: ignore[method-assign]

        row2 = h.repo.get_job_for_owner(sid2, "alice")
        assert row2 is not None and row2["status"] == "failed" and row2["result_object_key"] == key2
        assert h.store.head_object_length(key2) == nbytes
        assert h.repo.get_storage_usage() == {"committed_bytes": 0, "reserved_bytes": nbytes, "total_bytes": nbytes}

        # Explicit owner DELETE removes the failed job's lingering blob and frees quota
        d2 = h.client.delete(f"/api/simulations/{sid2}", headers=h.user_headers("alice"))
        assert d2.status_code == 200 and d2.json()["freed_bytes"] == nbytes
        assert h.repo.get_storage_usage() == {"committed_bytes": 0, "reserved_bytes": 0, "total_bytes": 0}
        with pytest.raises(BackendError):
            h.store.head_object_length(key2)
    finally:
        h.close()


def test_m1_db_failure_during_complete_and_concurrent_complete_vs_fail(tmp_path: Path) -> None:
    raw, sha, nbytes, meta, snap = _sample_npz()
    h = _Harness(tmp_path, max_storage_bytes=2 * nbytes)
    try:
        # DB error during complete_job preserves blob & reservation for safe retry
        sid1 = h.submit("alice").json()["simulation_id"]
        att1, key1 = _claim_and_upload(h, sid1, raw, sha, nbytes)
        orig_complete = h.repo.complete_job
        h.repo.complete_job = lambda **kw: (_ for _ in ()).throw(RuntimeError("db tx boom"))  # type: ignore[method-assign]
        try:
            with pytest.raises(RuntimeError):
                h.app.state.hybrid_service.worker_complete_job(
                    type("W", (), {"worker_id": h.worker_id})(),
                    sid1,
                    type(
                        "P",
                        (),
                        _complete_payload(att1, sha, nbytes, meta, snap),
                    )(),
                )
        finally:
            h.repo.complete_job = orig_complete  # type: ignore[method-assign]
        assert h.store.head_object_length(key1) == nbytes
        assert h.repo.get_storage_usage() == {"committed_bytes": 0, "reserved_bytes": nbytes, "total_bytes": nbytes}
        assert h.worker_post(f"/api/internal/workers/jobs/{sid1}/complete", _complete_payload(att1, sha, nbytes, meta, snap)).status_code == 200

        # Concurrent complete vs fail on sid2: strictly one wins, never leaked or double-counted
        sid2 = h.submit("alice").json()["simulation_id"]
        att2, _key2 = _claim_and_upload(h, sid2, raw, sha, nbytes)
        barrier = threading.Barrier(2)
        results: dict[str, int] = {}

        def _do_complete() -> None:
            barrier.wait()
            results["complete"] = h.worker_post(
                f"/api/internal/workers/jobs/{sid2}/complete",
                _complete_payload(att2, sha, nbytes, meta, snap),
            ).status_code

        def _do_fail() -> None:
            barrier.wait()
            results["fail"] = h.worker_post(
                f"/api/internal/workers/jobs/{sid2}/fail",
                {"attempt": att2, "error_code": "race_err", "error_message": "race"},
            ).status_code

        t1 = threading.Thread(target=_do_complete)
        t2 = threading.Thread(target=_do_fail)
        t1.start(); t2.start(); t1.join(); t2.join()
        codes = sorted(results.values())
        assert codes[0] == 200 and codes[1] in (404, 409)
        usage = h.repo.get_storage_usage()
        row2 = h.repo.get_job_for_owner(sid2, "alice")
        assert row2 is not None
        if row2["status"] == "completed":
            assert usage == {"committed_bytes": 2 * nbytes, "reserved_bytes": 0, "total_bytes": 2 * nbytes}
            # HIGH-1 regression guard: a losing /fail must NEVER have deleted a committed artifact.
            assert h.store.head_object_length(_key2) == nbytes
        elif row2.get("result_object_key") is None:
            assert usage == {"committed_bytes": nbytes, "reserved_bytes": 0, "total_bytes": nbytes}
        else:
            # Windows concurrent open-file lock blocked unlink during /fail: M1 kept bytes counted until explicit DELETE.
            assert usage == {"committed_bytes": nbytes, "reserved_bytes": nbytes, "total_bytes": 2 * nbytes}
            d_race = h.client.delete(f"/api/simulations/{sid2}", headers=h.user_headers("alice"))
            assert d_race.status_code == 200 and d_race.json()["freed_bytes"] == nbytes
            assert h.repo.get_storage_usage() == {"committed_bytes": nbytes, "reserved_bytes": 0, "total_bytes": nbytes}
    finally:
        h.close()


def test_m1_postgres_counts_uncleaned_failed_artifact_bytes(tmp_path: Path) -> None:
    pg_bin = find_pg_bin()
    if pg_bin is None:
        pytest.skip("PostgreSQL binaries unavailable in this environment.")
    cluster = LocalPostgresCluster(pg_bin, tmp_path / "pg_m1")
    dsn = cluster.init_and_start()
    try:
        with psycopg.connect(dsn, autocommit=True) as conn:
            apply_all_migrations(conn)
        raw, sha, nbytes, _meta, _snap = _sample_npz()
        h = _Harness(tmp_path, max_storage_bytes=nbytes, pg_dsn=dsn)
        try:
            sid = h.submit("alice").json()["simulation_id"]
            att, key = _claim_and_upload(h, sid, raw, sha, nbytes)
            orig_del = h.store.delete_object
            h.store.delete_object = lambda _k: (_ for _ in ()).throw(BackendError(502, "artifact_store_unreachable", "down"))  # type: ignore[method-assign]
            try:
                assert h.worker_post(
                    f"/api/internal/workers/jobs/{sid}/fail",
                    {"attempt": att, "error_code": "boom", "error_message": "boom"},
                ).status_code == 200
            finally:
                h.store.delete_object = orig_del  # type: ignore[method-assign]
            assert h.repo.get_storage_usage() == {"committed_bytes": 0, "reserved_bytes": nbytes, "total_bytes": nbytes}
            assert h.submit("alice").status_code == 507
            d = h.client.delete(f"/api/simulations/{sid}", headers=h.user_headers("alice"))
            assert d.status_code == 200 and d.json()["freed_bytes"] == nbytes
            assert h.repo.get_storage_usage() == {"committed_bytes": 0, "reserved_bytes": 0, "total_bytes": 0}
        finally:
            h.close()
    finally:
        cluster.stop()


# ---------------------------------------------------------------------------
# M3 — Server-side scientific validation trust boundary
# ---------------------------------------------------------------------------


def test_m3_server_clamps_forged_validation_and_rejects_mismatched_identity(tmp_path: Path) -> None:
    raw, sha, nbytes, meta, snap = _sample_npz()
    h = _Harness(tmp_path, max_storage_bytes=10 * nbytes)
    try:
        # 1. Reference Case-0 with forged scientifically_validated=True / "pass" -> clamped to False / reference_only
        sid_ref = h.submit("alice").json()["simulation_id"]
        att, _ = _claim_and_upload(h, sid_ref, raw, sha, nbytes)
        r_ref = h.worker_post(
            f"/api/internal/workers/jobs/{sid_ref}/complete",
            _complete_payload(att, sha, nbytes, meta, snap, validation_status="pass", validation_label="Validated!", scientifically_validated=True),
        )
        assert r_ref.status_code == 200
        assert r_ref.json()["scientifically_validated"] is False
        assert r_ref.json()["validation_status"] == "reference_only"

        # 2. Custom overridden run with forged scientifically_validated=True / "pass" -> clamped to False / unvalidated
        rc = h.client.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-0",
                "execution_mode": "pinn_train",
                "material": {"name": "Custom", "k": 80.0, "rho": 7850.0, "cp": 460.0},
                "nx": 11,
                "nt": 5,
            },
            headers=h.user_headers("alice"),
        )
        assert rc.status_code == 202, rc.text
        sid_cust = rc.json()["simulation_id"]
        att_c, _ = _claim_and_upload(h, sid_cust, raw, sha, nbytes)
        cust_meta = {**meta, "case_id": "custom-Case-0", "is_canonical": False, "execution_mode": "pinn_train", "scientifically_validated": True}
        r_cust = h.worker_post(
            f"/api/internal/workers/jobs/{sid_cust}/complete",
            _complete_payload(att_c, sha, nbytes, cust_meta, snap, validation_status="pass", validation_label="Validated!", scientifically_validated=True),
        )
        assert r_cust.status_code == 200
        assert r_cust.json()["scientifically_validated"] is False
        assert r_cust.json()["validation_status"] == "unvalidated"

        # 3. Forged is_canonical=True on custom job -> 422 metadata_mismatch
        sid_bad = h.client.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-0",
                "execution_mode": "pinn_train",
                "material": {"name": "Custom", "k": 80.0, "rho": 7850.0, "cp": 460.0},
                "nx": 11,
                "nt": 5,
            },
            headers=h.user_headers("alice"),
        ).json()["simulation_id"]
        att_b, _ = _claim_and_upload(h, sid_bad, raw, sha, nbytes)
        forged_meta = {**meta, "case_id": "Case-0", "is_canonical": True, "execution_mode": "pinn_train"}
        r_bad = h.worker_post(
            f"/api/internal/workers/jobs/{sid_bad}/complete",
            _complete_payload(att_b, sha, nbytes, forged_meta, snap),
        )
        assert r_bad.status_code == 422 and r_bad.json()["error"]["code"] == "metadata_mismatch"

        # 4. Canonical Case-0 pinn_pretrained: fake 64-hex hash clamped to False/unvalidated; trusted hash allowed True
        sid_p1 = h.client.post(
            "/api/simulations/run",
            json={"case_id": "Case-0", "execution_mode": "pinn_pretrained", "nx": 11, "nt": 5},
            headers=h.user_headers("alice"),
        ).json()["simulation_id"]
        att_p1, _ = _claim_and_upload(h, sid_p1, raw, sha, nbytes)
        p_meta_fake_sha = {
            **meta,
            "execution_mode": "pinn_pretrained",
            "checkpoint_identity": {"checkpoint_source": "canonical:Case-0", "checkpoint_sha256": hashlib.sha256(b"fake").hexdigest()},
        }
        r_p1 = h.worker_post(
            f"/api/internal/workers/jobs/{sid_p1}/complete",
            _complete_payload(att_p1, sha, nbytes, p_meta_fake_sha, snap, validation_status="pass_with_limitations", scientifically_validated=True),
        )
        assert r_p1.status_code == 200
        assert r_p1.json()["scientifically_validated"] is False
        assert r_p1.json()["validation_status"] == "unvalidated"
        assert "Checkpoint Verification Failed" in r_p1.json()["validation_label"]
        row_p1 = h.repo.get_job_for_owner(sid_p1, "alice")
        assert row_p1 is not None and row_p1["metadata_json"]["validation_assessment"] is None

        trusted_sha = h.app.state.hybrid_service._canonical_hashes["Case-0"]
        sid_p2 = h.client.post(
            "/api/simulations/run",
            json={"case_id": "Case-0", "execution_mode": "pinn_pretrained", "nx": 11, "nt": 5},
            headers=h.user_headers("alice"),
        ).json()["simulation_id"]
        att_p2, _ = _claim_and_upload(h, sid_p2, raw, sha, nbytes)
        p_meta_ok = {
            **meta,
            "execution_mode": "pinn_pretrained",
            "checkpoint_identity": {"checkpoint_source": "canonical:Case-0", "checkpoint_sha256": trusted_sha},
        }
        r_p2 = h.worker_post(
            f"/api/internal/workers/jobs/{sid_p2}/complete",
            _complete_payload(att_p2, sha, nbytes, p_meta_ok, snap, validation_status="pass_with_limitations", scientifically_validated=True),
        )
        assert r_p2.status_code == 200 and r_p2.json()["scientifically_validated"] is True
    finally:
        h.close()


# ---------------------------------------------------------------------------
# M4 — Full schema validation & size bounds before persistence
# ---------------------------------------------------------------------------


def test_m4_rejects_invalid_status_metadata_snapshot_and_oversized_payload_before_commit(tmp_path: Path) -> None:
    raw, sha, nbytes, meta, snap = _sample_npz()
    h = _Harness(tmp_path, max_storage_bytes=4 * nbytes)
    try:
        sid = h.submit("alice").json()["simulation_id"]
        att, _obj_key = _claim_and_upload(h, sid, raw, sha, nbytes)

        # Invalid validation_status
        r1 = h.worker_post(
            f"/api/internal/workers/jobs/{sid}/complete",
            _complete_payload(att, sha, nbytes, meta, snap, validation_status="bogus_status"),
        )
        assert r1.status_code == 422 and r1.json()["error"]["code"] == "invalid_validation_status"

        # Malformed metadata_json (missing required keys)
        r2 = h.worker_post(
            f"/api/internal/workers/jobs/{sid}/complete",
            _complete_payload(att, sha, nbytes, {"resolution": {"nx": 11, "nt": 5}}, snap),
        )
        assert r2.status_code == 422 and r2.json()["error"]["code"] == "invalid_completion_metadata"

        # Empty / malformed snapshot_json
        r3 = h.worker_post(
            f"/api/internal/workers/jobs/{sid}/complete",
            _complete_payload(att, sha, nbytes, meta, {}),
        )
        assert r3.status_code == 422 and r3.json()["error"]["code"] == "invalid_completion_snapshot"

        # Oversized snapshot_json (> 1 MiB) — rejected by outer HTTP body cap (413) or service guard (422)
        big_snap = {**snap, "pad": "x" * 1_100_000}
        r4 = h.worker_post(
            f"/api/internal/workers/jobs/{sid}/complete",
            _complete_payload(att, sha, nbytes, meta, big_snap),
        )
        assert r4.status_code in (413, 422)

        # Direct service-layer check confirms inner 1 MiB JSON cap raises 422 completion_payload_too_large
        from thermosim.backend.hybrid_service import _validate_and_normalize_completion
        from thermosim.backend.schemas import WorkerCompleteRequest
        job_row = h.repo.get_job_for_owner(sid, "alice")
        assert job_row is not None
        with pytest.raises(BackendError) as exc_big:
            _validate_and_normalize_completion(
                simulation_id=sid,
                job_row=job_row,
                payload=WorkerCompleteRequest.model_validate(_complete_payload(att, sha, nbytes, meta, big_snap)),
            )
        assert exc_big.value.status_code == 422 and exc_big.value.code == "completion_payload_too_large"

        # Job must remain untouched in 'uploading' state until a valid payload arrives
        row = h.repo.get_job_for_owner(sid, "alice")
        assert row is not None and row["status"] == "uploading" and row["metadata_json"] is None

        # Valid retry commits cleanly
        r_ok = h.worker_post(
            f"/api/internal/workers/jobs/{sid}/complete",
            _complete_payload(att, sha, nbytes, meta, snap),
        )
        assert r_ok.status_code == 200
        assert h.client.get(f"/api/simulations/{sid}/results?encoding=json", headers=h.user_headers("alice")).status_code == 200
    finally:
        h.close()
