"""Reproducible multi-seed XPINN/cPINN vs single-domain HeatPINN validation (Case-0).

Addresses benchmark fairness caveats:
- Explicit CUDA warmup before timing either model.
- Multi-seed runs (42, 43, 44) with alternating execution order.
- Matched interior (1,024), IC (128), and BC (128 per end) collocation budgets.
- Matched end-to-end inference timing (NumPy grid -> meshgrid -> H2D -> forward -> D2H).
- Reports mean and sample std across seeds; keeps original single-seed baseline context.
"""

from __future__ import annotations

import json
from pathlib import Path
import time

import numpy as np
import torch

from thermosim.physics import audit_energy_conservation, compute_error_metrics, make_case_0
from thermosim.pinn.config import enforce_tf32_off, resolve_device, set_seed
from thermosim.pinn.domain_decomp import DomainDecompConfig, train_domain_decomposed_pinn
from thermosim.pinn.model import HeatPINN
from thermosim.reference import evaluate_analytical


def _cuda_warmup(device: torch.device) -> None:
    if device.type != "cuda":
        return
    a = torch.randn(128, 128, device=device, dtype=torch.float64, requires_grad=True)
    b = (a @ a.T).sum()
    b.backward()
    torch.cuda.synchronize()


def _run_single_domain_matched(
    case0,
    *,
    seed: int,
    adam_steps: int,
    lbfgs_max_iter: int,
    nx: int = 101,
    nt: int = 101,
) -> dict:
    """Matched single-domain HeatPINN trained with identical float64 Adam+L-BFGS protocol."""
    enforce_tf32_off()
    set_seed(seed)
    device = resolve_device("auto")
    dtype = torch.float64
    model = HeatPINN(dimension=1, hidden_layers=(48, 48, 48)).to(device=device, dtype=dtype)
    scaling = case0.compute_scaling()
    fo_max = float(scaling.Fo_max)

    eng2 = torch.quasirandom.SobolEngine(dimension=2, scramble=True, seed=seed + 100)
    pts = eng2.draw(1024).to(device=device, dtype=dtype)
    eng1 = torch.quasirandom.SobolEngine(dimension=1, scramble=True, seed=seed + 200)
    x_ic = eng1.draw(128).to(device=device, dtype=dtype)
    th_ic = torch.sin(np.pi * x_ic)
    t_bc = torch.quasirandom.SobolEngine(dimension=1, scramble=True, seed=seed + 300).draw(128).to(device=device, dtype=dtype)

    def _loss() -> torch.Tensor:
        xi = pts[:, 0:1].detach().requires_grad_(True)
        ti = pts[:, 1:2].detach().requires_grad_(True)
        u = model(torch.cat([xi, ti], dim=1))
        ux = torch.autograd.grad(u, xi, torch.ones_like(u), create_graph=True, retain_graph=True)[0]
        uxx = torch.autograd.grad(ux, xi, torch.ones_like(ux), create_graph=True, retain_graph=True)[0]
        ut = torch.autograd.grad(u, ti, torch.ones_like(u), create_graph=True, retain_graph=True)[0]
        lp = torch.mean((ut - fo_max * uxx) ** 2)
        lic = torch.mean((model(torch.cat([x_ic, torch.zeros_like(x_ic)], dim=1)) - th_ic) ** 2)
        ul = model(torch.cat([torch.zeros_like(t_bc), t_bc], dim=1))
        ur = model(torch.cat([torch.ones_like(t_bc), t_bc], dim=1))
        lbc = 0.5 * (torch.mean(ul**2) + torch.mean(ur**2))
        return lp + 10.0 * lic + 10.0 * lbc

    if device.type == "cuda":
        torch.cuda.synchronize()
    t0 = time.perf_counter()
    opt = torch.optim.Adam(model.parameters(), lr=2e-3)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=adam_steps, eta_min=1e-4)
    for _ in range(adam_steps):
        opt.zero_grad(set_to_none=True)
        lv = _loss()
        lv.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
        opt.step()
        sched.step()
    lbfgs = torch.optim.LBFGS(
        model.parameters(),
        lr=1.0,
        max_iter=lbfgs_max_iter,
        history_size=50,
        line_search_fn="strong_wolfe",
    )

    def _cl():
        lbfgs.zero_grad(set_to_none=True)
        lv = _loss()
        lv.backward()
        return lv

    lbfgs.step(_cl)
    final_loss = float(_loss().detach().cpu().item())
    if device.type == "cuda":
        torch.cuda.synchronize()
    train_s = time.perf_counter() - t0

    x_grid = np.linspace(0.0, float(case0.Lx), nx, dtype=np.float64)
    t_grid = np.linspace(0.0, float(case0.t_max), nt, dtype=np.float64)
    T_ref = evaluate_analytical(case0, x_grid, t_grid)

    # Matched end-to-end inference timing (meshgrid + H2D + forward + D2H)
    if device.type == "cuda":
        torch.cuda.synchronize()
    t0_inf = time.perf_counter()
    tt, xx = np.meshgrid(t_grid / float(case0.t_max), x_grid / float(case0.Lx), indexing="ij")
    z = torch.tensor(np.stack([xx.ravel(), tt.ravel()], axis=1), device=device, dtype=dtype)
    with torch.inference_mode():
        T_pred = model(z).detach().cpu().numpy().reshape(nt, nx)
    if device.type == "cuda":
        torch.cuda.synchronize()
    inf_s = time.perf_counter() - t0_inf

    err = compute_error_metrics(T_pred, T_ref, t_base=float(scaling.T_base))
    energy = audit_energy_conservation(case0, x_grid, t_grid, T_pred)
    pts_h = torch.quasirandom.SobolEngine(dimension=2, scramble=True, seed=seed + 10000).draw(512).to(device=device, dtype=dtype)
    xh = pts_h[:, 0:1].detach().requires_grad_(True)
    th = pts_h[:, 1:2].detach().requires_grad_(True)
    uh = model(torch.cat([xh, th], dim=1))
    uxh = torch.autograd.grad(uh, xh, torch.ones_like(uh), create_graph=True, retain_graph=True)[0]
    uxxh = torch.autograd.grad(uxh, xh, torch.ones_like(uxh), create_graph=True, retain_graph=True)[0]
    uth = torch.autograd.grad(uh, th, torch.ones_like(uh), create_graph=True, retain_graph=True)[0]
    pde_mse = float(torch.mean((uth - fo_max * uxxh) ** 2).detach().cpu().item())

    return {
        "seed": seed,
        "method": "single_domain_heatpinn_matched",
        "n_subdomains": 1,
        "total_params": int(sum(p.numel() for p in model.parameters())),
        "device": str(device),
        "dtype": "float64",
        "grid_shape": [nt, nx],
        "training_time_s": float(train_s),
        "inference_time_s": float(inf_s),
        "final_loss": final_loss,
        "rel_l2_delta_t": float(err.relative_l2_delta_t),
        "mae": float(err.mae),
        "rmse": float(err.rmse),
        "l_inf": float(err.l_inf),
        "pde_residual_mse": pde_mse,
        "interface_temp_jump_rmse": None,
        "interface_temp_jump_max": None,
        "interface_flux_jump_rmse": None,
        "interface_flux_jump_max": None,
        "max_energy_imbalance": float(energy.max_imbalance),
        "final_energy_imbalance": float(energy.imbalance_ratio[-1]),
    }


