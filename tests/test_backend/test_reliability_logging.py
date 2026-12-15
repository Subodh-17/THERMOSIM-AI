"""Package 3 Unit U1 TDD tests: structured thermosim.backend logging and exception sanitization (D-07)."""

from __future__ import annotations

import logging
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from fastapi.testclient import TestClient
import httpx
import pytest

from tests._e2e_support import ManagedProcess, REPO_ROOT, free_port, wait_http_ok, wait_port_free
from thermosim.backend.app import create_app
from thermosim.backend.core import BackendSettings


def test_u1_completed_job_logs_submitted_started_completed(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="thermosim.backend")
    app = create_app(BackendSettings())
    with TestClient(app) as client:
        resp = client.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-0",
                "execution_mode": "reference",
                "reference_solver": "analytical",
                "nx": 11,
                "nt": 11,
                "wait_for_completion": True,
            },
        )
        assert resp.status_code == 202
        sim_id = resp.json()["simulation_id"]
        assert resp.json()["status"] == "completed"

    messages = [rec.getMessage() for rec in caplog.records if rec.name == "thermosim.backend"]
    assert any("job_submitted" in m and f"job_id={sim_id}" in m for m in messages), messages
    assert any("job_started" in m and f"job_id={sim_id}" in m for m in messages), messages
    assert any("job_completed" in m and f"job_id={sim_id}" in m and "duration_s=" in m for m in messages), messages


def test_u1_failing_job_sanitizes_client_error_and_logs_traceback(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="thermosim.backend")
    secret_path = r"C:\secret\internal\model_weights.pt"
    app = create_app(BackendSettings())
    with TestClient(app) as client:
        mgr = app.state.manager
        orig_solve = mgr._solve_reference_grid

        def failing_solve(prob, x, y, t, solver_choice):
            raise RuntimeError(secret_path)

        mgr._solve_reference_grid = failing_solve  # type: ignore[method-assign]
        try:
            resp = client.post(
                "/api/simulations/run",
                json={
                    "case_id": "Case-0",
                    "execution_mode": "reference",
                    "reference_solver": "analytical",
                    "nx": 11,
                    "nt": 11,
                    "wait_for_completion": True,
                },
            )
        finally:
            mgr._solve_reference_grid = orig_solve  # type: ignore[method-assign]

        assert resp.status_code == 202
        body = resp.json()
        sim_id = body["simulation_id"]
        assert body["status"] == "failed"
        assert body["error"]["code"] == "execution_failed"
        assert secret_path not in body["error"]["message"]
        assert "RuntimeError" in body["error"]["message"]
        assert sim_id in body["error"]["message"]

    # Server log captures full traceback and secret detail
    full_log = "\n".join(
        f"{rec.getMessage()} {rec.exc_text or ''}" for rec in caplog.records if rec.name == "thermosim.backend"
    )
    assert f"job_id={sim_id}" in full_log
    assert secret_path in full_log or any(secret_path in str(r.exc_info) for r in caplog.records)


def test_u1_unhandled_route_exception_logs_traceback(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.ERROR, logger="thermosim.backend")
    secret_detail = r"C:\private\db_crash"
    app = create_app(BackendSettings())
    with TestClient(app, raise_server_exceptions=False) as client:
        mgr = app.state.manager
        orig_cases = mgr.list_cases

        def boom_cases():
            raise RuntimeError(secret_detail)

        mgr.list_cases = boom_cases  # type: ignore[method-assign]
        try:
            r = client.get("/api/simulations/cases")
        finally:
            mgr.list_cases = orig_cases  # type: ignore[method-assign]

        assert r.status_code == 500
        err = r.json()["error"]
        assert err["code"] == "internal_server_error"
        assert secret_detail not in str(err)

    assert any(rec.name == "thermosim.backend" and rec.levelno >= logging.ERROR and rec.exc_info for rec in caplog.records)


def test_u1_services_execute_job_never_embeds_raw_exc_in_client_error() -> None:
    text = Path("src/thermosim/backend/services.py").read_text(encoding="utf-8")
    assert 'f"{type(exc).__name__}: {exc}"' not in text


