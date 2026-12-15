"""Task 004F.6 — Scientific Remediation & Controlled Candidate Comparison for Case-2B."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn as nn

from thermosim.physics import audit_energy_conservation, get_canonical_case
from thermosim.physics.problem import ProblemSpec
from thermosim.pinn import (
    HeatPINN,
    PINNConfig,
    audit_pinn_energy_convergence,
    enforce_tf32_off,
    evaluate_pinn_against_reference,
    plot_pinn_diagnostics,
    save_prediction_fields_npz,
    set_seed,
)
from thermosim.pinn.config import resolve_device
from thermosim.pinn.evaluate import _eval_boundary_normal_derivs, _predict_T_grid
from thermosim.pinn.losses import compute_pinn_losses
from thermosim.pinn.sampling import (
    CollocationBatch,
    _eval_bc_safe,
    _eval_source_safe,
    _sobol_unit,
    sample_collocation_batch,
)
from thermosim.pinn.trainer import _state_dict_sha256
from thermosim.reference import solve_reference


class ModifiedHeatPINN(nn.Module):
    """Modified MLP with U/V input gating (PINN_TRAINING_SPECIFICATION.md Sec. 2.2 Candidate B)."""

    def __init__(
        self,
        dimension: int = 2,
        hidden_layers: tuple[int, ...] = (128, 128, 128, 128),
        activation: str = "tanh",
    ) -> None:
        super().__init__()
        self.dimension = dimension
        self.d_in = dimension + 1
        self.hidden_layers = hidden_layers
        self.activation_name = activation
        act_cls = nn.Tanh if activation == "tanh" else nn.SiLU
        gain = nn.init.calculate_gain("tanh") if activation == "tanh" else 1.0
        w0 = hidden_layers[0]
        self.act = act_cls()

        def _lin(in_d: int, out_d: int, g: float = gain) -> nn.Linear:
            m = nn.Linear(in_d, out_d)
            nn.init.xavier_normal_(m.weight, gain=g)
            nn.init.zeros_(m.bias)
            return m

        self.enc_u = _lin(self.d_in, w0)
        self.enc_v = _lin(self.d_in, w0)
        self.in_proj = _lin(self.d_in, w0)
        self.hidden = nn.ModuleList([_lin(hidden_layers[i], hidden_layers[i + 1]) for i in range(len(hidden_layers) - 1)])
        self.out_proj = _lin(hidden_layers[-1], 1, g=1.0)

    def forward(self, z_tilde: torch.Tensor) -> torch.Tensor:
        u = self.act(self.enc_u(z_tilde))
        v = self.act(self.enc_v(z_tilde))
        h = self.act(self.in_proj(z_tilde))
        for lin in self.hidden:
            z = self.act(lin(h))
            h = (1.0 - z) * u + z * v
        return self.out_proj(h)


class BLSimilarityHeatPINN(nn.Module):
    """Dimensionless diffusion-scaled boundary-layer coordinate MLP (no problem amplitude baked in)."""

    def __init__(
        self,
        fo_max: float,
        dimension: int = 2,
        hidden_layers: tuple[int, ...] = (128, 128, 128, 128),
        activation: str = "tanh",
        reg_eps: float = 3e-5,
    ) -> None:
        super().__init__()
        self.dimension = dimension
        self.d_in = dimension + 1
        self.fo_max = float(fo_max)
        self.reg_eps = float(reg_eps)
        self.hidden_layers = hidden_layers
        self.activation_name = activation
        layers: list[nn.Module] = []
        in_d = self.d_in + 2
        gain = nn.init.calculate_gain("tanh")
        for width in hidden_layers:
            lin = nn.Linear(in_d, width)
            nn.init.xavier_normal_(lin.weight, gain=gain)
            nn.init.zeros_(lin.bias)
            layers.extend([lin, nn.Tanh()])
            in_d = width
        out_lin = nn.Linear(in_d, 1)
        nn.init.xavier_normal_(out_lin.weight, gain=1.0)
        nn.init.zeros_(out_lin.bias)
        layers.append(out_lin)
        self.net = nn.Sequential(*layers)

    def forward(self, z_tilde: torch.Tensor) -> torch.Tensor:
        x_t = z_tilde[:, 0:1]
        y_t = z_tilde[:, 1:2]
        t_t = z_tilde[:, 2:3]
        t_pos = torch.clamp(t_t, min=0.0)
        tau = torch.sqrt(t_pos + 1e-6)
        eta = torch.tanh(x_t / (2.0 * torch.sqrt(self.fo_max * t_pos + self.reg_eps)))
        feats = torch.cat([x_t, y_t, t_t, tau, eta], dim=-1)
        return self.net(feats)


class StepLiftedHeatPINN(nn.Module):
    """Linear superposition: exact step-Dirichlet similarity singular term + smooth neural residual."""

    def __init__(
        self,
        fo_max: float,
        delta_theta_step: float = 0.5,
        dimension: int = 2,
        hidden_layers: tuple[int, ...] = (128, 128, 128, 128),
        activation: str = "tanh",
    ) -> None:
        super().__init__()
        self.dimension = dimension
        self.d_in = dimension + 1
        self.fo_max = float(fo_max)
        self.delta_theta_step = float(delta_theta_step)
        self.hidden_layers = hidden_layers
        self.activation_name = activation
        self.residual_net = HeatPINN(dimension=dimension, hidden_layers=hidden_layers, activation=activation)

    def forward(self, z_tilde: torch.Tensor) -> torch.Tensor:
        x_t = z_tilde[:, 0:1]
        t_t = z_tilde[:, 2:3]
        t_pos_mask = (t_t > 0.0).to(dtype=z_tilde.dtype)
        t_safe = torch.where(t_t > 0.0, t_t, torch.ones_like(t_t))
        erfc_part = t_pos_mask * self.delta_theta_step * torch.special.erfc(
            x_t / (2.0 * torch.sqrt(self.fo_max * t_safe))
        )
        return erfc_part + self.residual_net(z_tilde)


def sample_spatiotemporal_graded_batch(
    problem: ProblemSpec,
    n_interior: int,
    n_ic: int,
    n_bc_per_face: int,
    seed: int = 42,
    x_power: float = 1.6,
    t_power: float = 1.6,
    dir_t_power: float = 1.3,
    uniform_frac: float = 0.5,
) -> CollocationBatch:
    """Mixed uniform + wall-startup graded Sobol batch concentrating resolution near x=0 and t=0."""
    sc = problem.compute_scaling()
    dim = problem.dimension
    k = problem.material.k
    rho_cp = problem.material.rho * problem.material.cp
    lx_tilde = problem.Lx / sc.L_ref
    ly_tilde = float(problem.Ly) / sc.L_ref

    # Interior: mix uniform coverage with x^x_power, t^t_power boundary-layer coverage
    u_int = _sobol_unit(3, n_interior, seed=seed * 100)
    n_unif = int(round(uniform_frac * n_interior))
    z_int = np.empty_like(u_int)
    z_int[:n_unif, 0] = u_int[:n_unif, 0] * lx_tilde
    z_int[:n_unif, 1] = u_int[:n_unif, 1] * ly_tilde
    z_int[:n_unif, 2] = u_int[:n_unif, 2]
    z_int[n_unif:, 0] = (u_int[n_unif:, 0] ** x_power) * lx_tilde
    z_int[n_unif:, 1] = u_int[n_unif:, 1] * ly_tilde
    z_int[n_unif:, 2] = u_int[n_unif:, 2] ** t_power

    q_src_phys = _eval_source_safe(problem, z_int[:, :2] * sc.L_ref, z_int[:, 2] * problem.t_max)
    q_tilde_src = (problem.t_max / (rho_cp * sc.Delta_T_ref)) * q_src_phys

    # IC: mix uniform + graded near x=0 so initial temperature resolves corner wall gradient cleanly
    u_ic = _sobol_unit(2, n_ic, seed=seed * 100 + 1)
    n_ic_unif = int(round(uniform_frac * n_ic))
    z_ic = np.zeros((n_ic, 3), dtype=np.float64)
    z_ic[:n_ic_unif, 0] = u_ic[:n_ic_unif, 0] * lx_tilde
    z_ic[n_ic_unif:, 0] = (u_ic[n_ic_unif:, 0] ** x_power) * lx_tilde
    z_ic[:, 1] = u_ic[:, 1] * ly_tilde
    coords_ic = z_ic[:, :2] * sc.L_ref
    t0_phys = problem.eval_ic(coords_ic[:, 0], coords_ic[:, 1])
    theta_0 = (t0_phys - sc.T_ref) / sc.Delta_T_ref

    # BCs: gentle t^dir_t_power on Dirichlet wall (>= 1e-4 away from corner t=0) + standard faces
    faces = ("left", "right", "bottom", "top")
    z_dir_l, tb_l = [], []
    z_neu_l, n_neu_l, qin_l = [], [], []
    z_rob_l, n_rob_l, bi_l, tinf_l = [], [], [], []
    for f_idx, fname in enumerate(faces):
        bc = problem.bcs[fname]
        u_f = _sobol_unit(2, n_bc_per_face, seed=seed * 100 + 10 + f_idx)
        zf = np.empty((n_bc_per_face, 3), dtype=np.float64)
        if fname in ("left", "right"):
            zf[:, 0] = 0.0 if fname == "left" else lx_tilde
            zf[:, 1] = u_f[:, 0] * ly_tilde
            t_col = u_f[:, 1] ** (dir_t_power if fname == "left" else t_power)
            zf[:, 2] = np.clip(t_col, 1e-4 if fname == "left" else 1e-6, 1.0 - 1e-6)
            normal = np.array([-1.0 if fname == "left" else 1.0, 0.0], dtype=np.float64)
        else:
            zf[:, 0] = u_f[:, 0] * lx_tilde
            zf[:, 1] = 0.0 if fname == "bottom" else ly_tilde
            zf[:, 2] = u_f[:, 1]
            normal = np.array([0.0, -1.0 if fname == "bottom" else 1.0], dtype=np.float64)
        coords_f = zf[:, :2] * sc.L_ref
        t_f = zf[:, 2] * problem.t_max
        normals = np.repeat(normal[None, :], n_bc_per_face, axis=0)
        if bc.kind == "dirichlet":
            vals = _eval_bc_safe(bc, coords_f, t_f)
            z_dir_l.append(zf)
            tb_l.append((vals - sc.T_ref) / sc.Delta_T_ref)
        elif bc.kind == "neumann":
            vals = _eval_bc_safe(bc, coords_f, t_f)
            z_neu_l.append(zf)
            n_neu_l.append(normals)
            qin_l.append((sc.L_ref / (k * sc.Delta_T_ref)) * vals)
        else:
            vals = _eval_bc_safe(bc, coords_f, t_f)
            z_rob_l.append(zf)
            n_rob_l.append(normals)
            bi_l.append(np.full(n_bc_per_face, bc.h * sc.L_ref / k, dtype=np.float64))
            tinf_l.append((vals - sc.T_ref) / sc.Delta_T_ref)

    def _cat(parts: list[np.ndarray], cols: int) -> torch.Tensor:
        arr = np.concatenate(parts, axis=0) if parts else np.empty((0, cols), dtype=np.float64)
        return torch.from_numpy(arr.reshape(-1, cols) if arr.ndim == 1 else arr)

    return CollocationBatch(
        z_interior=torch.from_numpy(z_int),
        q_tilde_src=torch.from_numpy(q_tilde_src[:, None]),
        z_ic=torch.from_numpy(z_ic),
        theta_0=torch.from_numpy(theta_0[:, None]),
        z_dir=_cat(z_dir_l, 3),
        theta_b=_cat(tb_l, 1),
        z_neu=_cat(z_neu_l, 3),
        n_neu=_cat(n_neu_l, dim),
        q_tilde_in=_cat(qin_l, 1),
        z_rob=_cat(z_rob_l, 3),
        n_rob=_cat(n_rob_l, dim),
        bi_rob=_cat(bi_l, 1),
        theta_inf=_cat(tinf_l, 1),
    )


def train_candidate(
    name: str,
    model: nn.Module,
    batch_f64: CollocationBatch,
    prob: ProblemSpec,
    cfg: PINNConfig,
    out_dir: Path,
) -> tuple[nn.Module, list[dict[str, float]], dict[str, Any]]:
    """Train candidate model on GPU with TF32 off (Adam cosine + float64 L-BFGS)."""
    enforce_tf32_off()
    set_seed(cfg.seed)
    dev = resolve_device("cuda")
    sc = prob.compute_scaling()
    batch = batch_f64.to(dev, torch.float32)

    init_sha = _state_dict_sha256(model)  # type: ignore[arg-type]
    model = model.to(device=dev, dtype=torch.float32)
    torch.cuda.reset_peak_memory_stats(dev)

    opt = torch.optim.Adam(model.parameters(), lr=cfg.lr)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=cfg.adam_steps, eta_min=cfg.eta_min)
    history: list[dict[str, float]] = []

    torch.cuda.synchronize(dev)
    t0 = time.perf_counter()
    model.train()
    for step in range(1, cfg.adam_steps + 1):
        opt.zero_grad(set_to_none=True)
        loss, comps = compute_pinn_losses(model, batch, sc.Fo_max, cfg)  # type: ignore[arg-type]
        if step == 1 or step % cfg.log_interval == 0 or step == cfg.adam_steps:
            if not torch.isfinite(loss):
                raise FloatingPointError(f"{name}: non-finite loss at Adam step {step}")
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=cfg.grad_clip_norm)
        opt.step()
        sched.step()
        if step == 1 or step % cfg.log_interval == 0 or step == cfg.adam_steps:
            torch.cuda.synchronize(dev)
            history.append(
                {"step": float(step), "stage": 1.0, "elapsed_s": time.perf_counter() - t0, **{k: float(v.detach().cpu()) for k, v in comps.items()}}
            )
    torch.cuda.synchronize(dev)
    adam_s = time.perf_counter() - t0

    # Stage 2: float64 L-BFGS polish
    model = model.to(dtype=torch.float64)
    batch_f64_dev = batch_f64.to(dev, torch.float64)
    lbfgs = torch.optim.LBFGS(
        model.parameters(),
        lr=1.0,
        max_iter=cfg.lbfgs_max_iter,
        history_size=50,
        line_search_fn="strong_wolfe",
        tolerance_grad=1e-7,
        tolerance_change=1e-9,
    )
    t_lb0 = time.perf_counter()
    lbfgs_evals = [0]

    def _closure() -> torch.Tensor:
        lbfgs.zero_grad(set_to_none=True)
        l_tot, _ = compute_pinn_losses(model, batch_f64_dev, sc.Fo_max, cfg)  # type: ignore[arg-type]
        l_tot.backward()
        lbfgs_evals[0] += 1
        return l_tot

    lbfgs.step(_closure)
    torch.cuda.synchronize(dev)
    lbfgs_s = time.perf_counter() - t_lb0

    _, fcomps = compute_pinn_losses(model, batch_f64_dev, sc.Fo_max, cfg, create_graph=False)  # type: ignore[arg-type]
    final_losses = {k: float(v.detach().cpu()) for k, v in fcomps.items()}
    history.append({"step": float(cfg.adam_steps + lbfgs_evals[0]), "stage": 2.0, "elapsed_s": adam_s + lbfgs_s, **final_losses})

    vram_mb = float(torch.cuda.max_memory_allocated(dev) / (1024.0 * 1024.0))
    out_dir.mkdir(parents=True, exist_ok=True)
    torch.save({k: v.detach().cpu() for k, v in model.state_dict().items()}, out_dir / "model.pt")
    (out_dir / "history.json").write_text(json.dumps(history, indent=2), encoding="utf-8")
    manifest = {
        "candidate_name": name,
        "case": prob.case_manifest(),
        "pinn_config": cfg.model_dump(),
        "init_weights_sha256": init_sha,
        "final_model_dtype": "torch.float64",
        "device": "cuda",
        "allow_tf32": False,
        "adam_elapsed_s": adam_s,
        "lbfgs_elapsed_s": lbfgs_s,
        "total_elapsed_s": adam_s + lbfgs_s,
        "peak_cuda_memory_mb": vram_mb,
        "final_losses": final_losses,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return model, history, manifest


def evaluate_candidate_full(
    name: str,
    model: nn.Module,
    prob: ProblemSpec,
    cfg: PINNConfig,
    ref_T: np.ndarray,
    dU_ref: np.ndarray,
    out_dir: Path,
    history: list[dict[str, float]] | None = None,
) -> dict[str, Any]:
    """Evaluate any model cleanly on the identical canonical grid, reference solver, and conservation gates."""
    param = next(model.parameters())
    dev, dt = param.device, param.dtype
    eval_res = evaluate_pinn_against_reference(model, prob, config=cfg, nt=101)  # type: ignore[arg-type]
    conv = audit_pinn_energy_convergence(model, prob, nt_levels=(101, 201, 401))  # type: ignore[arg-type]

    x, y, t = eval_res.x, eval_res.y, eval_res.t
    assert y is not None
    Tp = eval_res.T_pinn
    err = Tp - ref_T
    # Stored energy diagnostics at t=10 s (idx=1) and t=1000 s (idx=100)
    eb_full = eval_res.full_interval_energy_balance
    assert eb_full is not None
    dU_p = eb_full.delta_U
    du_10_rel = float((dU_p[1] - dU_ref[1]) / dU_ref[1])
    du_1000_rel = float((dU_p[-1] - dU_ref[-1]) / dU_ref[-1])

    # Left wall flux at t=10 s (W/m) & excluded t=0 relL2
    dT_dn = _eval_boundary_normal_derivs(model, prob, x, t, y, dev, dt)  # type: ignore[arg-type]
    wy = np.ones(len(y)) * (y[1] - y[0])
    wy[0] *= 0.5
    wy[-1] *= 0.5
    q_left = prob.material.k * (dT_dn["left"] @ wy)
    rel_l2_excl_t0 = float(np.linalg.norm(err[1:]) / np.linalg.norm(ref_T[1:] - 300.0))

    if history is not None:
        save_prediction_fields_npz(eval_res, prob, out_dir / "fields.npz", checkpoint_path=out_dir / "model.pt")
        plot_pinn_diagnostics(eval_res, history, out_dir)

    summary = {
        "name": name,
        "relL2_dT": eval_res.error_metrics.relative_l2_delta_t,
        "relL2_excl_t0": rel_l2_excl_t0,
        "mae": eval_res.error_metrics.mae,
        "rmse": eval_res.error_metrics.rmse,
        "l_inf_global": eval_res.error_metrics.l_inf,
        "ic_max_abs_err_t0": float(np.max(np.abs(err[0]))),
        "ic_rmse_t0": float(np.sqrt(np.mean(err[0] ** 2))),
        "T_min": float(Tp.min()),
        "max_err_t10": float(np.max(np.abs(err[1]))),
        "max_err_tge100": float(np.max(np.abs(err[10:]))),
        "dU_pinn_10s": float(dU_p[1]),
        "dU_ref_10s": float(dU_ref[1]),
        "dU_rel_err_10s": du_10_rel,
        "dU_pinn_1000s": float(dU_p[-1]),
        "dU_ref_1000s": float(dU_ref[-1]),
        "dU_rel_err_1000s": du_1000_rel,
        "q_in_left_10s_Wm": float(q_left[1]),
        "q_left_post_step_J": eval_res.q_bdry_by_face["left"],
        "q_left_full_J": eval_res.full_interval_q_bdry_by_face["left"],
        "boundary_flux_rmse": eval_res.boundary_flux_rmse,
        "energy_convergence": conv,
        "converged_epsE_nt401": conv["gated_value"],
        "epsE_nt101": eval_res.energy_balance.max_imbalance,
        "energy_imbalance_fixed_scale_max": eval_res.energy_imbalance_fixed_scale_max,
        "delta_u_vs_ref_max_rel": eval_res.delta_u_vs_ref_max_rel,
        "heldout_pde_mse": eval_res.heldout_residuals["pde"],
        "heldout_ic_mse": eval_res.heldout_residuals["ic"],
        "heldout_bc_mse": eval_res.heldout_residuals["bc"],
    }
    (out_dir / "task004F6_metrics.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    enforce_tf32_off()
    prob = get_canonical_case("Case-2B")
    sc = prob.compute_scaling()
    dev = resolve_device("cuda")
    x = np.linspace(0.0, prob.Lx, 101, dtype=np.float64)
    y = np.linspace(0.0, float(prob.Ly), 101, dtype=np.float64)
    t = np.linspace(0.0, prob.t_max, 101, dtype=np.float64)
    ref_T = solve_reference(prob, nx=101, ny=101, nt=201).T[::2]
    dU_ref = audit_energy_conservation(prob, x, t, ref_T, y=y).delta_U

    here = Path(__file__).resolve().parent
    out_root = here / "outputs" / "candidates_task004F6"
    out_root.mkdir(parents=True, exist_ok=True)
    all_results: list[dict[str, Any]] = []

    # 1. Re-evaluate preserved p=1.0 (active canonical) & p=1.5 cleanly without touching source folders
    for label, dpath in (
        ("canonical_p1.0", here / "outputs" / "Case-2B"),
        ("candidate_p1.5", here / "outputs" / "candidates_task004F5" / "Case-2B_p15"),
    ):
        man = json.loads((dpath / "manifest.json").read_text(encoding="utf-8"))
        cfg = PINNConfig(**man["pinn_config"])
        dt = torch.float64 if man.get("final_model_dtype") == "torch.float64" else torch.float32
        net = HeatPINN(2, cfg.hidden_layers, cfg.activation)
        net.load_state_dict(torch.load(dpath / "model.pt", map_location="cpu", weights_only=True))
        net = net.to(device=dev, dtype=dt)
        eval_out = out_root / label
        eval_out.mkdir(parents=True, exist_ok=True)
        all_results.append(evaluate_candidate_full(label, net, prob, cfg, ref_T, dU_ref, eval_out))

    # 2. Candidate C1: Pure Modified MLP + Spatio-Temporal Wall/Startup Grading + IC Rebalancing
    cfg_c1 = PINNConfig.for_problem(
        prob, n_interior=20480, n_ic=2048, n_bc_per_face=1024, w_pde=2.0, w_ic=20.0, w_bc=5.0, adam_steps=5000, lbfgs_max_iter=300, log_interval=1000
    )
    b_c1 = sample_spatiotemporal_graded_batch(prob, cfg_c1.n_interior, cfg_c1.n_ic, cfg_c1.n_bc_per_face, seed=cfg_c1.seed)
    m_c1, h_c1, _ = train_candidate("C1_modmlp_spatiotemporal", ModifiedHeatPINN(2, cfg_c1.hidden_layers, cfg_c1.activation), b_c1, prob, cfg_c1, out_root / "C1_modmlp_spatiotemporal")
    all_results.append(evaluate_candidate_full("C1_modmlp_spatiotemporal", m_c1, prob, cfg_c1, ref_T, dU_ref, out_root / "C1_modmlp_spatiotemporal", h_c1))

    # 3. Candidate C2: Diffusion-Scaled Boundary-Layer Feature MLP (no step amplitude hardcoded)
    cfg_c2 = PINNConfig.for_problem(
        prob, n_interior=20480, n_ic=2048, n_bc_per_face=1024, w_pde=2.0, w_ic=15.0, w_bc=10.0, adam_steps=5000, lbfgs_max_iter=300, log_interval=1000
    )
    b_c2 = sample_spatiotemporal_graded_batch(prob, cfg_c2.n_interior, cfg_c2.n_ic, cfg_c2.n_bc_per_face, seed=cfg_c2.seed)
    m_c2, h_c2, _ = train_candidate("C2_bl_similarity_features", BLSimilarityHeatPINN(sc.Fo_max, 2, cfg_c2.hidden_layers, cfg_c2.activation), b_c2, prob, cfg_c2, out_root / "C2_bl_similarity_features")
    all_results.append(evaluate_candidate_full("C2_bl_similarity_features", m_c2, prob, cfg_c2, ref_T, dU_ref, out_root / "C2_bl_similarity_features", h_c2))

    # 4. Candidate C3: Analytical Step-Singularity Decomposition (erfc wall layer + smooth HeatPINN residual)
    cfg_c3 = PINNConfig.for_problem(
        prob, n_interior=16384, n_ic=1024, n_bc_per_face=512, w_pde=1.0, w_ic=5.0, w_bc=5.0, adam_steps=5000, lbfgs_max_iter=300, log_interval=1000
    )
    b_c3 = sample_collocation_batch(prob, cfg_c3.n_interior, cfg_c3.n_ic, cfg_c3.n_bc_per_face, seed=cfg_c3.seed, scaling=sc, t_power=1.0)
    m_c3, h_c3, _ = train_candidate("C3_erfc_step_lifted", StepLiftedHeatPINN(sc.Fo_max, 0.5, 2, cfg_c3.hidden_layers, cfg_c3.activation), b_c3, prob, cfg_c3, out_root / "C3_erfc_step_lifted")
    all_results.append(evaluate_candidate_full("C3_erfc_step_lifted", m_c3, prob, cfg_c3, ref_T, dU_ref, out_root / "C3_erfc_step_lifted", h_c3))

    (out_root / "comparison_summary.json").write_text(json.dumps(all_results, indent=2), encoding="utf-8")
    for r in all_results:
        print(
            f"[{r['name']:26s}] relL2={r['relL2_dT']:.5f} Linf={r['l_inf_global']:.2f}K "
            f"IC_Linf={r['ic_max_abs_err_t0']:.2f}K dU10={r['dU_rel_err_10s']:+.2%} "
            f"dU1000={r['dU_rel_err_1000s']:+.2%} epsE401={r['converged_epsE_nt401']:.5f} "
            f"PDE={r['heldout_pde_mse']:.2e}"
        )


if __name__ == "__main__":
    main()
