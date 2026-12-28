"""PINN training loop (Adam cosine decay + optional float64 L-BFGS polish) and reproducibility."""

from __future__ import annotations

import hashlib
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import numpy as np
import torch

from thermosim.physics.problem import ProblemSpec
from .config import PINNConfig, enforce_tf32_off, resolve_device, set_seed
from .losses import compute_pinn_losses
from .model import PINNModel, StepLiftedHeatPINN, build_pinn_model
from .sampling import sample_collocation_batch


@dataclass
class PINNTrainResult:
    """Trained PINN model, loss history, timing, and hardware telemetry."""

    model: PINNModel
    config: PINNConfig
    history: list[dict[str, float]]
    adam_elapsed_s: float
    lbfgs_elapsed_s: float
    total_elapsed_s: float
    device: str
    peak_cuda_memory_mb: float
    final_losses: dict[str, float]
    used_lbfgs: bool
    manifest: dict[str, Any]


def _sync_if_cuda(device: torch.device) -> None:
    if device.type == "cuda":
        torch.cuda.synchronize(device)


def _state_dict_sha256(model: PINNModel) -> str:
    h = hashlib.sha256()
    for k, v in model.state_dict().items():
        h.update(k.encode("utf-8"))
        h.update(v.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()


def train_pinn(
    problem: ProblemSpec,
    config: PINNConfig | None = None,
    output_dir: str | Path | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> PINNTrainResult:
    """Train dimensionless HeatPINN on ProblemSpec with reproducible seeding and TF32 off."""
    cfg = config or PINNConfig.for_problem(problem)
    enforce_tf32_off()
    set_seed(cfg.seed)
    device = resolve_device(cfg.device)
    base_dtype = torch.float32 if cfg.dtype == "float32" else torch.float64

    scaling = problem.compute_scaling()
    batch_f64 = sample_collocation_batch(
        problem,
        n_interior=cfg.n_interior,
        n_ic=cfg.n_ic,
        n_bc_per_face=cfg.n_bc_per_face,
        seed=cfg.seed,
        scaling=scaling,
        t_power=cfg.t_sample_power,
    )
    batch = batch_f64.to(device=device, dtype=base_dtype)

    # Cross-device weight parity rule: initialize on CPU under seed, then transfer to target device
    model = build_pinn_model(problem.dimension, cfg, problem=problem)
    init_weights_sha256 = _state_dict_sha256(model)
    model = model.to(device=device, dtype=base_dtype)

    if device.type == "cuda":
        torch.cuda.reset_peak_memory_stats(device)

    optimizer = torch.optim.Adam(model.parameters(), lr=cfg.lr)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
        optimizer, T_max=cfg.adam_steps, eta_min=cfg.eta_min
    )

    history: list[dict[str, float]] = []
    _sync_if_cuda(device)
    t_start = time.perf_counter()

    model.train()
    last_components: dict[str, torch.Tensor] = {}
    for step in range(1, cfg.adam_steps + 1):
        if cancel_check is not None and cancel_check():
            raise InterruptedError("Simulation cancelled by request.")
        optimizer.zero_grad(set_to_none=True)
        total, comps = compute_pinn_losses(model, batch, scaling.Fo_max, cfg)
        if not torch.isfinite(total):
            raise FloatingPointError(f"Non-finite PINN loss encountered at Adam step {step}: {total}")
        total.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=cfg.grad_clip_norm)
        optimizer.step()
        scheduler.step()
        last_components = comps

        if step == 1 or step % cfg.log_interval == 0 or step == cfg.adam_steps:
            _sync_if_cuda(device)
            history.append(
                {
                    "step": float(step),
                    "stage": 1.0,
                    "elapsed_s": time.perf_counter() - t_start,
                    **{k: float(v.detach().cpu()) for k, v in comps.items()},
                }
            )

    _sync_if_cuda(device)
    adam_elapsed = time.perf_counter() - t_start

    # Decide Stage 2 float64 L-BFGS polish (grad clipping disabled)
    run_lbfgs = False
    if cfg.lbfgs_mode == "always":
        run_lbfgs = True
    elif cfg.lbfgs_mode == "auto":
        # Trigger Stage 2 L-BFGS only when physics RMS residual (PDE RMS, IC RMS, or BC RMS) exceeds threshold
        max_rms = max(
            float(last_components["pde_rms"].detach().cpu()),
            float(torch.sqrt(last_components["ic"]).detach().cpu()),
            float(torch.sqrt(last_components["bc"]).detach().cpu()),
        )
        run_lbfgs = max_rms > cfg.lbfgs_residual_threshold

    lbfgs_elapsed = 0.0
    if run_lbfgs:
        if cancel_check is not None and cancel_check():
            raise InterruptedError("Simulation cancelled by request.")
        _sync_if_cuda(device)
        t_lbfgs = time.perf_counter()
        model = model.to(dtype=torch.float64)
        batch_lbfgs = batch_f64.to(device=device, dtype=torch.float64)
        lbfgs = torch.optim.LBFGS(
            model.parameters(),
            lr=1.0,
            max_iter=cfg.lbfgs_max_iter,
            history_size=50,
            line_search_fn="strong_wolfe",
            tolerance_grad=1e-7,
            tolerance_change=1e-9,
        )
        lbfgs_evals = [0]

        def closure() -> torch.Tensor:
            if cancel_check is not None and cancel_check():
                raise InterruptedError("Simulation cancelled by request.")
            lbfgs.zero_grad(set_to_none=True)
            loss_val, _ = compute_pinn_losses(model, batch_lbfgs, scaling.Fo_max, cfg)
            if not torch.isfinite(loss_val):
                raise FloatingPointError(f"Non-finite PINN loss in L-BFGS eval {lbfgs_evals[0]}")
            loss_val.backward()
            lbfgs_evals[0] += 1
            return loss_val

        lbfgs.step(closure)
        _sync_if_cuda(device)
        lbfgs_elapsed = time.perf_counter() - t_lbfgs
        # Re-evaluate once at accepted final weights (excluding rejected Strong Wolfe trial probes)
        _, last_components = compute_pinn_losses(
            model, batch_lbfgs, scaling.Fo_max, cfg, create_graph=False
        )
        history.append(
            {
                "step": float(cfg.adam_steps + 1),
                "lbfgs_evals": float(lbfgs_evals[0]),
                "stage": 2.0,
                "elapsed_s": adam_elapsed + lbfgs_elapsed,
                **{k: float(v.detach().cpu()) for k, v in last_components.items()},
            }
        )

    peak_vram_mb = (
        torch.cuda.max_memory_allocated(device) / (1024.0 * 1024.0) if device.type == "cuda" else 0.0
    )
    total_elapsed = adam_elapsed + lbfgs_elapsed
    final_losses = {k: float(v.detach().cpu()) for k, v in last_components.items()}

    manifest: dict[str, Any] = {
        "case": problem.case_manifest(),
        "pinn_config": cfg.model_dump(),
        "step_lift_params": model.export_step_params() if isinstance(model, StepLiftedHeatPINN) else None,
        "init_weights_sha256": init_weights_sha256,
        "used_lbfgs": run_lbfgs,
        "final_model_dtype": str(next(model.parameters()).dtype),
        "device": str(device),
        "gpu_name": torch.cuda.get_device_name(device) if device.type == "cuda" else None,
        "allow_tf32": torch.backends.cuda.matmul.allow_tf32,
        "cudnn_allow_tf32": torch.backends.cudnn.allow_tf32 if torch.backends.cudnn.is_available() else None,
        "fp32_matmul_precision": torch.get_float32_matmul_precision(),
        "python_version": sys.version.split()[0],
        "torch_version": torch.__version__,
        "numpy_version": np.__version__,
        "adam_elapsed_s": adam_elapsed,
        "lbfgs_elapsed_s": lbfgs_elapsed,
        "total_elapsed_s": total_elapsed,
        "peak_cuda_memory_mb": peak_vram_mb,
        "final_losses": final_losses,
    }

    if output_dir is not None:
        out_path = Path(output_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        torch.save(model.state_dict(), out_path / "model.pt")
        (out_path / "history.json").write_text(json.dumps(history, indent=2), encoding="utf-8")
        (out_path / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    return PINNTrainResult(
        model=model,
        config=cfg,
        history=history,
        adam_elapsed_s=adam_elapsed,
        lbfgs_elapsed_s=lbfgs_elapsed,
        total_elapsed_s=total_elapsed,
        device=str(device),
        peak_cuda_memory_mb=peak_vram_mb,
        final_losses=final_losses,
        used_lbfgs=run_lbfgs,
        manifest=manifest,
    )