def _summarize(rows: list[dict], keys: list[str]) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    for k in keys:
        vals = [float(r[k]) for r in rows if r.get(k) is not None]
        if not vals:
            continue
        arr = np.asarray(vals, dtype=np.float64)
        out[k] = {
            "mean": float(np.mean(arr)),
            "std": float(np.std(arr, ddof=1)) if arr.size > 1 else 0.0,
            "min": float(np.min(arr)),
            "max": float(np.max(arr)),
        }
    return out


def main() -> None:
    case0 = make_case_0()
    device = resolve_device("auto")
    _cuda_warmup(device)

    seeds = [42, 43, 44]
    adam_steps = 800
    lbfgs_max_iter = 100
    xpinn_rows: list[dict] = []
    single_rows: list[dict] = []

    for idx, seed in enumerate(seeds):
        cfg = DomainDecompConfig(
            n_subdomains=2,
            hidden_layers=(32, 32, 32),
            n_interior_per_sub=512,
            n_ic_per_sub=64,
            n_bc_per_end=128,
            n_interface_t=128,
            adam_steps=adam_steps,
            lbfgs_max_iter=lbfgs_max_iter,
            seed=seed,
            device="auto",
        )
        # Alternate execution order across seeds to eliminate order bias
        if idx % 2 == 0:
            _, xm = train_domain_decomposed_pinn(case0, cfg, nx_eval=101, nt_eval=101)
            xd = {"seed": seed, "order": "xpinn_first", **xm.to_dict()}
            sd = {"order": "single_second", **_run_single_domain_matched(case0, seed=seed, adam_steps=adam_steps, lbfgs_max_iter=lbfgs_max_iter)}
        else:
            sd = {"order": "single_first", **_run_single_domain_matched(case0, seed=seed, adam_steps=adam_steps, lbfgs_max_iter=lbfgs_max_iter)}
            _, xm = train_domain_decomposed_pinn(case0, cfg, nx_eval=101, nt_eval=101)
            xd = {"seed": seed, "order": "xpinn_second", **xm.to_dict()}
        xpinn_rows.append(xd)
        single_rows.append(sd)

    metric_keys = [
        "training_time_s",
        "inference_time_s",
        "final_loss",
        "rel_l2_delta_t",
        "mae",
        "rmse",
        "l_inf",
        "pde_residual_mse",
        "interface_temp_jump_rmse",
        "interface_temp_jump_max",
        "interface_flux_jump_rmse",
        "interface_flux_jump_max",
        "max_energy_imbalance",
        "final_energy_imbalance",
    ]
    out = {
        "case_id": "Case-0",
        "protocol": {
            "seeds": seeds,
            "cuda_warmup": True,
            "alternating_order": True,
            "adam_steps": adam_steps,
            "lbfgs_max_iter": lbfgs_max_iter,
            "n_interior_total": 1024,
            "n_ic_total": 128,
            "n_bc_per_end_matched": 128,
            "inference_timing_scope": "end_to_end_numpy_meshgrid_h2d_forward_d2h",
            "flux_loss_normalized_by_k_ref": True,
        },
        "environment": {
            "torch": torch.__version__,
            "cuda_available": torch.cuda.is_available(),
            "gpu_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
            "allow_tf32": False,
        },
        "xpinn_cpinn_2sub_summary": _summarize(xpinn_rows, metric_keys),
        "single_domain_matched_summary": _summarize(single_rows, metric_keys),
        "xpinn_cpinn_2sub_runs": xpinn_rows,
        "single_domain_matched_runs": single_rows,
    }
    out_path = Path("reports/production/xpinn_cpinn_case0_validation.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out["xpinn_cpinn_2sub_summary"], indent=2))
    print(json.dumps(out["single_domain_matched_summary"], indent=2))


if __name__ == "__main__":
    main()
