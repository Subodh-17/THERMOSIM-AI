"""PINN scientific validation against reference solvers, energy conservation, and plotting."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch

from thermosim.physics.conservation import (
    EnergyBalanceResult,
    audit_energy_conservation,
    compute_boundary_flux_mismatch,
)
from thermosim.physics.metrics import ErrorMetrics, compute_error_metrics
from thermosim.physics.problem import ProblemSpec
from thermosim.reference.analytical import evaluate_analytical
from thermosim.reference.crank_nicolson import solve_reference
from .config import PINNConfig, enforce_tf32_off
from .losses import compute_pinn_losses
from .model import HeatPINN
from .sampling import sample_collocation_batch


@dataclass
class PINNEvaluationResult:
    """Comprehensive PINN accuracy, held-out residual, and energy-conservation report."""

    case_id: str
    error_metrics: ErrorMetrics
    energy_balance: EnergyBalanceResult
    boundary_flux_rmse: dict[str, float]
    heldout_residuals: dict[str, float]
    x: np.ndarray
    y: np.ndarray | None
    t: np.ndarray
    T_pinn: np.ndarray
    T_ref: np.ndarray
    reference_source: str
    energy_window_note: str
    full_interval_max_energy_imbalance: float | None = None


def _predict_grid_chunked(
    model: HeatPINN,
    z_grid: np.ndarray,
    device: torch.device,
    dtype: torch.dtype,
    batch_size: int = 131072,
) -> np.ndarray:
    """Evaluate dimensionless theta on arbitrary grid points using chunked inference_mode."""
    model.eval()
    n = z_grid.shape[0]
    preds = np.empty(n, dtype=np.float64)
    with torch.inference_mode():
        for start in range(0, n, batch_size):
            end = min(start + batch_size, n)
            zt = torch.from_numpy(z_grid[start:end]).to(device=device, dtype=dtype)
            preds[start:end] = model(zt).squeeze(-1).detach().cpu().numpy().astype(np.float64)
    return preds


def _eval_boundary_normal_derivs(
    model: HeatPINN,
    problem: ProblemSpec,
    x: np.ndarray,
    t: np.ndarray,
    y: np.ndarray | None,
    device: torch.device,
    dtype: torch.dtype,
) -> dict[str, np.ndarray]:
    """Compute physical outward normal derivatives dT/dn [K/m] on validation grid boundaries."""
    sc = problem.compute_scaling()
    scale_grad = sc.Delta_T_ref / sc.L_ref
    nt = t.shape[0]
    t_tilde = t / problem.t_max
    lx_tilde = problem.Lx / sc.L_ref
    model.eval()

    def _grad_on_points(z_np: np.ndarray) -> np.ndarray:
        z_t = torch.from_numpy(z_np).to(device=device, dtype=dtype).requires_grad_(True)
        theta = model(z_t)
        grad_z = torch.autograd.grad(theta.sum(), z_t, create_graph=False)[0]
        return grad_z[:, : problem.dimension].detach().cpu().numpy().astype(np.float64)

    out: dict[str, np.ndarray] = {}
    if problem.dimension == 1:
        for face, x_tilde, nx_sign in (("left", 0.0, -1.0), ("right", lx_tilde, 1.0)):
            z_np = np.column_stack([np.full(nt, x_tilde), t_tilde])
            g = _grad_on_points(z_np)
            out[face] = scale_grad * nx_sign * g[:, 0]
    else:
        assert y is not None and problem.Ly is not None
        nx, ny = x.shape[0], y.shape[0]
        x_tilde = x / sc.L_ref
        y_tilde = y / sc.L_ref
        ly_tilde = float(problem.Ly) / sc.L_ref

        for face, fixed_val, axis, n_sign in (
            ("left", 0.0, 0, -1.0),
            ("right", lx_tilde, 0, 1.0),
            ("bottom", 0.0, 1, -1.0),
            ("top", ly_tilde, 1, 1.0),
        ):
            if axis == 0:
                T_m, Y_m = np.meshgrid(t_tilde, y_tilde, indexing="ij")
                z_np = np.column_stack(
                    [np.full(T_m.size, fixed_val), Y_m.reshape(-1), T_m.reshape(-1)]
                )
                g = _grad_on_points(z_np)[:, 0].reshape(nt, ny)
            else:
                T_m, X_m = np.meshgrid(t_tilde, x_tilde, indexing="ij")
                z_np = np.column_stack(
                    [X_m.reshape(-1), np.full(T_m.size, fixed_val), T_m.reshape(-1)]
                )
                g = _grad_on_points(z_np)[:, 1].reshape(nt, nx)
            out[face] = scale_grad * n_sign * g
    return out


def evaluate_pinn_against_reference(
    model: HeatPINN,
    problem: ProblemSpec,
    config: PINNConfig | None = None,
    nx: int | None = None,
    ny: int | None = None,
    nt: int = 101,
) -> PINNEvaluationResult:
    """Evaluate trained PINN on validation grid, unseen Sobol test points, and energy conservation."""
    enforce_tf32_off()
    cfg = config or PINNConfig.for_problem(problem)
    sc = problem.compute_scaling()
    param = next(model.parameters())
    device, dtype = param.device, param.dtype

    nx_val = nx or (201 if problem.dimension == 1 else 101)
    ny_val = (ny or 101) if problem.dimension == 2 else None
    if nx_val < 3 or nx_val % 2 == 0:
        raise ValueError(f"nx must be odd >= 3 for Simpson energy quadrature, got {nx_val}.")
    if ny_val is not None and (ny_val < 3 or ny_val % 2 == 0):
        raise ValueError(f"ny must be odd >= 3 for Simpson energy quadrature, got {ny_val}.")
    if nt < 3 or nt % 2 == 0:
        raise ValueError(f"nt must be odd >= 3 for Simpson energy quadrature, got {nt}.")

    x = np.linspace(0.0, problem.Lx, nx_val, dtype=np.float64)
    y = np.linspace(0.0, float(problem.Ly), ny_val, dtype=np.float64) if ny_val is not None else None
    t = np.linspace(0.0, problem.t_max, nt, dtype=np.float64)

    # Build dimensionless validation mesh in (Nt, Nx[, Ny]) indexing='ij'
    if problem.dimension == 1:
        T_m, X_m = np.meshgrid(t / problem.t_max, x / sc.L_ref, indexing="ij")
        z_grid = np.column_stack([X_m.reshape(-1), T_m.reshape(-1)])
        theta_pred = _predict_grid_chunked(model, z_grid, device, dtype).reshape(nt, nx_val)
    else:
        assert y is not None and ny_val is not None
        T_m, X_m, Y_m = np.meshgrid(t / problem.t_max, x / sc.L_ref, y / sc.L_ref, indexing="ij")
        z_grid = np.column_stack([X_m.reshape(-1), Y_m.reshape(-1), T_m.reshape(-1)])
        theta_pred = _predict_grid_chunked(model, z_grid, device, dtype).reshape(nt, nx_val, ny_val)

    T_pinn = sc.T_ref + sc.Delta_T_ref * theta_pred

    # Reference evaluation on identical grid points
    if problem.case_id in ("Case-0", "Case-1A", "Case-1B", "Case-1C", "Case-2A"):
        if problem.case_id == "Case-1C" and nt > 2 and float(t[1]) < 0.5:
            ref_sol = solve_reference(problem, nx=nx_val, ny=ny_val, nt=nt)
            T_ref = ref_sol.T
            ref_source = ref_sol.metadata["solver"]
        else:
            T_ref = evaluate_analytical(problem, x, t, y=y)
            ref_source = f"Closed-form analytical ({problem.case_id})"
    else:
        # Use finer nt=201 for Case-2B Crank-Nicolson if nt=101 requested, then slice [::2]
        if problem.case_id == "Case-2B" and nt == 101:
            ref_sol = solve_reference(problem, nx=nx_val, ny=ny_val, nt=201)
            T_ref = ref_sol.T[::2]
        else:
            ref_sol = solve_reference(problem, nx=nx_val, ny=ny_val, nt=nt)
            T_ref = ref_sol.T
        ref_source = ref_sol.metadata["solver"]

    # Accuracy metrics (for Case-1C step-Dirichlet, also exclude t=0 singular slice if desired; full grid reported)
    metrics = compute_error_metrics(T_pinn, T_ref, t_base=sc.T_base)

    # Energy conservation & boundary-flux cross-check on validation grid
    dT_dn_bdry = _eval_boundary_normal_derivs(model, problem, x, t, y, device, dtype)

    # Odd-length post-step window handling for step-Dirichlet problems (t^{-1/2} startup singularity)
    has_dirichlet = any(bc.kind == "dirichlet" for bc in problem.bcs.values())
    start_idx = 0
    window_note = f"Full interval t in [0, {problem.t_max}]s"
    full_eb_max: float | None = None
    if problem.is_step_discontinuous and has_dirichlet:
        t_cut = 1.0 if problem.dimension == 1 else 20.0
        start_idx = min(int(np.searchsorted(t, t_cut)), nt - 3)
        if (nt - start_idx) % 2 == 0:
            start_idx = max(0, start_idx - 1) if start_idx + 1 > nt - 3 else start_idx + 1
        window_note = f"Post-step window t >= {t[start_idx]:.2f}s (odd Nt={nt - start_idx})"
        full_eb = audit_energy_conservation(problem, x, t, T_pinn, y=y, dT_dn_bdry=dT_dn_bdry)
        full_eb_max = full_eb.max_imbalance

    dT_dn_win = {k: v[start_idx:] for k, v in dT_dn_bdry.items()}
    eb = audit_energy_conservation(
        problem, x, t[start_idx:], T_pinn[start_idx:], y=y, dT_dn_bdry=dT_dn_win
    )
    if full_eb_max is None:
        full_eb_max = eb.max_imbalance
    flux_mismatch = compute_boundary_flux_mismatch(
        problem, x, t[start_idx:], T_pinn[start_idx:], dT_dn_win, y=y
    )

    # Held-out unseen test collocation residuals (disjoint test seed = seed + 10_000)
    test_batch = sample_collocation_batch(
        problem,
        n_interior=cfg.n_interior,
        n_ic=cfg.n_ic,
        n_bc_per_face=cfg.n_bc_per_face,
        seed=cfg.seed + 10_000,
        scaling=sc,
    ).to(device=device, dtype=dtype)
    model.eval()
    _, heldout_comps = compute_pinn_losses(model, test_batch, sc.Fo_max, cfg, create_graph=False)
    heldout_residuals = {k: float(v.detach().cpu()) for k, v in heldout_comps.items()}

    return PINNEvaluationResult(
        case_id=problem.case_id,
        error_metrics=metrics,
        energy_balance=eb,
        boundary_flux_rmse=flux_mismatch,
        heldout_residuals=heldout_residuals,
        x=x,
        y=y,
        t=t,
        T_pinn=T_pinn,
        T_ref=T_ref,
        reference_source=ref_source,
        energy_window_note=window_note,
        full_interval_max_energy_imbalance=full_eb_max,
    )


def plot_pinn_diagnostics(
    eval_res: PINNEvaluationResult,
    history: list[dict[str, float]],
    output_dir: str | Path,
) -> list[Path]:
    """Generate clean matplotlib diagnostic plots (comparison, error over time, loss curve)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []

    # 1. Training loss convergence
    steps = [h["step"] for h in history]
    fig, ax = plt.subplots(figsize=(7, 4))
    for key, label in (("total", "Total"), ("pde", "PDE"), ("ic", "IC"), ("bc", "BC")):
        vals = [max(h[key], 1e-12) for h in history]
        ax.semilogy(steps, vals, label=label)
    ax.set_xlabel("Optimization Step")
    ax.set_ylabel("Loss (dimensionless)")
    ax.set_title(f"{eval_res.case_id} — PINN Training Convergence")
    ax.legend()
    ax.grid(True, alpha=0.3)
    p_loss = out / "loss_history.png"
    fig.savefig(p_loss, dpi=150, bbox_inches="tight")
    plt.close(fig)
    saved.append(p_loss)

    # 2. Temperature prediction vs reference & error
    if eval_res.y is None:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4))
        t_idxs = [0, len(eval_res.t) // 4, len(eval_res.t) // 2, -1]
        for idx in t_idxs:
            tv = eval_res.t[idx]
            ax1.plot(eval_res.x, eval_res.T_ref[idx], "-", label=f"Ref t={tv:.1f}s")
            ax1.plot(eval_res.x, eval_res.T_pinn[idx], "--", label=f"PINN t={tv:.1f}s")
        ax1.set_xlabel("x [m]")
        ax1.set_ylabel("Temperature [K]")
        ax1.set_title(f"{eval_res.case_id} — PINN vs Reference")
        ax1.legend(fontsize=7, ncol=2)
        ax1.grid(True, alpha=0.3)

        ax2.plot(eval_res.t, eval_res.error_metrics.rmse_vs_time, label="RMSE(t)")
        ax2.plot(eval_res.t, eval_res.error_metrics.l_inf_vs_time, label="L_inf(t)")
        ax2.set_xlabel("t [s]")
        ax2.set_ylabel("Error [K]")
        ax2.set_title(f"{eval_res.case_id} — Temporal Error")
        ax2.legend()
        ax2.grid(True, alpha=0.3)
        p_cmp = out / "comparison.png"
        fig.savefig(p_cmp, dpi=150, bbox_inches="tight")
        plt.close(fig)
        saved.append(p_cmp)
    else:
        fig, axes = plt.subplots(1, 3, figsize=(13, 3.8))
        idx = len(eval_res.t) // 2
        vmin = float(min(eval_res.T_ref[idx].min(), eval_res.T_pinn[idx].min()))
        vmax = float(max(eval_res.T_ref[idx].max(), eval_res.T_pinn[idx].max()))
        im0 = axes[0].imshow(
            eval_res.T_ref[idx].T, origin="lower", aspect="auto",
            extent=[eval_res.x[0], eval_res.x[-1], eval_res.y[0], eval_res.y[-1]],
            vmin=vmin, vmax=vmax, cmap="inferno",
        )
        axes[0].set_title(f"Reference t={eval_res.t[idx]:.0f}s")
        fig.colorbar(im0, ax=axes[0], label="T [K]")

        im1 = axes[1].imshow(
            eval_res.T_pinn[idx].T, origin="lower", aspect="auto",
            extent=[eval_res.x[0], eval_res.x[-1], eval_res.y[0], eval_res.y[-1]],
            vmin=vmin, vmax=vmax, cmap="inferno",
        )
        axes[1].set_title(f"PINN t={eval_res.t[idx]:.0f}s")
        fig.colorbar(im1, ax=axes[1], label="T [K]")

        err_map = np.abs(eval_res.T_pinn[idx] - eval_res.T_ref[idx])
        im2 = axes[2].imshow(
            err_map.T, origin="lower", aspect="auto",
            extent=[eval_res.x[0], eval_res.x[-1], eval_res.y[0], eval_res.y[-1]],
            cmap="viridis",
        )
        axes[2].set_title("|PINN - Ref| [K]")
        fig.colorbar(im2, ax=axes[2], label="|dT| [K]")
        for ax in axes:
            ax.set_xlabel("x [m]")
            ax.set_ylabel("y [m]")
        p_cmp = out / "comparison.png"
        fig.savefig(p_cmp, dpi=150, bbox_inches="tight")
        plt.close(fig)
        saved.append(p_cmp)

    return saved
