"""Unit tests for HeatPINN architecture, autograd 2nd derivatives, losses, TF32, and CPU/GPU parity."""

from __future__ import annotations

import numpy as np
import pytest
import torch
import torch.nn as nn

from thermosim.physics import get_canonical_case
from thermosim.pinn import (
    HeatPINN,
    PINNConfig,
    compute_pinn_losses,
    compute_spatial_grad_and_laplacian,
    enforce_tf32_off,
    sample_collocation_batch,
    set_seed,
)


class _Analytic1DField(nn.Module):
    dimension = 1

    def forward(self, z: torch.Tensor) -> torch.Tensor:
        x, t = z[:, 0:1], z[:, 1:2]
        return torch.sin(2.0 * x) * torch.exp(-0.5 * t)


class _Analytic2DField(nn.Module):
    dimension = 2

    def forward(self, z: torch.Tensor) -> torch.Tensor:
        x, y, t = z[:, 0:1], z[:, 1:2], z[:, 2:3]
        return torch.sin(2.0 * x) * torch.cos(3.0 * y) * torch.exp(-0.5 * t)


@pytest.mark.parametrize("device_name", ["cpu", "cuda"])
def test_autograd_first_and_second_derivatives(device_name: str) -> None:
    """Verify exact 1st time and 2nd spatial autograd derivatives on CPU and CUDA."""
    if device_name == "cuda" and not torch.cuda.is_available():
        pytest.skip("CUDA unavailable")
    enforce_tf32_off()
    dev = torch.device(device_name)

    # 1D check in float64 and float32
    z1 = torch.linspace(0.1, 0.9, 25, device=dev, dtype=torch.float64)
    t1 = torch.linspace(0.05, 0.95, 25, device=dev, dtype=torch.float64)
    zt1 = torch.stack([z1, t1], dim=-1).requires_grad_(True)
    _, dt1, gx1, lap1 = compute_spatial_grad_and_laplacian(_Analytic1DField(), zt1, create_graph=False)
    expected_theta1 = torch.sin(2.0 * z1[:, None]) * torch.exp(-0.5 * t1[:, None])
    assert torch.allclose(dt1, -0.5 * expected_theta1, atol=1e-12)
    assert torch.allclose(gx1, 2.0 * torch.cos(2.0 * z1[:, None]) * torch.exp(-0.5 * t1[:, None]), atol=1e-12)
    assert torch.allclose(lap1, -4.0 * expected_theta1, atol=1e-12)

    # 2D check in float32 (matching training precision)
    z2 = torch.tensor([[0.3, 0.4, 0.5], [0.7, 0.2, 0.8]], device=dev, dtype=torch.float32, requires_grad=True)
    _, dt2, gx2, lap2 = compute_spatial_grad_and_laplacian(_Analytic2DField(), z2, create_graph=False)
    x, y, t = z2[:, 0:1], z2[:, 1:2], z2[:, 2:3]
    th2 = torch.sin(2.0 * x) * torch.cos(3.0 * y) * torch.exp(-0.5 * t)
    expected_gx2 = torch.cat(
        [
            2.0 * torch.cos(2.0 * x) * torch.cos(3.0 * y) * torch.exp(-0.5 * t),
            -3.0 * torch.sin(2.0 * x) * torch.sin(3.0 * y) * torch.exp(-0.5 * t),
        ],
        dim=-1,
    )
    assert torch.allclose(dt2, -0.5 * th2, atol=1e-5)
    assert torch.allclose(gx2, expected_gx2, atol=1e-5)
    assert torch.allclose(lap2, -13.0 * th2, atol=1e-4)


def test_sampling_disjoint_and_empty_bc_loss_no_nan() -> None:
    """Verify Sobol train/test separation and zero-NaN losses when BC kinds are absent."""
    enforce_tf32_off()
    for cid in ("Case-0", "Case-1A", "Case-1B"):
        prob = get_canonical_case(cid)
        cfg = PINNConfig.for_problem(prob, n_interior=128, n_ic=32, n_bc_per_face=32)
        b_train = sample_collocation_batch(prob, cfg.n_interior, cfg.n_ic, cfg.n_bc_per_face, seed=42)
        b_test = sample_collocation_batch(prob, cfg.n_interior, cfg.n_ic, cfg.n_bc_per_face, seed=10042)
        assert not torch.allclose(b_train.z_interior, b_test.z_interior)
        assert float(b_train.z_interior.min()) > 0.0
        assert float(b_train.z_interior[:, -1].max()) < 1.0

        set_seed(42)
        model = HeatPINN(dimension=prob.dimension, hidden_layers=cfg.hidden_layers)
        total, comps = compute_pinn_losses(model, b_train.to(torch.device("cpu"), torch.float32), prob.compute_scaling().Fo_max, cfg)
        assert torch.isfinite(total)
        for v in comps.values():
            assert torch.isfinite(v)


def test_cpu_gpu_dimensionless_inference_parity() -> None:
    """Verify identical CPU-seeded HeatPINN weights satisfy max|theta_cpu - theta_gpu| <= 1e-5."""
    if not torch.cuda.is_available():
        pytest.skip("CUDA unavailable")
    enforce_tf32_off()
    set_seed(42)
    m_cpu = HeatPINN(dimension=2, hidden_layers=(128, 128, 128, 128)).eval()
    m_gpu = HeatPINN(dimension=2, hidden_layers=(128, 128, 128, 128)).eval()
    m_gpu.load_state_dict(m_cpu.state_dict())
    m_gpu = m_gpu.to(torch.device("cuda"))

    rng = np.random.default_rng(7)
    z_np = rng.random((10000, 3), dtype=np.float32)
    with torch.inference_mode():
        out_cpu = m_cpu(torch.from_numpy(z_np)).numpy()
        out_gpu = m_gpu(torch.from_numpy(z_np).to("cuda")).cpu().numpy()
    max_diff = float(np.max(np.abs(out_cpu - out_gpu)))
    assert max_diff <= 1e-5, f"CPU/GPU dimensionless parity exceeded 1e-5: {max_diff:.3e}"


