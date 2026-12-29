"""A lost run goes back to the queue with a fresh waiting time, and its upload is deleted, also after failures and restarts.

Every test runs on SQLite and, where one can be started, on a real PostgreSQL.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any, Iterator

import psycopg
import pytest

from thermosim.backend.app import _reap_and_delete_leftovers
from thermosim.backend.artifacts import build_attempt_object_key
from thermosim.backend.core import BackendError
from thermosim.backend.hybrid_repo import PostgresHybridRepository, SQLiteHybridRepository

from .hybrid_helpers import LocalPostgresCluster, MutableClock, apply_all_migrations, find_pg_bin, generate_ed25519_test_keys

DAY = 24 * 3600.0
OWNER, SID = "owner-1", "sim-1"
KEYS = {n: build_attempt_object_key(OWNER, SID, n) for n in (1, 2)}


class Store:
    """Counts deletions; refuses the keys in `broken`."""

    def __init__(self) -> None:
        self.files: set[str] = set()
        self.broken: set[str] = set()

    def delete_object(self, key: str) -> None:
        if key in self.broken:
            raise BackendError(502, "artifact_store_unreachable", "down")
        self.files.discard(key)


@pytest.fixture(scope="module")
def pg_dsn(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str | None]:
    pg_bin = find_pg_bin()
    if pg_bin is None:
        yield None
        return
    cluster = LocalPostgresCluster(pg_bin, tmp_path_factory.mktemp("leftovers_pg"))
    dsn = cluster.init_and_start()
    try:
        with psycopg.connect(dsn, autocommit=True) as conn:
            apply_all_migrations(conn)
        yield dsn
    finally:
        cluster.stop()


@pytest.fixture(params=["sqlite", "postgres"])
def bed(request: pytest.FixtureRequest, tmp_path: Any, pg_dsn: str | None) -> Iterator[Any]:
    """(repo, clock, reopen) with two enrolled workers; reopen() stands for an API restart."""
    clock = MutableClock()
    if request.param == "postgres":
        if pg_dsn is None:
            pytest.skip("PostgreSQL server binaries unavailable in this environment.")
        with psycopg.connect(pg_dsn, autocommit=True) as conn:
            conn.execute("TRUNCATE TABLE worker_nonces, jobs, workers, audit_log RESTART IDENTITY CASCADE")
    opened: list[Any] = []

    def reopen() -> Any:
        while opened:
            opened.pop().close()
        opened.append(
            PostgresHybridRepository(pg_dsn, now_fn=clock.now_dt_fn) if request.param == "postgres"
            else SQLiteHybridRepository(tmp_path / "jobs.sqlite3", now_fn=clock.now_dt_fn)
        )
        return opened[0]

    repo = reopen()
    for wid in ("w-1", "w-2"):
        repo.register_worker(worker_id=wid, display_name=wid, public_key_pem=generate_ed25519_test_keys()[1])
        repo.set_worker_status(wid, "active")
    yield repo, clock, reopen
    opened[0].close()


def _enqueue(repo: Any, sid: str = SID, **kw: Any) -> None:
    repo.enqueue_job(simulation_id=sid, owner_sub=OWNER, idempotency_key=None, is_canonical=True,
                     request_json={"case_id": "Case-0", "execution_mode": "reference"}, **kw)


def _job(repo: Any, sid: str = SID) -> dict[str, Any]:
    row = repo.get_job_for_owner(sid, OWNER)
    assert row is not None
    return row


def _lose_during_upload(repo: Any, clock: MutableClock, store: Store, attempt: int = 1) -> None:
    """Claim the run, upload its file and go silent until the lease has run out."""
    assert repo.claim_next_job("w-1", lease_s=30.0)["attempt"] == attempt
    repo.mark_uploading(simulation_id=SID, worker_id="w-1", attempt=attempt, object_key=KEYS[attempt], lease_s=30.0, reserved_bytes=1000)
    store.files.add(KEYS[attempt])
    clock.advance(31.0)


def test_a_requeued_run_waits_a_full_day_from_its_requeue(bed: Any) -> None:
    repo, clock, _ = bed
    _enqueue(repo)
    clock.advance(DAY - 10)  # taken just before it would have expired
    assert repo.claim_next_job("w-1", lease_s=30.0) is not None
    clock.advance(31.0)
    assert [repo.reap_expired()[k] for k in ("requeued", "failed_lost")] == [1, 0]
    assert _job(repo)["status"] == "queued"  # it was failed in the same pass before
    clock.advance(DAY)
    assert repo.reap_expired()["failed_lost"] == 0
    clock.advance(1.0)
    assert repo.reap_expired()["failed_lost"] == 1
    assert _job(repo)["stage"] == "queue_expired"


def test_a_run_lost_again_and_again_ends_as_worker_lost(bed: Any) -> None:
    repo, clock, _ = bed
    _enqueue(repo, max_attempts=3)
    for attempt in (1, 2, 3):
        assert repo.claim_next_job("w-1", lease_s=30.0)["attempt"] == attempt
        assert repo.claim_next_job("w-2", lease_s=30.0) is None  # never run twice at once
        clock.advance(31.0)
        first, again = repo.reap_expired(), repo.reap_expired()
        assert (first["requeued"], first["failed_lost"]) == ((1, 0) if attempt < 3 else (0, 1))
        assert (again["requeued"], again["failed_lost"]) == (0, 0)
    assert (_job(repo)["status"], _job(repo)["stage"], _job(repo)["attempt"]) == ("failed", "worker_lost", 3)
    assert repo.claim_next_job("w-2", lease_s=30.0) is None


def test_the_lost_worker_cannot_touch_the_run_any_more(bed: Any) -> None:
    repo, clock, _ = bed
    store = Store()
    _enqueue(repo)
    _lose_during_upload(repo, clock, store)
    repo.reap_expired()
    assert repo.claim_next_job("w-2", lease_s=30.0)["attempt"] == 2
    late = {"simulation_id": SID, "worker_id": "w-1", "attempt": 1}
    for call in (
        lambda: repo.mark_uploading(**late, object_key=KEYS[1]),
        lambda: repo.fail_job(**late, error_code="x", error_message="x", execution_time_s=1.0),
        lambda: repo.complete_job(**late, object_key=KEYS[1], result_sha256="0" * 64, result_bytes=1, execution_time_s=1.0, validation_status="pass",
                                  validation_label="x", scientifically_validated=False, metadata_json={}, snapshot_json={}),
    ):
        with pytest.raises(BackendError) as err:
            call()
        assert err.value.code == "lease_lost"
    assert (_job(repo)["status"], _job(repo)["claimed_by_worker_id"]) == ("claimed", "w-2")


@pytest.mark.parametrize("ending", ["requeued", "failed", "cancelled"])
def test_an_upload_that_cannot_be_deleted_is_deleted_later_even_after_a_restart(bed: Any, ending: str) -> None:
    repo, clock, reopen = bed
    store = Store()
    _enqueue(repo, max_attempts=2 if ending == "requeued" else 1)
    _lose_during_upload(repo, clock, store)
    if ending == "cancelled":
        repo.request_cancel(SID, OWNER)
    store.broken = {KEYS[1]}
    for _ in range(3):  # storage stays down
        _reap_and_delete_leftovers(repo, store)
    assert _job(repo)["status"] == ("queued" if ending == "requeued" else ending)
    assert store.files == {KEYS[1]} and _job(repo)["result_object_key"] == KEYS[1]
    assert repo.get_storage_usage(owner_sub=OWNER)["reserved_bytes"] == 1000  # the space is still taken, so it still counts

    repo = reopen()
    store.broken = set()
    _reap_and_delete_leftovers(repo, store)
    assert store.files == set() and _job(repo)["result_object_key"] is None
    assert repo.get_storage_usage(owner_sub=OWNER)["reserved_bytes"] == 0
    assert repo.reap_expired()["leftover_objects"] == []  # nothing left to repeat


def test_one_bad_file_does_not_keep_the_others_and_an_interrupted_pass_is_repeated(bed: Any) -> None:
    repo, clock, _ = bed
    store = Store()
    names = {f"s{i}": build_attempt_object_key(OWNER, f"s{i}", 1) for i in range(3)}
    for i, (sid, key) in enumerate(names.items()):
        _enqueue(repo, sid, max_attempts=1)
        repo.claim_next_job("w-1", lease_s=30.0)
        repo.mark_uploading(simulation_id=sid, worker_id="w-1", attempt=1, object_key=key, lease_s=30.0, reserved_bytes=10)
        store.files.add(key)
        clock.advance(31.0)
        repo.reap_expired()
    store.broken = {names["s1"]}
    store.delete_object(names["s2"])  # the process stopped after deleting the file and before updating the row
    _reap_and_delete_leftovers(repo, store)
    assert store.files == {names["s1"]}
    assert [_job(repo, s)["result_object_key"] for s in names] == [None, names["s1"], None]


def test_the_next_attempts_upload_is_never_taken_for_a_leftover(bed: Any) -> None:
    repo, clock, _ = bed
    store = Store()
    _enqueue(repo)
    _lose_during_upload(repo, clock, store)
    stale = repo.reap_expired()["leftover_objects"]
    assert stale == [(SID, KEYS[1])]
    repo.claim_next_job("w-2", lease_s=30.0)
    repo.clear_leftover_object_key(*stale[0])
    repo.mark_uploading(simulation_id=SID, worker_id="w-2", attempt=2, object_key=KEYS[2], lease_s=30.0, reserved_bytes=700)
    repo.clear_leftover_object_key(*stale[0])  # a second, slower clean-up pass finishes only now
    assert _job(repo)["result_object_key"] == KEYS[2]
    assert repo.reap_expired()["leftover_objects"] == []
    done = repo.complete_job(simulation_id=SID, worker_id="w-2", attempt=2, object_key=KEYS[2], result_sha256="0" * 64, result_bytes=700, execution_time_s=1.0,
                             validation_status="pass", validation_label="x", scientifically_validated=False, metadata_json={}, snapshot_json={})
    assert done["status"] == "completed" and repo.reap_expired()["leftover_objects"] == []


def _take_attempt_2(repo: Any) -> dict[str, Any]:
    repo.reap_expired()
    assert repo.claim_next_job("w-2", lease_s=30.0)["attempt"] == 2
    return {"simulation_id": SID, "worker_id": "w-2", "attempt": 2, "object_key": KEYS[2], "lease_s": 30.0, "reserved_bytes": 700}


def test_a_file_that_is_still_in_storage_is_never_replaced_in_the_row(bed: Any) -> None:
    """Attempt 2 used to take the row while attempt 1's file could not be deleted: the file and its space were then unknown to everyone."""
    repo, clock, reopen = bed
    store = Store()
    _enqueue(repo)
    _lose_during_upload(repo, clock, store)
    upload = _take_attempt_2(repo)
    store.broken = {KEYS[1]}
    for _ in range(3):
        _reap_and_delete_leftovers(repo, store)
        with pytest.raises(BackendError) as err:
            repo.mark_uploading(**upload)
        assert (err.value.status_code, err.value.code) == (503, "earlier_upload_not_removed")
        assert _job(repo)["result_object_key"] == KEYS[1]
        assert repo.get_storage_usage(owner_sub=OWNER)["reserved_bytes"] == 1000

    repo = reopen()  # the API restarts; the row alone has to be enough
    store.broken = set()
    _reap_and_delete_leftovers(repo, store)
    assert store.files == set() and repo.get_storage_usage(owner_sub=OWNER)["reserved_bytes"] == 0
    assert repo.mark_uploading(**upload)["result_object_key"] == KEYS[2]
    assert repo.get_storage_usage(owner_sub=OWNER)["reserved_bytes"] == 700


