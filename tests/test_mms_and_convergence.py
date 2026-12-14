"""Method of Manufactured Solutions (MMS) and grid/timestep convergence order tests."""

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
)


def _make_1d_mms_problem() -> tuple[ProblemSpec, callable]:
    L = 0.4
    t_max = 500.0
    gamma = 0.4 / t_max
    kappa = np.pi / L
    phi = 0.35
    k = CARBON_STEEL.k
    rho_cp = CARBON_STEEL.rho * CARBON_STEEL.cp
    h = 150.0

    def T_star(x: np.ndarray, t: float) -> np.ndarray:
        return 300.0 + 50.0 * np.exp(-gamma * t) * np.cos(kappa * x + phi)

    def dT_dx(x: np.ndarray, t: float) -> np.ndarray:
        return -50.0 * kappa * np.exp(-gamma * t) * np.sin(kappa * x + phi)

    def source_fn(x: np.ndarray, t: float) -> np.ndarray:
        return (k * (kappa**2) - rho_cp * gamma) * 50.0 * np.exp(-gamma * t) * np.cos(kappa * x + phi)

    prob = ProblemSpec(
        case_id="MMS-1D",
        description="1D smooth MMS with non-zero time-varying Neumann, Robin, and volumetric source",
        dimension=1,
        Lx=L,
        t_max=t_max,
        material=CARBON_STEEL,
        ic_fn=lambda x: T_star(x, 0.0),
        bcs={
            "left": BoundaryCondition(
                kind="neumann",
                fn=lambda coords, t: -k * dT_dx(coords[:, 0], t),
            ),
            "right": BoundaryCondition(
                kind="robin",
                h=h,
                fn=lambda coords, t: T_star(coords[:, 0], t) + (k / h) * dT_dx(coords[:, 0], t),
            ),
        },
        source_fn=source_fn,
    )
    return prob, T_star


def _make_2d_mms_problem() -> tuple[ProblemSpec, callable]:
    Lx, Ly = 0.4, 0.3
    t_max = 500.0
    gamma = 0.4 / t_max
    kx = np.pi / Lx
    ky = np.pi / Ly
    phi_x, phi_y = 0.35, 0.25
    k = CARBON_STEEL.k
    rho_cp = CARBON_STEEL.rho * CARBON_STEEL.cp
    h = 150.0

    def T_star(x: np.ndarray, y: np.ndarray, t: float) -> np.ndarray:
        return 300.0 + 50.0 * np.exp(-gamma * t) * np.cos(kx * x + phi_x) * np.cos(ky * y + phi_y)

    def dT_dx(x: np.ndarray, y: np.ndarray, t: float) -> np.ndarray:
        return -50.0 * kx * np.exp(-gamma * t) * np.sin(kx * x + phi_x) * np.cos(ky * y + phi_y)

    def dT_dy(x: np.ndarray, y: np.ndarray, t: float) -> np.ndarray:
        return -50.0 * ky * np.exp(-gamma * t) * np.cos(kx * x + phi_x) * np.sin(ky * y + phi_y)

    def source_fn(x: np.ndarray, y: np.ndarray, t: float) -> np.ndarray:
        return (k * (kx**2 + ky**2) - rho_cp * gamma) * (T_star(x, y, t) - 300.0)

    prob = ProblemSpec(
        case_id="MMS-2D",
        description="2D smooth MMS with time-varying Dirichlet, Robin, dual-ghost Neumann corners, and q'''",
        dimension=2,
        Lx=Lx,
        Ly=Ly,
        t_max=t_max,
        material=CARBON_STEEL,
        ic_fn=lambda x, y: T_star(x, y, 0.0),
        bcs={
            "left": BoundaryCondition(
                kind="dirichlet",
                fn=lambda coords, t: T_star(coords[:, 0], coords[:, 1], t),
            ),
            "right": BoundaryCondition(
                kind="robin",
                h=h,
                fn=lambda coords, t: T_star(coords[:, 0], coords[:, 1], t)
                + (k / h) * dT_dx(coords[:, 0], coords[:, 1], t),
            ),
            "bottom": BoundaryCondition(
                kind="neumann",
                fn=lambda coords, t: -k * dT_dy(coords[:, 0], coords[:, 1], t),
            ),
            "top": BoundaryCondition(
                kind="neumann",
                fn=lambda coords, t: k * dT_dy(coords[:, 0], coords[:, 1], t),
            ),
        },
        source_fn=source_fn,
    )
    return prob, T_star


