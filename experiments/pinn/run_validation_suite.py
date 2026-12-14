"""Run sequenced PINN training strategy evaluation and scientific validation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from thermosim.physics import get_canonical_case
from thermosim.pinn import (
    PINNConfig,
    evaluate_pinn_against_reference,
    plot_pinn_diagnostics,
    train_pinn,
)


def run_case(case_id: str, cfg_dict: dict[str, Any] | None, out_root: Path) -> dict[str, Any]:
    """Train, evaluate, plot, and summarize a single canonical case."""
    prob = get_canonical_case(case_id)
    cfg = PINNConfig(**cfg_dict) if cfg_dict is not None else PINNConfig.for_problem(prob)
    case_dir = out_root / case_id
    train_res = train_pinn(prob, cfg, output_dir=case_dir)
    eval_res = evaluate_pinn_against_reference(train_res.model, prob, config=cfg, nt=101)
    plot_pinn_diagnostics(eval_res, train_res.history, case_dir)

    em = eval_res.error_metrics
    eb = eval_res.energy_balance
    summary = {
        "case_id": case_id,
        "lbfgs_mode": cfg.lbfgs_mode,
        "used_lbfgs": train_res.used_lbfgs,
        "device": train_res.device,
        "adam_elapsed_s": round(train_res.adam_elapsed_s, 4),
        "lbfgs_elapsed_s": round(train_res.lbfgs_elapsed_s, 4),
        "total_elapsed_s": round(train_res.total_elapsed_s, 4),
        "peak_cuda_memory_mb": round(train_res.peak_cuda_memory_mb, 3),
        "reference_source": eval_res.reference_source,
        "mae": em.mae,
        "rmse": em.rmse,
        "relative_l2_abs": em.relative_l2_abs,
        "relative_l2_delta_t": em.relative_l2_delta_t,
        "l_inf": em.l_inf,
        "max_energy_imbalance": eb.max_imbalance,
        "final_energy_imbalance": float(eb.imbalance_ratio[-1]),
        "full_interval_max_energy_imbalance": eval_res.full_interval_max_energy_imbalance,
        "energy_window_note": eval_res.energy_window_note,
        "boundary_flux_rmse": eval_res.boundary_flux_rmse,
        "heldout_residuals": eval_res.heldout_residuals,
        "temporal_rmse_start_mid_end": [
            float(em.rmse_vs_time[0]),
            float(em.rmse_vs_time[len(em.rmse_vs_time) // 2]),
            float(em.rmse_vs_time[-1]),
        ],
        "spatial_rmse_max": float(em.spatial_rmse.max()),
    }
    (case_dir / "metrics.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run THERMOSIM AI PINN validation suite")
    parser.add_argument(
        "--cases",
        nargs="+",
        default=["Case-0", "Case-1A", "Case-1B", "Case-2A", "Case-2B"],
    )
    parser.add_argument("--ablation", action="store_true", help="Compare Adam-only vs Adam+L-BFGS on Case-0 and Case-1A")
    args = parser.parse_args()

    here = Path(__file__).resolve().parent
    configs = json.loads((here / "configs.json").read_text(encoding="utf-8"))
    out_root = here / "outputs"
    summary_path = here / "results_summary.json"
    results: dict[str, Any] = (
        json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}
    )

    if args.ablation:
        for cid in ("Case-0", "Case-1A"):
            adam_cfg = dict(configs[cid])
            adam_cfg["lbfgs_mode"] = "never"
            res_adam = run_case(cid, adam_cfg, out_root / "ablation_adam_only")
            print(f"[Adam-only] {cid}: relL2_dT={res_adam['relative_l2_delta_t']:.5f}, time={res_adam['total_elapsed_s']:.2f}s")
            results[f"{cid}_adam_only"] = res_adam

    for cid in args.cases:
        res = run_case(cid, configs.get(cid), out_root)
        print(
            f"[{cid}] relL2_dT={res['relative_l2_delta_t']:.5f}, "
            f"RMSE={res['rmse']:.4f}, L_inf={res['l_inf']:.4f}, "
            f"max_eps_E={res['max_energy_imbalance']:.5f}, "
            f"VRAM={res['peak_cuda_memory_mb']:.1f}MB, time={res['total_elapsed_s']:.2f}s"
        )
        results[cid] = res

    (here / "results_summary.json").write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
