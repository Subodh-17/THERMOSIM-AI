"""Autograd derivatives, PDE residuals, and dimensionless IC/BC composite losses."""

from __future__ import annotations

import torch

from .config import PINNConfig
from .model import PINNModel
from .sampling import CollocationBatch


def compute_spatial_grad_and_laplacian(
    model: PINNModel,
    z_tilde: torch.Tensor,
    create_graph: bool = True,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
    """Compute (theta, dtheta/d_tilde_t, grad_tilde_x theta, laplacian_tilde_x theta)."""
    theta = model(z_tilde)
    grad_z = torch.autograd.grad(
        theta.sum(),
        z_tilde,
        create_graph=True,
        retain_graph=True,
    )[0]
    dtheta_dt = grad_z[:, -1:]
    grad_x = grad_z[:, : model.dimension]

    lap = torch.zeros_like(dtheta_dt)
    for axis in range(model.dimension):
        d1 = grad_z[:, axis]
        d2 = torch.autograd.grad(
            d1.sum(),
            z_tilde,
            create_graph=create_graph,
            retain_graph=create_graph or (axis < model.dimension - 1),
        )[0][:, axis : axis + 1]
        lap = lap + d2
    return theta, dtheta_dt, grad_x, lap


def _boundary_spatial_grad(
    model: PINNModel, z_face: torch.Tensor, create_graph: bool = True
) -> tuple[torch.Tensor, torch.Tensor]:
    """Compute (theta, grad_tilde_x theta) on boundary points."""
    z_in = z_face.detach().requires_grad_(True)
    theta = model(z_in)
    grad_z = torch.autograd.grad(theta.sum(), z_in, create_graph=create_graph, retain_graph=create_graph)[0]
    return theta, grad_z[:, : model.dimension]


def compute_pinn_losses(
    model: PINNModel,
    batch: CollocationBatch,
    fo_max: float,
    config: PINNConfig,
    create_graph: bool = True,
) -> tuple[torch.Tensor, dict[str, torch.Tensor]]:
    """Compute composite dimensionless PINN loss and per-component metrics."""
    z_int = batch.z_interior.detach().requires_grad_(True)
    _, dtheta_dt, _, lap = compute_spatial_grad_and_laplacian(model, z_int, create_graph=create_graph)
    r_pde = dtheta_dt - fo_max * lap - batch.q_tilde_src
    l_pde = torch.mean(r_pde**2)

    theta_ic = model(batch.z_ic)
    l_ic = torch.mean((theta_ic - batch.theta_0) ** 2)

    zero = torch.zeros((), device=z_int.device, dtype=z_int.dtype)

    if batch.z_dir.shape[0] > 0:
        l_dir = torch.mean((model(batch.z_dir) - batch.theta_b) ** 2)
    else:
        l_dir = zero

    if batch.z_neu.shape[0] > 0:
        _, grad_neu = _boundary_spatial_grad(model, batch.z_neu, create_graph=create_graph)
        dtheta_dn = torch.sum(grad_neu * batch.n_neu, dim=-1, keepdim=True)
        l_neu = torch.mean((dtheta_dn - batch.q_tilde_in) ** 2)
    else:
        l_neu = zero

    if batch.z_rob.shape[0] > 0:
        theta_rob, grad_rob = _boundary_spatial_grad(model, batch.z_rob, create_graph=create_graph)
        dtheta_dn_rob = torch.sum(grad_rob * batch.n_rob, dim=-1, keepdim=True)
        s_bi = torch.clamp(batch.bi_rob, min=1.0)
        res_rob = (dtheta_dn_rob / s_bi) + (batch.bi_rob / s_bi) * (theta_rob - batch.theta_inf)
        l_rob = torch.mean(res_rob**2)
    else:
        l_rob = zero

    l_bc = l_dir + l_neu + l_rob
    total = config.w_pde * l_pde + config.w_ic * l_ic + config.w_bc * l_bc

    components = {
        "total": total,
        "pde": l_pde,
        "ic": l_ic,
        "bc": l_bc,
        "bc_dir": l_dir,
        "bc_neu": l_neu,
        "bc_rob": l_rob,
        "pde_rms": torch.sqrt(l_pde),
    }
    return total, components
