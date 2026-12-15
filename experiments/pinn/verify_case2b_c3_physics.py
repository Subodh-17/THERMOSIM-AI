"""Reproducible extended physical verification for Case-2B StepLiftedHeatPINN (C3)."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from thermosim.physics import get_canonical_case
from thermosim.physics.conservation import audit_energy_conservation
from thermosim.pinn import (
    audit_pinn_energy_convergence,
    enforce_tf32_off,
    evaluate_pinn_against_reference,
    load_pinn_checkpoint,
)
from thermosim.pinn.evaluate import _predict_T_grid, _validation_axes
from thermosim.reference.crank_nicolson import solve_reference


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify Case-2B StepLiftedHeatPINN extended physics & conservation")
    parser.add_argument("--case-dir", default="experiments/pinn/outputs/Case-2B")
    parser.add_argument("--write-report-json", default="")
    args = parser.parse_args()

    enforce_tf32_off()
    prob = get_canonical_case("Case-2B")
    case_dir = Path(args.case_dir)
    ckpt_sha = hashlib.sha256((case_dir / "model.pt").read_bytes()).hexdigest()

    model, cfg, manifest = load_pinn_checkpoint(case_dir, problem=prob)
    eval_res = evaluate_pinn_against_reference(model, prob, config=cfg, nt=101)
    conv_101_401 = audit_pinn_energy_convergence(model, prob, nt_levels=(101, 201, 401))
    conv_201_201 = audit_pinn_energy_convergence(model, prob, nt_levels=(201, 401), nx=201, ny=201)

    dev = next(model.parameters()).device
    dtp = next(model.parameters()).dtype
    x101, y101, _ = _validation_axes(prob, None, None, 101)
    ic_linf = float(np.max(np.abs(eval_res.T_pinn[0] - eval_res.T_ref[0])))

    ref_801 = solve_reference(prob, nx=len(x101), ny=len(y101), nt=801)
    t_801 = ref_801.t
    T_pinn_801 = _predict_T_grid(model, prob, ref_801.x, ref_801.y, t_801, dev, dtp)
    eb_cn_801 = audit_energy_conservation(prob, ref_801.x, t_801, ref_801.T, y=ref_801.y)
    eb_pinn_801 = audit_energy_conservation(prob, ref_801.x, t_801, T_pinn_801, y=ref_801.y)

    idx_10s = int(np.argmin(np.abs(t_801 - 10.0)))
    idx_1000s = int(np.argmin(np.abs(t_801 - 1000.0)))
    du_10s_pct = (eb_pinn_801.delta_U[idx_10s] - eb_cn_801.delta_U[idx_10s]) / abs(eb_cn_801.delta_U[idx_10s]) * 100.0
    du_1000s_pct = (eb_pinn_801.delta_U[idx_1000s] - eb_cn_801.delta_U[idx_1000s]) / abs(eb_cn_801.delta_U[idx_1000s]) * 100.0

    em = eval_res.error_metrics
    eb = eval_res.energy_balance
    report = {
        "case_id": "Case-2B",
        "case_dir": str(case_dir),
        "checkpoint_sha256": ckpt_sha,
        "init_weights_sha256": manifest.get("init_weights_sha256", ""),
        "model_type": cfg.model_type,
        "step_lift_params": manifest.get("step_lift_params"),
        "final_model_dtype": str(manifest.get("final_model_dtype", "")),
        "mae": em.mae,
        "rmse": em.rmse,
        "relative_l2_abs": em.relative_l2_abs,
        "relative_l2_delta_t": em.relative_l2_delta_t,
        "l_inf": em.l_inf,
        "ic_linf_K": ic_linf,
        "max_energy_imbalance_nt101": eb.max_imbalance,
        "final_energy_imbalance_nt101": float(eb.imbalance_ratio[-1]),
        "energy_convergence": conv_101_401,
        "energy_convergence_201x201": conv_201_201,
        "du_10s_vs_cn801_pct": float(du_10s_pct),
        "du_1000s_vs_cn801_pct": float(du_1000s_pct),
        "delta_u_vs_ref_max_rel": eval_res.delta_u_vs_ref_max_rel,
        "heldout_residuals": eval_res.heldout_residuals,
        "boundary_flux_rmse": eval_res.boundary_flux_rmse,
        "q_bdry_by_face_J": eval_res.q_bdry_by_face,
    }
    if args.write_report_json:
        Path(args.write_report_json).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
