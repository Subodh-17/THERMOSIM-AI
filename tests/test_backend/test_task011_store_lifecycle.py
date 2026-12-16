"""TASK 011 regression tests for Package 3 Lows L-4 (startup lock leak) and L-5 (evict unlink-before-commit)."""

from __future__ import annotations

import gc
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import numpy as np
import pytest

from thermosim.backend.app import create_app
from thermosim.backend.core import BackendSettings
from thermosim.backend.store import JobStore


def _record(sim_id: str) -> dict:
    return {
        "simulation_id": sim_id,
        "status": "queued",
        "stage": "queued",
        "created_at_utc": "2026-12-16T00:00:00+00:00",
        "is_canonical": True,
        "scientifically_validated": False,
        "validation_status": "pending",
        "validation_label": "Pending Execution Completion",
        "request_json": '{"case_id":"Case-0"}',
    }


def _seed_completed(store: JobStore, n: int) -> None:
    x = t = np.array([0.0, 1.0])
    for i in range(n):
        sid = f"j{i}"
        store.insert_job(_record(sid))
        rel, sha, nbytes = store.put_result(sid, x=x, y=None, t=t, T_field=np.ones((2, 2)))
        assert store.transition(sid, ("queued",), status="completed", stage="completed",
                                result_path=rel, result_sha256=sha, result_bytes=nbytes)


def test_l5_evict_unlinks_result_files_only_after_commit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = JobStore.open(tmp_path)
    try:
        _seed_completed(store, 4)

        seen_in_tx: list[bool] = []
        real_unlink = Path.unlink

        def spy_unlink(self: Path, missing_ok: bool = False) -> None:
            if self.suffix == ".npz":
                seen_in_tx.append(store._conn.in_transaction)
            real_unlink(self, missing_ok=missing_ok)

        monkeypatch.setattr(Path, "unlink", spy_unlink)
        ev = store.evict(max_results=1, max_history=2)
        assert ev == {"results_evicted": 3, "rows_deleted": 2}
        assert seen_in_tx and not any(seen_in_tx), "result files must be unlinked after the eviction commits"
        assert sorted(p.name for p in (tmp_path / "results").glob("*.npz")) == ["j3.npz"]
    finally:
        store.close()


def test_l5_evict_post_commit_unlink_failure_is_best_effort(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # A result file held open by a reader (Windows PermissionError) must not abort eviction after the commit.
    store = JobStore.open(tmp_path)
    try:
        _seed_completed(store, 4)
        real_unlink = Path.unlink

        def flaky_unlink(self: Path, missing_ok: bool = False) -> None:
            if self.name == "j0.npz":
                raise PermissionError("held open")
            real_unlink(self, missing_ok=missing_ok)

        monkeypatch.setattr(Path, "unlink", flaky_unlink)
        assert store.evict(max_results=1, max_history=2) == {"results_evicted": 3, "rows_deleted": 2}
        assert sorted(p.name for p in (tmp_path / "results").glob("*.npz")) == ["j0.npz", "j3.npz"]
        monkeypatch.setattr(Path, "unlink", real_unlink)
    finally:
        store.close()
    # The leftover file is an orphan; startup recovery removes it.
    store = JobStore.open(tmp_path)
    try:
        assert store.recover()["orphans_removed"] == 1
        assert sorted(p.name for p in (tmp_path / "results").glob("*.npz")) == ["j3.npz"]
    finally:
        store.close()


def test_l4_startup_failure_after_store_open_releases_instance_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runs_dir = tmp_path / "runs"

    class Boom(RuntimeError):
        pass

    def failing_runtime(_cfg: object) -> None:
        raise Boom("runtime init failed")

    # `thermosim.backend.app` the attribute is the FastAPI instance; patch the module itself.
    monkeypatch.setattr(sys.modules["thermosim.backend.app"], "BackendRuntime", failing_runtime)
    closes: list[int] = []
    real_close = JobStore.close

    def spy_close(self: JobStore) -> None:
        closes.append(1)
        real_close(self)

    monkeypatch.setattr(JobStore, "close", spy_close)
    # GC off: a collection would release the leaked lock by finalising the store and hide the bug.
    gc.disable()
    try:
        with pytest.raises(Boom):
            with TestClient(create_app(BackendSettings(runs_dir=runs_dir))):
                pass
        assert closes, "the lifespan must close the store when startup fails after it opened"
    finally:
        gc.enable()

    # Before the fix the lock stayed held: this open raised "Another THERMOSIM backend instance holds the store lock".
    JobStore.open(runs_dir).close()
