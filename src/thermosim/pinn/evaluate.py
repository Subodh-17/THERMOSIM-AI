"""PINN scientific validation against reference solvers, energy conservation, and plotting."""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import torch

from thermosim.physics.conservation import (
    EnergyBalanceResult,
    _cum_simpson_time,
    audit_energy_conservation,
    compute_boundary_flux_mismatch,
    simpson_weights_1d,
)
from thermosim.physics.metrics import ErrorMetrics, compute_error_metrics
from thermosim.physics.problem import ProblemSpec
from thermosim.reference.analytical import ANALYTICAL_CASE_IDS, evaluate_analytical
from thermosim.reference.crank_nicolson import solve_reference
from .config import PINNConfig, enforce_tf32_off
from .losses import compute_pinn_losses
from .model import PINNModel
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
    full_interval_energy_balance: EnergyBalanceResult | None = None
    post_step_energy_balance: EnergyBalanceResult | None = None
    q_bdry_by_face: dict[str, float] = field(default_factory=dict)
    full_interval_q_bdry_by_face: dict[str, float] = field(default_factory=dict)
    # Quadrature-robust diagnostics (audit F-03): fixed E_scale denominator, and stored energy vs reference
    energy_imbalance_fixed_scale_max: float | None = None
    delta_u_vs_ref_max_rel: float | None = None