@pytest.mark.mms
def test_1d_mms_mixed_bc_and_source() -> None:
    """1D Crank-Nicolson must solve mixed Neumann + Robin + q''' MMS accurately."""
    prob, T_star = _make_1d_mms_problem()
    sol = solve_1d_crank_nicolson(prob, nx=201, nt=201)
    T_exact = np.stack([T_star(sol.x, float(tv)) for tv in sol.t], axis=0)
    metrics = compute_error_metrics(sol.T, T_exact, t_base=300.0)
    assert metrics.relative_l2_delta_t < 1e-4


@pytest.mark.mms
def test_2d_mms_mixed_bc_corners_and_source() -> None:
    """2D Sparse Crank-Nicolson must solve Dirichlet + Robin + Neumann corners + q''' MMS accurately."""
    prob, T_star = _make_2d_mms_problem()
    sol = solve_2d_crank_nicolson(prob, nx=101, ny=101, nt=101)
    assert sol.y is not None
    X, Y = np.meshgrid(sol.x, sol.y, indexing="ij")
    T_exact = np.stack([T_star(X, Y, float(tv)) for tv in sol.t], axis=0)
    metrics = compute_error_metrics(sol.T, T_exact, t_base=300.0)
    assert metrics.relative_l2_delta_t < 5e-4


