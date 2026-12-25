"""Analytical parity, Robin sensitivity, Rannacher step-BC, and 2D mixed-BC tests."""

from __future__ import annotations

import numpy as np
import pytest

from thermosim.physics import compute_error_metrics, get_canonical_case
from thermosim.physics.cases import CARBON_STEEL
from thermosim.physics.problem import BoundaryCondition, ProblemSpec
from thermosim.reference import (
    evaluate_analytical,
    solve_1d_crank_nicolson,
    solve_2d_crank_nicolson,
    solve_reference,
)


@pytest.mark.parametrize("case_id", ["Case-0", "Case-1A", "Case-1B", "Case-2A"])
def test_analytical_vs_crank_nicolson_parity(case_id: str) -> None:
    """Smooth 1D and 2D Crank-Nicolson solutions must match closed-form analytical < 0.1%."""
    prob = get_canonical_case(case_id)
    sol = solve_reference(prob)
    T_exact = evaluate_analytical(prob, sol.x, sol.t, y=sol.y)
    scaling = prob.compute_scaling()
    metrics = compute_error_metrics(sol.T, T_exact, t_base=scaling.T_base)
    assert metrics.relative_l2_delta_t < 1e-3, (
        f"{case_id}: expected < 0.1% relative L2 delta-T error, got {metrics.relative_l2_delta_t:.6e}"
    )


def test_case_1c_step_dirichlet_rannacher_vs_analytical() -> None:
    """Verify Rannacher Crank-Nicolson handles step-Dirichlet Case-1C cleanly for t >= 0.5s."""
    prob = get_canonical_case("Case-1C")
    sol = solve_1d_crank_nicolson(prob, nx=201, nt=1201)  # dt = 0.5s
    mask = sol.t >= 0.5
    T_exact_post = evaluate_analytical(prob, sol.x, sol.t[mask])
    scaling = prob.compute_scaling()
    metrics = compute_error_metrics(sol.T[mask], T_exact_post, t_base=scaling.T_base)
    assert metrics.relative_l2_delta_t < 2e-3
    # Ensure no non-physical undershoot/overshoot oscillations outside [300, 400] K
    assert float(np.min(sol.T)) >= 300.0 - 1e-9
    assert float(np.max(sol.T)) <= 400.0 + 1e-9


def test_case_1a_exact_t0_and_robin_sensitivity() -> None:
    """Confirm Case-1A exact t=0 IC recovery and strong Robin BC sensitivity (MR-13)."""
    prob_robin = get_canonical_case("Case-1A")
    x0 = np.linspace(0.0, prob_robin.Lx, 201)
    T_t0 = evaluate_analytical(prob_robin, x0, np.array([0.0]))
    assert np.allclose(T_t0[0], 400.0, atol=1e-12)

    prob_adiabatic = ProblemSpec(
        case_id="Case-1A-Adiabatic",
        description="Adiabatic control for Case-1A sensitivity check",
        dimension=1,
        Lx=prob_robin.Lx,
        t_max=prob_robin.t_max,
        material=CARBON_STEEL,
        ic_fn=prob_robin.ic_fn,
        bcs={
            "left": BoundaryCondition(kind="neumann", value=0.0),
            "right": BoundaryCondition(kind="neumann", value=0.0),
        },
    )
    sol_r = solve_1d_crank_nicolson(prob_robin, nx=201, nt=201)
    sol_a = solve_1d_crank_nicolson(prob_adiabatic, nx=201, nt=201)
    scaling = prob_robin.compute_scaling()
    metrics = compute_error_metrics(sol_a.T, sol_r.T, t_base=scaling.T_base)
    # Dropping Robin must produce massive error (>> 2% acceptance threshold)
    assert metrics.relative_l2_delta_t > 0.25


def test_case_2b_mixed_bc_self_convergence_and_bounds() -> None:
    """Verify 2D Gaussian hotspot + mixed Dirichlet/Neumann/Robin Case-2B self-consistency."""
    prob = get_canonical_case("Case-2B")
    coarse = solve_2d_crank_nicolson(prob, nx=101, ny=101, nt=201)
    fine = solve_2d_crank_nicolson(prob, nx=201, ny=201, nt=401)
    fine_sub = fine.T[::2, ::2, ::2]
    scaling = prob.compute_scaling()
    metrics = compute_error_metrics(coarse.T, fine_sub, t_base=scaling.T_base)
    assert metrics.relative_l2_delta_t < 1.5e-3
    assert float(np.min(coarse.T)) >= 300.0 - 1e-6
    assert float(np.max(coarse.T)) <= 400.0 + 1e-6


@pytest.mark.parametrize("face", ["left", "right"])
def test_positive_neumann_value_heats_the_body(face: str) -> None:
    """A positive Neumann value q'' is heat entering: +k dT/dn = q'' with n pointing out of the body."""
    q, t_max = 10_000.0, 200.0
    prob = ProblemSpec(
        case_id=f"neumann-sign-{face}",
        description="One heated face, one insulated face",
        dimension=1,
        Lx=0.1,
        t_max=t_max,
        material=CARBON_STEEL,
        ic_fn=lambda x: np.full_like(np.asarray(x, dtype=float), 300.0),
        bcs={f: BoundaryCondition(kind="neumann", value=q if f == face else 0.0) for f in ("left", "right")},
    )
    sol = solve_1d_crank_nicolson(prob, nx=401, nt=401)
    final = sol.T[-1]
    stored = CARBON_STEEL.rho * CARBON_STEEL.cp * np.trapezoid(final - 300.0, sol.x)
    assert stored == pytest.approx(q * t_max, rel=1e-6)
    inward = final if face == "right" else final[::-1]
    dT_dn = (3 * inward[-1] - 4 * inward[-2] + inward[-3]) / (2 * (sol.x[1] - sol.x[0]))
    assert CARBON_STEEL.k * dT_dn == pytest.approx(q, rel=0.02)