def _predict_grid_chunked(
    model: PINNModel,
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


def eval_boundary_normal_derivs(
    model: PINNModel,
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


def validation_axes(
    problem: ProblemSpec, nx: int | None, ny: int | None, nt: int
) -> tuple[np.ndarray, np.ndarray | None, np.ndarray]:
    """Odd-count uniform (x, y, t) validation axes required by Simpson energy quadrature."""
    nx_val = (201 if problem.dimension == 1 else 101) if nx is None else nx
    ny_val = (101 if ny is None else ny) if problem.dimension == 2 else None
    if nx_val < 3 or nx_val % 2 == 0:
        raise ValueError(f"nx must be odd >= 3 for Simpson energy quadrature, got {nx_val}.")
    if ny_val is not None and (ny_val < 3 or ny_val % 2 == 0):
        raise ValueError(f"ny must be odd >= 3 for Simpson energy quadrature, got {ny_val}.")
    if nt < 3 or nt % 2 == 0:
        raise ValueError(f"nt must be odd >= 3 for Simpson energy quadrature, got {nt}.")
    x = np.linspace(0.0, problem.Lx, nx_val, dtype=np.float64)
    y = np.linspace(0.0, float(problem.Ly), ny_val, dtype=np.float64) if ny_val is not None else None
    t = np.linspace(0.0, problem.t_max, nt, dtype=np.float64)
    return x, y, t


def predict_T_grid(
    model: PINNModel,
    problem: ProblemSpec,
    x: np.ndarray,
    y: np.ndarray | None,
    t: np.ndarray,
    device: torch.device,
    dtype: torch.dtype,
) -> np.ndarray:
    """Physical temperature [K] on the (Nt, Nx[, Ny]) validation grid."""
    sc = problem.compute_scaling()
    if y is None:
        T_m, X_m = np.meshgrid(t / problem.t_max, x / sc.L_ref, indexing="ij")
        z_grid = np.column_stack([X_m.reshape(-1), T_m.reshape(-1)])
        shape: tuple[int, ...] = (t.shape[0], x.shape[0])
    else:
        T_m, X_m, Y_m = np.meshgrid(t / problem.t_max, x / sc.L_ref, y / sc.L_ref, indexing="ij")
        z_grid = np.column_stack([X_m.reshape(-1), Y_m.reshape(-1), T_m.reshape(-1)])
        shape = (t.shape[0], x.shape[0], y.shape[0])
    theta = _predict_grid_chunked(model, z_grid, device, dtype).reshape(shape)
    return sc.T_ref + sc.Delta_T_ref * theta


def energy_window_start(problem: ProblemSpec, t: np.ndarray) -> tuple[int, str]:
    """Start index of the gated energy window: post-step (odd length) for step-Dirichlet cases, else 0."""
    nt = t.shape[0]
    has_dirichlet = any(bc.kind == "dirichlet" for bc in problem.bcs.values())
    if not (problem.is_step_discontinuous and has_dirichlet):
        return 0, f"Full interval t in [0, {problem.t_max}]s"
    t_cut = 1.0 if problem.dimension == 1 else 20.0
    start_idx = min(int(np.searchsorted(t, t_cut)), nt - 3)
    if (nt - start_idx) % 2 == 0:
        start_idx = max(0, start_idx - 1) if start_idx + 1 > nt - 3 else start_idx + 1
    return start_idx, f"Post-step window t >= {t[start_idx]:.2f}s (odd Nt={nt - start_idx})"


# Backward-compatible private aliases
_eval_boundary_normal_derivs = eval_boundary_normal_derivs
_validation_axes = validation_axes
_predict_T_grid = predict_T_grid
_energy_window_start = energy_window_start


def audit_pinn_energy_convergence(
    model: PINNModel,
    problem: ProblemSpec,
    nt_levels: tuple[int, ...] = (201, 401),
    nx: int | None = None,
    ny: int | None = None,
    rel_tol: float = 0.10,
    abs_tol: float = 1e-3,
) -> dict[str, Any]:
    """Gated max energy imbalance at successive temporal refinements (Math Spec Sec. 5.3, ADR-020).

    The gated value is the finest level; it counts only if the last two levels agree within
    max(rel_tol * value, abs_tol). abs_tol (0.1 percentage point) keeps tiny, far-below-gate values
    from failing on relative noise.
    """
    if len(nt_levels) < 2:
        raise ValueError("Convergence audit needs at least two Nt levels.")
    param = next(model.parameters())
    device, dtype = param.device, param.dtype
    values: list[float] = []
    note = ""
    for nt in nt_levels:
        x, y, t = _validation_axes(problem, nx, ny, nt)
        T_pinn = _predict_T_grid(model, problem, x, y, t, device, dtype)
        dn = _eval_boundary_normal_derivs(model, problem, x, t, y, device, dtype)
        s, note = _energy_window_start(problem, t)
        eb = audit_energy_conservation(
            problem, x, t[s:], T_pinn[s:], y=y, dT_dn_bdry={k: v[s:] for k, v in dn.items()}
        )
        values.append(float(eb.max_imbalance))
    abs_change = abs(values[-1] - values[-2])
    rel_change = abs_change / max(values[-1], 1e-12)
    return {
        "nt_levels": list(nt_levels),
        "max_imbalance": values,
        "rel_change_last_two": rel_change,
        "rel_tol": rel_tol,
        "abs_tol": abs_tol,
        "converged": bool(abs_change <= max(rel_tol * values[-1], abs_tol)),
        "gated_value": values[-1],
        "window_note": note,
    }


def evaluate_pinn_against_reference(
    model: PINNModel,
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

    x, y, t = _validation_axes(problem, nx, ny, nt)
    nx_val = x.shape[0]
    ny_val = y.shape[0] if y is not None else None
    T_pinn = _predict_T_grid(model, problem, x, y, t, device, dtype)

    # Reference evaluation on identical grid points
    if problem.case_id in ANALYTICAL_CASE_IDS:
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

    def _face_heat_totals(t_sub: np.ndarray, derivs: dict[str, np.ndarray]) -> dict[str, float]:
        k_cond = problem.material.k
        totals: dict[str, float] = {}
        if problem.dimension == 1:
            for face in ("left", "right"):
                q_cum = _cum_simpson_time(t_sub, k_cond * derivs[face])
                totals[face] = float(q_cum[-1])
        else:
            assert y is not None
            wx = simpson_weights_1d(x)
            wy = simpson_weights_1d(y)
            for face in ("left", "right"):
                rate = k_cond * (derivs[face] @ wy)
                totals[face] = float(_cum_simpson_time(t_sub, rate)[-1])
            for face in ("bottom", "top"):
                rate = k_cond * (derivs[face] @ wx)
                totals[face] = float(_cum_simpson_time(t_sub, rate)[-1])
        return totals

    full_eb = audit_energy_conservation(problem, x, t, T_pinn, y=y, dT_dn_bdry=dT_dn_bdry)
    full_q_faces = _face_heat_totals(t, dT_dn_bdry)

    # Odd-length post-step window handling for step-Dirichlet problems (t^{-1/2} startup singularity)
    start_idx, window_note = _energy_window_start(problem, t)
    post_eb: EnergyBalanceResult | None = None
    if start_idx > 0:
        dT_dn_win = {k: v[start_idx:] for k, v in dT_dn_bdry.items()}
        eb = audit_energy_conservation(
            problem, x, t[start_idx:], T_pinn[start_idx:], y=y, dT_dn_bdry=dT_dn_win
        )
        post_eb = eb
        q_faces = _face_heat_totals(t[start_idx:], dT_dn_win)
    else:
        dT_dn_win = dT_dn_bdry
        eb = full_eb
        q_faces = full_q_faces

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

    fixed_scale_max = float(
        np.max(np.abs(full_eb.delta_U - (full_eb.Q_bdry_net + full_eb.Q_gen))) / full_eb.E_scale
    )
    # Stored energy needs no boundary-flux time quadrature, so it is immune to the t^{-1/2} startup error.
    dU_ref = audit_energy_conservation(problem, x, t, T_ref, y=y).delta_U
    du_mask = np.abs(dU_ref) > 0.01 * full_eb.E_scale
    du_vs_ref = (
        float(np.max(np.abs(full_eb.delta_U[du_mask] - dU_ref[du_mask]) / np.abs(dU_ref[du_mask])))
        if du_mask.any()
        else None
    )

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
        full_interval_max_energy_imbalance=full_eb.max_imbalance,
        full_interval_energy_balance=full_eb,
        post_step_energy_balance=post_eb,
        q_bdry_by_face=q_faces,
        full_interval_q_bdry_by_face=full_q_faces,
        energy_imbalance_fixed_scale_max=fixed_scale_max,
        delta_u_vs_ref_max_rel=du_vs_ref,
    )


def save_prediction_fields_npz(
    eval_res: PINNEvaluationResult,
    problem: ProblemSpec,
    output_path: str | Path,
    checkpoint_path: str | Path | None = None,
    metadata_extra: dict[str, Any] | None = None,
) -> Path:
    """Persist validated spatiotemporal T_pinn/T_ref arrays and Section 3.5 metadata as fields.npz."""
    for name, arr in (("T_pinn", eval_res.T_pinn), ("T_ref", eval_res.T_ref), ("x", eval_res.x), ("t", eval_res.t)):
        if not np.all(np.isfinite(arr)):
            raise ValueError(f"Non-finite values in '{name}' cannot be exported.")
    if eval_res.y is not None and not np.all(np.isfinite(eval_res.y)):
        raise ValueError("Non-finite values in 'y' cannot be exported.")

    ckpt_sha = None
    if checkpoint_path is not None and Path(checkpoint_path).exists():
        ckpt_sha = hashlib.sha256(Path(checkpoint_path).read_bytes()).hexdigest()

    meta: dict[str, Any] = {
        "schema_version": "thermosim.fields.v1",
        "case_manifest": problem.case_manifest(),
        "resolution": {
            "nx": int(eval_res.x.shape[0]),
            "ny": int(eval_res.y.shape[0]) if eval_res.y is not None else 0,
            "nt": int(eval_res.t.shape[0]),
        },
        "T_pinn_shape": list(eval_res.T_pinn.shape),
        "T_pinn_dtype": str(eval_res.T_pinn.dtype),
        "reference_source": eval_res.reference_source,
        "checkpoint_path": str(checkpoint_path) if checkpoint_path is not None else None,
        "checkpoint_sha256": ckpt_sha,
    }
    if metadata_extra:
        meta["extra"] = metadata_extra

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        out,
        T_pinn=np.asarray(eval_res.T_pinn, dtype=np.float64),
        T_ref=np.asarray(eval_res.T_ref, dtype=np.float64),
        x=np.asarray(eval_res.x, dtype=np.float64),
        y=np.asarray(eval_res.y, dtype=np.float64) if eval_res.y is not None else np.empty((0,), dtype=np.float64),
        t=np.asarray(eval_res.t, dtype=np.float64),
        metadata_json=np.array(json.dumps(meta)),
    )
    return out


def load_prediction_fields_npz(npz_path: str | Path) -> dict[str, Any]:
    """Load persisted fields.npz bundle, validating finite arrays and metadata."""
    path = Path(npz_path)
    with np.load(path, allow_pickle=False) as data:
        meta = json.loads(str(data["metadata_json"].item()))
        y_arr = np.asarray(data["y"], dtype=np.float64)
        out = {
            "T_pinn": np.asarray(data["T_pinn"], dtype=np.float64),
            "T_ref": np.asarray(data["T_ref"], dtype=np.float64),
            "x": np.asarray(data["x"], dtype=np.float64),
            "y": y_arr if y_arr.size > 0 else None,
            "t": np.asarray(data["t"], dtype=np.float64),
            "metadata": meta,
        }
    for k in ("T_pinn", "T_ref", "x", "t"):
        if not np.all(np.isfinite(out[k])):
            raise ValueError(f"Loaded field '{k}' in {path} contains non-finite values.")
    if out["y"] is not None and not np.all(np.isfinite(out["y"])):
        raise ValueError(f"Loaded field 'y' in {path} contains non-finite values.")
    if out["T_ref"].shape != out["T_pinn"].shape:
        raise ValueError(f"T_ref vs T_pinn shape mismatch in {path}: {out['T_ref'].shape} vs {out['T_pinn'].shape}.")
    if tuple(out["T_pinn"].shape) != tuple(meta["T_pinn_shape"]):
        raise ValueError(f"Shape mismatch on reload: {out['T_pinn'].shape} vs {meta['T_pinn_shape']}.")
    return out


def plot_pinn_diagnostics(
    eval_res: PINNEvaluationResult,
    history: list[dict[str, float]],
    output_dir: str | Path,
) -> list[Path]:
    """Generate diagnostic, multi-time heat propagation, and profile comparison plots."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    unit_t = "[-]" if eval_res.case_id == "Case-0" else "[K]"
    unit_s = "[-]" if eval_res.case_id == "Case-0" else "[s]"
    unit_x = "[-]" if eval_res.case_id == "Case-0" else "[m]"

    # 1. Training loss convergence (when optimization history is supplied)
    if history:
        steps = [h["step"] for h in history]
        fig, ax = plt.subplots(figsize=(7, 4), constrained_layout=True)
        for key, label in (("total", "Total"), ("pde", "PDE"), ("ic", "IC"), ("bc", "BC")):
            vals = [max(h[key], 1e-12) for h in history]
            ax.semilogy(steps, vals, label=label)
        ax.set_xlabel("Optimization Step")
        ax.set_ylabel("Loss (dimensionless)")
        ax.set_title(f"{eval_res.case_id} — PINN Training Convergence")
        ax.legend()
        ax.grid(True, alpha=0.3)
        p_loss = out / "loss_history.png"
        fig.savefig(p_loss, dpi=150)
        plt.close(fig)
        saved.append(p_loss)

    nt = len(eval_res.t)
    snap_idxs = sorted({0, nt // 4, nt // 2, (3 * nt) // 4, nt - 1})

    # 2. Multi-timestamp heat propagation & error figures
    if eval_res.y is None:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.2), constrained_layout=True)
        for idx in snap_idxs:
            tv = eval_res.t[idx]
            ax1.plot(eval_res.x, eval_res.T_ref[idx], "-", label=f"Ref t={tv:.1f}")
            ax1.plot(eval_res.x, eval_res.T_pinn[idx], "--", label=f"PINN t={tv:.1f}")
        ax1.set_xlabel(f"x {unit_x}")
        ax1.set_ylabel(f"Temperature {unit_t}")
        ax1.set_title(f"{eval_res.case_id} — PINN vs Reference Profiles")
        ax1.legend(fontsize=7, ncol=2)
        ax1.grid(True, alpha=0.3)

        ax2.plot(eval_res.t, eval_res.error_metrics.rmse_vs_time, label="RMSE(t)")
        ax2.plot(eval_res.t, eval_res.error_metrics.l_inf_vs_time, label="L_inf(t)")
        ax2.set_xlabel(f"t {unit_s}")
        ax2.set_ylabel(f"Error {unit_t}")
        ax2.set_title(f"{eval_res.case_id} — Temporal Error")
        ax2.legend()
        ax2.grid(True, alpha=0.3)
        p_cmp = out / "comparison.png"
        fig.savefig(p_cmp, dpi=150)
        plt.close(fig)
        saved.append(p_cmp)

        # Space-time heat propagation contour map (x vs t)
        fig, axes = plt.subplots(1, 3, figsize=(13, 3.8), constrained_layout=True)
        vmin = float(min(eval_res.T_ref.min(), eval_res.T_pinn.min()))
        vmax = float(max(eval_res.T_ref.max(), eval_res.T_pinn.max()))
        ext = [eval_res.x[0], eval_res.x[-1], eval_res.t[0], eval_res.t[-1]]
        im0 = axes[0].imshow(eval_res.T_ref, origin="lower", aspect="auto", extent=ext, vmin=vmin, vmax=vmax, cmap="inferno")
        axes[0].set_title("Reference T(x, t)")
        im1 = axes[1].imshow(eval_res.T_pinn, origin="lower", aspect="auto", extent=ext, vmin=vmin, vmax=vmax, cmap="inferno")
        axes[1].set_title("PINN T(x, t)")
        fig.colorbar(im1, ax=axes[:2], label=f"T {unit_t}")
        im2 = axes[2].imshow(np.abs(eval_res.T_pinn - eval_res.T_ref), origin="lower", aspect="auto", extent=ext, cmap="viridis")
        axes[2].set_title("|PINN - Ref|(x, t)")
        fig.colorbar(im2, ax=axes[2], label=f"|dT| {unit_t}")
        for ax in axes:
            ax.set_xlabel(f"x {unit_x}")
            ax.set_ylabel(f"t {unit_s}")
        p_prop = out / "heat_propagation_profiles.png"
        fig.savefig(p_prop, dpi=150)
        plt.close(fig)
        saved.append(p_prop)
    else:
        # 2D Multi-Timestamp Propagation Grid (5 snapshots: Ref / PINN / |Err| with shared scales)
        n_snaps = len(snap_idxs)
        fig, axes = plt.subplots(3, n_snaps, figsize=(3.2 * n_snaps, 8.2), constrained_layout=True)
        vmin = float(min(eval_res.T_ref[snap_idxs].min(), eval_res.T_pinn[snap_idxs].min()))
        vmax = float(max(eval_res.T_ref[snap_idxs].max(), eval_res.T_pinn[snap_idxs].max()))
        err_all = np.abs(eval_res.T_pinn[snap_idxs] - eval_res.T_ref[snap_idxs])
        emax = max(float(err_all.max()), 1e-8)
        ext = [eval_res.x[0], eval_res.x[-1], eval_res.y[0], eval_res.y[-1]]

        im_t = None
        im_e = None
        t_sfx = "" if eval_res.case_id == "Case-0" else "s"
        for col, idx in enumerate(snap_idxs):
            tv = eval_res.t[idx]
            im_t = axes[0, col].imshow(eval_res.T_ref[idx].T, origin="lower", aspect="equal", extent=ext, vmin=vmin, vmax=vmax, cmap="inferno")
            axes[0, col].set_title(f"Ref t={tv:.3g}{t_sfx}", fontsize=9)
            axes[1, col].imshow(eval_res.T_pinn[idx].T, origin="lower", aspect="equal", extent=ext, vmin=vmin, vmax=vmax, cmap="inferno")
            axes[1, col].set_title(f"PINN t={tv:.3g}{t_sfx}", fontsize=9)
            im_e = axes[2, col].imshow(err_all[col].T, origin="lower", aspect="equal", extent=ext, vmin=0.0, vmax=emax, cmap="viridis")
            axes[2, col].set_title(f"|Err| t={tv:.3g}{t_sfx}", fontsize=9)
            axes[2, col].set_xlabel(f"x {unit_x}")
        for r in range(3):
            axes[r, 0].set_ylabel(f"y {unit_x}")
        fig.colorbar(im_t, ax=axes[:2, :], label=f"Temperature {unit_t}", shrink=0.85)
        fig.colorbar(im_e, ax=axes[2, :], label=f"|PINN - Ref| {unit_t}", shrink=0.85)
        fig.suptitle(f"{eval_res.case_id} — Time-Dependent 2D Heat Propagation & Reference Comparison", fontsize=11)
        p_cmp = out / "comparison.png"
        fig.savefig(p_cmp, dpi=150)
        plt.close(fig)
        saved.append(p_cmp)

        # Centerline spatial profile snapshots + center-point temporal probe
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.2), constrained_layout=True)
        mid_y = len(eval_res.y) // 2
        mid_x = len(eval_res.x) // 2
        for idx in snap_idxs:
            tv = eval_res.t[idx]
            ax1.plot(eval_res.x, eval_res.T_ref[idx, :, mid_y], "-", label=f"Ref t={tv:.3g}{t_sfx}")
            ax1.plot(eval_res.x, eval_res.T_pinn[idx, :, mid_y], "--", label=f"PINN t={tv:.3g}{t_sfx}")
        ax1.set_xlabel(f"x {unit_x} (at y={eval_res.y[mid_y]:.2f}m)")
        ax1.set_ylabel(f"Temperature {unit_t}")
        ax1.set_title(f"{eval_res.case_id} — Centerline Profile Evolution")
        ax1.legend(fontsize=7, ncol=2)
        ax1.grid(True, alpha=0.3)

        ax2.plot(eval_res.t, eval_res.T_ref[:, mid_x, mid_y], "-", label=f"Ref probe ({eval_res.x[mid_x]:.2f}, {eval_res.y[mid_y]:.2f})")
        ax2.plot(eval_res.t, eval_res.T_pinn[:, mid_x, mid_y], "--", label="PINN probe")
        ax2.set_xlabel(f"t {unit_s}")
        ax2.set_ylabel(f"Temperature {unit_t}")
        ax2.set_title(f"{eval_res.case_id} — Center-Point Probe T(t)")
        ax2.legend()
        ax2.grid(True, alpha=0.3)
        p_prop = out / "heat_propagation_profiles.png"
        fig.savefig(p_prop, dpi=150)
        plt.close(fig)
        saved.append(p_prop)

    return saved
