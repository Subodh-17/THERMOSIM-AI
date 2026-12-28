"""Process-lifecycle and artifact helpers for live-server tests (E2E, uvicorn).

Guarantees:
- Every spawned server is owned: its pid, create time and command line are recorded, and only that
  process and its descendants are ever terminated (create-time checks guard against pid reuse).
- On Windows each spawned process is placed in its own Job Object with KILL_ON_JOB_CLOSE, so the
  whole tree dies even if the test process itself is killed hard (no ``finally`` runs).
- Generated evidence goes to a unique per-run directory under ``test-artifacts/``, never into
  retained historical evidence under ``reports/``.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import os
import re
import shutil
import signal
import socket
import subprocess
import time
from typing import IO, Any

import psutil

REPO_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = REPO_ROOT / "frontend"
ARTIFACT_ROOT = REPO_ROOT / "test-artifacts"
HISTORICAL_EVIDENCE_DIRS = (
    REPO_ROOT / "reports" / "qa_screenshots_task005B",
    REPO_ROOT / "reports" / "qa_screenshots_task005C",
)
_RUN_ID_RE = re.compile(r"\d{8}T\d{6}Z-[0-9a-f]{16}")


# --------------------------------------------------------------------------- Windows job objects
if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _k32.CreateJobObjectW.restype = wintypes.HANDLE
    _k32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    _k32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    _k32.OpenProcess.restype = wintypes.HANDLE
    _k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    _k32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    _k32.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
    _k32.CloseHandle.argtypes = (wintypes.HANDLE,)

    class _IoCounters(ctypes.Structure):
        _fields_ = [(n, ctypes.c_ulonglong) for n in ("r_ops", "w_ops", "o_ops", "r_bytes", "w_bytes", "o_bytes")]

    class _BasicLimits(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _BasicLimits),
            ("IoInfo", _IoCounters),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    def _kill_on_close_job_for(pid: int) -> int | None:
        """Create a KILL_ON_JOB_CLOSE job and put ``pid`` in it. Returns the job handle (or None)."""
        job = _k32.CreateJobObjectW(None, None)
        if not job:
            return None
        info = _ExtendedLimits()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        ok = _k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))  # Extended limits
        hproc = _k32.OpenProcess(0x0100 | 0x0001, False, pid)  # PROCESS_SET_QUOTA | PROCESS_TERMINATE
        if ok and hproc:
            ok = _k32.AssignProcessToJobObject(job, hproc)
        if hproc:
            _k32.CloseHandle(hproc)
        if not ok:
            _k32.CloseHandle(job)
            return None
        return job

    def _close_job(job: int | None) -> None:
        if job:
            _k32.TerminateJobObject(job, 1)
            _k32.CloseHandle(job)

else:  # pragma: no cover - POSIX path relies on process-tree termination only

    def _kill_on_close_job_for(pid: int) -> int | None:
        return None

    def _close_job(job: int | None) -> None:
        return None


# --------------------------------------------------------------------------- managed processes
class ManagedProcess:
    """A spawned process tree that the test owns and is guaranteed to clean up."""

    def __init__(
        self,
        name: str,
        cmd: list[str],
        cwd: Path,
        env: dict[str, str] | None,
        log_path: Path,
        *,
        creationflags: int = 0,
    ) -> None:
        self.name = name
        self.cmd = cmd
        self.log_path = log_path
        log_path.parent.mkdir(parents=True, exist_ok=True)
        self._log: IO[bytes] = open(log_path, "wb")
        # Output goes to a file: an unread PIPE can fill up and stall a chatty server.
        popen_kwargs: dict[str, Any] = {
            "cwd": str(cwd),
            "env": env,
            "stdout": self._log,
            "stderr": subprocess.STDOUT,
        }
        if os.name == "nt" and creationflags:
            popen_kwargs["creationflags"] = creationflags
        self.proc = subprocess.Popen(cmd, **popen_kwargs)
        self.pid = self.proc.pid
        self._job = _kill_on_close_job_for(self.pid)
        try:
            self._root = psutil.Process(self.pid)
            self.create_time = self._root.create_time()
        except psutil.NoSuchProcess:
            self._root, self.create_time = None, time.time()
        self._seen: dict[int, psutil.Process] = {}
        self.started_utc = _utc()
        self.record: dict[str, Any] = {
            "name": name,
            "pid": self.pid,
            "create_time": self.create_time,
            "cmdline": cmd,
            "started_utc": self.started_utc,
            "job_object": bool(self._job),
            "log": str(log_path),
        }
        self.remember_descendants()

    def remember_descendants(self) -> None:
        """Snapshot current descendants so they are still known if an intermediate parent exits."""
        if self._root is None:
            return
        try:
            for child in self._root.children(recursive=True):
                self._seen.setdefault(child.pid, child)
        except psutil.NoSuchProcess:
            pass

    def alive(self) -> bool:
        return self.proc.poll() is None

    def log_tail(self, n: int = 40) -> str:
        try:
            if not self._log.closed:  # stop() closes it; failure paths read the tail afterwards
                self._log.flush()
            return "\n".join(self.log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-n:])
        except OSError:
            return "<log unavailable>"

    def _owned_tree(self) -> list[psutil.Process]:
        self.remember_descendants()
        procs = list(self._seen.values())
        if self._root is not None:
            procs.insert(0, self._root)
        # psutil.Process.is_running() compares create time, so a reused pid is never treated as ours.
        return [p for p in procs if _is_running(p)]

    def stop(self, timeout: float = 10.0) -> dict[str, Any]:
        """Terminate the owned tree; return the ownership record including any leaked pids."""
        tree = self._owned_tree()
        self.record["descendant_pids"] = [p.pid for p in tree if p.pid != self.pid]
        for p in tree:
            try:
                p.terminate()
            except psutil.NoSuchProcess:
                pass
        _, alive = psutil.wait_procs(tree, timeout=timeout / 2)
        for p in alive:
            try:
                p.kill()
            except psutil.NoSuchProcess:
                pass
        psutil.wait_procs(alive, timeout=timeout / 2)
        _close_job(self._job)
        self._job = None
        try:
            self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            pass
        self._log.close()
        leaked = [p.pid for p in tree if _is_running(p)]
        self.record.update(stopped_utc=_utc(), returncode=self.proc.returncode, leaked_pids=leaked)
        return self.record

    def graceful_stop(self, timeout: float = 10.0) -> dict[str, Any]:
        """Send a real OS graceful shutdown signal (CTRL_BREAK_EVENT on Windows, SIGTERM on POSIX)."""
        tree = self._owned_tree()
        self.record["descendant_pids"] = [p.pid for p in tree if p.pid != self.pid]
        sig = signal.CTRL_BREAK_EVENT if (os.name == "nt" and hasattr(signal, "CTRL_BREAK_EVENT")) else signal.SIGTERM
        self.proc.send_signal(sig)
        timed_out = False
        try:
            self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            for p in self._owned_tree():
                try:
                    p.kill()
                except psutil.NoSuchProcess:
                    pass
            _close_job(self._job)
            self._job = None
            self.proc.wait(timeout=5.0)
        else:
            if self._job and os.name == "nt":
                _k32.CloseHandle(self._job)
                self._job = None
        if not self._log.closed:
            self._log.close()
        leaked = [p.pid for p in tree if _is_running(p)]
        self.record.update(
            stopped_utc=_utc(),
            returncode=self.proc.returncode,
            leaked_pids=leaked,
            graceful_timed_out=timed_out,
        )
        return self.record


def _is_running(p: psutil.Process) -> bool:
    try:
        return p.is_running() and p.status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# --------------------------------------------------------------------------- ports and readiness
def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def wait_port_free(port: int, timeout: float = 15.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with socket.socket() as s:
            if os.name != "nt":  # as servers do: Linux holds closed connections for 60 s; a live listener still fails the bind
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return
            except OSError:
                time.sleep(0.25)
    raise AssertionError(f"Port {port} still in use {timeout:.0f}s after its server was stopped.")


def wait_http_ok(url: str, owner: ManagedProcess, timeout: float = 30.0) -> None:
    """Poll ``url`` until HTTP 200; fail fast with the server log if the owner process exits."""
    import httpx

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not owner.alive():
            raise AssertionError(
                f"{owner.name} exited with code {owner.proc.returncode} before becoming ready.\n"
                f"--- {owner.log_path} (tail) ---\n{owner.log_tail()}"
            )
        try:
            if httpx.get(url, timeout=0.5).status_code == 200:
                owner.remember_descendants()
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.25)
    raise AssertionError(f"{owner.name} not ready at {url} within {timeout:.0f}s.\n--- log tail ---\n{owner.log_tail()}")


# --------------------------------------------------------------------------- run directories
def new_run_dir(kind: str) -> Path:
    """Create a unique, never-reused artifact directory ``test-artifacts/<kind>/<run_id>/``.

    The run id is UTC seconds plus the system-wide monotonic ``perf_counter_ns`` (fixed-width hex), so
    names sort in creation order even within one second (the Windows wall clock steps only ~1 ms).
    """
    while True:
        run_id = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-{time.perf_counter_ns():016x}"
        run_dir = ARTIFACT_ROOT / kind / run_id
        run_dir.parent.mkdir(parents=True, exist_ok=True)
        try:
            run_dir.mkdir()
            break
        except FileExistsError:  # same tick in another process; take the next one
            continue
    assert_not_historical(run_dir)
    return run_dir


def assert_not_historical(path: Path) -> None:
    resolved = path.resolve()
    for hist in HISTORICAL_EVIDENCE_DIRS:
        if resolved == hist.resolve() or hist.resolve() in resolved.parents:
            raise AssertionError(f"Refusing to write test output into retained historical evidence: {resolved}")


def prune_runs(kind: str, keep: int = 10) -> list[str]:
    """Delete all but the newest ``keep`` run directories of ``kind`` (only names matching the run-id pattern)."""
    root = ARTIFACT_ROOT / kind
    if not root.is_dir():
        return []
    runs = sorted(p for p in root.iterdir() if p.is_dir() and _RUN_ID_RE.fullmatch(p.name))
    removed = []
    for old in runs[: max(0, len(runs) - keep)]:
        shutil.rmtree(old, ignore_errors=True)
        removed.append(old.name)
    return removed


# --------------------------------------------------------------------------- frontend build
def node_executable() -> str:
    node = shutil.which("node")
    if node is None:
        raise AssertionError("Prerequisite missing: Node.js is not on PATH (required to build and serve the frontend).")
    return node


def vite_entry() -> Path:
    vite = FRONTEND_DIR / "node_modules" / "vite" / "bin" / "vite.js"
    if not vite.is_file():
        raise AssertionError(
            f"Prerequisite missing: {vite} not found. Install frontend dependencies first: `cd frontend; npm ci`."
        )
    return vite


def build_frontend_isolated(
    out_dir: Path, log_path: Path, timeout: float = 300.0, env_overrides: dict[str, str] | None = None
) -> dict[str, Any]:
    """Build the current frontend sources into ``out_dir``.

    The shared ``frontend/dist`` is never read or written, so a concurrent ``npm run build`` cannot
    delete files this run depends on, and the served bundle always matches the sources under test.
    """
    cmd = [node_executable(), str(vite_entry()), "build", "--outDir", str(out_dir), "--emptyOutDir", "--logLevel", "warn"]
    # Isolate E2E builds from developer frontend/.env.local so local OAuth/API overrides never leak into tests.
    build_env = {k: v for k, v in os.environ.items() if not k.startswith("VITE_")}
    for key in (
        "VITE_API_BASE_URL",
        "VITE_SUPABASE_URL",
        "VITE_SUPABASE_ANON_KEY",
        "VITE_SUPABASE_OAUTH_PROVIDER",
        "VITE_OAUTH_REDIRECT_URI",
        "VITE_OAUTH_SCOPES",
        "VITE_OIDC_AUTHORIZE_URL",
        "VITE_OIDC_TOKEN_URL",
        "VITE_OIDC_CLIENT_ID",
        "VITE_OIDC_LOGOUT_URL",
    ):
        build_env[key] = ""
    build_env.update(env_overrides or {})
    t0 = time.perf_counter()
    mp = ManagedProcess("vite-build", cmd, FRONTEND_DIR, build_env, log_path)
    try:
        mp.proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        pass
    finally:
        record = mp.stop()
    record["elapsed_s"] = round(time.perf_counter() - t0, 2)
    if record["returncode"] != 0 or not (out_dir / "index.html").is_file():
        raise AssertionError(f"Isolated frontend build failed (rc={record['returncode']}).\n--- {log_path} ---\n{mp.log_tail()}")
    return record
