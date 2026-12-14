"""First-Law integral energy conservation and non-vacuous Simpson quadrature tests."""

from __future__ import annotations

import numpy as np
import pytest

from thermosim.physics import audit_energy_conservation, get_canonical_case
from thermosim.reference import (
    evaluate_analytical,
    solve_1d_crank_nicolson,
    solve_2d_crank_nicolson,
)


@pytest.mark.conservation
def test_non_vacuous_quadrature_sanity_case_1a_and_2a() -> None:
    """Verify Simpson 1/3 quadrature audit on exact non-zero-flux solutions."""
    # 2D Case-2A (smooth C^inf Dirichlet flux, non-zero energy loss)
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
    assert abs(float(res2.delta_U[-1])) > 0.1 * res2.E_scale  # non-vacuous (~36.7% energy change)
    assert res2.max_imbalance < 1e-4

    # 1D Case-1A (Robin cooling; early sqrt(t) boundary-layer transient converges with fine dt)
    p1a = get_canonical_case("Case-1A")
    x1 = np.linspace(0.0, p1a.Lx, 201)
    t1 = np.linspace(0.0, p1a.t_max, 1001)
    T1 = evaluate_analytical(p1a, x1, t1)
    rb = p1a.bcs["right"]
    dT_dn_1a = {
        "left": np.zeros_like(t1),
        "right": -(rb.h / p1a.material.k) * (T1[:, -1] - float(rb.t_inf)),
    }
    res1 = audit_energy_conservation(p1a, x1, t1, T1, dT_dn_bdry=dT_dn_1a)
    assert abs(float(res1.delta_U[-1])) > 0.1 * res1.E_scale
    assert res1.imbalance_ratio[-1] < 1e-4
    assert res1.max_imbalance < 1e-3


@pytest.mark.conservation
def test_fdm_energy_conservation_across_cases() -> None:
    """Verify 1D and 2D Crank-Nicolson solutions satisfy First-Law integral energy balance."""
    # Case-1B: strictly adiabatic, Delta U must stay invariant
    p1b = get_canonical_case("Case-1B")
    s1b = solve_1d_crank_nicolson(p1b, nx=201, nt=101)
    res1b = audit_energy_conservation(p1b, s1b.x, s1b.t, s1b.T)
    assert res1b.max_imbalance < 1e-4
    assert np.max(np.abs(res1b.delta_U)) / res1b.E_scale < 1e-4

    # Case-1A: Robin cooling (pass prescribed BC fluxes at boundary since IC T_0=400 is flat at t=0)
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

    # Case-2B: 2D Gaussian hotspot + Mixed BCs (audit post-step window t >= 20s per Step-BC exclusion note MR-14)
    p2b = get_canonical_case("Case-2B")
    s2b = solve_2d_crank_nicolson(p2b, nx=101, ny=101, nt=201)
    res2b = audit_energy_conservation(p2b, s2b.x, s2b.t[4:], s2b.T[4:], y=s2b.y)
    assert res2b.max_imbalance < 1.5e-2  # <= 1.5% Case-2B target
