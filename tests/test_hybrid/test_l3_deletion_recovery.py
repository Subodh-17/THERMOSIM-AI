"""L3: a deletion stuck in `deletion_requested_at` after a storage failure is visible and safely retryable."""

from __future__ import annotations

from pathlib import Path
import threading
from typing import Iterator

import psycopg
import pytest

from thermosim.backend.core import BackendError

from tests.test_hybrid.hybrid_helpers import LocalPostgresCluster, apply_all_migrations, find_pg_bin
from tests.test_hybrid.test_storage_quota_and_deletion import _Harness, _sample_npz


@pytest.fixture(params=["sqlite", "postgres"])
def pg_dsn(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[str | None]:
    """Run each L3 test on SQLite and on a disposable local PostgreSQL (row locks are what production relies on)."""
    if request.param == "sqlite":
        yield None
        return
    pg_bin = find_pg_bin()
    if pg_bin is None:
        pytest.skip("PostgreSQL binaries unavailable in this environment.")
    cluster = LocalPostgresCluster(pg_bin, tmp_path / "pg_l3")
    dsn = cluster.init_and_start()
    try:
        with psycopg.connect(dsn, autocommit=True) as conn:
            apply_all_migrations(conn)
        yield dsn
    finally:
        cluster.stop()


def _completed_job(h: _Harness, owner: str, raw: bytes, sha: str, nbytes: int, meta: dict, snap: dict) -> tuple[str, str]:
    sim_id = h.submit(owner).json()["simulation_id"]
    _c, up, comp = h.claim_upload_complete(sim_id, raw, sha, nbytes, meta, snap)
    assert up.status_code == 200 and comp.status_code == 200
    return sim_id, up.json()["object_key"]


def _history_item(h: _Harness, owner: str, sim_id: str) -> dict:
    items = h.client.get("/api/simulations", headers=h.user_headers(owner)).json()["items"]
    return next(i for i in items if i["simulation_id"] == sim_id)


def _deleted_audits(h: _Harness, sim_id: str) -> int:
    return sum(1 for e in h.repo.list_audit_events(target_id=sim_id) if e["action"] == "simulation_deleted")


def test_failed_storage_delete_is_marked_pending_retryable_and_never_touches_other_owners(tmp_path: Path, pg_dsn: str | None) -> None:
    raw, sha, nbytes, meta, snap = _sample_npz()
    h = _Harness(tmp_path, max_storage_bytes=4 * nbytes, pg_dsn=pg_dsn)
    try:
        sim_a, key_a = _completed_job(h, "alice", raw, sha, nbytes, meta, snap)
        sim_b, key_b = _completed_job(h, "bob", raw, sha, nbytes, meta, snap)
        assert key_a != key_b
        assert _history_item(h, "alice", sim_a)["deletion_pending"] is False

        orig_del = h.store.delete_object
        h.store.delete_object = lambda _k: (_ for _ in ()).throw(BackendError(502, "artifact_store_error", "boom"))  # type: ignore[method-assign]
        try:
            for _ in range(2):  # a retry that fails again keeps the same pending state
                r = h.client.delete(f"/api/simulations/{sim_a}", headers=h.user_headers("alice"))
                assert r.status_code == 502
                err = r.json()["error"]
                assert err["code"] == "deletion_retry_required"
                assert err["details"] == {"deletion_pending": True, "retry_safe": True, "cause": "artifact_store_error"}
        finally:
            h.store.delete_object = orig_del  # type: ignore[method-assign]

        item = _history_item(h, "alice", sim_a)
        assert item["deletion_pending"] is True and item["results_status"] == "unavailable" and item["results_available"] is False
        # Accounting still counts the artifact: nothing was freed while it still exists.
        assert h.repo.get_storage_usage()["committed_bytes"] == 2 * nbytes
        assert h.store.head_object_length(key_a) == nbytes
        # The pending request is audited once, not once per retry.
        assert [e["action"] for e in h.repo.list_audit_events(target_id=sim_a)].count("deletion_requested") == 1

        # Another user can neither see nor finish (or block) alice's pending deletion.
        assert h.client.delete(f"/api/simulations/{sim_a}", headers=h.user_headers("bob")).status_code == 404

        ok = h.client.delete(f"/api/simulations/{sim_a}", headers=h.user_headers("alice"))
        assert ok.status_code == 200
        assert ok.json()["artifact_deleted"] is True and ok.json()["freed_bytes"] == nbytes and ok.json()["already_deleted"] is False
        dup = h.client.delete(f"/api/simulations/{sim_a}", headers=h.user_headers("alice"))
        assert dup.status_code == 200 and dup.json()["already_deleted"] is True and dup.json()["freed_bytes"] == 0

        with pytest.raises(BackendError):
            h.store.head_object_length(key_a)
        assert h.store.head_object_length(key_b) == nbytes  # bob's artifact and accounting untouched
        assert h.repo.get_storage_usage() == {"committed_bytes": nbytes, "reserved_bytes": 0, "total_bytes": nbytes}
        assert _history_item(h, "bob", sim_b)["deletion_pending"] is False
        assert _deleted_audits(h, sim_a) == 1
    finally:
        h.close()


def test_retry_when_object_is_already_gone_finishes_deletion(tmp_path: Path, pg_dsn: str | None) -> None:
    raw, sha, nbytes, meta, snap = _sample_npz()
    h = _Harness(tmp_path, max_storage_bytes=2 * nbytes, pg_dsn=pg_dsn)
    try:
        sim_id, key = _completed_job(h, "alice", raw, sha, nbytes, meta, snap)
        orig_del = h.store.delete_object

        def _delete_then_fail(k: str) -> None:  # storage removed the object but the response was lost
            orig_del(k)
            raise BackendError(502, "artifact_store_unreachable", "timeout")

        h.store.delete_object = _delete_then_fail  # type: ignore[method-assign]
        try:
            assert h.client.delete(f"/api/simulations/{sim_id}", headers=h.user_headers("alice")).status_code == 502
        finally:
            h.store.delete_object = orig_del  # type: ignore[method-assign]
        with pytest.raises(BackendError):
            h.store.head_object_length(key)

        ok = h.client.delete(f"/api/simulations/{sim_id}", headers=h.user_headers("alice"))
        assert ok.status_code == 200 and ok.json()["freed_bytes"] == nbytes
        assert h.repo.get_storage_usage() == {"committed_bytes": 0, "reserved_bytes": 0, "total_bytes": 0}
        assert h.repo.get_job_for_owner(sim_id, "alice") is None
    finally:
        h.close()


def test_concurrent_retries_delete_once_and_account_once(tmp_path: Path, pg_dsn: str | None) -> None:
    raw, sha, nbytes, meta, snap = _sample_npz()
    h = _Harness(tmp_path, max_storage_bytes=2 * nbytes, pg_dsn=pg_dsn)
    try:
        sim_id, key = _completed_job(h, "alice", raw, sha, nbytes, meta, snap)
        orig_del = h.store.delete_object
        h.store.delete_object = lambda _k: (_ for _ in ()).throw(BackendError(502, "artifact_store_error", "boom"))  # type: ignore[method-assign]
        try:
            assert h.client.delete(f"/api/simulations/{sim_id}", headers=h.user_headers("alice")).status_code == 502
        finally:
            h.store.delete_object = orig_del  # type: ignore[method-assign]

        n = 4
        barrier = threading.Barrier(n)
        results: list[dict] = []
        lock = threading.Lock()

        def _retry() -> None:
            barrier.wait()
            r = h.client.delete(f"/api/simulations/{sim_id}", headers=h.user_headers("alice"))
            with lock:
                results.append({"code": r.status_code, **r.json()})

        threads = [threading.Thread(target=_retry) for _ in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert [r["code"] for r in results] == [200] * n
        assert sum(1 for r in results if not r["already_deleted"]) == 1
        assert sum(r["freed_bytes"] for r in results) == nbytes
        assert h.repo.get_storage_usage() == {"committed_bytes": 0, "reserved_bytes": 0, "total_bytes": 0}
        assert _deleted_audits(h, sim_id) == 1
        with pytest.raises(BackendError):
            h.store.head_object_length(key)
    finally:
        h.close()


def _storage_answering(h: _Harness, answers: list[int]) -> list[int]:
    """Route deletes through the real R2ArtifactStore error mapping; storage answers with `answers` in turn."""
    import httpx

    from thermosim.backend.artifacts import R2ArtifactStore

    seen: list[int] = []
    local_delete = h.store.delete_object

    def handler(request: httpx.Request) -> httpx.Response:
        status = answers[min(len(seen), len(answers) - 1)]
        seen.append(status)
        return httpx.Response(status, text="<Error><Code>AccessDenied</Code></Error>" if status in (401, 403) else "")

    r2 = R2ArtifactStore(
        endpoint_url="https://s3.example.test", bucket="priv", access_key_id="ak", secret_access_key="sk",
        region="ap-south-1", http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    def _delete(key: str) -> None:
        r2.delete_object(key)  # raises like production storage would
        local_delete(key)  # storage said deleted (2xx) or already gone (404): mirror it locally

    h.store.delete_object = _delete  # type: ignore[method-assign]
    return seen


@pytest.mark.parametrize("auth_status", [401, 403])
def test_storage_auth_failure_is_not_offered_as_a_plain_retry(tmp_path: Path, pg_dsn: str | None, auth_status: int) -> None:
    """IR-LOW-02: bad storage credentials keep the run pending and the quota counted, but say a retry will not help."""
    raw, sha, nbytes, meta, snap = _sample_npz()
    h = _Harness(tmp_path, max_storage_bytes=2 * nbytes, pg_dsn=pg_dsn)
    try:
        sim_id, key = _completed_job(h, "alice", raw, sha, nbytes, meta, snap)
        seen = _storage_answering(h, [auth_status, auth_status, 204])
        for _ in range(2):
            r = h.client.delete(f"/api/simulations/{sim_id}", headers=h.user_headers("alice"))
            assert r.status_code == 503
            err = r.json()["error"]
            assert err["code"] == "deletion_blocked_storage_access"
            assert err["details"] == {
                "deletion_pending": True, "retry_safe": False, "operator_action_required": True,
                "cause": "artifact_store_auth_error",
            }
            assert "operator" in err["message"] and "ak" not in err["message"].split()
        assert _history_item(h, "alice", sim_id)["deletion_pending"] is True
        assert h.repo.get_storage_usage()["committed_bytes"] == nbytes  # never released before the object is gone
        assert h.store.head_object_length(key) == nbytes
        assert [e["action"] for e in h.repo.list_audit_events(target_id=sim_id)].count("deletion_requested") == 1
        assert h.client.delete(f"/api/simulations/{sim_id}", headers=h.user_headers("bob")).status_code == 404

        ok = h.client.delete(f"/api/simulations/{sim_id}", headers=h.user_headers("alice"))  # operator fixed access
        assert ok.status_code == 200 and ok.json()["freed_bytes"] == nbytes
        again = h.client.delete(f"/api/simulations/{sim_id}", headers=h.user_headers("alice"))
        assert again.status_code == 200 and again.json()["already_deleted"] is True and again.json()["freed_bytes"] == 0
        assert seen == [auth_status, auth_status, 204]
        assert h.repo.get_storage_usage()["total_bytes"] == 0 and _deleted_audits(h, sim_id) == 1
    finally:
        h.close()


def test_storage_outage_stays_retryable_and_missing_object_completes(tmp_path: Path, pg_dsn: str | None) -> None:
    raw, sha, nbytes, meta, snap = _sample_npz()
    h = _Harness(tmp_path, max_storage_bytes=2 * nbytes, pg_dsn=pg_dsn)
    try:
        sim_id, _key = _completed_job(h, "alice", raw, sha, nbytes, meta, snap)
        seen = _storage_answering(h, [503, 404])  # outage, then the object turns out to be already gone
        r = h.client.delete(f"/api/simulations/{sim_id}", headers=h.user_headers("alice"))
        assert r.status_code == 502
        assert r.json()["error"]["code"] == "deletion_retry_required"
        assert r.json()["error"]["details"]["retry_safe"] is True
        assert h.repo.get_storage_usage()["committed_bytes"] == nbytes

        ok = h.client.delete(f"/api/simulations/{sim_id}", headers=h.user_headers("alice"))
        assert ok.status_code == 200 and ok.json()["freed_bytes"] == nbytes
        assert seen == [503, 404]
        assert h.repo.get_storage_usage()["total_bytes"] == 0 and _deleted_audits(h, sim_id) == 1
    finally:
        h.close()
