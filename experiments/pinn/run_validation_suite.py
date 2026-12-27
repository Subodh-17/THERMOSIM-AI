"""Run sequenced PINN training, field export, conservation reporting, and visual generation."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any

import torch

from thermosim.physics import energy_refinement_levels, get_canonical_case
from thermosim.pinn import (
    PINNConfig,
    audit_pinn_energy_convergence,
    evaluate_pinn_against_reference,
    load_pinn_checkpoint,
    plot_pinn_diagnostics,
    save_prediction_fields_npz,
    train_pinn,
)
from thermosim.pinn.config import resolve_device


def run_case(
    case_id: str,
    cfg_dict: dict[str, Any] | None,
    out_root: Path,
    reeval_only: bool = False,
) -> dict[str, Any]:
    """Train (or reload saved checkpoint), evaluate, export fields.npz, plot, and summarize."""
    prob = get_canonical_case(case_id)
    case_dir = out_root / case_id

    if reeval_only and (case_dir / "model.pt").exists() and (case_dir / "manifest.json").exists():
        man_raw = json.loads((case_dir / "manifest.json").read_text(encoding="utf-8"))
        cfg_raw = PINNConfig(**man_raw["pinn_config"])
        dev = resolve_device(cfg_raw.device)
        model, cfg, manifest = load_pinn_checkpoint(case_dir, problem=prob, device=dev)
        history = json.loads((case_dir / "history.json").read_text(encoding="utf-8"))
        # Training manifest is immutable provenance (audit F-02); re-evaluation provenance goes elsewhere.
        eval_manifest = {
            "case": prob.case_manifest(),
            "checkpoint_sha256": hashlib.sha256((case_dir / "model.pt").read_bytes()).hexdigest(),
            "evaluated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        (case_dir / "eval_manifest.json").write_text(json.dumps(eval_manifest, indent=2), encoding="utf-8")
        used_lbfgs = bool(manifest.get("used_lbfgs", False))
        adam_s = float(manifest.get("adam_elapsed_s", 0.0))
        lbfgs_s = float(manifest.get("lbfgs_elapsed_s", 0.0))
        total_s = float(manifest.get("total_elapsed_s", adam_s + lbfgs_s))
        vram_mb = float(manifest.get("peak_cuda_memory_mb", 0.0))
        dev_str = str(manifest.get("device", str(dev)))
    else:
        cfg = PINNConfig(**cfg_dict) if cfg_dict is not None else PINNConfig.for_problem(prob)
        train_res = train_pinn(prob, cfg, output_dir=case_dir)
        model = train_res.model
        history = train_res.history
        used_lbfgs = train_res.used_lbfgs
        adam_s = train_res.adam_elapsed_s
        lbfgs_s = train_res.lbfgs_elapsed_s
        total_s = train_res.total_elapsed_s
        vram_mb = train_res.peak_cuda_memory_mb
        dev_str = train_res.device

    eval_res = evaluate_pinn_against_reference(model, prob, config=cfg, nt=101)
    save_prediction_fields_npz(
        eval_res, prob, case_dir / "fields.npz", checkpoint_path=case_dir / "model.pt"
    )
    plot_pinn_diagnostics(eval_res, history, case_dir)
    # Gated conservation value: finest Nt, accepted only if the last two levels agree (ADR-020, ADR-038)
    nt_levels = tuple(sorted({101, 201, *energy_refinement_levels(case_id, prob)}))
    energy_conv = audit_pinn_energy_convergence(model, prob, nt_levels=nt_levels)

    em = eval_res.error_metrics
    eb = eval_res.energy_balance
    summary = {
        "case_id": case_id,
        "model_type": cfg.model_type,
        "lbfgs_mode": cfg.lbfgs_mode,
        "used_lbfgs": used_lbfgs,
        "device": dev_str,
        "adam_elapsed_s": round(adam_s, 4),
        "lbfgs_elapsed_s": round(lbfgs_s, 4),
        "total_elapsed_s": round(total_s, 4),
        "peak_cuda_memory_mb": round(vram_mb, 3),
        "reference_source": eval_res.reference_source,
        "mae": em.mae,
        "rmse": em.rmse,
        "relative_l2_abs": em.relative_l2_abs,
        "relative_l2_delta_t": em.relative_l2_delta_t,
        "l_inf": em.l_inf,
        "max_energy_imbalance": eb.max_imbalance,
        "final_energy_imbalance": float(eb.imbalance_ratio[-1]),
        "energy_convergence": energy_conv,
        "energy_imbalance_fixed_scale_max": eval_res.energy_imbalance_fixed_scale_max,
        "delta_u_vs_ref_max_rel": eval_res.delta_u_vs_ref_max_rel,
        "full_interval_max_energy_imbalance": eval_res.full_interval_max_energy_imbalance,
        "full_interval_note": "Informational only: max over the switched denominator is not convergent under refinement for step data (audit F-03, ADR-020).",
        "full_interval_final_energy_imbalance": (
            float(eval_res.full_interval_energy_balance.imbalance_ratio[-1])
            if eval_res.full_interval_energy_balance is not None
            else eb.imbalance_ratio[-1]
        ),
        "post_step_max_energy_imbalance": (
            eval_res.post_step_energy_balance.max_imbalance
            if eval_res.post_step_energy_balance is not None
            else None
        ),
        "energy_window_note": eval_res.energy_window_note,
        "q_bdry_by_face_J": eval_res.q_bdry_by_face,
        "full_interval_q_bdry_by_face_J": eval_res.full_interval_q_bdry_by_face,
        "boundary_flux_rmse": eval_res.boundary_flux_rmse,
        "heldout_residuals": eval_res.heldout_residuals,
        "temporal_rmse_start_mid_end": [
            float(em.rmse_vs_time[0]),
            float(em.rmse_vs_time[len(em.rmse_vs_time) // 2]),
            float(em.rmse_vs_time[-1]),
        ],
        "spatial_rmse_max": float(em.spatial_rmse.max()),
        "fields_npz": "fields.npz",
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
    parser.add_argument("--ablation", action="store_true", help="Compare Adam-only vs Adam+L-BFGS")
    parser.add_argument("--reeval-only", action="store_true", help="Reload existing checkpoints and regenerate metrics/fields/plots")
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
            res_adam = run_case(cid, adam_cfg, out_root / "ablation_adam_only", reeval_only=args.reeval_only)
            results[f"{cid}_ablation_adam_only"] = res_adam

    for cid in args.cases:
        res = run_case(cid, configs.get(cid), out_root, reeval_only=args.reeval_only)
        print(
            f"[{cid}] relL2_dT={res['relative_l2_delta_t']:.5f}, "
            f"max_eps_E(Nt101)={res['max_energy_imbalance']:.5f}, "
            f"gated_eps_E={res['energy_convergence']['gated_value']:.5f} "
            f"(converged={res['energy_convergence']['converged']}), "
            f"full_eps_E={res['full_interval_max_energy_imbalance']:.5f}, "
            f"VRAM={res['peak_cuda_memory_mb']:.1f}MB"
        )
        results[cid] = res

    summary_path.write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