@pytest.mark.mms
def test_2d_mms_robin_robin_corners_and_temporal_order() -> None:
    """Verify 2D Robin-Robin corners and O(dt^2) temporal convergence on time-varying MMS-2D."""
    Lx, Ly = 0.4, 0.3
    t_max = 500.0
    gamma = 0.4 / t_max
    kx, ky = np.pi / Lx, np.pi / Ly
    phi_x, phi_y = 0.35, 0.25
    k = CARBON_STEEL.k
    rho_cp = CARBON_STEEL.rho * CARBON_STEEL.cp
    h = 150.0

    def T_star(x: np.ndarray, y: np.ndarray, t: float) -> np.ndarray:
        return 300.0 + 50.0 * np.exp(-gamma * t) * np.cos(kx * x + phi_x) * np.cos(ky * y + phi_y)

    def dT_dx(x: np.ndarray, y: np.ndarray, t: float) -> np.ndarray:
        return -50.0 * kx * np.exp(-gamma * t) * np.sin(kx * x + phi_x) * np.cos(ky * y + phi_y)

    def dT_dy(x: np.ndarray, y: np.ndarray, t: float) -> np.ndarray:
        return -50.0 * ky * np.exp(-gamma * t) * np.cos(kx * x + phi_x) * np.sin(ky * y + phi_y)

    prob_rr = ProblemSpec(
        case_id="MMS-2D-RR",
        description="2D smooth MMS with Robin-Robin and Dirichlet-Robin corners + q'''",
        dimension=2,
        Lx=Lx,
        Ly=Ly,
        t_max=t_max,
        material=CARBON_STEEL,
        ic_fn=lambda x, y: T_star(x, y, 0.0),
        bcs={
            "left": BoundaryCondition(
                kind="dirichlet",
                fn=lambda coords, t: T_star(coords[:, 0], coords[:, 1], t),
            ),
            "right": BoundaryCondition(
                kind="robin",
                h=h,
                fn=lambda coords, t: T_star(coords[:, 0], coords[:, 1], t)
                + (k / h) * dT_dx(coords[:, 0], coords[:, 1], t),
            ),
            "bottom": BoundaryCondition(
                kind="robin",
                h=h,
                fn=lambda coords, t: T_star(coords[:, 0], coords[:, 1], t)
                - (k / h) * dT_dy(coords[:, 0], coords[:, 1], t),
            ),
            "top": BoundaryCondition(
                kind="robin",
                h=h,
                fn=lambda coords, t: T_star(coords[:, 0], coords[:, 1], t)
                + (k / h) * dT_dy(coords[:, 0], coords[:, 1], t),
            ),
        },
        source_fn=lambda x, y, t: (k * (kx**2 + ky**2) - rho_cp * gamma) * (T_star(x, y, t) - 300.0),
    )

    sol_rr = solve_2d_crank_nicolson(prob_rr, nx=81, ny=81, nt=81)
    assert sol_rr.y is not None
    X, Y = np.meshgrid(sol_rr.x, sol_rr.y, indexing="ij")
    T_ex = np.stack([T_star(X, Y, float(tv)) for tv in sol_rr.t], axis=0)
    assert compute_error_metrics(sol_rr.T, T_ex, t_base=300.0).relative_l2_delta_t < 5e-4

    # 2D temporal O(dt^2) order on time-varying mixed-BC + source MMS-2D (faster decay so dt error dominates dx error)
    gamma_t = 2.0 / t_max

    def T_star_fast(x: np.ndarray, y: np.ndarray, t: float) -> np.ndarray:
        return 300.0 + 50.0 * np.exp(-gamma_t * t) * np.cos(kx * x + phi_x) * np.cos(ky * y + phi_y)

    def dT_dx_fast(x: np.ndarray, y: np.ndarray, t: float) -> np.ndarray:
        return -50.0 * kx * np.exp(-gamma_t * t) * np.sin(kx * x + phi_x) * np.cos(ky * y + phi_y)

    def dT_dy_fast(x: np.ndarray, y: np.ndarray, t: float) -> np.ndarray:
        return -50.0 * ky * np.exp(-gamma_t * t) * np.cos(kx * x + phi_x) * np.sin(ky * y + phi_y)

    prob_2m_fast = ProblemSpec(
        case_id="MMS-2D-Temporal",
        description="2D time-varying mixed-BC + source MMS for temporal order verification",
        dimension=2,
        Lx=Lx,
        Ly=Ly,
        t_max=t_max,
        material=CARBON_STEEL,
        ic_fn=lambda x, y: T_star_fast(x, y, 0.0),
        bcs={
            "left": BoundaryCondition(
                kind="dirichlet",
                fn=lambda coords, t: T_star_fast(coords[:, 0], coords[:, 1], t),
            ),
            "right": BoundaryCondition(
                kind="robin",
                h=h,
                fn=lambda coords, t: T_star_fast(coords[:, 0], coords[:, 1], t)
                + (k / h) * dT_dx_fast(coords[:, 0], coords[:, 1], t),
            ),
            "bottom": BoundaryCondition(
                kind="neumann",
                fn=lambda coords, t: -k * dT_dy_fast(coords[:, 0], coords[:, 1], t),
            ),
            "top": BoundaryCondition(
                kind="neumann",
                fn=lambda coords, t: k * dT_dy_fast(coords[:, 0], coords[:, 1], t),
            ),
        },
        source_fn=lambda x, y, t: (k * (kx**2 + ky**2) - rho_cp * gamma_t) * (T_star_fast(x, y, t) - 300.0),
    )
    errs_t = []
    for nt in (11, 21, 41):
        s = solve_2d_crank_nicolson(prob_2m_fast, nx=201, ny=201, nt=nt)
        X2, Y2 = np.meshgrid(s.x, s.y, indexing="ij")
        ex2 = np.stack([T_star_fast(X2, Y2, float(tv)) for tv in s.t], axis=0)
        errs_t.append(compute_error_metrics(s.T, ex2, t_base=300.0).relative_l2_delta_t)
    pt_1 = float(np.log2(errs_t[0] / errs_t[1]))
    pt_2 = float(np.log2(errs_t[1] / errs_t[2]))
    assert 1.90 <= pt_1 <= 2.10 and 1.90 <= pt_2 <= 2.10, f"Unexpected 2D MMS temporal orders: {pt_1}, {pt_2}"


