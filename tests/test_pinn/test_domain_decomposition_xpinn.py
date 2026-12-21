"""Tests for 1D spatial domain-decomposed XPINN/cPINN (REQ-3.3-GH-01)."""

from __future__ import annotations

import numpy as np
import pytest

from thermosim.physics import make_case_0
from thermosim.pinn.domain_decomp import DomainDecompConfig, DomainDecomposedHeatPINN, train_domain_decomposed_pinn


def test_xpinn_cpinn_rejects_single_subdomain() -> None:
    with pytest.raises(ValueError, match="n_subdomains >= 2"):
        DomainDecompConfig(n_subdomains=1)


def test_xpinn_cpinn_rejects_volumetric_source() -> None:
    sourced = make_case_0().model_copy(update={"source_fn": lambda x, t: 1.0})
    with pytest.raises(ValueError, match="volumetric heat sources"):
        DomainDecomposedHeatPINN(sourced, DomainDecompConfig(n_subdomains=2, hidden_layers=(8,)))


def test_xpinn_cpinn_predict_grid_rejects_out_of_bounds() -> None:
    case0 = make_case_0()
    model = DomainDecomposedHeatPINN(case0, DomainDecompConfig(n_subdomains=2, hidden_layers=(8,)))
    x_bad = np.array([-0.01, 0.5, 1.0])
    t_ok = np.array([0.0, 0.5])
    with pytest.raises(ValueError, match="x_grid"):
        model.predict_grid(x_bad, t_ok)
    x_ok = np.array([0.0, 0.5, 1.0])
    t_bad = np.array([0.0, float(case0.t_max) + 0.1])
    with pytest.raises(ValueError, match="t_grid"):
        model.predict_grid(x_ok, t_bad)
    assert model.k_ref == pytest.approx(float(case0.material.k))


def test_xpinn_cpinn_converges_and_satisfies_interface_and_energy_gates() -> None:
    case0 = make_case_0()
    cfg = DomainDecompConfig(
        n_subdomains=2,
        hidden_layers=(24, 24),
        n_interior_per_sub=256,
        n_ic_per_sub=64,
        n_bc_per_end=64,
        n_interface_t=64,
        adam_steps=600,
        lbfgs_max_iter=100,
        seed=42,
        device="auto",
    )
    model, metrics = train_domain_decomposed_pinn(case0, cfg, nx_eval=101, nt_eval=51)
    assert isinstance(model, DomainDecomposedHeatPINN)
    assert metrics.n_subdomains == 2
    assert np.isfinite(metrics.final_loss)
    # Scientific gates (strictly tighter than loose sanity checks)
    assert metrics.rel_l2_delta_t <= 0.02, f"rel_l2={metrics.rel_l2_delta_t}"
    assert metrics.pde_residual_mse <= 1e-2, f"pde_mse={metrics.pde_residual_mse}"
    assert metrics.interface_temp_jump_rmse <= 5e-3, f"u_jump={metrics.interface_temp_jump_rmse}"
    assert metrics.interface_flux_jump_rmse <= 5e-2, f"q_jump={metrics.interface_flux_jump_rmse}"
    assert metrics.max_energy_imbalance <= 0.02, f"eps_E={metrics.max_energy_imbalance}"
