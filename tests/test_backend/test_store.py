"""Package 3 Unit U7a TDD tests: standalone SQLite WAL + npz JobStore."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

import numpy as np
import pytest

from tests._e2e_support import REPO_ROOT


def _sample_record(sim_id: str, *, status: str = "queued", stage: str = "queued") -> dict:
    return {
        "simulation_id": sim_id,
        "status": status,
        "stage": stage,
        "created_at_utc": "2026-12-15T12:00:00+00:00",
        "is_canonical": True,
        "scientifically_validated": False,
        "validation_status": "pending",
        "validation_label": "Pending Execution Completion",
        "request_json": '{"case_id":"Case-0"}',
    }


def test_u7a_terminal_transition_refused_and_roundtrip_bit_identical(tmp_path: Path) -> None:
    from thermosim.backend.store import JobStore, ResultCorruptError

    store = JobStore.open(tmp_path)
    try:
        store.insert_job(_sample_record("s1"))
        assert store.transition("s1", ("queued",), status="running", stage="preparing") is True

        x = np.linspace(0.0, 1.0, 11, dtype=np.float64)
        y = np.linspace(0.0, 0.5, 5, dtype=np.float64)
        t = np.linspace(0.0, 10.0, 7, dtype=np.float64)
        T = np.linspace(300.0, 350.0, 7 * 11 * 5, dtype=np.float64).reshape(7, 11, 5)

        rel_path, sha, nbytes = store.put_result("s1", x=x, y=y, t=t, T_field=T)
        assert nbytes > 0
        assert store.transition(
            "s1",
            ("queued", "running"),
            status="completed",
            stage="completed",
            result_path=rel_path,
            result_sha256=sha,
            result_bytes=nbytes,
        ) is True

        # Terminal rows cannot transition back
        assert store.transition("s1", ("queued", "running"), status="cancelled", stage="cancelled") is False
        assert store.transition("s1", ("completed",), status="failed") is False
        row = store.get("s1")
        assert row is not None and row["status"] == "completed"

        loaded = store.load_result("s1")
        assert np.array_equal(loaded["x"], x)
        assert np.array_equal(loaded["y"], y)
        assert np.array_equal(loaded["t"], t)
        assert np.array_equal(loaded["T_field"], T)

        # Flip 1 byte on disk -> fails closed
        npz_path = tmp_path / rel_path
        raw = bytearray(npz_path.read_bytes())
        raw[-1] ^= 0xFF
        npz_path.write_bytes(bytes(raw))
        with pytest.raises(ResultCorruptError):
            store.load_result("s1")

        # Deleted npz -> fails closed
        npz_path.unlink()
        with pytest.raises(ResultCorruptError):
            store.load_result("s1")
    finally:
        store.close()


def test_u7a_recovery_marks_interrupted_and_cleans_orphans(tmp_path: Path) -> None:
    from thermosim.backend.store import JobStore

    store = JobStore.open(tmp_path)
    try:
        store.insert_job(_sample_record("q1", status="queued", stage="queued"))
        store.insert_job(_sample_record("r1", status="running", stage="training_pinn"))
        store.insert_job(_sample_record("c1", status="queued", stage="queued"))

        x = np.linspace(0.0, 1.0, 5, dtype=np.float64)
        t = np.linspace(0.0, 1.0, 3, dtype=np.float64)
        T = np.ones((3, 5), dtype=np.float64)
        rel_path, sha, nbytes = store.put_result("c1", x=x, y=None, t=t, T_field=T)
        assert store.transition(
            "c1",
            ("queued",),
            status="completed",
            stage="completed",
            result_path=rel_path,
            result_sha256=sha,
            result_bytes=nbytes,
        )

        # Create orphan .npz and .tmp files on disk
        orphan_tmp = tmp_path / "results" / "r1.npz.tmp"
        orphan_npz = tmp_path / "results" / "orphan_dead.npz"
        orphan_tmp.write_bytes(b"partial")
        orphan_npz.write_bytes(b"unreferenced")

        counts = store.recover()
        assert counts["recovered_interrupted"] == 2
        assert counts["orphans_removed"] == 2
        assert not orphan_tmp.exists()
        assert not orphan_npz.exists()

        for sid in ("q1", "r1"):
            row = store.get(sid)
            assert row is not None
            assert row["status"] == "failed"
            assert row["stage"] == "interrupted"
            assert '"job_interrupted"' in (row["error_json"] or "")

        c1_row = store.get("c1")
        assert c1_row is not None and c1_row["status"] == "completed"
        loaded = store.load_result("c1")
        assert loaded["y"] is None
        assert np.array_equal(loaded["T_field"], T)
    finally:
        store.close()


def test_u7a_instance_lock_blocks_second_open_and_recovers_after_hard_kill(tmp_path: Path) -> None:
    import psutil
    from thermosim.backend.store import JobStore

    # Spawn a subprocess holding the JobStore lock cleanly, then hard-kill its whole process tree
    # (Windows venv python.exe spawns the real interpreter as a child process).
    script = (
        "import pathlib, time; "
        "from thermosim.backend.store import JobStore; "
        f"s = JobStore.open(pathlib.Path({str(tmp_path)!r})); "
        "print('LOCKED', flush=True); "
        "time.sleep(30)"
    )
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    proc = subprocess.Popen(
        [sys.executable, "-c", script],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        text=True,
    )
    try:
        line = proc.stdout.readline().strip() if proc.stdout else ""
        assert line == "LOCKED", proc.stderr.read() if proc.stderr else ""

        # While subprocess holds lock, a second open() MUST fail
        with pytest.raises(RuntimeError, match="lock"):
            JobStore.open(tmp_path)

        # Hard-kill holding interpreter tree (handles Windows venv launcher -> child python.exe)
        parent = psutil.Process(proc.pid)
        tree = parent.children(recursive=True) + [parent]
        for p in tree:
            try:
                p.kill()
            except psutil.NoSuchProcess:
                pass
        psutil.wait_procs(tree, timeout=5.0)
        proc.wait(timeout=5.0)

        # OS releases lock automatically -> fresh open() succeeds immediately
        store = JobStore.open(tmp_path)
        try:
            # Same-process second open also fails
            with pytest.raises(RuntimeError, match="lock"):
                JobStore.open(tmp_path)
        finally:
            store.close()
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5.0)


def test_u7a_concurrent_threads_eight_by_two_hundred_no_db_locked_errors(tmp_path: Path) -> None:
    from thermosim.backend.store import JobStore

    store = JobStore.open(tmp_path)
    try:
        total = 8 * 200
        for i in range(total):
            store.insert_job(_sample_record(f"job-{i:04d}"))

        def worker(tid: int) -> int:
            ok = 0
            start = tid * 200
            for j in range(start, start + 200):
                sid = f"job-{j:04d}"
                assert store.transition(sid, ("queued",), status="running", stage="preparing") is True
                assert store.transition(sid, ("running",), status="completed", stage="completed") is True
                ok += 1
            return ok

        with ThreadPoolExecutor(max_workers=8) as pool:
            counts = list(pool.map(worker, range(8)))
        assert counts == [200] * 8

        rows, n_total = store.list(limit=2000, offset=0)
        assert n_total == total
        assert len(rows) == total
        assert all(r["status"] == "completed" for r in rows)
    finally:
        store.close()


def test_u7a_eviction_keeps_newest_results_and_history_and_checks_schema_version(tmp_path: Path) -> None:
    from thermosim.backend.store import JobStore, ResultExpiredError

    store = JobStore.open(tmp_path)
    try:
        x = np.array([0.0, 1.0], dtype=np.float64)
        t = np.array([0.0, 1.0], dtype=np.float64)
        T = np.ones((2, 2), dtype=np.float64)
        for i in range(6):
            sid = f"j{i}"
            store.insert_job(_sample_record(sid))
            rel_path, sha, nbytes = store.put_result(sid, x=x, y=None, t=t, T_field=T)
            assert store.transition(
                sid,
                ("queued",),
                status="completed",
                stage="completed",
                result_path=rel_path,
                result_sha256=sha,
                result_bytes=nbytes,
            )

        ev = store.evict(max_results=2, max_history=4)
        assert ev["rows_deleted"] == 2
        assert ev["results_evicted"] >= 2

        # Oldest 2 rows completely gone (j0, j1)
        assert store.get("j0") is None
        assert store.get("j1") is None
        # j2, j3 have metadata/status kept, result file deleted -> ResultExpiredError
        for expired_id in ("j2", "j3"):
            r = store.get(expired_id)
            assert r is not None and r["status"] == "completed" and r["results_expired"] == 1
            assert not (tmp_path / "results" / f"{expired_id}.npz").exists()
            with pytest.raises(ResultExpiredError):
                store.load_result(expired_id)
        # Newest 2 (j4, j5) retain intact results
        for kept_id in ("j4", "j5"):
            assert np.array_equal(store.load_result(kept_id)["T_field"], T)
    finally:
        store.close()

    # Bump PRAGMA user_version -> refuse to open
    conn = sqlite3.connect(str(tmp_path / "index.db"))
    conn.execute("PRAGMA user_version = 99")
    conn.commit()
    conn.close()
    with pytest.raises(RuntimeError, match="schema"):
        JobStore.open(tmp_path)


def test_u7a_store_has_no_scientific_core_imports() -> None:
    text = (REPO_ROOT / "src" / "thermosim" / "backend" / "store.py").read_text(encoding="utf-8")
    for forbidden in ("thermosim.physics", "thermosim.pinn", "thermosim.reference", "thermosim.parallel"):
        assert forbidden not in text
