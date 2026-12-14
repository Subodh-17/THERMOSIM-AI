"""First-Law integral energy conservation, Q_gen source, and Simpson quadrature tests."""

from __future__ import annotations

import numpy as np
import pytest

from thermosim.physics import (
    audit_energy_conservation,
    compute_boundary_flux_mismatch,
    get_canonical_case,
)
from thermosim.physics.cases import CARBON_STEEL
from thermosim.physics.problem import BoundaryCondition, ProblemSpec
from thermosim.reference import (
    evaluate_analytical,
    solve_1d_crank_nicolson,
    solve_2d_crank_nicolson,
)
from tests.test_mms_and_convergence import _make_1d_mms_problem, _make_2d_mms_problem


@pytest.mark.conservation
def test_non_vacuous_quadrature_sanity_nt_101() -> None:
    """Verify Simpson 1/3 quadrature passes < 1e-4 on Nt=101 smooth non-zero-flux/source problems."""
    # 2D Case-2A (smooth Dirichlet flux, non-zero energy loss)
    p2a = get_canonical_case("Case-2A")
    x2 = np.linspace(0.0, p2a.Lx, 101)
    y2 = np.linspace(0.0, float(p2a.Ly), 101)
    t2 = np.linspace(0.0, p2a.t_max, 101)
    T2 = evaluate_analytical(p2a, x2, t2, y=y2)
    alpha2 = p2a.material.alpha
    rate = alpha2 * (np.pi**2) * (1.0 / (p2a.Lx**2) + 1.0 / (float(p2a.Ly) ** 2))
    decay = 100.0 * np.exp(-rate * t2)[:, None]
    dT_dn_2a = {
        "left": -(np.pi / p2a.Lx) * decay * np.sin(np.pi * y2[None, :] / float(p2a.Ly)),
        "right": -(np.pi / p2a.Lx) * decay * np.sin(np.pi * y2[None, :] / float(p2a.Ly)),
        "bottom": -(np.pi / float(p2a.Ly)) * decay * np.sin(np.pi * x2[None, :] / p2a.Lx),
        "top": -(np.pi / float(p2a.Ly)) * decay * np.sin(np.pi * x2[None, :] / p2a.Lx),
    }
    res2 = audit_energy_conservation(p2a, x2, t2, T2, y=y2, dT_dn_bdry=dT_dn_2a)
    assert abs(float(res2.delta_U[-1])) > 0.1 * res2.E_scale
    assert res2.max_imbalance < 1e-4

    # 1D smooth MMS-1D (non-zero Neumann + non-zero Robin + non-zero q''') on Nt=101
    p1m, T1_star = _make_1d_mms_problem()
    x1 = np.linspace(0.0, p1m.Lx, 201)
    t1 = np.linspace(0.0, p1m.t_max, 101)
    T1 = np.stack([T1_star(x1, float(tv)) for tv in t1], axis=0)
    gamma = 0.4 / p1m.t_max
    kappa = np.pi / p1m.Lx
    phi = 0.35
    dT_dn_1m = {
        "left": 50.0 * kappa * np.exp(-gamma * t1) * np.sin(phi),
        "right": -50.0 * kappa * np.exp(-gamma * t1) * np.sin(kappa * p1m.Lx + phi),
    }
    res1m = audit_energy_conservation(p1m, x1, t1, T1, dT_dn_bdry=dT_dn_1m)
    assert abs(float(res1m.Q_gen[-1])) > 1e5
    assert abs(float(res1m.delta_U[-1])) > 0.01 * res1m.E_scale
    assert res1m.max_imbalance < 1e-4
    # Also verify boundary flux consistency helper on exact fields
    flux_err = compute_boundary_flux_mismatch(p1m, x1, t1, T1, dT_dn_1m)
    assert max(flux_err.values()) < 1e-10


@pytest.mark.conservation
def test_non_symmetric_adiabatic_and_source_conservation() -> None:
    """Verify non-symmetric adiabatic conservation (not hidden by cos symmetry) and 2D Q_gen."""
    # Asymmetric multi-mode adiabatic case (350 + 30*cos(pi x/L) + 20*cos(2 pi x/L))
    L = 0.5
    p_asym = ProblemSpec(
        case_id="Adiabatic-Asym",
        description="Non-symmetric multi-mode adiabatic rod",
        dimension=1,
        Lx=L,
        t_max=2000.0,
        material=CARBON_STEEL,
        ic_fn=lambda x: 350.0 + 30.0 * np.cos(np.pi * x / L) + 20.0 * np.cos(2.0 * np.pi * x / L),
        bcs={
            "left": BoundaryCondition(kind="neumann", value=0.0),
            "right": BoundaryCondition(kind="neumann", value=0.0),
        },
    )
    s_asym = solve_1d_crank_nicolson(p_asym, nx=201, nt=101)
    res_asym = audit_energy_conservation(p_asym, s_asym.x, s_asym.t, s_asym.T)
    assert res_asym.max_imbalance < 1e-4
    assert np.max(np.abs(res_asym.delta_U)) / res_asym.E_scale < 1e-4

    # 2D MMS with active Q_gen source + Dirichlet + Robin + Neumann
    p2m, _ = _make_2d_mms_problem()
    s2m = solve_2d_crank_nicolson(p2m, nx=101, ny=101, nt=101)
    res2m = audit_energy_conservation(p2m, s2m.x, s2m.t, s2m.T, y=s2m.y)
    assert abs(float(res2m.Q_gen[-1])) > 1e5
    assert res2m.max_imbalance < 1e-3


@pytest.mark.conservation
def test_fdm_energy_conservation_across_canonical_cases() -> None:
    """Verify canonical 1D and 2D Crank-Nicolson solutions satisfy First-Law tolerances."""
    # Case-1B: strictly adiabatic
    p1b = get_canonical_case("Case-1B")
    s1b = solve_1d_crank_nicolson(p1b, nx=201, nt=101)
    res1b = audit_energy_conservation(p1b, s1b.x, s1b.t, s1b.T)
    assert res1b.max_imbalance < 1e-4

    # Case-1A: Robin cooling (with fine exact check + FDM check under Robin BC flux)
    p1a = get_canonical_case("Case-1A")
    s1a = solve_1d_crank_nicolson(p1a, nx=201, nt=201)
    rb = p1a.bcs["right"]
    dT_dn_1a = {
        "left": np.zeros_like(s1a.t),
        "right": -(rb.h / p1a.material.k) * (s1a.T[:, -1] - float(rb.t_inf)),
    }
    res1a = audit_energy_conservation(p1a, s1a.x, s1a.t, s1a.T, dT_dn_bdry=dT_dn_1a)
    assert res1a.max_imbalance < 1e-2  # <= 1.0% Case-1A target

    # Case-2A: 2D Dirichlet cooling
    p2a = get_canonical_case("Case-2A")
    s2a = solve_2d_crank_nicolson(p2a, nx=101, ny=101, nt=101)
    res2a = audit_energy_conservation(p2a, s2a.x, s2a.t, s2a.T, y=s2a.y)
    assert res2a.max_imbalance < 1e-3

    # Case-2B: 2D Gaussian hotspot + Mixed BCs (post-step window t >= 20s per Math Spec Sec. 5.3)
    p2b = get_canonical_case("Case-2B")
    s2b = solve_2d_crank_nicolson(p2b, nx=101, ny=101, nt=201)
    res2b = audit_energy_conservation(p2b, s2b.x, s2b.t[4:], s2b.T[4:], y=s2b.y)
    assert res2b.max_imbalance < 1.5e-2
