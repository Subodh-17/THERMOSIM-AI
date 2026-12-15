"""Structured benchmark metrics schemas, timing summaries, and JSON/CSV persistence."""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import Any

import numpy as np


@dataclass(frozen=True)
class TimingStats:
    """Repeated-measurement distribution metrics (seconds)."""

    cold_s: float
    warm_samples_s: list[float]
    median_s: float
    mean_s: float
    std_s: float
    min_s: float
    max_s: float
    q1_s: float | None = None
    q3_s: float | None = None
    cv_pct: float | None = None  # sample std / mean of warm samples


def summarize_timings(cold_s: float, warm_samples_s: list[float]) -> TimingStats:
    arr = np.asarray(warm_samples_s, dtype=np.float64)
    std = float(np.std(arr, ddof=1)) if arr.size > 1 else 0.0
    return TimingStats(
        cold_s=float(cold_s),
        warm_samples_s=[float(x) for x in warm_samples_s],
        median_s=float(np.median(arr)),
        mean_s=float(np.mean(arr)),
        std_s=std,
        min_s=float(np.min(arr)),
        max_s=float(np.max(arr)),
        q1_s=float(np.percentile(arr, 25)),
        q3_s=float(np.percentile(arr, 75)),
        cv_pct=100.0 * std / float(np.mean(arr)) if arr.size > 1 else None,
    )


def bootstrap_speedup_ci(
    seq_samples_s: list[float], mode_samples_s: list[float], n_boot: int = 4000, seed: int = 0
) -> tuple[float, float] | None:
    """95% percentile-bootstrap CI of median(seq) / median(mode); None with fewer than 3 samples per side."""
    a = np.asarray(seq_samples_s, dtype=np.float64)
    b = np.asarray(mode_samples_s, dtype=np.float64)
    if a.size < 3 or b.size < 3:
        return None
    rng = np.random.default_rng(seed)
    ratio = np.median(rng.choice(a, (n_boot, a.size)), axis=1) / np.median(rng.choice(b, (n_boot, b.size)), axis=1)
    return float(np.percentile(ratio, 2.5)), float(np.percentile(ratio, 97.5))


@dataclass
class BenchmarkRecord:
    """Complete record for one isolated prediction or training benchmark mode."""

    category: str  # "prediction" | "training"
    mode: str
    case_id: str
    grid_shape: list[int]
    n_points: int
    model_arch: list[int]
    dtype: str
    workers: int
    cpu_threads: int
    affinity_ids: list[int]
    workload_steps: int
    startup_elapsed_s: float
    model_load_elapsed_s: float
    transfer_elapsed_s: float
    compute_timing: TimingStats
    e2e_timing: TimingStats
    speedup_compute_vs_seq: float | None
    speedup_e2e_vs_seq: float | None
    efficiency_compute_pct: float | None
    cpu_util_pct_mean: float | None
    cpu_util_pct_max: float | None
    peak_ram_rss_mb: float
    gpu_util_pct_mean: float | None
    gpu_util_pct_max: float | None
    peak_vram_allocated_mb: float | None
    peak_vram_reserved_mb: float | None
    unavailable_metrics: list[str]
    max_theta_diff_vs_seq: float | None
    relative_l2_delta_t: float | None
    mae: float | None
    rmse: float | None
    l_inf: float | None
    heldout_pde_mse: float | None
    heldout_ic_mse: float | None
    heldout_bc_mse: float | None
    max_energy_imbalance: float | None
    seed: int
    full_interval_max_energy_imbalance: float | None = None
    energy_window_note: str = ""
    checkpoint_sha256: str = ""
    notes: str = ""
    environment: dict[str, Any] = field(default_factory=dict)
    speedup_ci95_low: float | None = None
    speedup_ci95_high: float | None = None
    baseline_cv_pct: float | None = None
    model_type: str = "mlp"


