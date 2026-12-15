"""Package 3 Unit U5 TDD tests: bounded graceful shutdown and interrupted job disposition."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import threading
import time

from fastapi.testclient import TestClient
import httpx

from tests._e2e_support import ManagedProcess, REPO_ROOT, free_port, wait_http_ok, wait_port_free
from thermosim.backend.app import create_app
from thermosim.backend.core import BackendSettings


def test_u5_shutdown_aborts_real_cpu_training_and_queued_jobs_promptly() -> None:
    app = create_app(BackendSettings(max_workers=1, job_timeout_s=60.0))
    sim_running: str
    sim_queued: str
    with TestClient(app) as client:
        r1 = client.post(
            "/api/simulations/run",
            json={
                "case_id": None,
                "execution_mode": "pinn_train",
                "device": "cpu",
                "nx": 21,
                "nt": 11,
                "dimension": 1,
                "geometry": {"Lx": 0.1},
                "t_max": 20.0,
                "material": {"name": "TestSteel", "k": 45.0, "rho": 7850.0, "cp": 460.0},
                "initial_temperature": {"kind": "uniform", "t0_k": 300.0},
                "boundary_conditions": {
                    "left": {"kind": "dirichlet", "value": 400.0},
                    "right": {"kind": "neumann", "value": 0.0},
                },
                "training_options": {
                    "model_type": "mlp",
                    "hidden_layers": [64, 64, 64, 64],
                    "adam_steps": 2000,
                    "n_interior": 2048,
                    "n_ic": 128,
                    "n_bc_per_face": 128,
                    "seed": 42,
                },
            },
        )
        assert r1.status_code == 202
        sim_running = r1.json()["simulation_id"]

        # Queue a second job while worker 1 is busy training
        r2 = client.post(
            "/api/simulations/run",
            json={"case_id": "Case-0", "execution_mode": "reference", "reference_solver": "analytical", "nx": 11, "nt": 11},
        )
        assert r2.status_code == 202
        sim_queued = r2.json()["simulation_id"]

        deadline = time.perf_counter() + 5.0
        while time.perf_counter() < deadline:
            if client.get(f"/api/simulations/{sim_running}/status").json()["stage"] == "training_pinn":
                break
            time.sleep(0.02)

        t_exit0 = time.perf_counter()

    exit_elapsed = time.perf_counter() - t_exit0
    assert exit_elapsed < 3.0, f"Lifespan shutdown blocked for {exit_elapsed:.2f}s (expected < 3.0s)"

    mgr = app.state.manager
    st_running = mgr.get_status(sim_running)
    st_queued = mgr.get_status(sim_queued)
    assert st_running.status == "failed"
    assert st_running.stage == "interrupted"
    assert st_running.error is not None and st_running.error.code == "job_interrupted"

    assert st_queued.status == "failed"
    assert st_queued.stage == "interrupted"
    assert st_queued.error is not None and st_queued.error.code == "job_interrupted"


def test_u5_shutdown_respects_grace_bound_on_uninterruptible_stub() -> None:
    grace_s = 0.5
    app = create_app(BackendSettings(max_workers=1, job_timeout_s=30.0, shutdown_grace_s=grace_s))
    started = threading.Event()
    release = threading.Event()
    try:
        with TestClient(app) as client:
            mgr = app.state.manager
            orig_solve = mgr._solve_reference_grid

            def blocking_stub(prob, x, y, t, solver_choice):
                started.set()
                release.wait(timeout=6.0)
                return orig_solve(prob, x, y, t, solver_choice)

            mgr._solve_reference_grid = blocking_stub  # type: ignore[method-assign]
            r = client.post(
                "/api/simulations/run",
                json={"case_id": "Case-0", "execution_mode": "reference", "reference_solver": "analytical", "nx": 11, "nt": 11},
            )
            assert r.status_code == 202
            assert started.wait(timeout=3.0)
            t_exit0 = time.perf_counter()

        exit_elapsed = time.perf_counter() - t_exit0
        assert exit_elapsed <= grace_s + 1.0, (
            f"Shutdown took {exit_elapsed:.2f}s > grace_s+1.0 ({grace_s + 1.0:.2f}s)"
        )
    finally:
        release.set()


def test_u5_live_uvicorn_subprocess_shutdown_prompt_and_clean(tmp_path: Path) -> None:
    """Verify genuine Windows CTRL_BREAK_EVENT (or POSIX SIGTERM) graceful shutdown of a live uvicorn server."""
    port = free_port()
    runs_dir = tmp_path / "backend_runs"
    log_path = tmp_path / "uvicorn.log"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    env["THERMOSIM_RUNS_DIR"] = str(runs_dir)
    env["THERMOSIM_SHUTDOWN_GRACE_S"] = "10.0"
    env["PYTHONUNBUFFERED"] = "1"
    creationflags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    proc = ManagedProcess(
        name="uvicorn-u5-graceful",
        cmd=[
            sys.executable,
            "-m",
            "uvicorn",
            "thermosim.backend.app:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=REPO_ROOT,
        env=env,
        log_path=log_path,
        creationflags=creationflags,
    )
    sim_id: str
    try:
        base_url = f"http://127.0.0.1:{port}"
        wait_http_ok(f"{base_url}/api/health", proc, timeout=30.0)

        # Start a cooperative long-running CPU training job (~20s un-aborted)
        r = httpx.post(
            f"{base_url}/api/simulations/run",
            json={
                "case_id": None,
                "execution_mode": "pinn_train",
                "device": "cpu",
                "nx": 21,
                "nt": 11,
                "dimension": 1,
                "geometry": {"Lx": 0.1},
                "t_max": 20.0,
                "material": {"name": "TestSteel", "k": 45.0, "rho": 7850.0, "cp": 460.0},
                "initial_temperature": {"kind": "uniform", "t0_k": 300.0},
                "boundary_conditions": {
                    "left": {"kind": "dirichlet", "value": 400.0},
                    "right": {"kind": "neumann", "value": 0.0},
                },
                "training_options": {
                    "model_type": "mlp",
                    "hidden_layers": [64, 64, 64, 64],
                    "adam_steps": 2000,
                    "n_interior": 2048,
                    "seed": 42,
                },
            },
            timeout=5.0,
        )
        assert r.status_code == 202
        sim_id = r.json()["simulation_id"]
        st_deadline = time.perf_counter() + 10.0
        while time.perf_counter() < st_deadline:
            if httpx.get(f"{base_url}/api/simulations/{sim_id}/status", timeout=2.0).json()["stage"] == "training_pinn":
                break
            time.sleep(0.05)

        t0 = time.perf_counter()
        rec = proc.graceful_stop(timeout=10.0)
        elapsed = time.perf_counter() - t0
        assert not rec["graceful_timed_out"], f"Graceful shutdown timed out after {elapsed:.2f}s"
        assert not proc.alive()
        assert rec["leaked_pids"] == []
        assert elapsed <= 10.0, f"Live uvicorn graceful shutdown took {elapsed:.2f}s"
        wait_port_free(port, timeout=10.0)
    finally:
        if proc.alive():
            proc.stop(timeout=5.0)

    # Verify lifespan shutdown handler signalled the running job and logged clean shutdown
    log_text = log_path.read_text(encoding="utf-8", errors="replace")
    assert f"job_interrupted job_id={sim_id}" in log_text, log_text
    assert "shutdown_started" in log_text, log_text
    assert "shutdown_completed" in log_text, log_text
    assert "backend_shutdown_completed" in log_text, log_text

    # Before restarting the backend, verify SQLite already contains failed/interrupted/job_interrupted
    with sqlite3.connect(str(runs_dir / "index.db")) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT status, stage, scientifically_validated, validation_status, error_json FROM jobs WHERE simulation_id = ?",
            (sim_id,),
        ).fetchone()
    assert row is not None
    assert row["status"] == "failed"
    assert row["stage"] == "interrupted"
    assert row["scientifically_validated"] == 0
    assert row["validation_status"] == "fail"
    assert json.loads(row["error_json"])["code"] == "job_interrupted"

    # Restart backend against the same runs_dir: shutdown already persisted failure cleanly, so recovered == 0
    app_restarted = create_app(BackendSettings(runs_dir=runs_dir))
    with TestClient(app_restarted) as c2:
        h = c2.get("/api/health").json()
        assert h["store"] == "ok"
        assert h["recovered_interrupted_jobs"] == 0
        st = c2.get(f"/api/simulations/{sim_id}/status")
        assert st.status_code == 200
        body = st.json()
        assert body["status"] == "failed"
        assert body["stage"] == "interrupted"
        assert body["error"]["code"] == "job_interrupted"
        assert body["scientifically_validated"] is False
