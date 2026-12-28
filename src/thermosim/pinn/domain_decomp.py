"""1D Spatial Domain-Decomposed XPINN/cPINN module (REQ-3.3-GH-01).

Implements non-overlapping spatial subdomain partitioning along x with independent
local HeatPINN models, explicit interface temperature continuity (cPINN/XPINN),
heat-flux continuity (cPINN), and PDE-residual continuity (XPINN).

Distinct from sample-parallel Gloo DDP (`thermosim.parallel.training`): each
subdomain owns its own neural network weights and local coordinate map.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import time
from typing import Any, Callable

import numpy as np
import torch
import torch.nn as nn

from thermosim.physics import ProblemSpec, audit_energy_conservation, compute_error_metrics
from thermosim.reference import evaluate_analytical

from .config import enforce_tf32_off, resolve_device, set_seed
from .model import HeatPINN


@dataclass(frozen=True)
class DomainDecompConfig:
    """Configuration for 1D spatial XPINN/cPINN training and evaluation."""

    n_subdomains: int = 2
    hidden_layers: tuple[int, ...] = (32, 32, 32)
    activation: str = "tanh"
    n_interior_per_sub: int = 512
    n_ic_per_sub: int = 64
    n_bc_per_end: int = 128
    n_interface_t: int = 128
    w_pde: float = 1.0
    w_ic: float = 10.0
    w_bc: float = 10.0
    w_iface_u: float = 20.0
    w_iface_flux: float = 5.0
    w_iface_res: float = 1.0
    adam_steps: int = 2500
    lr: float = 2e-3
    lbfgs_max_iter: int = 200
    seed: int = 42
    device: str = "auto"

    def __post_init__(self) -> None:
        if self.n_subdomains < 2:
            raise ValueError("Spatial domain decomposition requires n_subdomains >= 2.")


@dataclass(frozen=True)
class SubdomainMetrics:
    """Measured scientific, interface, conservation, and timing metrics."""

    method: str
    n_subdomains: int
    total_params: int
    device: str
    dtype: str
    grid_shape: tuple[int, int]
    training_time_s: float
    inference_time_s: float
    final_loss: float
    rel_l2_delta_t: float
    mae: float
    rmse: float
    l_inf: float
    pde_residual_mse: float
    interface_temp_jump_rmse: float
    interface_temp_jump_max: float
    interface_flux_jump_rmse: float
    interface_flux_jump_max: float
    max_energy_imbalance: float
    final_energy_imbalance: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _sobol_1d(n: int, seed: int, device: torch.device, dtype: torch.dtype) -> torch.Tensor:
    engine = torch.quasirandom.SobolEngine(dimension=1, scramble=True, seed=seed)
    return engine.draw(n).to(device=device, dtype=dtype)


def _sobol_2d(n: int, seed: int, device: torch.device, dtype: torch.dtype) -> torch.Tensor:
    engine = torch.quasirandom.SobolEngine(dimension=2, scramble=True, seed=seed)
    return engine.draw(n).to(device=device, dtype=dtype)


def _grad_scalar(y: torch.Tensor, x: torch.Tensor) -> torch.Tensor:
    return torch.autograd.grad(y, x, grad_outputs=torch.ones_like(y), create_graph=True, retain_graph=True)[0]


def _local_pde_residual(
    model: nn.Module,
    xi: torch.Tensor,
    t_tilde: torch.Tensor,
    *,
    fo_max: float,
    dx_tilde: float,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """Compute (theta, dtheta/dxi, dimensionless PDE residual) on local (xi, t_tilde)."""
    z = torch.cat([xi, t_tilde], dim=1)
    theta = model(z)
    theta_xi = _grad_scalar(theta, xi)
    theta_xi_xi = _grad_scalar(theta_xi, xi)
    theta_t = _grad_scalar(theta, t_tilde)
    coeff = float(fo_max) / (float(dx_tilde) ** 2)
    res = theta_t - coeff * theta_xi_xi
    return theta, theta_xi, res


class DomainDecomposedHeatPINN(nn.Module):
    """Non-overlapping 1D spatial XPINN/cPINN composed of local HeatPINN submodules."""

    def __init__(self, problem: ProblemSpec, config: DomainDecompConfig) -> None:
        super().__init__()
        if problem.dimension != 1:
            raise ValueError("DomainDecomposedHeatPINN currently supports 1D ProblemSpec only.")
        for side in ("left", "right"):
            if problem.bcs[side].kind != "dirichlet":
                raise ValueError("DomainDecomposedHeatPINN prototype requires Dirichlet BCs on left/right faces.")
        if problem.source_fn is not None:
            raise ValueError("DomainDecomposedHeatPINN prototype does not model volumetric heat sources.")
        self.problem = problem
        self.scaling = problem.compute_scaling()
        self.config = config
        self.edges_m = np.linspace(0.0, float(problem.Lx), config.n_subdomains + 1, dtype=np.float64)
        self.dx_tilde = (self.edges_m[1:] - self.edges_m[:-1]) / float(problem.Lx)
        self.models = nn.ModuleList(
            [
                HeatPINN(dimension=1, hidden_layers=config.hidden_layers, activation=config.activation)
                for _ in range(config.n_subdomains)
            ]
        )
        # Uniform conductivity per subdomain (normalized by k_ref in loss to prevent k^2 scaling)
        self.k_sub = [float(problem.material.k)] * config.n_subdomains
        self.k_ref = max(max(self.k_sub), 1e-12)

    def _to_theta(self, T_si: np.ndarray | torch.Tensor) -> np.ndarray | torch.Tensor:
        return (T_si - float(self.scaling.T_ref)) / float(self.scaling.Delta_T_ref)

    def _to_T(self, theta: np.ndarray | torch.Tensor) -> np.ndarray | torch.Tensor:
        return float(self.scaling.T_ref) + float(self.scaling.Delta_T_ref) * theta

    def predict_grid(self, x_grid: np.ndarray, t_grid: np.ndarray, *, device: torch.device | None = None) -> np.ndarray:
        """Stitch local subdomain predictions into global T(nt, nx) array."""
        self.eval()
        x_arr = np.asarray(x_grid, dtype=np.float64)
        t_arr = np.asarray(t_grid, dtype=np.float64)
        if x_arr.ndim != 1 or t_arr.ndim != 1:
            raise ValueError("x_grid and t_grid must be 1D arrays.")
        if x_arr.size == 0 or t_arr.size == 0:
            raise ValueError("x_grid and t_grid must be non-empty.")
        Lx = float(self.problem.Lx)
        t_max = float(self.problem.t_max)
        if float(np.min(x_arr)) < -1e-12 or float(np.max(x_arr)) > Lx + 1e-12:
            raise ValueError(f"x_grid values must lie within [0, {Lx}].")
        if float(np.min(t_arr)) < -1e-12 or float(np.max(t_arr)) > t_max + 1e-12:
            raise ValueError(f"t_grid values must lie within [0, {t_max}].")
        x_safe = np.clip(x_arr, 0.0, Lx)
        t_safe = np.clip(t_arr, 0.0, t_max)

        dev = device or next(self.parameters()).device
        dtype = next(self.parameters()).dtype
        nt, nx = int(t_safe.shape[0]), int(x_safe.shape[0])
        t_tilde = t_safe / t_max
        theta_out = np.zeros((nt, nx), dtype=np.float64)

        with torch.inference_mode():
            for m in range(self.config.n_subdomains):
                x0, x1 = float(self.edges_m[m]), float(self.edges_m[m + 1])
                if m < self.config.n_subdomains - 1:
                    mask = (x_safe >= x0) & (x_safe < x1)
                else:
                    mask = (x_safe >= x0) & (x_safe <= x1)
                if not np.any(mask):
                    continue
                xm = x_safe[mask]
                xi = (xm - x0) / (x1 - x0)
                tt, xx = np.meshgrid(t_tilde, xi, indexing="ij")
                z = torch.tensor(np.stack([xx.ravel(), tt.ravel()], axis=1), device=dev, dtype=dtype)
                pred = self.models[m](z).detach().cpu().numpy().reshape(nt, xm.shape[0]).astype(np.float64)
                theta_out[:, mask] = pred
        return np.asarray(self._to_T(theta_out), dtype=np.float64)

    def measure_interface_jumps(
        self,
        t_eval: np.ndarray,
        *,
        device: torch.device | None = None,
    ) -> dict[str, float]:
        """Measure interface temperature continuity and conductive heat-flux continuity."""
        self.eval()
        dev = device or next(self.parameters()).device
        dtype = next(self.parameters()).dtype
        t_tilde = torch.tensor(
            (t_eval / float(self.problem.t_max)).reshape(-1, 1),
            device=dev,
            dtype=dtype,
        )
        u_jumps: list[np.ndarray] = []
        q_jumps: list[np.ndarray] = []
        for m in range(self.config.n_subdomains - 1):
            xi_l = torch.ones_like(t_tilde, requires_grad=True)
            xi_r = torch.zeros_like(t_tilde, requires_grad=True)
            u_l = self.models[m](torch.cat([xi_l, t_tilde], dim=1))
            u_r = self.models[m + 1](torch.cat([xi_r, t_tilde], dim=1))
            du_l = _grad_scalar(u_l, xi_l)
            du_r = _grad_scalar(u_r, xi_r)
            q_l = -self.k_sub[m] * float(self.scaling.Delta_T_ref) / (float(self.dx_tilde[m]) * float(self.problem.Lx)) * du_l
            q_r = -self.k_sub[m + 1] * float(self.scaling.Delta_T_ref) / (float(self.dx_tilde[m + 1]) * float(self.problem.Lx)) * du_r
            u_jumps.append((u_l - u_r).detach().cpu().numpy().ravel())
            q_jumps.append((q_l - q_r).detach().cpu().numpy().ravel())
        uj = np.concatenate(u_jumps)
        qj = np.concatenate(q_jumps)
        return {
            "interface_temp_jump_rmse": float(np.sqrt(np.mean(uj**2))),
            "interface_temp_jump_max": float(np.max(np.abs(uj))),
            "interface_flux_jump_rmse": float(np.sqrt(np.mean(qj**2))),
            "interface_flux_jump_max": float(np.max(np.abs(qj))),
        }

    def measure_pde_residual_mse(self, n_pts_per_sub: int = 256, *, seed: int = 10042) -> float:
        """Evaluate held-out interior PDE residual MSE across all subdomains."""
        self.eval()
        dev = next(self.parameters()).device
        dtype = next(self.parameters()).dtype
        res_list: list[np.ndarray] = []
        for m in range(self.config.n_subdomains):
            pts = _sobol_2d(n_pts_per_sub, seed + m * 17, dev, dtype)
            xi = pts[:, 0:1].clone().detach().requires_grad_(True)
            tt = pts[:, 1:2].clone().detach().requires_grad_(True)
            _, _, res = _local_pde_residual(
                self.models[m],
                xi,
                tt,
                fo_max=float(self.scaling.Fo_max),
                dx_tilde=float(self.dx_tilde[m]),
            )
            res_list.append(res.detach().cpu().numpy().ravel())
        all_res = np.concatenate(res_list)
        return float(np.mean(all_res**2))


def train_domain_decomposed_pinn(
    problem: ProblemSpec,
    config: DomainDecompConfig,
    *,
    nx_eval: int = 101,
    nt_eval: int = 101,
    cancel_check: Callable[[], bool] | None = None,
) -> tuple[DomainDecomposedHeatPINN, SubdomainMetrics]:
    """Train a 1D spatial XPINN/cPINN with Adam + float64 L-BFGS polish and validate."""
    enforce_tf32_off()
    set_seed(config.seed)
    device = resolve_device(config.device)
    dtype = torch.float64

    model = DomainDecomposedHeatPINN(problem, config).to(device=device, dtype=dtype)
    scaling = model.scaling
    fo_max = float(scaling.Fo_max)
    M = config.n_subdomains

    # Pre-sample deterministic Sobol collocation points per subdomain
    int_pts = []
    ic_pts = []
    ic_targets = []
    for m in range(M):
        p = _sobol_2d(config.n_interior_per_sub, config.seed + 100 + m * 31, device, dtype)
        int_pts.append((p[:, 0:1], p[:, 1:2]))
        xi_ic = _sobol_1d(config.n_ic_per_sub, config.seed + 200 + m * 31, device, dtype)
        x_phys = float(model.edges_m[m]) + xi_ic.detach().cpu().numpy().ravel() * float(model.edges_m[m + 1] - model.edges_m[m])
        T0 = np.asarray(problem.eval_ic(x_phys), dtype=np.float64).reshape(-1, 1)
        th0 = (T0 - float(scaling.T_ref)) / float(scaling.Delta_T_ref)
        ic_pts.append(xi_ic)
        ic_targets.append(torch.tensor(th0, device=device, dtype=dtype))

    t_bc = _sobol_1d(config.n_bc_per_end, config.seed + 300, device, dtype)
    th_left = float((problem.bcs["left"].value - scaling.T_ref) / scaling.Delta_T_ref)
    th_right = float((problem.bcs["right"].value - scaling.T_ref) / scaling.Delta_T_ref)
    t_iface = _sobol_1d(config.n_interface_t, config.seed + 400, device, dtype)

    def _compute_total_loss() -> torch.Tensor:
        loss_pde = torch.zeros((), device=device, dtype=dtype)
        loss_ic = torch.zeros((), device=device, dtype=dtype)
        for m in range(M):
            xi_i = int_pts[m][0].detach().requires_grad_(True)
            tt_i = int_pts[m][1].detach().requires_grad_(True)
            _, _, res_i = _local_pde_residual(model.models[m], xi_i, tt_i, fo_max=fo_max, dx_tilde=float(model.dx_tilde[m]))
            loss_pde = loss_pde + torch.mean(res_i**2)
            t0 = torch.zeros_like(ic_pts[m])
            th_ic_pred = model.models[m](torch.cat([ic_pts[m], t0], dim=1))
            loss_ic = loss_ic + torch.mean((th_ic_pred - ic_targets[m]) ** 2)
        loss_pde = loss_pde / M
        loss_ic = loss_ic / M

        # Global outer Dirichlet BCs
        u_left = model.models[0](torch.cat([torch.zeros_like(t_bc), t_bc], dim=1))
        u_right = model.models[M - 1](torch.cat([torch.ones_like(t_bc), t_bc], dim=1))
        loss_bc = 0.5 * (torch.mean((u_left - th_left) ** 2) + torch.mean((u_right - th_right) ** 2))

        # Interface temperature (cPINN/XPINN), conductive heat flux (cPINN), and PDE residual (XPINN) continuity
        loss_iu = torch.zeros((), device=device, dtype=dtype)
        loss_iq = torch.zeros((), device=device, dtype=dtype)
        loss_ir = torch.zeros((), device=device, dtype=dtype)
        for m in range(M - 1):
            xi_l = torch.ones_like(t_iface, requires_grad=True)
            xi_r = torch.zeros_like(t_iface, requires_grad=True)
            tt_if = t_iface.detach().requires_grad_(True)
            u_l, du_l, r_l = _local_pde_residual(model.models[m], xi_l, tt_if, fo_max=fo_max, dx_tilde=float(model.dx_tilde[m]))
            u_r, du_r, r_r = _local_pde_residual(model.models[m + 1], xi_r, tt_if, fo_max=fo_max, dx_tilde=float(model.dx_tilde[m + 1]))
            q_l = ((model.k_sub[m] / model.k_ref) / float(model.dx_tilde[m])) * du_l
            q_r = ((model.k_sub[m + 1] / model.k_ref) / float(model.dx_tilde[m + 1])) * du_r
            loss_iu = loss_iu + torch.mean((u_l - u_r) ** 2)
            loss_iq = loss_iq + torch.mean((q_l - q_r) ** 2)
            loss_ir = loss_ir + torch.mean((r_l - r_r) ** 2)
        n_if = max(1, M - 1)
        loss_iu = loss_iu / n_if
        loss_iq = loss_iq / n_if
        loss_ir = loss_ir / n_if

        return (
            config.w_pde * loss_pde
            + config.w_ic * loss_ic
            + config.w_bc * loss_bc
            + config.w_iface_u * loss_iu
            + config.w_iface_flux * loss_iq
            + config.w_iface_res * loss_ir
        )

    if device.type == "cuda":
        torch.cuda.synchronize()
    t0_train = time.perf_counter()

    opt = torch.optim.Adam(model.parameters(), lr=config.lr)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=config.adam_steps, eta_min=1e-4)
    final_loss_val = float("nan")
    for _ in range(config.adam_steps):
        if cancel_check is not None and cancel_check():
            raise InterruptedError("Simulation cancelled by request.")
        opt.zero_grad(set_to_none=True)
        loss = _compute_total_loss()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
        opt.step()
        sched.step()
        final_loss_val = float(loss.detach().cpu().item())

    if config.lbfgs_max_iter > 0:
        if cancel_check is not None and cancel_check():
            raise InterruptedError("Simulation cancelled by request.")
        lbfgs = torch.optim.LBFGS(
            model.parameters(),
            lr=1.0,
            max_iter=config.lbfgs_max_iter,
            history_size=50,
            line_search_fn="strong_wolfe",
        )

        def _closure() -> torch.Tensor:
            if cancel_check is not None and cancel_check():
                raise InterruptedError("Simulation cancelled by request.")
            lbfgs.zero_grad(set_to_none=True)
            loss_v = _compute_total_loss()
            loss_v.backward()
            return loss_v

        lbfgs.step(_closure)
        final_loss_val = float(_compute_total_loss().detach().cpu().item())

    if device.type == "cuda":
        torch.cuda.synchronize()
    train_elapsed_s = time.perf_counter() - t0_train

    # Independent validation vs exact analytical solution
    x_grid = np.linspace(0.0, float(problem.Lx), nx_eval, dtype=np.float64)
    t_grid = np.linspace(0.0, float(problem.t_max), nt_eval, dtype=np.float64)
    T_ref = evaluate_analytical(problem, x_grid, t_grid)

    if device.type == "cuda":
        torch.cuda.synchronize()
    t0_inf = time.perf_counter()
    T_pred = model.predict_grid(x_grid, t_grid, device=device)
    if device.type == "cuda":
        torch.cuda.synchronize()
    inf_elapsed_s = time.perf_counter() - t0_inf

    err = compute_error_metrics(T_pred, T_ref, t_base=float(scaling.T_base))
    jumps = model.measure_interface_jumps(t_grid, device=device)
    pde_mse = model.measure_pde_residual_mse(256, seed=config.seed + 10000)
    energy = audit_energy_conservation(problem, x_grid, t_grid, T_pred)
    n_params = sum(p.numel() for p in model.parameters())

    return model, SubdomainMetrics(
        method="xpinn_cpinn_1d",
        n_subdomains=M,
        total_params=int(n_params),
        device=str(device),
        dtype="float64",
        grid_shape=(nt_eval, nx_eval),
        training_time_s=float(train_elapsed_s),
        inference_time_s=float(inf_elapsed_s),
        final_loss=float(final_loss_val),
        rel_l2_delta_t=float(err.relative_l2_delta_t),
        mae=float(err.mae),
        rmse=float(err.rmse),
        l_inf=float(err.l_inf),
        pde_residual_mse=float(pde_mse),
        interface_temp_jump_rmse=jumps["interface_temp_jump_rmse"],
        interface_temp_jump_max=jumps["interface_temp_jump_max"],
        interface_flux_jump_rmse=jumps["interface_flux_jump_rmse"],
        interface_flux_jump_max=jumps["interface_flux_jump_max"],
        max_energy_imbalance=float(energy.max_imbalance),
        final_energy_imbalance=float(energy.imbalance_ratio[-1]),
    )
