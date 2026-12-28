"""TASK 006 Package 1: tests for the live-server test infrastructure itself.

Covers process-tree cleanup on normal stop, on an exception, on hard termination of the owning
(test) process, ownership (unrelated processes survive), run-directory isolation, and integrity of
retained historical QA evidence.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import textwrap
import time

import psutil
import pytest

from _e2e_support import (
    ARTIFACT_ROOT,
    HISTORICAL_EVIDENCE_DIRS,
    REPO_ROOT,
    ManagedProcess,
    assert_not_historical,
    new_run_dir,
    prune_runs,
    wait_port_free,
)

# Child that starts a grandchild, reports both pids, then lives until killed.
_TREE_SCRIPT = textwrap.dedent(
    """
    import os, subprocess, sys, time
    g = subprocess.Popen([sys.executable, "-c", "import os,time; print(os.getpid(), flush=True); time.sleep(120)"],
                         stdout=subprocess.PIPE, text=True)
    print(os.getpid(), g.stdout.readline().strip(), flush=True)
    time.sleep(120)
    """
)

# Child that starts a grandchild and exits at once, orphaning it (the npm.cmd -> node failure mode).
_ORPHAN_SCRIPT = textwrap.dedent(
    """
    import os, subprocess, sys
    g = subprocess.Popen([sys.executable, "-c", "import os,time; print(os.getpid(), flush=True); time.sleep(120)"],
                         stdout=subprocess.PIPE, text=True)
    print(g.stdout.readline().strip(), flush=True)
    """
)


def _read_pids(log: Path, n: int, timeout: float = 20.0) -> list[int]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        tokens = log.read_text(encoding="utf-8", errors="replace").split() if log.exists() else []
        if len(tokens) >= n:
            return [int(t) for t in tokens[:n]]
        time.sleep(0.1)
    raise AssertionError(f"process did not report {n} pid(s): {log.read_text(errors='replace') if log.exists() else ''}")


def _gone(pid: int, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not psutil.pid_exists(pid):
            return True
        try:
            if psutil.Process(pid).status() == psutil.STATUS_ZOMBIE:
                return True
        except psutil.NoSuchProcess:
            return True
        time.sleep(0.1)
    return False


def test_managed_process_tree_is_cleaned_up_on_exception(tmp_path: Path) -> None:
    mp = ManagedProcess("tree", [sys.executable, "-c", _TREE_SCRIPT], tmp_path, os.environ.copy(), tmp_path / "tree.log")
    child_pid, grandchild_pid = _read_pids(tmp_path / "tree.log", 2)
    try:
        with pytest.raises(RuntimeError):
            try:
                raise RuntimeError("simulated test failure after servers started")
            finally:
                record = mp.stop()
    finally:
        if mp.alive():
            mp.stop()
    assert _gone(child_pid) and _gone(grandchild_pid) and _gone(mp.pid)
    assert record["leaked_pids"] == []
    assert str(child_pid) in mp.log_tail()  # log stays readable after stop() for failure messages
    assert record["pid"] == mp.pid and record["cmdline"][0] == sys.executable


def test_orphaned_grandchild_is_still_owned_and_killed(tmp_path: Path) -> None:
    mp = ManagedProcess("orphan", [sys.executable, "-c", _ORPHAN_SCRIPT], tmp_path, os.environ.copy(), tmp_path / "o.log")
    (grandchild_pid,) = _read_pids(tmp_path / "o.log", 1)
    mp.proc.wait(timeout=20)  # intermediate parent has exited; grandchild is orphaned
    if os.name != "nt":
        psutil.Process(grandchild_pid).kill()
        pytest.skip("Orphan capture relies on Windows Job Objects; POSIX uses process-tree termination only.")
    assert psutil.pid_exists(grandchild_pid)
    record = mp.stop()
    assert _gone(grandchild_pid), "orphaned grandchild survived stop() (job object not effective)"
    assert record["job_object"] is True


@pytest.mark.skipif(os.name != "nt", reason="Kill-on-close Job Objects are a Windows mechanism.")
def test_tree_dies_when_owning_process_is_killed_hard(tmp_path: Path) -> None:
    """Simulates an interrupted pytest run (no finally executes): children must still terminate."""
    harness = textwrap.dedent(
        f"""
        import os, sys, time
        sys.path.insert(0, {str(Path(__file__).parent)!r})
        from pathlib import Path
        from _e2e_support import ManagedProcess
        mp = ManagedProcess("srv", [sys.executable, "-c", {_TREE_SCRIPT!r}], Path({str(tmp_path)!r}), os.environ.copy(),
                            Path({str(tmp_path / "srv.log")!r}))
        print("ready", flush=True)
        time.sleep(120)
        """
    )
    h = subprocess.Popen([sys.executable, "-c", harness], stdout=subprocess.PIPE, text=True)
    try:
        assert h.stdout is not None and h.stdout.readline().strip() == "ready"
        child_pid, grandchild_pid = _read_pids(tmp_path / "srv.log", 2)
        # TerminateProcess on the harness: its finally/atexit code never runs, like a killed pytest.
        psutil.Process(h.pid).kill()
        assert _gone(child_pid), "server survived hard kill of its owner"
        assert _gone(grandchild_pid), "server grandchild survived hard kill of its owner"
    finally:
        if h.poll() is None:
            h.kill()
        h.wait(timeout=10)


def test_stop_does_not_touch_unrelated_processes(tmp_path: Path) -> None:
    bystander = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        mp = ManagedProcess("tree", [sys.executable, "-c", _TREE_SCRIPT], tmp_path, os.environ.copy(), tmp_path / "t.log")
        _read_pids(tmp_path / "t.log", 2)
        record = mp.stop()
        assert bystander.pid not in record["descendant_pids"]
        assert bystander.poll() is None, "unrelated process was terminated"
    finally:
        bystander.kill()
        bystander.wait(timeout=10)


def test_run_dirs_are_unique_isolated_and_pruned_safely() -> None:
    kind = "selftest"
    a, b = new_run_dir(kind), new_run_dir(kind)
    try:
        assert a != b and a.parent == b.parent == ARTIFACT_ROOT / kind
        stray = ARTIFACT_ROOT / kind / "keep-me-not-a-run"
        stray.mkdir()
        removed = prune_runs(kind, keep=1)
        assert removed == [a.name] and not a.exists() and b.exists() and stray.exists()
        for hist in HISTORICAL_EVIDENCE_DIRS:
            with pytest.raises(AssertionError):
                assert_not_historical(hist / "x.png")
    finally:
        import shutil

        shutil.rmtree(ARTIFACT_ROOT / kind, ignore_errors=True)


def test_retained_historical_qa_evidence_is_unchanged() -> None:
    manifest = json.loads((Path(__file__).parent / "fixtures" / "historical_evidence_sha256.json").read_text("utf-8"))
    expected = manifest["sha256"]
    assert len(expected) == 17
    actual_files = sorted(p.relative_to(REPO_ROOT).as_posix() for d in HISTORICAL_EVIDENCE_DIRS for p in d.glob("*"))
    assert actual_files == sorted(expected), "files added to or removed from retained historical evidence"
    changed = [f for f, h in expected.items() if hashlib.sha256((REPO_ROOT / f).read_bytes()).hexdigest() != h]
    assert changed == [], f"retained historical evidence modified: {changed}"


def test_missing_frontend_dependencies_fail_with_actionable_message(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import _e2e_support

    monkeypatch.setattr(_e2e_support, "FRONTEND_DIR", tmp_path)
    with pytest.raises(AssertionError, match=r"Prerequisite missing: .*vite\.js not found.*npm ci"):
        _e2e_support.vite_entry()


def test_port_check_ignores_closed_connections_but_not_a_live_server() -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        with socket.create_connection(("127.0.0.1", port)) as client:
            conn, _ = server.accept()
            conn.close()  # the server closes first, so Linux keeps its side of the connection for 60 s
            assert client.recv(1) == b""
        with pytest.raises(AssertionError, match="still in use"):
            wait_port_free(port, timeout=0.3)
    wait_port_free(port, timeout=1.0)


def test_started_processes_use_this_checkout():
    out = subprocess.run([sys.executable, "-c", "import thermosim; print(thermosim.__file__)"], capture_output=True, text=True, check=True).stdout
    assert Path(out.strip()).resolve().is_relative_to(Path(__file__).resolve().parents[1])