def test_m2_live_uvicorn_subprocess_logs_startup_jobs_compare_and_shutdown_without_duplicates(
    tmp_path: Path,
) -> None:
    """Verify INFO/WARNING/ERROR thermosim.backend logs actually emit once in a real uvicorn process."""
    port = free_port()
    runs_dir = tmp_path / "runs_m2_logs"
    outputs_copy = tmp_path / "outputs_m2"
    shutil.copytree(REPO_ROOT / "experiments" / "pinn" / "outputs" / "Case-0", outputs_copy / "Case-0")
    shutil.copytree(REPO_ROOT / "experiments" / "pinn" / "outputs" / "Case-1A", outputs_copy / "Case-1A")
    # Corrupt copied Case-0 model.pt to trigger an authentic runtime job_failed during pinn_pretrained
    (outputs_copy / "Case-0" / "model.pt").write_bytes(b"corrupt_checkpoint_payload_secret_path")

    log_path = tmp_path / "uvicorn_m2.log"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    env["THERMOSIM_RUNS_DIR"] = str(runs_dir)
    env["THERMOSIM_OUTPUTS_DIR"] = str(outputs_copy)
    env["THERMOSIM_JOB_TIMEOUT_S"] = "1.5"
    env["THERMOSIM_SHUTDOWN_GRACE_S"] = "8.0"
    env["PYTHONUNBUFFERED"] = "1"
    creationflags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    proc = ManagedProcess(
        name="uvicorn-m2-log",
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
    completed_id: str
    cancelled_id: str
    timeout_id: str
    failed_id: str
    try:
        base_url = f"http://127.0.0.1:{port}"
        wait_http_ok(f"{base_url}/api/health", proc, timeout=30.0)

        # 1. Completed job + /compare
        r_ok = httpx.post(
            f"{base_url}/api/simulations/run",
            json={
                "case_id": "Case-0",
                "execution_mode": "reference",
                "reference_solver": "analytical",
                "nx": 11,
                "nt": 11,
                "wait_for_completion": True,
            },
            timeout=10.0,
        )
        assert r_ok.status_code == 202
        assert r_ok.json()["status"] == "completed"
        completed_id = r_ok.json()["simulation_id"]

        r_cmp = httpx.post(
            f"{base_url}/api/simulations/{completed_id}/compare",
            json={"reference_solver": "analytical", "include_fields": False},
            timeout=10.0,
        )
        assert r_cmp.status_code == 200

        # 2. Cancelled running job
        train_req = {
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
        }
        r_can = httpx.post(f"{base_url}/api/simulations/run", json=train_req, timeout=5.0)
        assert r_can.status_code == 202
        cancelled_id = r_can.json()["simulation_id"]
        dl = time.perf_counter() + 5.0
        while time.perf_counter() < dl:
            st = httpx.get(f"{base_url}/api/simulations/{cancelled_id}/status", timeout=2.0).json()
            if st["stage"] == "training_pinn":
                break
            time.sleep(0.05)
        httpx.post(f"{base_url}/api/simulations/{cancelled_id}/cancel", timeout=5.0)
        dl = time.perf_counter() + 5.0
        while time.perf_counter() < dl:
            if httpx.get(f"{base_url}/api/simulations/{cancelled_id}/status", timeout=2.0).json()["status"] == "cancelled":
                break
            time.sleep(0.05)

        # 3. Timed-out job
        r_to = httpx.post(f"{base_url}/api/simulations/run", json=train_req, timeout=5.0)
        assert r_to.status_code == 202
        timeout_id = r_to.json()["simulation_id"]
        dl = time.perf_counter() + 8.0
        while time.perf_counter() < dl:
            st = httpx.get(f"{base_url}/api/simulations/{timeout_id}/status", timeout=2.0).json()
            if st["status"] == "failed":
                assert st["stage"] == "timeout"
                break
            time.sleep(0.05)
        else:
            raise AssertionError("Timed-out job did not transition to failed/timeout in time.")

        # 4. Runtime failed job (sanitized client error + full server log)
        r_fail = httpx.post(
            f"{base_url}/api/simulations/run",
            json={
                "case_id": "Case-0",
                "execution_mode": "pinn_pretrained",
                "device": "cpu",
                "nx": 101,
                "nt": 201,
                "wait_for_completion": True,
            },
            timeout=10.0,
        )
        assert r_fail.status_code == 202
        fail_body = r_fail.json()
        assert fail_body["status"] == "failed"
        assert fail_body["error"]["code"] == "execution_failed"
        assert "outputs_m2" not in fail_body["error"]["message"]
        failed_id = fail_body["simulation_id"]

        rec = proc.graceful_stop(timeout=8.0)
        assert not rec["graceful_timed_out"]
        wait_port_free(port, timeout=10.0)
    finally:
        if proc.alive():
            proc.stop(timeout=5.0)

    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    backend_lines = [ln for ln in lines if "[thermosim.backend]" in ln]

    def _matching(event: str, extra: str | None = None) -> list[str]:
        return [
            ln
            for ln in backend_lines
            if ln.split("[thermosim.backend] ", 1)[1].split(" ", 1)[0] == event and (extra is None or extra in ln)
        ]

    assert len(_matching("backend_startup")) == 1, backend_lines
    assert len(_matching("backend_shutdown_started")) == 1, backend_lines
    assert len(_matching("backend_shutdown_completed", "duration_s=")) == 1, backend_lines
    assert len(_matching("shutdown_started")) == 1, backend_lines
    assert len(_matching("shutdown_completed", "duration_s=")) == 1, backend_lines

    assert len(_matching("job_submitted", f"job_id={completed_id}")) == 1, backend_lines
    assert len(_matching("job_started", f"job_id={completed_id}")) == 1, backend_lines
    assert len(_matching("job_completed", f"job_id={completed_id}")) == 1, backend_lines
    assert "duration_s=" in _matching("job_completed", f"job_id={completed_id}")[0]
    assert "status=completed" in _matching("job_completed", f"job_id={completed_id}")[0]

    assert len(_matching("job_cancelled", f"job_id={cancelled_id}")) == 1, backend_lines
    assert "status=cancelled" in _matching("job_cancelled", f"job_id={cancelled_id}")[0]

    assert len(_matching("job_timeout", f"job_id={timeout_id}")) == 1, backend_lines
    assert "status=failed" in _matching("job_timeout", f"job_id={timeout_id}")[0]

    assert len(_matching("job_failed", f"job_id={failed_id}")) == 1, backend_lines
    assert "status=failed" in _matching("job_failed", f"job_id={failed_id}")[0]

    assert len(_matching("compare_admitted", f"job_id={completed_id}")) == 1, backend_lines
    assert len(_matching("compare_started", f"job_id={completed_id}")) == 1, backend_lines
    assert len(_matching("compare_completed", f"job_id={completed_id}")) == 1, backend_lines
    assert "duration_s=" in _matching("compare_completed", f"job_id={completed_id}")[0]