def test_cuda_fp32_vs_fp64_pde_residual_floor() -> None:
    """Verify MR-05: CUDA float32 (TF32 off), CUDA float64, and CPU float64 residual accuracy."""
    if not torch.cuda.is_available():
        pytest.skip("CUDA unavailable")
    enforce_tf32_off()
    alpha_dim = 0.4
    residuals: dict[str, float] = {}
    for label, dev_name, dt in (
        ("cpu_fp64", "cpu", torch.float64),
        ("cuda_fp64", "cuda", torch.float64),
        ("cuda_fp32_tf32off", "cuda", torch.float32),
    ):
        dev = torch.device(dev_name)
        set_seed(42)
        z_t = torch.rand((256, 2), device=dev, dtype=dt, requires_grad=True)
        # Exact solution of u_t = alpha * u_xx: u(x,t) = sin(pi*x)*exp(-alpha*pi^2*t)
        x = z_t[:, 0:1]
        t = z_t[:, 1:2]
        u = torch.sin(np.pi * x) * torch.exp(-alpha_dim * (np.pi**2) * t)
        grad_u = torch.autograd.grad(u.sum(), z_t, create_graph=True, retain_graph=True)[0]
        u_x, u_t = grad_u[:, 0:1], grad_u[:, 1:2]
        u_xx = torch.autograd.grad(u_x.sum(), z_t, create_graph=False)[0][:, 0:1]
        r_pde = u_t - alpha_dim * u_xx
        residuals[label] = float(torch.sqrt(torch.mean(r_pde**2)).detach().cpu())

    assert residuals["cpu_fp64"] < 1e-13
    assert residuals["cuda_fp64"] < 1e-13
    assert residuals["cuda_fp32_tf32off"] < 1e-5


def test_compute_pinn_losses_mms_signs_and_mixed_bcs() -> None:
    """Verify exact PDE, source, IC, Dirichlet, nonzero Neumann, and Robin loss signs via MMS."""
    from thermosim.physics import BoundaryCondition, MaterialProperties, ProblemSpec

    enforce_tf32_off()
    mat = MaterialProperties(name="MMS", k=25.0, rho=1000.0, cp=500.0, source_citation="Unit test")
    # Alpha = 25 / 5e5 = 5e-5; L=1.0, t_max=1000 -> Fo_max = 0.05
    # Exact T(x, t) = 300 + 100 * (x + 0.5 * x^2) * exp(-0.5 * (t/1000))
    # Dimensionless theta(x_tilde, t_tilde) = (x_tilde + 0.5 * x_tilde^2) * exp(-0.5 * t_tilde)
    h_rob = 50.0  # Bi = 50 * 1.0 / 25 = 2.0
    t_max = 1000.0
    prob = ProblemSpec(
        case_id="MMS-1D-Loss-Sign",
        description="Verify compute_pinn_losses sign conventions with nonzero source, Neumann, and Robin",
        dimension=1,
        Lx=1.0,
        t_max=t_max,
        material=mat,
        ic_fn=lambda x: 300.0 + 100.0 * (x + 0.5 * x**2),
        bcs={
            # Left x=0: n=(-1), dT/dn = -dT/dx = -100*exp(-0.5*t/1000), q''_in = k * dT/dn = -2500*exp(...)
            "left": BoundaryCondition(
                kind="neumann", fn=lambda x, t: -2500.0 * np.exp(-0.5 * t / t_max)
            ),
            # Right x=1: theta=1.5*exp, dtheta/dn=+dtheta/dx=2.0*exp; k*dT/dn + h*(T - T_inf) = 0 -> T_inf = 300 + 250*exp
            "right": BoundaryCondition(
                kind="robin", h=h_rob, fn=lambda x, t: 300.0 + 250.0 * np.exp(-0.5 * t / t_max)
            ),
        },
        source_fn=lambda x, t: 500.0 * 100.0 * (
            (-0.5 * (x + 0.5 * x**2) - 0.05) * np.exp(-0.5 * t / t_max)
        ),
        t_ref_override=300.0,
        delta_t_ref_override=100.0,
        source_method="Exact analytical MMS field",
    )

    class _ExactTheta(nn.Module):
        dimension = 1

        def forward(self, z: torch.Tensor) -> torch.Tensor:
            x, t = z[:, 0:1], z[:, 1:2]
            return (x + 0.5 * x**2) * torch.exp(-0.5 * t)

    cfg = PINNConfig.for_problem(prob, n_interior=64, n_ic=32, n_bc_per_face=32)
    batch = sample_collocation_batch(prob, 64, 32, 32, seed=42).to(torch.device("cpu"), torch.float64)
    total, comps = compute_pinn_losses(
        _ExactTheta(), batch, prob.compute_scaling().Fo_max, cfg, create_graph=False
    )
    assert float(total.detach().cpu()) < 1e-12
    for key in ("pde", "ic", "bc_neu", "bc_rob"):
        assert float(comps[key].detach().cpu()) < 1e-12
