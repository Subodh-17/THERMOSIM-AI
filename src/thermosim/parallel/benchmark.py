"""Isolated-subprocess parallel prediction and training benchmark orchestrator."""

from __future__ import annotations

import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time
from typing import Any

import numpy as np
import psutil
import torch

from thermosim.physics import get_canonical_case
from thermosim.pinn.config import PINNConfig, enforce_tf32_off
from thermosim.pinn.evaluate import evaluate_pinn_against_reference
from thermosim.pinn.model import build_pinn_model, load_pinn_checkpoint
from .config import detect_cpu_topology
from .results import BenchmarkRecord, bootstrap_speedup_ci, summarize_timings

# A speedup is only reported as reliable when the sequential baseline repeats within this CV (audit F-04)
BASELINE_CV_LIMIT_PCT = 5.0


def _run_cli_subprocess(payload: dict[str, Any], work_dir: Path) -> dict[str, Any]:
    work_dir.mkdir(parents=True, exist_ok=True)
    req_path = work_dir / f"{payload['tag']}_payload.json"
    res_path = work_dir / f"{payload['tag']}_result.json"
    req_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    proc = subprocess.run(
        [sys.executable, "-m", "thermosim.parallel._cli", "--payload-json", str(req_path), "--result-json", str(res_path)],
        capture_output=True,
        text=True,
        check=False,
        timeout=1800,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Isolated benchmark subprocess failed for '{payload['tag']}' (rc={proc.returncode}):\n"
            f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    return json.loads(res_path.read_text(encoding="utf-8"))


def _power_state() -> dict[str, Any]:
    """Active Windows power plan and AC/battery state: both change CPU clocks and so every timing."""
    plan = None
    if sys.platform == "win32":
        try:
            plan = subprocess.run(
                ["powercfg", "/getactivescheme"], capture_output=True, text=True, timeout=10, check=False
            ).stdout.strip() or None
        except (OSError, subprocess.SubprocessError):
            plan = None
    bat = psutil.sensors_battery()
    return {
        "power_plan": plan,
        "on_ac_power": None if bat is None else bool(bat.power_plugged),
        "battery_pct": None if bat is None else float(bat.percent),
    }


def _speedup_reliability_note(seq_cv: float | None) -> str:
    if seq_cv is not None and seq_cv > BASELINE_CV_LIMIT_PCT:
        return f" [UNRELIABLE: sequential baseline CV {seq_cv:.1f}% > {BASELINE_CV_LIMIT_PCT:.0f}%]"
    return ""


def _host_env_summary() -> dict[str, Any]:
    topo = detect_cpu_topology()
    return {
        **_power_state(),
        "os": platform.platform(),
        "python": sys.version.split()[0],
        "torch": torch.__version__,
        "cuda_available": torch.cuda.is_available(),
        "gpu_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "physical_cores": topo.physical_cores,
        "logical_cores": topo.logical_cores,
        "p_core_physical_ids": list(topo.p_core_physical_ids),
    }


def run_prediction_benchmark_suite(
    case_id: str,
    checkpoint_dir: str | Path,
    nx: int,
    nt: int,
    ny: int | None = None,
    modes: tuple[tuple[str, int, bool], ...] = (
        ("seq_cpu", 1, False),
        ("thread_cpu", 8, True),
        ("thread_cpu", 16, False),
        ("mp_cpu", 4, False),
        ("mp_cpu", 8, False),
        ("cuda_gpu", 1, False),
    ),
    repeats: int = 5,
    batch_size: int = 524288,
    chunk_size: int = 65536,
    work_dir: str | Path | None = None,
) -> list[BenchmarkRecord]:
    """Run prediction modes in isolated fresh OS subprocesses on identical model & grid."""
    enforce_tf32_off()
    prob = get_canonical_case(case_id)
    ckpt = Path(checkpoint_dir)
    # Compute reference accuracy once on the canonical checkpoint
    ref_model, cfg, manifest = load_pinn_checkpoint(ckpt, problem=prob, device="cpu", dtype=torch.float32)
    eval_ref = evaluate_pinn_against_reference(ref_model, prob, config=cfg, nt=101)

    if prob.dimension == 2 and ny is None:
        raise ValueError(f"2D case '{case_id}' requires explicit ny grid dimension.")
    grid_shape = [nt, nx] if prob.dimension == 1 else [nt, nx, int(ny)]
    n_pts = int(np.prod(grid_shape))
    env_info = _host_env_summary()

    tmp_ctx = tempfile.TemporaryDirectory() if work_dir is None else None
    wdir = Path(work_dir) if work_dir is not None else Path(tmp_ctx.name)
    try:
        raw_outputs: list[tuple[tuple[str, int, bool], dict[str, Any]]] = []
        seq_theta: np.ndarray | None = None
        seq_compute_med: float | None = None
        seq_e2e_med: float | None = None
        seq_warm: list[float] = []

        for mode, workers, p_core in modes:
            if mode == "cuda_gpu" and not torch.cuda.is_available():
                continue
            tag = f"pred_{case_id}_{mode}_w{workers}_pcore{int(p_core)}"
            payload = {
                "kind": "prediction",
                "tag": tag,
                "mode": mode,
                "case_id": case_id,
                "checkpoint_dir": str(ckpt),
                "nx": nx,
                "ny": ny,
                "nt": nt,
                "workers": workers,
                "p_core_only": p_core,
                "repeats": repeats,
                "batch_size": batch_size,
                "chunk_size": chunk_size,
                "pre_env_threads": 1,
                "telemetry_interval_s": 0.05,
                "theta_out_npy": str(wdir / f"{tag}_theta.npy"),
            }
            res = _run_cli_subprocess(payload, wdir)
            raw_outputs.append(((mode, workers, p_core), res))
            theta_arr = np.load(res["theta_out_npy"])
            if theta_arr.shape != (n_pts,) or not np.all(np.isfinite(theta_arr)):
                raise RuntimeError(f"Invalid prediction output shape/finiteness for {tag}: {theta_arr.shape}")
            if mode == "seq_cpu":
                seq_theta = theta_arr
                seq_warm = list(res["warm_compute_s"])
                seq_compute_med = float(np.median(res["warm_compute_s"]))
                seq_e2e_med = float(np.median(res["warm_e2e_s"]))

        records: list[BenchmarkRecord] = []
        for (mode, workers, p_core), res in raw_outputs:
            theta_arr = np.load(res["theta_out_npy"])
            max_diff = float(np.max(np.abs(theta_arr - seq_theta))) if seq_theta is not None else None
            comp_stats = summarize_timings(res["cold_compute_s"], res["warm_compute_s"])
            e2e_stats = summarize_timings(res["cold_e2e_s"], res["warm_e2e_s"])
            sp_comp = (seq_compute_med / comp_stats.median_s) if seq_compute_med is not None else None
            sp_e2e = (seq_e2e_med / e2e_stats.median_s) if seq_e2e_med is not None else None
            eff = (sp_comp / workers * 100.0) if (sp_comp is not None and mode in ("thread_cpu", "mp_cpu") and workers >= 1) else None
            tel = res["telemetry"]
            note = (
                f"Single-process P-core pinned baseline affinity={res['affinity_ids']}"
                if mode == "seq_cpu"
                else (f"P-core affinity={res['affinity_ids']}" if p_core else f"Unpinned workers={workers}")
            )
            if mode == "cuda_gpu":
                note = f"RTX 5070 batched inference (batch={batch_size}, transfer_s={res['transfer_elapsed_s']:.4f})"
            if eff is not None and eff > 100.0:
                note += f" [ANOMALY: efficiency {eff:.1f}% > 100% — verify baseline parity]"
            seq_cv = summarize_timings(0.0, seq_warm).cv_pct if seq_warm else None
            note += _speedup_reliability_note(seq_cv)
            ci = bootstrap_speedup_ci(seq_warm, res["warm_compute_s"]) if seq_warm else None

            records.append(
                BenchmarkRecord(
                    category="prediction",
                    mode=f"{mode}_w{workers}{'_pcore' if p_core else ''}" if mode in ("thread_cpu", "mp_cpu") else mode,
                    case_id=case_id,
                    grid_shape=grid_shape,
                    n_points=n_pts,
                    model_arch=[prob.dimension + 1, *cfg.hidden_layers, 1],
                    dtype=cfg.dtype,
                    workers=res["workers"],
                    cpu_threads=res["cpu_threads"],
                    affinity_ids=res["affinity_ids"],
                    workload_steps=repeats,
                    startup_elapsed_s=float(res["startup_elapsed_s"]),
                    model_load_elapsed_s=float(res["model_load_elapsed_s"]),
                    transfer_elapsed_s=float(res["transfer_elapsed_s"]),
                    compute_timing=comp_stats,
                    e2e_timing=e2e_stats,
                    speedup_compute_vs_seq=sp_comp,
                    speedup_e2e_vs_seq=sp_e2e,
                    efficiency_compute_pct=eff,
                    cpu_util_pct_mean=tel["cpu_util_pct_mean"],
                    cpu_util_pct_max=tel["cpu_util_pct_max"],
                    peak_ram_rss_mb=float(tel["peak_ram_rss_mb"]),
                    gpu_util_pct_mean=tel["gpu_util_pct_mean"],
                    gpu_util_pct_max=tel["gpu_util_pct_max"],
                    peak_vram_allocated_mb=tel["peak_vram_allocated_mb"],
                    peak_vram_reserved_mb=tel["peak_vram_reserved_mb"],
                    unavailable_metrics=tel["unavailable_metrics"],
                    max_theta_diff_vs_seq=max_diff,
                    relative_l2_delta_t=eval_ref.error_metrics.relative_l2_delta_t,
                    mae=eval_ref.error_metrics.mae,
                    rmse=eval_ref.error_metrics.rmse,
                    l_inf=eval_ref.error_metrics.l_inf,
                    heldout_pde_mse=eval_ref.heldout_residuals["pde"],
                    heldout_ic_mse=eval_ref.heldout_residuals["ic"],
                    heldout_bc_mse=eval_ref.heldout_residuals["bc"],
                    max_energy_imbalance=eval_ref.energy_balance.max_imbalance,
                    seed=cfg.seed,
                    full_interval_max_energy_imbalance=eval_ref.full_interval_max_energy_imbalance,
                    energy_window_note=eval_ref.energy_window_note,
                    checkpoint_sha256=res.get("checkpoint_sha256", ""),
                    notes=note,
                    environment=env_info,
                    speedup_ci95_low=ci[0] if ci else None,
                    speedup_ci95_high=ci[1] if ci else None,
                    baseline_cv_pct=seq_cv,
                    model_type=cfg.model_type,
                )
            )
        return records
    finally:
        if tmp_ctx is not None:
            tmp_ctx.cleanup()


def _eval_model_theta_on_mesh(model_pt: Path, prob: Any, cfg: PINNConfig) -> np.ndarray:
    sc = prob.compute_scaling()
    m = build_pinn_model(prob.dimension, cfg, problem=prob).eval()
    state = torch.load(model_pt, map_location="cpu", weights_only=True)
    m.load_state_dict(
        {k: (v.to(torch.float32) if torch.is_floating_point(v) else v) for k, v in state.items()},
        strict=True,
    )
    x = np.linspace(0.0, prob.Lx, 51, dtype=np.float64)
    t = np.linspace(0.0, prob.t_max, 21, dtype=np.float64)
    if prob.dimension == 1:
        T_m, X_m = np.meshgrid(t / prob.t_max, x / sc.L_ref, indexing="ij")
        z = np.column_stack([X_m.reshape(-1), T_m.reshape(-1)]).astype(np.float32)
    else:
        y = np.linspace(0.0, float(prob.Ly), 51, dtype=np.float64)
        T_m, X_m, Y_m = np.meshgrid(t / prob.t_max, x / sc.L_ref, y / sc.L_ref, indexing="ij")
        z = np.column_stack([X_m.reshape(-1), Y_m.reshape(-1), T_m.reshape(-1)]).astype(np.float32)
    with torch.inference_mode():
        return m(torch.from_numpy(z)).squeeze(-1).numpy()


def run_training_benchmark_suite(
    case_id: str,
    pinn_config: PINNConfig,
    modes: tuple[tuple[str, int, bool], ...] = (
        ("train_seq_cpu", 1, False),
        ("train_ddp_cpu", 4, True),
        ("train_ddp_cpu", 8, True),
        ("train_cuda_gpu", 1, False),
    ),
    repeats: int = 1,
    rounds: int = 5,
    cooldown_s: float = 0.0,
    work_dir: str | Path | None = None,
) -> list[BenchmarkRecord]:
    """Interleaved training benchmark (audit F-04): `rounds` rounds, each running every mode once in a fresh
    subprocess (one cold + `repeats` warm runs), with the mode order rotated every round so thermal and
    power drift hits all modes alike. Speedup = median(seq warm) / median(mode warm), with a bootstrap 95% CI.
    """
    if rounds < 1:
        raise ValueError(f"rounds must be >= 1, got {rounds}.")
    enforce_tf32_off()
    prob = get_canonical_case(case_id)
    cfg = pinn_config.model_copy(update={"lbfgs_mode": "never"})
    env_info = _host_env_summary()
    active = [m for m in modes if not (m[0] == "train_cuda_gpu" and not torch.cuda.is_available())]

    tmp_ctx = tempfile.TemporaryDirectory() if work_dir is None else None
    wdir = Path(work_dir) if work_dir is not None else Path(tmp_ctx.name)
    try:
        acc: dict[tuple[str, int, bool], dict[str, Any]] = {
            m: {"cold_c": [], "cold_e": [], "warm_c": [], "warm_e": [], "trials": [], "res": None} for m in active
        }
        init_shas: set[str] = set()
        for rnd in range(rounds):
            k = rnd % len(active)
            for mode, workers, p_core in active[k:] + active[:k]:
                if cooldown_s > 0:
                    time.sleep(cooldown_s)
                tag = f"train_{case_id}_{mode}_w{workers}_pcore{int(p_core)}_r{rnd}"
                payload = {
                    "kind": "training",
                    "tag": tag,
                    "mode": mode,
                    "case_id": case_id,
                    "pinn_config": cfg.model_dump(),
                    "workers": workers,
                    "p_core_only": p_core,
                    "repeats": repeats,
                    "pre_env_threads": 1,
                    "telemetry_interval_s": 0.05,
                    "model_out_pt": str(wdir / f"{tag}_model.pt"),
                }
                res = _run_cli_subprocess(payload, wdir)
                init_shas.add(res["init_weights_sha256"])
                a_m = acc[(mode, workers, p_core)]
                a_m["cold_c"].append(res["cold_compute_s"])
                a_m["cold_e"].append(res["cold_e2e_s"])
                a_m["warm_c"].extend(res["warm_compute_s"])
                a_m["warm_e"].extend(res["warm_e2e_s"])
                tel = res["telemetry"]
                a_m["trials"].append(
                    {
                        "round": rnd,
                        "warm_compute_s": res["warm_compute_s"],
                        "gpu_temp_c_start": tel.get("gpu_temp_c_start"),
                        "gpu_temp_c_max": tel.get("gpu_temp_c_max"),
                        "gpu_sm_clock_mhz_mean": tel.get("gpu_sm_clock_mhz_mean"),
                        "on_ac_power": _power_state()["on_ac_power"],
                    }
                )
                a_m["res"] = res

        if len(init_shas) > 1:
            raise RuntimeError(f"Training initial weights diverged across modes: {init_shas}")

        seq_key = next((m for m in active if m[0] == "train_seq_cpu"), None)
        seq_c = acc[seq_key]["warm_c"] if seq_key else []
        seq_e = acc[seq_key]["warm_e"] if seq_key else []
        seq_cv = summarize_timings(0.0, seq_c).cv_pct if seq_c else None
        seq_theta = (
            _eval_model_theta_on_mesh(Path(acc[seq_key]["res"]["model_out_pt"]), prob, cfg) if seq_key else None
        )

        records: list[BenchmarkRecord] = []
        n_coll = cfg.n_interior + cfg.n_ic + (2 if prob.dimension == 1 else 4) * cfg.n_bc_per_face
        for (mode, workers, p_core), a_m in acc.items():
            res = a_m["res"]
            theta = _eval_model_theta_on_mesh(Path(res["model_out_pt"]), prob, cfg)
            max_diff = float(np.max(np.abs(theta - seq_theta))) if seq_theta is not None else None
            comp_stats = summarize_timings(float(np.median(a_m["cold_c"])), a_m["warm_c"])
            e2e_stats = summarize_timings(float(np.median(a_m["cold_e"])), a_m["warm_e"])
            sp_comp = float(np.median(seq_c)) / comp_stats.median_s if seq_c else None
            sp_e2e = float(np.median(seq_e)) / e2e_stats.median_s if seq_e else None
            ci = bootstrap_speedup_ci(seq_c, a_m["warm_c"]) if seq_c else None
            eff = (sp_comp / workers * 100.0) if (sp_comp is not None and mode == "train_ddp_cpu" and workers >= 1) else None
            tel = res["telemetry"]
            em = res["eval_metrics"]
            note = res["optimizer_note"] + f" | {rounds} interleaved rounds x {max(repeats, 1)} warm run(s)"
            if eff is not None and eff > 100.0:
                note += f" [ANOMALY: efficiency {eff:.1f}% > 100% — verify baseline/thermal parity]"
            note += _speedup_reliability_note(seq_cv)

            records.append(
                BenchmarkRecord(
                    category="training",
                    mode=f"{mode}_w{workers}" if mode == "train_ddp_cpu" else mode,
                    case_id=case_id,
                    grid_shape=[cfg.n_interior, cfg.n_ic, cfg.n_bc_per_face],
                    n_points=n_coll,
                    model_arch=[prob.dimension + 1, *cfg.hidden_layers, 1],
                    dtype=cfg.dtype,
                    workers=res["workers"],
                    cpu_threads=res["cpu_threads"],
                    affinity_ids=res["affinity_ids"],
                    workload_steps=cfg.adam_steps,
                    startup_elapsed_s=float(res["startup_elapsed_s"]),
                    model_load_elapsed_s=0.0,
                    transfer_elapsed_s=0.0,
                    compute_timing=comp_stats,
                    e2e_timing=e2e_stats,
                    speedup_compute_vs_seq=sp_comp,
                    speedup_e2e_vs_seq=sp_e2e,
                    efficiency_compute_pct=eff,
                    cpu_util_pct_mean=tel["cpu_util_pct_mean"],
                    cpu_util_pct_max=tel["cpu_util_pct_max"],
                    peak_ram_rss_mb=float(tel["peak_ram_rss_mb"]),
                    gpu_util_pct_mean=tel["gpu_util_pct_mean"],
                    gpu_util_pct_max=tel["gpu_util_pct_max"],
                    peak_vram_allocated_mb=tel["peak_vram_allocated_mb"],
                    peak_vram_reserved_mb=tel["peak_vram_reserved_mb"],
                    unavailable_metrics=tel["unavailable_metrics"],
                    max_theta_diff_vs_seq=max_diff,
                    relative_l2_delta_t=em["relative_l2_delta_t"],
                    mae=em["mae"],
                    rmse=em["rmse"],
                    l_inf=em["l_inf"],
                    heldout_pde_mse=em["heldout_pde_mse"],
                    heldout_ic_mse=em["heldout_ic_mse"],
                    heldout_bc_mse=em["heldout_bc_mse"],
                    max_energy_imbalance=em["max_energy_imbalance"],
                    seed=cfg.seed,
                    full_interval_max_energy_imbalance=em.get("full_interval_max_energy_imbalance"),
                    energy_window_note=em.get("energy_window_note", ""),
                    checkpoint_sha256=res.get("checkpoint_sha256", ""),
                    notes=note,
                    environment={**env_info, "trials": a_m["trials"]},
                    speedup_ci95_low=ci[0] if ci else None,
                    speedup_ci95_high=ci[1] if ci else None,
                    baseline_cv_pct=seq_cv,
                    model_type=cfg.model_type,
                )
            )
        return records
    finally:
        if tmp_ctx is not None:
            tmp_ctx.cleanup()
