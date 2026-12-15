"""Run reproducible isolated-subprocess parallel prediction & training benchmarks."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from thermosim.parallel import (
    BenchmarkRecord,
    run_prediction_benchmark_suite,
    run_training_benchmark_suite,
    save_benchmark_json_and_csv,
)
from thermosim.physics import get_canonical_case
from thermosim.pinn import PINNConfig


def _plot_benchmark_category(records: list[BenchmarkRecord], category: str, out_path: Path) -> None:
    sub = [r for r in records if r.category == category]
    if not sub:
        return

    cases = list(dict.fromkeys(r.case_id for r in sub))
    n_cases = len(cases)
    fig, axes = plt.subplots(n_cases, 3, figsize=(15, 4.2 * n_cases), constrained_layout=True)
    if n_cases == 1:
        axes = np.expand_dims(axes, axis=0)

    for row, cid in enumerate(cases):
        rows = [r for r in sub if r.case_id == cid]
        modes = [r.mode for r in rows]
        comp_med = [r.compute_timing.median_s for r in rows]
        e2e_med = [r.e2e_timing.median_s for r in rows]
        speedups = [r.speedup_compute_vs_seq or 0.0 for r in rows]
        ram_mb = [r.peak_ram_rss_mb for r in rows]
        vram_mb = [r.peak_vram_allocated_mb or 0.0 for r in rows]

        x = np.arange(len(modes))
        w = 0.36
        axes[row, 0].bar(x - w / 2, comp_med, w, label="Compute (warm median)")
        axes[row, 0].bar(x + w / 2, e2e_med, w, label="E2E (warm median)")
        axes[row, 0].set_xticks(x)
        axes[row, 0].set_xticklabels(modes, rotation=25, ha="right", fontsize=8)
        axes[row, 0].set_ylabel("Time [s]")
        axes[row, 0].set_title(f"{cid} ({category}) — Wall-Clock Time")
        axes[row, 0].legend(fontsize=8)
        axes[row, 0].grid(True, axis="y", alpha=0.3)

        colors = ["#4c72b0" if s >= 1.0 else "#c44e52" for s in speedups]
        bars = axes[row, 1].bar(x, speedups, color=colors)
        axes[row, 1].axhline(1.0, color="black", linestyle="--", linewidth=1.0)
        axes[row, 1].set_xticks(x)
        axes[row, 1].set_xticklabels(modes, rotation=25, ha="right", fontsize=8)
        axes[row, 1].set_ylabel("Speedup S = T_seq / T_mode")
        axes[row, 1].set_title(f"{cid} ({category}) — Compute Speedup")
        axes[row, 1].grid(True, axis="y", alpha=0.3)
        for b, s in zip(bars, speedups):
            axes[row, 1].text(b.get_x() + b.get_width() / 2, b.get_height(), f"{s:.2f}x", ha="center", va="bottom", fontsize=7)

        axes[row, 2].bar(x - w / 2, ram_mb, w, label="Peak Host RAM RSS [MB]")
        axes[row, 2].bar(x + w / 2, vram_mb, w, label="Peak CUDA Alloc [MB]")
        axes[row, 2].set_xticks(x)
        axes[row, 2].set_xticklabels(modes, rotation=25, ha="right", fontsize=8)
        axes[row, 2].set_ylabel("Memory [MB]")
        axes[row, 2].set_title(f"{cid} ({category}) — Resource Utilization")
        axes[row, 2].legend(fontsize=8)
        axes[row, 2].grid(True, axis="y", alpha=0.3)

    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run THERMOSIM AI Phase D parallel benchmarks")
    parser.add_argument("--skip-prediction", action="store_true")
    parser.add_argument("--skip-training", action="store_true")
    args = parser.parse_args()

    here = Path(__file__).resolve().parent
    repo_root = here.parents[1]
    cfg_data = json.loads((here / "benchmark_configs.json").read_text(encoding="utf-8"))
    out_dir = here / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "benchmark_results.json"

    from thermosim.parallel.results import TimingStats
    all_records: list[BenchmarkRecord] = []
    if json_path.exists() and (args.skip_prediction or args.skip_training):
        for raw in json.loads(json_path.read_text(encoding="utf-8")):
            if (args.skip_prediction and raw["category"] == "prediction") or (
                args.skip_training and raw["category"] == "training"
            ):
                raw["compute_timing"] = TimingStats(**raw["compute_timing"])
                raw["e2e_timing"] = TimingStats(**raw["e2e_timing"])
                all_records.append(BenchmarkRecord(**raw))

    if not args.skip_prediction:
        for wl in cfg_data["prediction_workloads"]:
            cid = wl["case_id"]
            ckpt_dir = repo_root / wl["checkpoint_rel"]
            modes = tuple((m[0], int(m[1]), bool(m[2])) for m in wl["modes"])
            recs = run_prediction_benchmark_suite(
                case_id=cid,
                checkpoint_dir=ckpt_dir,
                nx=int(wl["nx"]),
                ny=int(wl["ny"]) if wl.get("ny") is not None else None,
                nt=int(wl["nt"]),
                modes=modes,
                repeats=int(wl["repeats"]),
                batch_size=int(wl.get("batch_size", 524288)),
                chunk_size=int(wl.get("chunk_size", 65536)),
            )
            all_records.extend(recs)
            for r in recs:
                print(
                    f"[PRED {cid}] {r.mode:22s} comp={r.compute_timing.median_s:.4f}s "
                    f"e2e={r.e2e_timing.median_s:.4f}s sp={r.speedup_compute_vs_seq:.2f}x "
                    f"diff={r.max_theta_diff_vs_seq:.2e} RAM={r.peak_ram_rss_mb:.1f}MB"
                )

    if not args.skip_training:
        for wl in cfg_data["training_workloads"]:
            cid = wl["case_id"]
            prob = get_canonical_case(cid)
            p_cfg = PINNConfig.for_problem(prob, **wl["pinn_overrides"])
            modes = tuple((m[0], int(m[1]), bool(m[2])) for m in wl["modes"])
            recs = run_training_benchmark_suite(
                case_id=cid,
                pinn_config=p_cfg,
                modes=modes,
                repeats=int(wl["repeats"]),
                rounds=int(wl.get("rounds", 5)),
                cooldown_s=float(wl.get("cooldown_s", 0.0)),
            )
            all_records.extend(recs)
            for r in recs:
                ci = (
                    f"[{r.speedup_ci95_low:.2f},{r.speedup_ci95_high:.2f}]"
                    if r.speedup_ci95_low is not None else "[n/a]"
                )
                print(
                    f"[TRAIN {cid}] {r.mode:18s} comp={r.compute_timing.median_s:.3f}s "
                    f"cv={r.compute_timing.cv_pct or 0.0:.1f}% "
                    f"e2e={r.e2e_timing.median_s:.3f}s sp={r.speedup_compute_vs_seq:.2f}x CI95={ci} "
                    f"relL2={r.relative_l2_delta_t:.5f} epsE={r.max_energy_imbalance:.5f} "
                    f"RAM={r.peak_ram_rss_mb:.1f}MB"
                )

    paths = save_benchmark_json_and_csv(all_records, out_dir)
    _plot_benchmark_category(all_records, "prediction", out_dir / "prediction_benchmark_charts.png")
    _plot_benchmark_category(all_records, "training", out_dir / "training_benchmark_charts.png")
    print("Saved benchmark artifacts:", {k: str(v) for k, v in paths.items()})


if __name__ == "__main__":
    main()
