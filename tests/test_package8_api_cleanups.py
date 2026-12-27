"""Package 8 tests: clean public APIs (G-25), canonical constant deduplication (G-26), and G-30."""

from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi.testclient import TestClient
import numpy as np
import pytest
import torch

from thermosim.backend.app import create_app
from thermosim.backend.core import BackendRuntime, BackendSettings
from thermosim.backend.schemas import (
    BoundaryConditionInput,
    GeometryInput,
    InitialConditionInput,
    MaterialInput,
    SimulationRunRequest,
)
from thermosim.backend.services import BackendError, SimulationManager, _has_t0_boundary_ic_mismatch
from thermosim.physics import BoundaryCondition, get_canonical_case
from thermosim.pinn import (
    PINNConfig,
    build_pinn_model,
    energy_window_start,
    eval_boundary_normal_derivs,
    predict_T_grid,
    validation_axes,
)
from thermosim.pinn import evaluate as pinn_evaluate
from thermosim.reference import ANALYTICAL_CASE_IDS
from thermosim.reference.analytical import ANALYTICAL_CASE_IDS as REF_ANALYTICAL_CASE_IDS


def test_g25_public_pinn_evaluate_helpers_and_backward_aliases() -> None:
    assert validation_axes is pinn_evaluate._validation_axes
    assert predict_T_grid is pinn_evaluate._predict_T_grid
    assert eval_boundary_normal_derivs is pinn_evaluate._eval_boundary_normal_derivs
    assert energy_window_start is pinn_evaluate._energy_window_start

    prob = get_canonical_case("Case-0")
    x, y, t = validation_axes(prob, 11, None, 11)
    assert y is None and x.shape == (11,) and t.shape == (11,)

    model = build_pinn_model(1, PINNConfig.for_problem(prob), problem=prob).to(dtype=torch.float64).eval()
    T_grid = predict_T_grid(model, prob, x, y, t, torch.device("cpu"), torch.float64)
    assert T_grid.shape == (11, 11)

    grads = eval_boundary_normal_derivs(model, prob, x, t, y, torch.device("cpu"), torch.float64)
    assert set(grads.keys()) == {"left", "right"}
    assert grads["left"].shape == (11,)

    start_idx, note = energy_window_start(prob, t)
    assert start_idx == 0 and "Full interval" in note


def test_g25_api_routes_and_manager_wait_for(tmp_path: Path) -> None:
    app = create_app(BackendSettings(runs_dir=tmp_path / "runs"))
    with TestClient(app) as client:
        resp = client.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-0",
                "execution_mode": "reference",
                "reference_solver": "analytical",
                "nx": 21,
                "nt": 21,
                "wait_for_completion": True,
            },
        )
        assert resp.status_code == 202
        body = resp.json()
        assert body["status"] == "completed"

        # Unknown id raises BackendError(404) cleanly through wait_for
        mgr: SimulationManager = app.state.manager
        with pytest.raises(BackendError) as exc_info:
            asyncio.run(mgr.wait_for("nonexistent_sim_id"))
        assert exc_info.value.code == "simulation_not_found"


def test_g26_analytical_case_ids_single_source_of_truth() -> None:
    assert ANALYTICAL_CASE_IDS is REF_ANALYTICAL_CASE_IDS
    assert ANALYTICAL_CASE_IDS == ("Case-0", "Case-1A", "Case-1B", "Case-1C", "Case-2A")

    # Verify evaluate_analytical accepts each listed case and rejects Case-2B
    from thermosim.reference import evaluate_analytical

    assert "Case-2B" not in ANALYTICAL_CASE_IDS
    with pytest.raises(ValueError, match="Case-2B"):
        evaluate_analytical(
            get_canonical_case("Case-2B"),
            np.linspace(0.0, 1.0, 5),
            np.linspace(0.0, 10.0, 5),
            y=np.linspace(0.0, 1.0, 5),
        )