def save_benchmark_json_and_csv(records: list[BenchmarkRecord], out_dir: str | Path) -> dict[str, Path]:
    """Write benchmark_results.json plus prediction_benchmarks.csv & training_benchmarks.csv."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    raw = [asdict(r) for r in records]
    json_path = out / "benchmark_results.json"
    json_path.write_text(json.dumps(raw, indent=2), encoding="utf-8")

    paths: dict[str, Path] = {"json": json_path}
    for cat in ("prediction", "training"):
        sub = [r for r in records if r.category == cat]
        if not sub:
            continue
        csv_path = out / f"{cat}_benchmarks.csv"
        fieldnames = [
            "mode",
            "case_id",
            "model_type",
            "n_points",
            "workers",
            "cpu_threads",
            "workload_steps",
            "startup_elapsed_s",
            "model_load_elapsed_s",
            "transfer_elapsed_s",
            "compute_cold_s",
            "compute_median_s",
            "compute_mean_s",
            "compute_std_s",
            "compute_cv_pct",
            "n_warm_samples",
            "e2e_cold_s",
            "e2e_median_s",
            "speedup_compute_vs_seq",
            "speedup_ci95_low",
            "speedup_ci95_high",
            "baseline_cv_pct",
            "speedup_e2e_vs_seq",
            "efficiency_compute_pct",
            "cpu_util_pct_mean",
            "peak_ram_rss_mb",
            "gpu_util_pct_mean",
            "peak_vram_allocated_mb",
            "peak_vram_reserved_mb",
            "max_theta_diff_vs_seq",
            "relative_l2_delta_t",
            "rmse",
            "l_inf",
            "max_energy_imbalance",
            "full_interval_max_energy_imbalance",
            "energy_window_note",
            "checkpoint_sha256",
            "notes",
        ]
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in sub:
                writer.writerow(
                    {
                        "mode": r.mode,
                        "case_id": r.case_id,
                        "model_type": r.model_type,
                        "n_points": r.n_points,
                        "workers": r.workers,
                        "cpu_threads": r.cpu_threads,
                        "workload_steps": r.workload_steps,
                        "startup_elapsed_s": round(r.startup_elapsed_s, 6),
                        "model_load_elapsed_s": round(r.model_load_elapsed_s, 6),
                        "transfer_elapsed_s": round(r.transfer_elapsed_s, 6),
                        "compute_cold_s": round(r.compute_timing.cold_s, 6),
                        "compute_median_s": round(r.compute_timing.median_s, 6),
                        "compute_mean_s": round(r.compute_timing.mean_s, 6),
                        "compute_std_s": round(r.compute_timing.std_s, 6),
                        "compute_cv_pct": r.compute_timing.cv_pct,
                        "n_warm_samples": len(r.compute_timing.warm_samples_s),
                        "e2e_cold_s": round(r.e2e_timing.cold_s, 6),
                        "e2e_median_s": round(r.e2e_timing.median_s, 6),
                        "speedup_compute_vs_seq": r.speedup_compute_vs_seq,
                        "speedup_ci95_low": r.speedup_ci95_low,
                        "speedup_ci95_high": r.speedup_ci95_high,
                        "baseline_cv_pct": r.baseline_cv_pct,
                        "speedup_e2e_vs_seq": r.speedup_e2e_vs_seq,
                        "efficiency_compute_pct": r.efficiency_compute_pct,
                        "cpu_util_pct_mean": r.cpu_util_pct_mean,
                        "peak_ram_rss_mb": round(r.peak_ram_rss_mb, 3),
                        "gpu_util_pct_mean": r.gpu_util_pct_mean,
                        "peak_vram_allocated_mb": r.peak_vram_allocated_mb,
                        "peak_vram_reserved_mb": r.peak_vram_reserved_mb,
                        "max_theta_diff_vs_seq": r.max_theta_diff_vs_seq,
                        "relative_l2_delta_t": r.relative_l2_delta_t,
                        "rmse": r.rmse,
                        "l_inf": r.l_inf,
                        "max_energy_imbalance": r.max_energy_imbalance,
                        "full_interval_max_energy_imbalance": r.full_interval_max_energy_imbalance,
                        "energy_window_note": r.energy_window_note,
                        "checkpoint_sha256": r.checkpoint_sha256,
                        "notes": r.notes,
                    }
                )
        paths[f"{cat}_csv"] = csv_path
    return paths
