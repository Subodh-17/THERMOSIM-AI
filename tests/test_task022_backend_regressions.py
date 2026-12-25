"""TASK 022 Phase 4 regression tests for confirmed backend validation & reliability fixes."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from thermosim.backend.app import create_app
from thermosim.backend.core import BackendSettings


def test_case0_with_material_override_enforces_si_kelvin_validation(tmp_path: Path) -> None:
    """Case-0 base + material override produces SI units and must reject non-positive Kelvin T_b / T0."""
    app = create_app(BackendSettings(runs_dir=tmp_path / "runs"))
    with TestClient(app) as client:
        resp_bad_bc = client.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-0",
                "execution_mode": "reference",
                "nx": 11,
                "nt": 5,
                "material": {"name": "Copper", "k": 400.0, "rho": 8960.0, "cp": 385.0},
                "boundary_conditions": {
                    "left": {"kind": "dirichlet", "value": -10.0},
                    "right": {"kind": "dirichlet", "value": 300.0},
                },
            },
        )
        assert resp_bad_bc.status_code == 422
        assert resp_bad_bc.json()["error"]["code"] == "invalid_physical_input"

        resp_bad_ic = client.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-0",
                "execution_mode": "reference",
                "nx": 11,
                "nt": 5,
                "material": {"name": "Copper", "k": 400.0, "rho": 8960.0, "cp": 385.0},
                "initial_temperature": {"kind": "uniform", "t0_k": 0.0},
            },
        )
        assert resp_bad_ic.status_code == 422
        assert resp_bad_ic.json()["error"]["code"] == "invalid_physical_input"


@pytest.mark.hardware
def test_reference_solver_reports_cpu_compute_device_and_rejects_cuda_gpu_backend(tmp_path: Path) -> None:
    """Reference solvers run strictly on CPU; never report compute_device='cuda' or allow cuda_gpu backend."""
    app = create_app(BackendSettings(runs_dir=tmp_path / "runs"))
    with TestClient(app) as client:
        resp_conflict = client.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-1C",
                "execution_mode": "reference",
                "parallel_backend": "cuda_gpu",
                "nx": 11,
                "nt": 5,
            },
        )
        assert resp_conflict.status_code == 422
        assert resp_conflict.json()["error"]["code"] == "conflicting_device"

        resp_ok = client.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-1C",
                "execution_mode": "reference",
                "device": "cuda",
                "nx": 11,
                "nt": 5,
                "wait_for_completion": True,
            },
        )
        assert resp_ok.status_code == 202
        sim_id = resp_ok.json()["simulation_id"]
        meta = client.get(f"/api/simulations/{sim_id}/metadata").json()
        assert meta["compute_device"] == "cpu"
        assert meta["estimated_memory_mb"]["estimated_vram_mb"] == 0.0


def test_submit_simulation_marks_sqlite_failed_when_executor_rejects(tmp_path: Path) -> None:
    """If executor.submit fails after insert_job, SQLite must not retain a stale 'queued' row."""
    app = create_app(BackendSettings(runs_dir=tmp_path / "runs"))
    with TestClient(app) as client:
        mgr = app.state.manager
        with patch.object(mgr.runtime.executor, "submit", side_effect=RuntimeError("cannot schedule new futures after shutdown")):
            resp = client.post(
                "/api/simulations/run",
                json={"case_id": "Case-1C", "execution_mode": "reference", "nx": 11, "nt": 5},
            )
        assert resp.status_code == 503
        assert resp.json()["error"]["code"] == "executor_unavailable"
        hist = client.get("/api/simulations").json()
        assert hist["total"] == 1
        assert hist["items"][0]["status"] == "failed"
        assert hist["items"][0]["stage"] == "interrupted"