def test_cleaning_up_twice_at_once_releases_the_space_once(bed: Any) -> None:
    repo, clock, _ = bed
    store = Store()
    _enqueue(repo)
    _lose_during_upload(repo, clock, store)
    upload = _take_attempt_2(repo)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda _i: _reap_and_delete_leftovers(repo, store), range(8)))
    assert store.files == set() and repo.get_storage_usage(owner_sub=OWNER)["reserved_bytes"] == 0
    repo.mark_uploading(**upload)
    store.files.add(KEYS[2])
    _reap_and_delete_leftovers(repo, store)
    repo.clear_leftover_object_key(SID, KEYS[1])  # one more late repeat
    assert store.files == {KEYS[2]} and repo.get_storage_usage(owner_sub=OWNER)["reserved_bytes"] == 700


def test_a_refused_larger_upload_keeps_counting_the_file_already_stored(bed: Any) -> None:
    """A partial upload is in storage and the worker asks again with a size that does not fit."""
    repo, _, _ = bed
    _enqueue(repo)
    repo.claim_next_job("w-1", lease_s=30.0)
    ask = {"simulation_id": SID, "worker_id": "w-1", "attempt": 1, "object_key": KEYS[1], "max_storage_bytes": 2000, "max_user_storage_bytes": 2000}
    repo.mark_uploading(**ask, reserved_bytes=1000)
    with pytest.raises(BackendError) as err:
        repo.mark_uploading(**ask, reserved_bytes=5000)
    assert err.value.code == "storage_quota_exceeded"
    assert repo.get_storage_usage(owner_sub=OWNER)["reserved_bytes"] == 1000 and _job(repo)["result_object_key"] == KEYS[1]
