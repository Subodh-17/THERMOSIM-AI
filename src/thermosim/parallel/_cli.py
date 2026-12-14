"""Isolated OS subprocess worker CLI for parallel prediction and training benchmarks."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import time
from typing import Any

# Configure BLAS/OMP threads strictly prior to importing NumPy/PyTorch in fresh subprocess
def _preconfigure_env(threads: int) -> None:
    os.environ["OMP_NUM_THREADS"] = str(threads)
    os.environ["MKL_NUM_THREADS"] = str(threads)
    os.environ["OPENBLAS_NUM_THREADS"] = str(threads)
    os.environ["NUMEXPR_NUM_THREADS"] = str(threads)


def _run_prediction_worker(payload: dict[str, Any]) -> dict[str, Any]:
    import numpy as np
    import torch
    from thermosim.physics import get_canonical_case
    from thermosim.pinn.config import PINNConfig, enforce_tf32_off
    from thermosim.pinn.model import HeatPINN
    from thermosim.parallel.prediction import (
        MPPredictionPool,
        predict_cuda_gpu,
        predict_seq_cpu,
        predict_thread_cpu,
    )

    enforce_tf32_off()
    mode: str = payload["mode"]
    case_id: str = payload["case_id"]
    ckpt_dir = Path(payload["checkpoint_dir"])
    manifest = json.loads((ckpt_dir / "manifest.json").read_text(encoding="utf-8"))
    cfg = PINNConfig(**manifest["pinn_config"])
    prob = get_canonical_case(case_id)

    t_load0 = time.perf_counter()
    model = HeatPINN(prob.dimension, cfg.hidden_layers, cfg.activation).eval()
    ckpt_bytes = (ckpt_dir / "model.pt").read_bytes()
    import hashlib
    ckpt_sha = hashlib.sha256(ckpt_bytes).hexdigest()
    state = torch.load(ckpt_dir / "model.pt", map_location="cpu", weights_only=True)
    model.load_state_dict({k: v.to(torch.float32) for k, v in state.items()})
    model_load_s = time.perf_counter() - t_load0

    # Deterministic dense grid coordinates
    sc = prob.compute_scaling()
    nx = int(payload["nx"])
    nt = int(payload["nt"])
    x = np.linspace(0.0, prob.Lx, nx, dtype=np.float64)
    t = np.linspace(0.0, prob.t_max, nt, dtype=np.float64)
    if prob.dimension == 1:
        T_m, X_m = np.meshgrid(t / prob.t_max, x / sc.L_ref, indexing="ij")
        z_grid = np.column_stack([X_m.reshape(-1), T_m.reshape(-1)]).astype(np.float32)
    else:
        ny = int(payload["ny"])
        y = np.linspace(0.0, float(prob.Ly), ny, dtype=np.float64)
        T_m, X_m, Y_m = np.meshgrid(t / prob.t_max, x / sc.L_ref, y / sc.L_ref, indexing="ij")
        z_grid = np.column_stack([X_m.reshape(-1), Y_m.reshape(-1), T_m.reshape(-1)]).astype(np.float32)

    workers = int(payload["workers"])
    p_core_only = bool(payload.get("p_core_only", True))
    repeats = int(payload["repeats"])
    batch_size = int(payload.get("batch_size", 524288))
    chunk_size = int(payload.get("chunk_size", 65536))
    tel_int = float(payload.get("telemetry_interval_s", 0.05))

    startup_s = 0.0
    warm_comp: list[float] = []
    warm_e2e: list[float] = []
    last_res = None

    if mode == "seq_cpu":
        cold = predict_seq_cpu(model, z_grid, chunk_size=chunk_size, telemetry_interval_s=tel_int)
        for _ in range(repeats):
            r = predict_seq_cpu(model, z_grid, chunk_size=chunk_size, telemetry_interval_s=tel_int)
            warm_comp.append(r.compute_elapsed_s)
            warm_e2e.append(r.e2e_elapsed_s)
            last_res = r
    elif mode == "thread_cpu":
        cold = predict_thread_cpu(model, z_grid, num_workers=workers, p_core_only=p_core_only, chunk_size=chunk_size, telemetry_interval_s=tel_int)
        for _ in range(repeats):
            r = predict_thread_cpu(model, z_grid, num_workers=workers, p_core_only=p_core_only, chunk_size=chunk_size, telemetry_interval_s=tel_int)
            warm_comp.append(r.compute_elapsed_s)
            warm_e2e.append(r.e2e_elapsed_s)
            last_res = r
    elif mode == "mp_cpu":
        with MPPredictionPool(model, n_points=z_grid.shape[0], num_workers=workers, chunk_size=chunk_size) as pool:
            startup_s = pool.startup_elapsed_s
            cold = pool.predict(z_grid, telemetry_interval_s=tel_int)
            for _ in range(repeats):
                r = pool.predict(z_grid, telemetry_interval_s=tel_int)
                warm_comp.append(r.compute_elapsed_s)
                warm_e2e.append(r.e2e_elapsed_s)
                last_res = r
    elif mode == "cuda_gpu":
        # Cold run initializes CUDA context + loads model once; warm trials time steady state cleanly
        cold = predict_cuda_gpu(model, z_grid, batch_size=batch_size, telemetry_interval_s=tel_int)
        for _ in range(repeats):
            r = predict_cuda_gpu(model, z_grid, batch_size=batch_size, telemetry_interval_s=tel_int)
            warm_comp.append(r.compute_elapsed_s)
            warm_e2e.append(r.e2e_elapsed_s)
            last_res = r
    else:
        raise ValueError(f"Unknown prediction mode: {mode}")

    assert last_res is not None
    theta_out_path = Path(payload["theta_out_npy"])
    theta_out_path.parent.mkdir(parents=True, exist_ok=True)
    np.save(theta_out_path, last_res.theta)

    tel = last_res.telemetry
    return {
        "mode": mode,
        "checkpoint_sha256": ckpt_sha,
        "workers": last_res.workers,
        "cpu_threads": last_res.torch_num_threads,
        "affinity_ids": last_res.affinity_ids,
        "n_points": last_res.n_points,
        "startup_elapsed_s": startup_s,
        "model_load_elapsed_s": model_load_s,
        "transfer_elapsed_s": last_res.transfer_elapsed_s,
        "cold_compute_s": cold.compute_elapsed_s,
        "cold_e2e_s": cold.e2e_elapsed_s + (startup_s if mode == "mp_cpu" else 0.0),
        "warm_compute_s": warm_comp,
        "warm_e2e_s": warm_e2e,
        "telemetry": {
            "cpu_util_pct_mean": tel.cpu_util_pct_mean,
            "cpu_util_pct_max": tel.cpu_util_pct_max,
            "peak_ram_rss_mb": tel.peak_ram_rss_mb,
            "gpu_util_pct_mean": tel.gpu_util_pct_mean,
            "gpu_util_pct_max": tel.gpu_util_pct_max,
            "peak_vram_allocated_mb": tel.peak_vram_allocated_mb,
            "peak_vram_reserved_mb": tel.peak_vram_reserved_mb,
            "unavailable_metrics": tel.unavailable_metrics,
        },
        "theta_out_npy": str(theta_out_path),
    }


def _run_training_worker(payload: dict[str, Any]) -> dict[str, Any]:
    import hashlib
    import torch
    from thermosim.physics import get_canonical_case
    from thermosim.pinn.config import PINNConfig, enforce_tf32_off
    from thermosim.pinn.evaluate import evaluate_pinn_against_reference
    from thermosim.parallel.training import train_cuda_gpu, train_ddp_cpu, train_seq_cpu

    enforce_tf32_off()
    mode: str = payload["mode"]
    case_id: str = payload["case_id"]
    prob = get_canonical_case(case_id)
    cfg = PINNConfig(**payload["pinn_config"])
    workers = int(payload.get("workers", 1))
    p_core_only = bool(payload.get("p_core_only", True))
    repeats = int(payload.get("repeats", 1))
    tel_int = float(payload.get("telemetry_interval_s", 0.05))

    def _run_once():
        if mode == "train_seq_cpu":
            return train_seq_cpu(prob, cfg, telemetry_interval_s=tel_int)
        if mode == "train_ddp_cpu":
            return train_ddp_cpu(prob, cfg, world_size=workers, threads_per_worker=1, p_core_only=p_core_only, telemetry_interval_s=tel_int)
        if mode == "train_cuda_gpu":
            return train_cuda_gpu(prob, cfg, telemetry_interval_s=tel_int)
        raise ValueError(f"Unknown training mode: {mode}")

    # Cold run (Trial 0) plus warm steady-state repeats
    cold = _run_once()
    warm_comp: list[float] = []
    warm_e2e: list[float] = []
    final_res = cold
    if repeats <= 1:
        warm_comp = [cold.train_elapsed_s]
        warm_e2e = [cold.total_elapsed_s]
    else:
        for _ in range(repeats):
            r = _run_once()
            warm_comp.append(r.train_elapsed_s)
            warm_e2e.append(r.total_elapsed_s)
            final_res = r

    # Scientific evaluation on identical validation grid
    eval_res = evaluate_pinn_against_reference(final_res.model, prob, config=cfg, nt=101)
    ckpt_out = Path(payload["model_out_pt"])
    ckpt_out.parent.mkdir(parents=True, exist_ok=True)
    torch.save(final_res.model.state_dict(), ckpt_out)
    ckpt_sha = hashlib.sha256(ckpt_out.read_bytes()).hexdigest()

    tel = final_res.telemetry
    return {
        "mode": mode,
        "checkpoint_sha256": ckpt_sha,
        "workers": final_res.workers,
        "cpu_threads": final_res.torch_num_threads,
        "affinity_ids": final_res.affinity_ids,
        "init_weights_sha256": final_res.init_weights_sha256,
        "startup_elapsed_s": final_res.startup_elapsed_s,
        "cold_compute_s": cold.train_elapsed_s,
        "cold_e2e_s": cold.total_elapsed_s,
        "warm_compute_s": warm_comp,
        "warm_e2e_s": warm_e2e,
        "telemetry": {
            "cpu_util_pct_mean": tel.cpu_util_pct_mean,
            "cpu_util_pct_max": tel.cpu_util_pct_max,
            "peak_ram_rss_mb": tel.peak_ram_rss_mb,
            "gpu_util_pct_mean": tel.gpu_util_pct_mean,
            "gpu_util_pct_max": tel.gpu_util_pct_max,
            "peak_vram_allocated_mb": tel.peak_vram_allocated_mb,
            "peak_vram_reserved_mb": tel.peak_vram_reserved_mb,
            "unavailable_metrics": tel.unavailable_metrics,
        },
        "eval_metrics": {
            "relative_l2_delta_t": eval_res.error_metrics.relative_l2_delta_t,
            "mae": eval_res.error_metrics.mae,
            "rmse": eval_res.error_metrics.rmse,
            "l_inf": eval_res.error_metrics.l_inf,
            "heldout_pde_mse": eval_res.heldout_residuals["pde"],
            "heldout_ic_mse": eval_res.heldout_residuals["ic"],
            "heldout_bc_mse": eval_res.heldout_residuals["bc"],
            "max_energy_imbalance": eval_res.energy_balance.max_imbalance,
            "full_interval_max_energy_imbalance": eval_res.full_interval_max_energy_imbalance,
            "energy_window_note": eval_res.energy_window_note,
        },
        "optimizer_note": final_res.optimizer_note,
        "model_out_pt": str(ckpt_out),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Isolated parallel benchmark subprocess worker")
    parser.add_argument("--payload-json", required=True)
    parser.add_argument("--result-json", required=True)
    args = parser.parse_args()

    payload = json.loads(Path(args.payload_json).read_text(encoding="utf-8"))
    _preconfigure_env(int(payload.get("pre_env_threads", 1)))

    kind = payload["kind"]
    out = _run_prediction_worker(payload) if kind == "prediction" else _run_training_worker(payload)
    Path(args.result_json).write_text(json.dumps(out, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
