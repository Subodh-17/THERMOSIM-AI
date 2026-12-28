"""Torch-free regression tests for orphan cleanup retry, bounded rate limiter, and queue_expired stage."""

from __future__ import annotations

from pathlib import Path

import pytest

from fastapi.testclient import TestClient

from thermosim.backend.app import _reap_with_orphan_retry
from thermosim.backend.auth import AuthenticatedUser
from thermosim.backend.core import BackendError
from thermosim.backend.hybrid_repo import SQLiteHybridRepository
from thermosim.backend.hybrid_service import HybridSimulationService

from .hybrid_helpers import make_hybrid_harness


def test_reap_orphan_cleanup_retries_and_bounds_pending() -> None:
    """Failed orphan object deletions are retained, retried on next tick, and bounded by max_pending."""

    class _FakeRepo:
        def __init__(self, batches: list[list[str]]) -> None:
            self._batches = list(batches)

        def reap_expired(self) -> dict[str, object]:
            keys = self._batches.pop(0) if self._batches else []
            return {"orphan_object_keys": keys}

    class _FakeStore:
        def __init__(self) -> None:
            self.fail_keys: set[str] = {"k1"}
            self.deleted: list[str] = []

        def delete_object(self, key: str) -> None:
            if key in self.fail_keys:
                raise RuntimeError("transient S3 503")
            self.deleted.append(key)

    repo = _FakeRepo([["k1", "k2"], []])
    store = _FakeStore()
    pending: dict[str, None] = {}

    # Tick 1: k1 fails and is kept; k2 succeeds.
    _reap_with_orphan_retry(repo, store, pending, max_pending=2)
    assert list(pending.keys()) == ["k1"]
    assert store.deleted == ["k2"]

    # Tick 2: k1 succeeds on retry and is cleared from pending.
    store.fail_keys.clear()
    _reap_with_orphan_retry(repo, store, pending, max_pending=2)
    assert pending == {}
    assert store.deleted == ["k2", "k1"]

    # Cap enforcement: oldest failed key is evicted when max_pending is exceeded.
    store.fail_keys = {"a", "b", "c"}
    repo_cap = _FakeRepo([["a", "b", "c"]])
    _reap_with_orphan_retry(repo_cap, store, pending, max_pending=2)
    assert list(pending.keys()) == ["b", "c"]


def test_rate_limiter_prunes_expired_caps_keys_and_limits_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Rate limiter prunes empty/expired buckets, caps tracked keys via LRU, and limits list/results."""
    now = [1000.0]
    monkeypatch.setattr("thermosim.backend.hybrid_service.time.monotonic", lambda: now[0])
    monkeypatch.setenv("THERMOSIM_RATE_LIMIT_PER_MIN", "2")
    monkeypatch.setenv("THERMOSIM_RATE_MAX_KEYS", "3")

    h = make_hybrid_harness(tmp_path)
    with TestClient(h["app"]):
        svc: HybridSimulationService = h["app"].state.hybrid_service

        # Fill 3 distinct keys, then add a 4th to trigger LRU eviction of oldest key.
        svc._check_rate_limit("u1", "list")
        svc._check_rate_limit("u2", "list")
        svc._check_rate_limit("u3", "list")
        assert len(svc._rate_buckets) == 3

        # Touch u1 so u2 becomes least-recently-used.
        svc._check_rate_limit("u1", "list")
        svc._check_rate_limit("u4", "list")
        assert len(svc._rate_buckets) == 3
        assert ("u2", "list") not in svc._rate_buckets
        assert ("u1", "list") in svc._rate_buckets
        assert ("u4", "list") in svc._rate_buckets

        # Advance past the 60s window and verify stale buckets are pruned.
        now[0] += 61.0
        svc._check_rate_limit("u5", "list")
        assert list(svc._rate_buckets.keys()) == [("u5", "list")]

        # Read endpoints enforce the per-minute limit (limit=2).
        user = AuthenticatedUser(sub="reader-1", role="viewer")
        svc.list_simulations(user)
        svc.list_simulations(user)
        with pytest.raises(BackendError) as exc_info:
            svc.list_simulations(user)
        assert exc_info.value.status_code == 429

        # get_results enforces limit=2 before even hitting the DB/store.
        for _ in range(2):
            with pytest.raises(BackendError) as res_err:
                svc.get_results("missing-id", user)
            assert res_err.value.status_code == 404
        with pytest.raises(BackendError) as res_429:
            svc.get_results("missing-id", user)
        assert res_429.value.status_code == 429


def test_sqlite_queue_expiry_uses_queue_expired_stage(tmp_path: Path) -> None:
    """Unclaimed queued jobs that age past 24h fail with stage/code 'queue_expired', not 'worker_lost'."""
    h = make_hybrid_harness(tmp_path)
    repo: SQLiteHybridRepository = h["repo"]
    repo.enqueue_job(
        simulation_id="stale-q-1",
        owner_sub="user-1",
        idempotency_key=None,
        is_canonical=True,
        request_json={"case_id": "Case-0", "execution_mode": "reference"},
    )
    h["clock"].advance(24 * 3600 + 60)
    res = repo.reap_expired()
    assert res["failed_lost"] == 1
    row = repo.get_job_for_owner("stale-q-1", "user-1")
    assert row is not None
    assert row["status"] == "failed"
    assert row["stage"] == "queue_expired"
    assert row["error_json"]["code"] == "queue_expired"