def test_g30_custom_dirichlet_step_discontinuity_detected_by_t0_mismatch(tmp_path: Path) -> None:
    # 1. Direct unit check of 1D & 2D t=0 IC/BC mismatch detection
    bc_smooth = {
        "left": BoundaryCondition(kind="dirichlet", value=300.0),
        "right": BoundaryCondition(kind="dirichlet", value=300.0),
    }
    bc_step = {
        "left": BoundaryCondition(kind="dirichlet", value=350.0),
        "right": BoundaryCondition(kind="dirichlet", value=300.0),
    }
    assert _has_t0_boundary_ic_mismatch(
        1, 0.2, None, lambda x: 300.0 + 40.0 * np.sin(np.pi * np.asarray(x) / 0.2), bc_smooth
    ) is False
    assert _has_t0_boundary_ic_mismatch(
        1, 0.2, None, lambda x: np.full_like(np.asarray(x, dtype=np.float64), 300.0), bc_step
    ) is True

    bc_2d_smooth = {
        "left": BoundaryCondition(kind="dirichlet", value=300.0),
        "right": BoundaryCondition(kind="dirichlet", value=300.0),
        "bottom": BoundaryCondition(kind="dirichlet", value=300.0),
        "top": BoundaryCondition(kind="dirichlet", value=300.0),
    }
    bc_2d_step = dict(bc_2d_smooth, top=BoundaryCondition(kind="dirichlet", value=340.0))
    assert _has_t0_boundary_ic_mismatch(
        2,
        0.2,
        0.2,
        lambda x, y: 300.0 + 40.0 * np.sin(np.pi * np.asarray(x) / 0.2) * np.sin(np.pi * np.asarray(y) / 0.2),
        bc_2d_smooth,
    ) is False
    assert _has_t0_boundary_ic_mismatch(
        2,
        0.2,
        0.2,
        lambda x, y: np.full_like(np.asarray(x, dtype=np.float64), 300.0),
        bc_2d_step,
    ) is True

    # Sudden cooling by surrounding air is a jump too; matching surroundings or h = 0 are not
    ic = lambda x: np.full_like(np.asarray(x, dtype=np.float64), 600.0)  # noqa: E731
    wall = BoundaryCondition(kind="neumann", value=0.0)
    assert _has_t0_boundary_ic_mismatch(1, 0.4, None, ic, {"left": wall, "right": BoundaryCondition(kind="robin", h=500.0, t_inf=300.0)}) is True
    assert _has_t0_boundary_ic_mismatch(1, 0.4, None, ic, {"left": wall, "right": BoundaryCondition(kind="robin", h=500.0, t_inf=600.0)}) is False
    assert _has_t0_boundary_ic_mismatch(1, 0.4, None, ic, {"left": wall, "right": BoundaryCondition(kind="robin", h=0.0, t_inf=300.0)}) is False

    # 2. End-to-end backend energy window & Rannacher check through HTTP API
    app = create_app(BackendSettings(runs_dir=tmp_path / "runs"))
    with TestClient(app) as client:
        smooth_payload = SimulationRunRequest(
            case_id=None,
            execution_mode="reference",
            dimension=1,
            geometry=GeometryInput(Lx=0.2),
            t_max=100.0,
            nx=21,
            nt=21,
            material=MaterialInput(name="Steel", k=50.0, rho=7850.0, cp=460.0),
            initial_temperature=InitialConditionInput(kind="sine", t0_k=300.0, amplitude_k=40.0),
            boundary_conditions={
                "left": BoundaryConditionInput(kind="dirichlet", value=300.0),
                "right": BoundaryConditionInput(kind="dirichlet", value=300.0),
            },
            wait_for_completion=True,
        ).model_dump()
        r_smooth = client.post("/api/simulations/run", json=smooth_payload)
        assert r_smooth.status_code == 202
        sim_smooth = r_smooth.json()["simulation_id"]
        res_smooth = client.get(f"/api/simulations/{sim_smooth}/results").json()
        assert "Full interval" in res_smooth["energy_metrics"]["window_note"]

        step_payload = SimulationRunRequest(
            case_id=None,
            execution_mode="reference",
            dimension=1,
            geometry=GeometryInput(Lx=0.2),
            t_max=100.0,
            nx=21,
            nt=21,
            material=MaterialInput(name="Steel", k=50.0, rho=7850.0, cp=460.0),
            initial_temperature=InitialConditionInput(kind="uniform", t0_k=300.0),
            boundary_conditions={
                "left": BoundaryConditionInput(kind="dirichlet", value=350.0),
                "right": BoundaryConditionInput(kind="dirichlet", value=300.0),
            },
            wait_for_completion=True,
        ).model_dump()
        r_step = client.post("/api/simulations/run", json=step_payload)
        assert r_step.status_code == 202
        sim_step = r_step.json()["simulation_id"]
        res_step = client.get(f"/api/simulations/{sim_step}/results").json()
        assert "Post-step window" in res_step["energy_metrics"]["window_note"]