@pytest.mark.convergence
def test_1d_spatial_and_temporal_order_2() -> None:
    """Verify O(dx^2) spatial and O(dt^2) temporal convergence orders p in [1.90, 2.10] on 1D MMS."""
    prob, T_star = _make_1d_mms_problem()
    errs_x = []
    for nx in (51, 101, 201):
        sol = solve_1d_crank_nicolson(prob, nx=nx, nt=401)
        T_exact = np.stack([T_star(sol.x, float(tv)) for tv in sol.t], axis=0)
        errs_x.append(compute_error_metrics(sol.T, T_exact, t_base=300.0).relative_l2_delta_t)
    px_1 = float(np.log2(errs_x[0] / errs_x[1]))
    px_2 = float(np.log2(errs_x[1] / errs_x[2]))
    assert 1.90 <= px_1 <= 2.10 and 1.90 <= px_2 <= 2.10, f"Unexpected 1D spatial orders: {px_1}, {px_2}"

    # Temporal convergence on smooth 1D MMS (where spatial error at nx=2001 is negligible vs dt)
    errs_t = []
    for nt in (11, 21, 41):
        sol = solve_1d_crank_nicolson(prob, nx=2001, nt=nt)
        T_exact = np.stack([T_star(sol.x, float(tv)) for tv in sol.t], axis=0)
        errs_t.append(compute_error_metrics(sol.T, T_exact, t_base=300.0).relative_l2_delta_t)
    pt_1 = float(np.log2(errs_t[0] / errs_t[1]))
    pt_2 = float(np.log2(errs_t[1] / errs_t[2]))
    assert 1.90 <= pt_1 <= 2.10 and 1.90 <= pt_2 <= 2.10, f"Unexpected 1D temporal orders: {pt_1}, {pt_2}"


@pytest.mark.convergence
def test_2d_spatial_and_temporal_order_2() -> None:
    """Verify O(dx^2) spatial and O(dt^2) temporal convergence orders p in [1.90, 2.10] in 2D."""
    prob_mms, T_star = _make_2d_mms_problem()
    errs_x = []
    for nxy in (26, 51, 101):
        sol = solve_2d_crank_nicolson(prob_mms, nx=nxy, ny=nxy, nt=201)
        assert sol.y is not None
        X, Y = np.meshgrid(sol.x, sol.y, indexing="ij")
        T_exact = np.stack([T_star(X, Y, float(tv)) for tv in sol.t], axis=0)
        errs_x.append(compute_error_metrics(sol.T, T_exact, t_base=300.0).relative_l2_delta_t)
    px_1 = float(np.log2(errs_x[0] / errs_x[1]))
    px_2 = float(np.log2(errs_x[1] / errs_x[2]))
    assert 1.90 <= px_1 <= 2.10 and 1.90 <= px_2 <= 2.10, f"Unexpected 2D spatial orders: {px_1}, {px_2}"

    prob_2a = get_canonical_case("Case-2A")
    errs_t = []
    for nt in (11, 21, 41):
        sol = solve_2d_crank_nicolson(prob_2a, nx=201, ny=201, nt=nt)
        T_exact = evaluate_analytical(prob_2a, sol.x, sol.t, y=sol.y)
        errs_t.append(compute_error_metrics(sol.T, T_exact, t_base=300.0).relative_l2_delta_t)
    pt_1 = float(np.log2(errs_t[0] / errs_t[1]))
    pt_2 = float(np.log2(errs_t[1] / errs_t[2]))
    assert 1.90 <= pt_1 <= 2.10 and 1.90 <= pt_2 <= 2.10, f"Unexpected 2D temporal orders: {pt_1}, {pt_2}"
