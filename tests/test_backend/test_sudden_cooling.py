"""A custom run with a sudden convective or heat-flux start is solved with the start-up treatment, checked against the exact series."""
from pathlib import Path

import numpy as np
import pytest
from scipy.optimize import brentq

from thermosim.backend.core import BackendSettings, CheckpointCache
from thermosim.backend.problem_resolver import ProblemResolver, has_t0_boundary_ic_mismatch
from thermosim.backend.schemas import (
    BoundaryConditionInput,
    GeometryInput,
    InitialConditionInput,
    MaterialInput,
    SimulationRunRequest,
    TrainingOptionsInput,
)
from thermosim.physics.problem import BoundaryCondition
from thermosim.reference.crank_nicolson import solve_1d_crank_nicolson

K, RHO, CP, LX = 50.0, 7850.0, 470.0, 0.4


def _exact(x: np.ndarray, t: np.ndarray, h: float) -> np.ndarray:
    bi = h * LX / K
    z = np.array([brentq(lambda v: v * np.sin(v) - bi * np.cos(v), i * np.pi + 1e-12, (i + 0.5) * np.pi - 1e-12) for i in range(300)])
    c = 4 * np.sin(z) / (2 * z + np.sin(2 * z))
    decay = np.exp(-(z**2) * K / (RHO * CP) * t[:, None] / LX**2)
    return 300.0 + 300.0 * np.einsum("n,tn,nx->tx", c, decay, np.cos(np.outer(z, x / LX)))


# Largest error on the website's default grid. Without the start-up treatment: 13 K and 110 K. With it but no finer first steps: 3.4 K and 16 K.
@pytest.mark.parametrize("h, first_steps_k, later_k", [(500.0, 0.3, 0.05), (5000.0, 0.6, 0.15)])
def test_sudden_convective_cooling_uses_the_start_up_treatment(tmp_path: Path, h: float, first_steps_k: float, later_k: float) -> None:
    settings = BackendSettings(runs_dir=tmp_path / "runs")
    req = SimulationRunRequest(
        execution_mode="reference",
        dimension=1,
        geometry=GeometryInput(Lx=LX),
        t_max=1000.0,
        material=MaterialInput(name="steel", k=K, rho=RHO, cp=CP),
        initial_temperature=InitialConditionInput(kind="uniform", t0_k=600.0),
        boundary_conditions={
            "left": BoundaryConditionInput(kind="neumann", value=0.0),
            "right": BoundaryConditionInput(kind="robin", h=h, t_inf=300.0),
        },
    )
    prob, _ = ProblemResolver(settings, CheckpointCache(tmp_path)).build_problem_spec(req)
    sol = solve_1d_crank_nicolson(prob, nx=101, nt=req.nt)
    err = np.abs(sol.T[1:] - _exact(sol.x, sol.t[1:], h))
    assert err.max() < first_steps_k
    assert err[5:].max() < later_k
    assert sol.T.min() >= 300.0 and sol.T.max() <= 600.0 + 1e-6
    # so the lifted network can be chosen for such a run as well
    train = req.model_copy(update={"execution_mode": "pinn_train", "training_options": TrainingOptionsInput(model_type="step_lifted"), "device": "cpu"})
    assert ProblemResolver(settings, CheckpointCache(tmp_path)).resolve(train).problem.is_step_discontinuous


# Largest error on the default grid. Without the start-up treatment: 17.5 K. With it but no finer first steps: 4.8 K.
@pytest.mark.parametrize("flux", [2e5, -2e5])
def test_sudden_heat_flux_uses_the_start_up_treatment(tmp_path: Path, flux: float) -> None:
    req = SimulationRunRequest(
        execution_mode="reference",
        dimension=1,
        geometry=GeometryInput(Lx=LX),
        t_max=1000.0,
        material=MaterialInput(name="steel", k=K, rho=RHO, cp=CP),
        initial_temperature=InitialConditionInput(kind="uniform", t0_k=1000.0),
        boundary_conditions={
            "left": BoundaryConditionInput(kind="neumann", value=0.0),
            "right": BoundaryConditionInput(kind="neumann", value=flux),
        },
    )
    prob, _ = ProblemResolver(BackendSettings(runs_dir=tmp_path / "runs"), CheckpointCache(tmp_path)).build_problem_spec(req)
    sol = solve_1d_crank_nicolson(prob, nx=101, nt=req.nt)
    # slab insulated on the left, constant flux on the right (Carslaw and Jaeger, series solution)
    n, s, fo = np.arange(1, 400), sol.x / LX, K / (RHO * CP) * sol.t[1:, None] / LX**2
    series = np.einsum("n,tn,nx->tx", 2 * (-1.0) ** n / (n * np.pi) ** 2, np.exp(-((n * np.pi) ** 2) * fo), np.cos(np.outer(n * np.pi, s)))
    err = np.abs(sol.T[1:] - (1000.0 + flux * LX / K * (fo + s**2 / 2 - 1 / 6 - series)))
    assert err.max() < 0.5
    assert err[5:].max() < 0.1


def test_insulated_faces_are_not_a_sudden_start(tmp_path: Path) -> None:
    faces = {f: BoundaryCondition(kind="neumann", value=0.0) for f in ("left", "right")}
    assert not has_t0_boundary_ic_mismatch(1, LX, None, lambda x: np.full_like(x, 600.0), faces)
