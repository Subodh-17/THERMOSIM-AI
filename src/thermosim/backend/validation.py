"""Canonical validation gates, scientific status assessment, and provenance metadata."""

from __future__ import annotations

import math
from typing import Any

from .core import CANONICAL_VALIDATED_RESOLUTIONS
from .schemas import ValidationAssessment, ValidationAxisStatus

METRIC_DEFINITIONS: dict[str, str] = {
    "relative_l2_delta_t": "||T_pred - T_ref||_2 / ||T_ref - T_base||_2 (relative L2 error over temperature excursion Delta T)",
    "relative_l2_abs": "||T_pred - T_ref||_2 / ||T_ref||_2 (relative L2 error over absolute temperature magnitude)",
    "rmse": "sqrt(mean((T_pred - T_ref)^2)) over evaluation grid",
    "mae": "mean(|T_pred - T_ref|) over evaluation grid",
    "l_inf": "max(|T_pred - T_ref|) pointwise worst-case absolute error",
    "max_energy_imbalance": "max_t |Delta U(t) - Q_net(t)| / max(|Delta U(t)|, 0.01 * E_scale) via composite Simpson quadrature (post-step window on step-Dirichlet cases per ADR-020)",
}

CANONICAL_THRESHOLDS: dict[str, dict[str, Any]] = {
    "Case-0": {
        "rel_l2_max": 0.01,
        "eps_e_max": 0.01,
        "pde_max": 0.01,
        "bdry_flux_rmse_max": None,
        "ic_diag_warn": 0.05,  # Dimensionless case (|Delta T| = 1.0)
        "du_rel_diag_warn": 0.02,
        "reference_only": False,
    },
    "Case-1A": {
        "rel_l2_max": 0.02,
        "eps_e_max": 0.01,
        "pde_max": 0.01,
        "bdry_flux_rmse_max": None,
        "ic_diag_warn": 2.0,
        "du_rel_diag_warn": 0.02,
        "reference_only": False,
    },
    "Case-1B": {
        "rel_l2_max": 0.02,
        "eps_e_max": 0.005,
        "pde_max": 0.01,
        "bdry_flux_rmse_max": 15.0,
        "ic_diag_warn": 2.0,
        "du_rel_diag_warn": None,  # Adiabatic redistribution: Delta U_ref ~ 0
        "reference_only": False,
    },
    "Case-1C": {
        "rel_l2_max": None,
        "eps_e_max": 0.01,
        "pde_max": None,
        "bdry_flux_rmse_max": None,
        "ic_diag_warn": 2.0,
        "du_rel_diag_warn": 0.02,
        "reference_only": True,
    },
    "Case-2A": {
        "rel_l2_max": 0.02,
        "eps_e_max": 0.01,
        "pde_max": 0.01,
        "bdry_flux_rmse_max": None,
        "ic_diag_warn": 2.0,
        "du_rel_diag_warn": 0.02,
        "reference_only": False,
    },
    "Case-2B": {
        "rel_l2_max": 0.03,
        "eps_e_max": 0.015,
        "pde_max": 0.01,
        "bdry_flux_rmse_max": None,
        "ic_diag_warn": 2.0,
        "du_rel_diag_warn": 0.02,
        "reference_only": False,
    },
}

AUTHORITATIVE_REFERENCE_KINDS: frozenset[str] = frozenset(
    {
        "analytical_exact",
        "validated_benchmark_exact",
        "validated_benchmark_subgrid",
        "validated_benchmark_interpolated",
    }
)


ENERGY_REFINEMENT_REL_TOL = 0.10   # Math Spec Sec. 5.3 / ADR-020: 10% relative limit
ENERGY_REFINEMENT_ABS_TOL = 1e-3   # Math Spec Sec. 5.3 / ADR-020: 0.1 percentage point floor


def _finite_float(val: Any) -> float | None:
    """Convert strict numeric scalar (excluding bool and strings) to finite float."""
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    f = float(val)
    return f if math.isfinite(f) else None


def _is_non_finite_provided(val: Any) -> bool:
    """Return True if a caller-supplied live scalar is present yet NaN/Inf/invalid."""
    return val is not None and _finite_float(val) is None


def compute_auto_strides(nx: int, ny: int | None, nt: int, max_points: int) -> tuple[int, int]:
    """Compute minimal (t_stride, spatial_stride) so downsampled output has <= max_points."""
    t_stride = 1
    spatial_stride = 1

    def _size(ts: int, ss: int) -> int:
        nx_s = (nx + ss - 1) // ss
        nt_s = (nt + ts - 1) // ts
        if ny is None:
            return nx_s * nt_s
        ny_s = (ny + ss - 1) // ss
        return nx_s * ny_s * nt_s

    while _size(t_stride, spatial_stride) > max_points:
        if spatial_stride <= t_stride and (ny is not None or nx > nt):
            spatial_stride += 1
        elif t_stride < 50:
            t_stride += 1
        else:
            spatial_stride += 1
        if t_stride >= 50 and spatial_stride >= 20:
            break
    return t_stride, spatial_stride


def is_validated_resolution(case_id: str, nx: int, ny: int | None, nt: int) -> bool:
    """Return True iff (nx, ny, nt) matches the canonical validated resolution for case_id."""
    spec = CANONICAL_VALIDATED_RESOLUTIONS.get(case_id)
    if spec is None:
        return False
    return nx == spec["nx"] and ny == spec["ny"] and nt == spec["nt"]


def _extract_historical_ic_diagnostic(
    case_id: str,
    canonical_metrics: dict[str, Any] | None,
) -> tuple[float | None, str]:
    """Return (diagnostic_value, metric_kind) from canonical metrics without conflating RMSE with L_inf."""
    if not isinstance(canonical_metrics, dict):
        return None, "none"
    ic_linf = _finite_float(canonical_metrics.get("ic_linf_K"))
    if ic_linf is not None:
        return ic_linf, "ic_linf"
    if case_id == "Case-1A":
        proxy = _finite_float(canonical_metrics.get("l_inf"))
        if proxy is not None:
            return proxy, "global_linf_proxy"
    t_rmse = canonical_metrics.get("temporal_rmse_start_mid_end")
    if isinstance(t_rmse, list) and len(t_rmse) > 0:
        rmse0 = _finite_float(t_rmse[0])
        if rmse0 is not None:
            return rmse0, "t0_rmse"
    return None, "none"


def _verify_energy_refinement(
    ec: Any,
) -> tuple[Literal["ok", "fail", "insufficient_evidence"], float | None, str | None]:
    """Independently verify ADR-020 Nt=201 vs Nt=401 refinement convergence.

    Requires:
      - strictly increasing integer nt_levels containing both 201 and 401, with nt_levels[-1] == 401;
      - matching-length finite non-negative max_imbalance list;
      - finite non-negative gated_value equal to max_imbalance[idx(401)];
      - optional rel_tol/abs_tol not relaxed beyond ADR-020 bounds (0.10, 1e-3);
      - numerical agreement |v401 - v201| <= max(0.10 * v401, 1e-3) regardless of self-reported converged flag.
    """
    if not isinstance(ec, dict):
        return "insufficient_evidence", None, "missing/invalid energy_convergence object"

    conv_flag = ec.get("converged")
    if conv_flag is False:
        bad_val = _finite_float(ec.get("gated_value"))
        return (
            "fail",
            bad_val,
            "Canonical energy_convergence.converged is False; refinement convergence gate failed.",
        )
    if conv_flag is not True:
        return "insufficient_evidence", None, "missing/non-boolean energy_convergence.converged flag"

    if "rel_tol" in ec:
        decl_rel = _finite_float(ec.get("rel_tol"))
        if decl_rel is None or decl_rel < 0.0 or decl_rel > ENERGY_REFINEMENT_REL_TOL + 1e-12:
            return (
                "insufficient_evidence",
                None,
                f"energy_convergence.rel_tol ({ec.get('rel_tol')!r}) violates ADR-020 cap {ENERGY_REFINEMENT_REL_TOL}.",
            )
    if "abs_tol" in ec:
        decl_abs = _finite_float(ec.get("abs_tol"))
        if decl_abs is None or decl_abs < 0.0 or decl_abs > ENERGY_REFINEMENT_ABS_TOL + 1e-12:
            return (
                "insufficient_evidence",
                None,
                f"energy_convergence.abs_tol ({ec.get('abs_tol')!r}) violates ADR-020 cap {ENERGY_REFINEMENT_ABS_TOL}.",
            )

    nt_levels = ec.get("nt_levels")
    if (
        not isinstance(nt_levels, list)
        or len(nt_levels) < 2
        or not all(isinstance(lv, int) and not isinstance(lv, bool) and lv > 0 for lv in nt_levels)
        or not all(nt_levels[i] < nt_levels[i + 1] for i in range(len(nt_levels) - 1))
        or 201 not in nt_levels
        or nt_levels[-1] != 401
    ):
        return (
            "insufficient_evidence",
            None,
            "missing/unverified 201-vs-401 temporal refinement (strictly increasing nt_levels with 201 and finest level 401 required)",
        )

    ec_imb = ec.get("max_imbalance")
    if not isinstance(ec_imb, list) or len(ec_imb) != len(nt_levels):
        return (
            "insufficient_evidence",
            None,
            "missing/mismatched energy_convergence.max_imbalance per-level results",
        )
    parsed_imb: list[float] = []
    for raw_v in ec_imb:
        fv = _finite_float(raw_v)
        if fv is None or fv < 0.0:
            return "insufficient_evidence", None, "non-finite or negative value in energy_convergence.max_imbalance"
        parsed_imb.append(fv)

    v201 = parsed_imb[nt_levels.index(201)]
    v401 = parsed_imb[nt_levels.index(401)]

    gated_val = _finite_float(ec.get("gated_value"))
    if gated_val is None or gated_val < 0.0 or not math.isclose(gated_val, v401, rel_tol=1e-12, abs_tol=1e-15):
        return (
            "insufficient_evidence",
            None,
            "energy_convergence.gated_value is missing or does not match the Nt=401 max_imbalance",
        )

    abs_change = abs(v401 - v201)
    tol_limit = max(ENERGY_REFINEMENT_REL_TOL * v401, ENERGY_REFINEMENT_ABS_TOL)
    if abs_change > tol_limit:
        return (
            "fail",
            v401,
            (
                f"Nt=201 vs Nt=401 energy refinement disagreed: |{v401*100:.4f}% - {v201*100:.4f}%| = "
                f"{abs_change*100:.4f} pp > max(10% rel, 0.1 pp) = {tol_limit*100:.4f} pp."
            ),
        )

    return "ok", v401, None


def build_validation_assessment(
    *,
    case_id: str,
    is_canonical: bool,
    exec_mode: str,
    execution_status: str,
    nx: int,
    ny: int | None,
    nt: int,
    temp_unit: str,
    canonical_metrics: dict[str, Any] | None = None,
    live_ic_l_inf: float | None = None,
    live_eps_e: float | None = None,
    live_pde_residual: float | None = None,
    live_bc_residual: float | None = None,
    live_compare_rel_l2: float | None = None,
    live_compare_is_coarse: bool = False,
    live_du_rel_diff: float | None = None,
    evidence_error: str | None = None,
    reference_quality_kind: str | None = None,
    comparison_reference_quality_kind: str | None = None,
) -> tuple[ValidationAssessment, bool]:
    """Compute unambiguous 8-axis scientific validation status without hiding missing or failing evidence.

    Returns (ValidationAssessment, scientifically_validated_bool).
    scientifically_validated is True ONLY when a canonical PINN model/run has complete verified passing gates.
    """
    gates = CANONICAL_THRESHOLDS.get(case_id, {})
    at_val_grid = is_canonical and is_validated_resolution(case_id, nx, ny, nt)
    limitations: list[str] = []
    any_gate_failed = False

    is_canon_pinn = is_canonical and exec_mode == "pinn_pretrained" and not gates.get("reference_only", False)
    is_canon_ref = is_canonical and exec_mode == "reference"
    has_valid_hist_dict = isinstance(canonical_metrics, dict) and evidence_error is None

    # 1. Configuration Validity
    if not is_canonical:
        cfg_status = ValidationAxisStatus(
            status="unvalidated",
            label="Custom Configuration (Unvalidated)",
            summary="Physical parameters or BCs differ from canonical presets; benchmark gates do not apply.",
            evidence_scope="current_run",
        )
    elif gates.get("reference_only"):
        cfg_status = ValidationAxisStatus(
            status="pass",
            label="Canonical Reference-Only Preset",
            summary=f"{case_id} matches canonical reference specification (no canonical PINN checkpoint).",
            evidence_scope="current_run",
        )
    elif is_canon_ref:
        cfg_status = ValidationAxisStatus(
            status="pass",
            label="Canonical Preset (Reference Mode)",
            summary=f"{case_id} matches canonical physical specification (evaluated with reference solver).",
            evidence_scope="current_run",
        )
    else:
        cfg_status = ValidationAxisStatus(
            status="pass",
            label="Canonical Preset (Locked)",
            summary=(
                f"{case_id} matches canonical physical specification"
                + (" at validated grid resolution." if at_val_grid else f" (preview grid {nx}x{f'{ny}x' if ny else ''}{nt}).")
            ),
            evidence_scope="current_run",
        )

    # 2. Execution Status
    if execution_status in ("failed", "cancelled"):
        any_gate_failed = True
        exec_axis = ValidationAxisStatus(
            status="fail",
            label=f"Execution: {execution_status.title()}",
            summary=f"Simulation backend status is '{execution_status}'.",
            evidence_scope="current_run",
        )
    elif execution_status == "not_started":
        exec_axis = ValidationAxisStatus(
            status="not_run",
            label="Preset Ready (Not Executed)",
            summary="Canonical preset catalog inspection (no live simulation job executed).",
            evidence_scope="none",
        )
    elif execution_status == "completed":
        exec_axis = ValidationAxisStatus(
            status="pass",
            label="Execution: Completed",
            summary="Simulation backend status is 'completed'.",
            evidence_scope="current_run",
        )
    else:
        exec_axis = ValidationAxisStatus(
            status="warning",
            label=f"Execution: {execution_status.title()}",
            summary=f"Simulation backend status is '{execution_status}'; validation awaits completion.",
            evidence_scope="current_run",
        )

    # Preview/Coarse-grid caveats
    if is_canon_pinn and not at_val_grid and execution_status != "not_started":
        val_spec = CANONICAL_VALIDATED_RESOLUTIONS.get(case_id)
        if val_spec:
            v_ny_s = f"{val_spec['ny']}x" if val_spec["ny"] else ""
            c_ny_s = f"{ny}x" if ny else ""
            v_str = f"{val_spec['nx']}x{v_ny_s}{val_spec['nt']}"
            c_str = f"{nx}x{c_ny_s}{nt}"
            limitations.append(
                f"Executed at preview grid ({c_str}); historical canonical gates were audited at {v_str}."
            )
    elif is_canon_ref and execution_status == "completed" and reference_quality_kind == "coarse_on_grid_cn":
        c_ny_s = f"{ny}x" if ny else ""
        c_str = f"{nx}x{c_ny_s}{nt}"
        limitations.append(
            f"Coarse/on-grid Crank-Nicolson discretization ({c_str}): numerical discretization accuracy differs from analytical/validated canonical benchmark."
        )

    # 3. Initial Condition Compliance (Precedence: fail > insufficient_evidence > warning > pass_with_limitations > not_run > pass)
    ic_warn_lim = float(gates.get("ic_diag_warn", 2.0))
    ic_thresh_str = f"{ic_warn_lim:g}"
    if _is_non_finite_provided(live_ic_l_inf):
        any_gate_failed = True
        ic_axis = ValidationAxisStatus(
            status="fail",
            label="IC Non-Finite Error",
            summary="Live t=0 initial-condition field contains non-finite (NaN/Inf) values.",
            evidence_scope="current_run",
            threshold=ic_warn_lim,
            units=temp_unit,
        )
        limitations.append("Live simulation produced non-finite values at t=0.")
    elif live_ic_l_inf is not None:
        ic_val = float(live_ic_l_inf)
        if ic_val > ic_warn_lim:
            if exec_mode == "reference":
                ic_axis = ValidationAxisStatus(
                    status="warning",
                    label="IC Discrete Notice",
                    summary=f"Measured t=0 reference grid delta is {ic_val:.3f} {temp_unit} (> {ic_thresh_str} {temp_unit}).",
                    evidence_scope="current_run",
                    measured_value=round(ic_val, 6),
                    threshold=ic_warn_lim,
                    units=temp_unit,
                )
            elif case_id == "Case-1A" and is_canon_pinn and ic_val <= 15.0:
                ic_axis = ValidationAxisStatus(
                    status="warning",
                    label="IC Corner Limitation",
                    summary=f"Worst t=0 error is {ic_val:.2f} {temp_unit} (localized at incompatible IC/Robin corner; diagnostic threshold {ic_thresh_str} {temp_unit}).",
                    evidence_scope="current_run",
                    measured_value=round(ic_val, 6),
                    threshold=ic_warn_lim,
                    units=temp_unit,
                )
                limitations.append(
                    f"Initial-condition corner discrepancy: max |T(x,0) - T0| = {ic_val:.2f} {temp_unit} (diagnostic threshold {ic_thresh_str} {temp_unit})."
                )
            elif is_canon_pinn:
                any_gate_failed = True
                ic_axis = ValidationAxisStatus(
                    status="fail",
                    label="IC Threshold Exceeded",
                    summary=f"Worst t=0 error is {ic_val:.3f} {temp_unit} (exceeds {ic_thresh_str} {temp_unit} diagnostic threshold).",
                    evidence_scope="current_run",
                    measured_value=round(ic_val, 6),
                    threshold=ic_warn_lim,
                    units=temp_unit,
                )
                limitations.append(
                    f"Initial-condition failure: max |T(t=0) - T0| = {ic_val:.3f} {temp_unit} (> {ic_thresh_str} {temp_unit})."
                )
            else:
                ic_axis = ValidationAxisStatus(
                    status="warning",
                    label="IC Diagnostic Warning",
                    summary=f"Worst t=0 error is {ic_val:.3f} {temp_unit} (exceeds {ic_thresh_str} {temp_unit} diagnostic threshold).",
                    evidence_scope="current_run",
                    measured_value=round(ic_val, 6),
                    threshold=ic_warn_lim,
                    units=temp_unit,
                )
        elif case_id == "Case-2B" and exec_mode != "reference" and ic_val > 0.5:
            ic_axis = ValidationAxisStatus(
                status="pass_with_limitations",
                label="IC Within Bounds (Startup Smoothing)",
                summary=f"Peak t=0 hotspot/step-corner error is {ic_val:.3f} {temp_unit} (<= {ic_thresh_str} {temp_unit}).",
                evidence_scope="current_run",
                measured_value=round(ic_val, 6),
                threshold=ic_warn_lim,
                units=temp_unit,
            )
            limitations.append(f"Case-2B initial-condition hotspot/wall smoothing L_inf = {ic_val:.3f} {temp_unit}.")
        else:
            ic_axis = ValidationAxisStatus(
                status="pass" if is_canonical or exec_mode == "reference" else "unvalidated",
                label="IC Compliant",
                summary=f"Initial-condition L_inf error is {ic_val:.4f} {temp_unit}.",
                evidence_scope="current_run",
                measured_value=round(ic_val, 6),
                threshold=ic_warn_lim,
                units=temp_unit,
            )
    else:
        hist_ic, hist_ic_kind = _extract_historical_ic_diagnostic(case_id, canonical_metrics if has_valid_hist_dict else None)
        if hist_ic_kind == "global_linf_proxy" and hist_ic is not None and is_canon_pinn:
            if hist_ic > 15.0:
                any_gate_failed = True
                ic_axis = ValidationAxisStatus(
                    status="fail",
                    label="Historical L_inf Proxy Exceeded",
                    summary=f"Historical global L_inf proxy is {hist_ic:.2f} {temp_unit} (> 15.0 {temp_unit}).",
                    evidence_scope="historical_canonical",
                    measured_value=round(hist_ic, 6),
                    threshold=ic_warn_lim,
                    units=temp_unit,
                )
            else:
                ic_axis = ValidationAxisStatus(
                    status="warning",
                    label=f"Historical Global L_inf Proxy ({hist_ic:.2f} {temp_unit})",
                    summary=f"Historical metrics.json global L_inf proxy = {hist_ic:.2f} {temp_unit} (localized at t=0 corner; true live L_inf evaluated on execution).",
                    evidence_scope="historical_canonical",
                    measured_value=round(hist_ic, 6),
                    threshold=ic_warn_lim,
                    units=temp_unit,
                )
                limitations.append(
                    f"Initial-condition corner discrepancy (historical global L_inf proxy): {hist_ic:.2f} {temp_unit} (diagnostic threshold {ic_thresh_str} {temp_unit})."
                )
        elif execution_status == "not_started" and is_canon_pinn:
            if hist_ic_kind == "t0_rmse" and hist_ic is not None:
                ic_lbl = "Live t=0 L_inf Pending (Hist RMSE Available)"
                ic_sum = f"Historical t=0 RMSE diagnostic = {hist_ic:.4f} {temp_unit}; true pointwise L_inf is measured on job execution."
                ic_thresh_field: float | None = None
            elif hist_ic_kind == "ic_linf" and hist_ic is not None:
                ic_lbl = "Live t=0 L_inf Pending (Hist L_inf Available)"
                ic_sum = f"Historical t=0 L_inf diagnostic = {hist_ic:.4f} {temp_unit}; true pointwise L_inf is measured on job execution."
                ic_thresh_field = ic_warn_lim
            else:
                ic_lbl = "Live t=0 L_inf Pending"
                ic_sum = "True pointwise t=0 L_inf is measured on job execution."
                ic_thresh_field = ic_warn_lim
            ic_axis = ValidationAxisStatus(
                status="not_run",
                label=ic_lbl,
                summary=ic_sum,
                evidence_scope="historical_canonical" if hist_ic is not None else "none",
                measured_value=round(hist_ic, 6) if hist_ic is not None else None,
                threshold=ic_thresh_field,
                units=temp_unit,
            )
        elif is_canon_pinn and execution_status == "completed":
            ic_axis = ValidationAxisStatus(
                status="insufficient_evidence",
                label="IC Evidence Unavailable",
                summary="Run-time initial-condition L_inf error was not measured on this completed run.",
                evidence_scope="none",
                threshold=ic_warn_lim,
                units=temp_unit,
            )
        else:
            ic_axis = ValidationAxisStatus(
                status="not_run" if is_canonical else "unvalidated",
                label="IC Not Evaluated",
                summary="Run-time initial-condition check was not provided.",
                evidence_scope="none",
            )

    # 4. Boundary Condition Compliance
    if _is_non_finite_provided(live_bc_residual):
        any_gate_failed = True
        bc_axis = ValidationAxisStatus(
            status="fail",
            label="BC Non-Finite Error",
            summary="Live held-out boundary residual is non-finite (NaN/Inf).",
            evidence_scope="current_run",
        )
    elif exec_mode == "reference":
        bc_axis = ValidationAxisStatus(
            status="pass" if is_canonical else "unvalidated",
            label="BCs Enforced (Reference Solver)",
            summary="Boundary conditions enforced directly by analytical series or Crank-Nicolson discretization.",
            evidence_scope="current_run",
        )
    elif is_canon_pinn:
        heldout = canonical_metrics.get("heldout_residuals") if has_valid_hist_dict else None
        bc_res = _finite_float(heldout.get("bc")) if isinstance(heldout, dict) else None
        flux_rmse = canonical_metrics.get("boundary_flux_rmse") if has_valid_hist_dict else None
        flux_lim = _finite_float(gates.get("bdry_flux_rmse_max"))

        flux_fail = False
        flux_missing = False
        max_flux: float | None = None
        if flux_lim is not None:
            expected_faces = ("left", "right")
            if isinstance(flux_rmse, dict):
                present_vals = {f: _finite_float(flux_rmse.get(f)) for f in expected_faces}
                numeric_present = [v for v in present_vals.values() if v is not None]
                if any(v > flux_lim for v in numeric_present):
                    flux_fail = True
                    max_flux = max(numeric_present)
                elif any(v is None for v in present_vals.values()):
                    flux_missing = True
                else:
                    max_flux = max(numeric_present)
            else:
                flux_missing = True
        elif isinstance(flux_rmse, dict):
            numeric_opt = [v for v in (_finite_float(x) for x in flux_rmse.values()) if v is not None]
            if numeric_opt:
                max_flux = max(numeric_opt)

        if flux_fail:
            any_gate_failed = True
            bc_axis = ValidationAxisStatus(
                status="fail",
                label="BC Flux Gate Failed",
                summary=f"Canonical boundary flux RMSE {max_flux:.2f} exceeds gate {flux_lim:.1f}.",
                evidence_scope="historical_canonical",
                measured_value=round(max_flux or 0.0, 6),
                threshold=flux_lim,
            )
        elif evidence_error is not None or bc_res is None or flux_missing:
            reason = evidence_error or ("missing boundary_flux_rmse faces" if flux_missing else "missing heldout_residuals.bc")
            bc_axis = ValidationAxisStatus(
                status="insufficient_evidence",
                label="BC Evidence Unavailable",
                summary=f"Canonical boundary evidence incomplete ({reason}); cannot verify compliance.",
                evidence_scope="none",
            )
        elif case_id in ("Case-1A", "Case-2B"):
            bc_axis = ValidationAxisStatus(
                status="pass_with_limitations",
                label="BC Evidence Present (Step/Flux Caveat)",
                summary=f"Diagnostic held-out BC residual = {bc_res:.2e}; boundary flux RMSE reflects t=0 step singularity corners.",
                evidence_scope="historical_canonical",
                measured_value=bc_res,
            )
        else:
            bc_axis = ValidationAxisStatus(
                status="pass",
                label="BC Evidence Present (Diagnostic)",
                summary=f"Canonical held-out BC residual = {bc_res:.2e}" + (f", max flux RMSE = {max_flux:.2f} (<= {flux_lim:.1f})" if max_flux is not None and flux_lim is not None else "") + ".",
                evidence_scope="historical_canonical",
                measured_value=bc_res,
                threshold=flux_lim,
            )
    else:
        live_bc = _finite_float(live_bc_residual)
        bc_axis = ValidationAxisStatus(
            status="unvalidated",
            label="BCs Unvalidated (On-Demand)",
            summary=(
                f"On-demand held-out BC residual = {live_bc:.2e} (no canonical gate)."
                if live_bc is not None
                else "On-demand training boundary residuals are not gated against canonical benchmarks."
            ),
            evidence_scope="current_run" if live_bc is not None else "none",
            measured_value=live_bc,
        )

    # 5. PDE Residual Compliance
    pde_lim = _finite_float(gates.get("pde_max"))
    if _is_non_finite_provided(live_pde_residual):
        any_gate_failed = True
        pde_axis = ValidationAxisStatus(
            status="fail",
            label="PDE Non-Finite Error",
            summary="Live held-out PDE residual is non-finite (NaN/Inf).",
            evidence_scope="current_run",
            threshold=pde_lim,
        )
    elif exec_mode == "reference":
        pde_axis = ValidationAxisStatus(
            status="not_applicable",
            label="PDE Residual N/A (Reference)",
            summary="Analytical/FDM reference solvers do not evaluate neural autograd PDE residuals.",
            evidence_scope="current_run",
        )
    elif is_canon_pinn and pde_lim is not None:
        heldout = canonical_metrics.get("heldout_residuals") if has_valid_hist_dict else None
        pde_val = _finite_float(heldout.get("pde")) if isinstance(heldout, dict) else None
        if pde_val is not None and not (pde_val < pde_lim):
            any_gate_failed = True
            pde_axis = ValidationAxisStatus(
                status="fail",
                label="PDE Gate Failed",
                summary=f"Canonical held-out PDE residual {pde_val:.3e} >= {pde_lim}.",
                evidence_scope="historical_canonical",
                measured_value=pde_val,
                threshold=pde_lim,
            )
        elif evidence_error is not None or pde_val is None:
            pde_axis = ValidationAxisStatus(
                status="insufficient_evidence",
                label="PDE Evidence Unavailable",
                summary=f"Canonical held-out PDE residual unavailable ({evidence_error or 'missing/null heldout_residuals.pde'}).",
                evidence_scope="none",
                threshold=pde_lim,
            )
        else:
            pde_axis = ValidationAxisStatus(
                status="pass",
                label="PDE Residual Compliant",
                summary=f"Historical canonical held-out Sobol PDE residual = {pde_val:.3e} (< {pde_lim}).",
                evidence_scope="historical_canonical",
                measured_value=pde_val,
                threshold=pde_lim,
            )
    else:
        live_pde = _finite_float(live_pde_residual)
        pde_axis = ValidationAxisStatus(
            status="unvalidated" if live_pde is None or pde_lim is None or live_pde < pde_lim else "warning",
            label="On-Demand PDE Residual",
            summary=(
                f"Live held-out PDE residual = {live_pde:.3e} (unvalidated bounded training)."
                if live_pde is not None
                else "On-demand training PDE residual not evaluated on held-out grid."
            ),
            evidence_scope="current_run" if live_pde is not None else "none",
            measured_value=live_pde,
            threshold=pde_lim,
        )

    # 6. Energy Conservation Compliance (Precedence: non-finite/converged=False/fail > insufficient > warning > caveats > pass)
    eps_lim = _finite_float(gates.get("eps_e_max"))
    du_warn_lim = _finite_float(gates.get("du_rel_diag_warn"))
    if _is_non_finite_provided(live_eps_e) or _is_non_finite_provided(live_du_rel_diff):
        any_gate_failed = True
        energy_axis = ValidationAxisStatus(
            status="fail",
            label="Energy Non-Finite Error",
            summary="Live energy conservation audit produced non-finite (NaN/Inf) values.",
            evidence_scope="current_run",
            threshold=eps_lim,
            units="ratio",
        )
    elif is_canon_ref or (is_canonical and gates.get("reference_only")):
        live_eps = _finite_float(live_eps_e)
        energy_axis = ValidationAxisStatus(
            status="not_applicable" if live_eps is not None else "not_run",
            label="Reference Energy Audit (Informational)" if live_eps is not None else "Reference Energy Audit Not Run",
            summary=(
                f"Measured on-grid Simpson energy imbalance = {live_eps*100:.3f}% (PINN surrogate gate {eps_lim*100:.2f}% does not apply to reference solver)."
                if live_eps is not None and eps_lim is not None
                else (
                    f"Measured on-grid Simpson energy imbalance = {live_eps*100:.3f}% (informational audit)."
                    if live_eps is not None
                    else "On-grid Simpson energy audit was not computed."
                )
            ),
            evidence_scope="current_run" if live_eps is not None else "none",
            measured_value=live_eps,
            threshold=None,
            units="ratio",
        )
    elif is_canon_pinn and eps_lim is not None:
        live_eps = _finite_float(live_eps_e)
        live_du = _finite_float(live_du_rel_diff)
        ec = canonical_metrics.get("energy_convergence") if has_valid_hist_dict else None
        raw_hist_eps = _finite_float(ec.get("gated_value")) if (isinstance(ec, dict) and evidence_error is None) else None
        ref_status, ref_val, ref_reason = (
            _verify_energy_refinement(ec)
            if evidence_error is None
            else ("insufficient_evidence", None, evidence_error)
        )
        nt_verified_401 = ref_status == "ok"
        hist_eps = ref_val if ref_status == "ok" else None
        raw_hist_du = canonical_metrics.get("delta_u_vs_ref_max_rel") if has_valid_hist_dict else None
        hist_du_max = _finite_float(raw_hist_du) if has_valid_hist_dict else None
        hist_du_malformed = has_valid_hist_dict and (
            (du_warn_lim is not None and hist_du_max is None)
            or (du_warn_lim is None and raw_hist_du is not None and hist_du_max is None)
        )

        live_fail = live_eps is not None and at_val_grid and (live_eps > eps_lim)
        hist_fail = raw_hist_eps is not None and (raw_hist_eps > eps_lim)

        du_candidates = [v for v in (live_du, hist_du_max) if v is not None]
        effective_du = max(du_candidates) if du_candidates else None

        if ref_status == "fail":
            any_gate_failed = True
            assert ref_reason is not None
            energy_axis = ValidationAxisStatus(
                status="fail",
                label="Energy Convergence Failed",
                summary=ref_reason,
                evidence_scope="historical_canonical",
                measured_value=ref_val,
                threshold=eps_lim,
                units="ratio",
            )
        elif live_fail or hist_fail:
            any_gate_failed = True
            bad_val = live_eps if live_fail else raw_hist_eps
            assert bad_val is not None
            energy_axis = ValidationAxisStatus(
                status="fail",
                label="Energy Gate Failed",
                summary=f"Energy imbalance {bad_val*100:.3f}% exceeds gate {eps_lim*100:.2f}%.",
                evidence_scope="current_run" if live_fail else "historical_canonical",
                measured_value=bad_val,
                threshold=eps_lim,
                units="ratio",
            )
        elif evidence_error is not None or hist_eps is None or not nt_verified_401:
            reason = evidence_error or ref_reason or "missing/unverified 201-vs-401 energy refinement evidence"
            energy_axis = ValidationAxisStatus(
                status="insufficient_evidence",
                label="Energy Evidence Unavailable",
                summary=(
                    f"Run on-grid imbalance = {live_eps*100:.3f}%, but canonical 201-vs-401 refinement evidence is unavailable ({reason})."
                    if live_eps is not None
                    else f"Canonical 201-vs-401 converged energy conservation evidence is unavailable ({reason})."
                ),
                evidence_scope="current_run" if live_eps is not None else "none",
                measured_value=live_eps,
                threshold=eps_lim,
                units="ratio",
            )
        elif hist_du_malformed:
            energy_axis = ValidationAxisStatus(
                status="insufficient_evidence",
                label="Delta-U Baseline Unavailable",
                summary="Required canonical delta_u_vs_ref_max_rel baseline is missing, null, or non-finite; stored-energy consistency cannot be verified.",
                evidence_scope="current_run" if live_eps is not None else "none",
                measured_value=live_eps,
                threshold=eps_lim,
                units="ratio",
            )
        elif not at_val_grid and live_eps is not None and live_eps > eps_lim:
            energy_axis = ValidationAxisStatus(
                status="warning",
                label="Off-Grid Energy Imbalance Elevated",
                summary=f"Coarse/preview grid imbalance = {live_eps*100:.3f}% exceeds canonical {eps_lim*100:.2f}% threshold (due to coarse quadrature grid).",
                evidence_scope="hybrid" if hist_eps is not None else "current_run",
                measured_value=live_eps,
                threshold=eps_lim,
                units="ratio",
            )
            limitations.append(
                f"Off-grid preview Simpson imbalance is {live_eps*100:.3f}% (> {eps_lim*100:.2f}% canonical gate evaluated on refined grid)."
            )
        elif effective_du is not None and du_warn_lim is not None and effective_du > du_warn_lim:
            detail_parts: list[str] = []
            if live_du is not None:
                detail_parts.append(f"live max-over-time |Delta U - Delta U_ref| = {live_du*100:.2f}%")
            if hist_du_max is not None:
                detail_parts.append(f"canonical baseline peak = {hist_du_max*100:.2f}%")
            tail_note = "; ".join(detail_parts) if detail_parts else "early-window transient"
            limitations.append(
                f"Early-window stored-energy discrepancy vs reference reaches {effective_du*100:.2f}% "
                f"(diagnostic warning threshold {du_warn_lim*100:.1f}%; {tail_note})."
            )
            nt_lbl = "Nt=401" if nt_verified_401 else "converged"
            measured_e = live_eps if live_eps is not None else hist_eps
            assert measured_e is not None
            energy_axis = ValidationAxisStatus(
                status="pass_with_limitations",
                label="Energy Gate Passed (Delta U Caveat)",
                summary=(
                    f"Run imbalance = {measured_e*100:.3f}% <= {eps_lim*100:.2f}% "
                    + (f"(historical {nt_lbl}: {hist_eps*100:.3f}%); " if hist_eps is not None else "; ")
                    + f"|Delta U - Delta U_ref| peaks at {effective_du*100:.2f}%."
                ),
                evidence_scope="hybrid" if (live_eps is not None and hist_eps is not None) else ("current_run" if live_eps is not None else "historical_canonical"),
                measured_value=measured_e,
                threshold=eps_lim,
                units="ratio",
            )
        else:
            nt_lbl = "Nt=401" if nt_verified_401 else "converged"
            if live_eps is not None and hist_eps is not None:
                note_sub = f"Run imbalance = {live_eps*100:.3f}% on requested grid (canonical {nt_lbl}: {hist_eps*100:.3f}%)"
                scope_e: Any = "hybrid" if not at_val_grid else "current_run"
                measured_e = live_eps
            elif live_eps is not None:
                note_sub = f"Validated-grid live imbalance = {live_eps*100:.3f}% (historical metrics unavailable)"
                scope_e = "current_run"
                measured_e = live_eps
            else:
                assert hist_eps is not None
                note_sub = f"Canonical converged imbalance ({nt_lbl}) = {hist_eps*100:.3f}%"
                scope_e = "historical_canonical"
                measured_e = hist_eps
            energy_axis = ValidationAxisStatus(
                status="pass" if (at_val_grid or live_eps is None) else "pass_with_limitations",
                label="Energy Conservation Compliant",
                summary=note_sub + f" <= {eps_lim*100:.2f}%.",
                evidence_scope=scope_e,
                measured_value=measured_e,
                threshold=eps_lim,
                units="ratio",
            )
    else:
        live_eps = _finite_float(live_eps_e)
        energy_axis = ValidationAxisStatus(
            status="unvalidated",
            label="Unvalidated Energy Audit",
            summary=(
                f"Measured on-grid imbalance = {live_eps*100:.3f}% (custom/on-demand run; no canonical gate)."
                if live_eps is not None
                else "Energy imbalance was not measured (custom/on-demand run)."
            ),
            evidence_scope="current_run" if live_eps is not None else "none",
            measured_value=live_eps,
            units="ratio",
        )

    # 7. Reference Comparison Quality
    rel_lim = _finite_float(gates.get("rel_l2_max"))
    eff_ref_kind = (
        comparison_reference_quality_kind
        or reference_quality_kind
        or ("coarse_on_grid_cn" if live_compare_is_coarse else "analytical_exact")
    )
    is_auth_ref = eff_ref_kind in AUTHORITATIVE_REFERENCE_KINDS
    hist_l2 = _finite_float(canonical_metrics.get("relative_l2_delta_t")) if has_valid_hist_dict else None

    if _is_non_finite_provided(live_compare_rel_l2):
        any_gate_failed = True
        cmp_axis = ValidationAxisStatus(
            status="fail",
            label="Comparison Non-Finite Error",
            summary="Live reference comparison produced non-finite (NaN/Inf) relative L2 error.",
            evidence_scope="current_run",
            threshold=rel_lim,
            units="ratio",
        )
    elif live_compare_rel_l2 is not None:
        live_l2 = float(live_compare_rel_l2)
        if is_canon_ref or gates.get("reference_only"):
            cmp_axis = ValidationAxisStatus(
                status="not_applicable",
                label="Reference Discretization Parity",
                summary=f"Reference-vs-reference relative L2 = {live_l2*100:.4f}% ({eff_ref_kind}; PINN surrogate gates do not apply).",
                evidence_scope="current_run",
                measured_value=live_l2,
                threshold=None,
                units="ratio",
            )
        elif not is_canonical or exec_mode == "pinn_train":
            cmp_axis = ValidationAxisStatus(
                status="unvalidated",
                label="Custom / On-Demand Parity",
                summary=f"Live comparison relative L2 = {live_l2*100:.3f}% ({eff_ref_kind}; exploratory metric, no canonical acceptance gate).",
                evidence_scope="current_run",
                measured_value=live_l2,
                units="ratio",
            )
        elif eff_ref_kind == "coarse_on_grid_cn":
            cmp_axis = ValidationAxisStatus(
                status="warning",
                label="Coarse On-Grid CN Parity (Not Validated Benchmark)",
                summary=f"On-grid Crank-Nicolson comparison relative L2 = {live_l2*100:.3f}% includes coarse CN discretization error and is not the validated canonical benchmark.",
                evidence_scope="current_run",
                measured_value=live_l2,
                threshold=rel_lim,
                units="ratio",
            )
            limitations.append(
                f"Reference comparison used coarse on-grid Crank-Nicolson (rel L2 = {live_l2*100:.3f}%), not analytical/validated benchmark truth."
            )
        elif eff_ref_kind in ("non_authoritative_high_nt_cn", "unsupported_high_nt", "validated_benchmark_upsampled"):
            cmp_axis = ValidationAxisStatus(
                status="warning",
                label="Non-Authoritative High-Nt CN (Unaudited nt > 201)",
                summary=(
                    f"Comparison at nt > 201 ({eff_ref_kind}, relative L2 = {live_l2*100:.4f}%) exceeds canonical "
                    "101x101x201 (dt=5.0s) methodology and is non-authoritative."
                ),
                evidence_scope="current_run",
                measured_value=live_l2,
                threshold=rel_lim,
                units="ratio",
            )
            limitations.append(
                f"High-Nt comparison ({eff_ref_kind}, rel L2 = {live_l2*100:.4f}%) exceeds the canonical 101x101x201 (dt=5.0s) validated methodology (temporal upsampling across the t=0 wall step is avoided); verdict is informational/non-authoritative only."
            )
        elif rel_lim is not None and live_l2 > rel_lim:
            any_gate_failed = True
            cmp_axis = ValidationAxisStatus(
                status="fail",
                label="Reference Accuracy Gate Failed",
                summary=f"Live comparison relative L2 {live_l2*100:.3f}% ({eff_ref_kind}) exceeds canonical threshold {rel_lim*100:.2f}%.",
                evidence_scope="current_run",
                measured_value=live_l2,
                threshold=rel_lim,
                units="ratio",
            )
        elif hist_l2 is not None and rel_lim is not None and hist_l2 > rel_lim:
            any_gate_failed = True
            cmp_axis = ValidationAxisStatus(
                status="fail",
                label="Canonical Accuracy Gate Failed",
                summary=f"Historical canonical relative L2 {hist_l2*100:.3f}% exceeds threshold {rel_lim*100:.2f}%.",
                evidence_scope="historical_canonical",
                measured_value=hist_l2,
                threshold=rel_lim,
                units="ratio",
            )
        elif eff_ref_kind == "validated_benchmark_interpolated":
            cmp_axis = ValidationAxisStatus(
                status="pass_with_limitations",
                label="Validated Ref Parity (Interpolated)",
                summary=f"Live comparison against interpolated 101x101x201 validated reference yields relative L2 = {live_l2*100:.4f}%.",
                evidence_scope="current_run",
                measured_value=live_l2,
                threshold=rel_lim,
                units="ratio",
            )
        else:
            cmp_axis = ValidationAxisStatus(
                status="pass",
                label="Reference Comparison Compliant",
                summary=f"Live comparison against authoritative reference ({eff_ref_kind}) yields relative L2 = {live_l2*100:.4f}%.",
                evidence_scope="current_run",
                measured_value=live_l2,
                threshold=rel_lim,
                units="ratio",
            )
    elif is_canon_pinn:
        if hist_l2 is not None and rel_lim is not None and hist_l2 > rel_lim:
            any_gate_failed = True
            cmp_axis = ValidationAxisStatus(
                status="fail",
                label="Canonical Accuracy Gate Failed",
                summary=f"Historical canonical relative L2 {hist_l2*100:.3f}% exceeds threshold {rel_lim*100:.2f}%.",
                evidence_scope="historical_canonical",
                measured_value=hist_l2,
                threshold=rel_lim,
                units="ratio",
            )
        elif evidence_error is not None or hist_l2 is None or rel_lim is None:
            cmp_axis = ValidationAxisStatus(
                status="insufficient_evidence",
                label="Accuracy Baseline Unavailable",
                summary=f"Canonical baseline relative L2 evidence unavailable ({evidence_error or 'missing/null relative_l2_delta_t'}).",
                evidence_scope="none",
                threshold=rel_lim,
                units="ratio",
            )
        else:
            cmp_axis = ValidationAxisStatus(
                status="pass",
                label="Canonical Baseline Verified (Live Pending)",
                summary=f"Historical canonical relative L2 = {hist_l2*100:.4f}% (<= {rel_lim*100:.2f}%); live run-level compare not yet triggered.",
                evidence_scope="historical_canonical",
                measured_value=hist_l2,
                threshold=rel_lim,
                units="ratio",
            )
    else:
        cmp_axis = ValidationAxisStatus(
            status="not_run",
            label="Comparison Not Run",
            summary="Execute Reference Comparison to compute pointwise accuracy against reference solver.",
            evidence_scope="none",
        )

    # 8. Model Validation & Strict Overall Verdict
    if execution_status in ("queued", "running"):
        overall_status: Any = "pending"
        overall_label = "Pending Execution Completion"
        scientifically_validated = False
        model_axis = ValidationAxisStatus(
            status="not_run",
            label="Validation Pending Execution",
            summary="Scientific validation is evaluated only after simulation execution completes.",
            evidence_scope="none",
        )
    elif execution_status in ("failed", "cancelled"):
        overall_status = "fail"
        overall_label = f"Not Validated (Execution {execution_status.title()})"
        scientifically_validated = False
        model_axis = ValidationAxisStatus(
            status="fail",
            label=f"Execution {execution_status.title()}",
            summary=f"Simulation ended with status '{execution_status}'; incomplete or failed runs are never validated.",
            evidence_scope="current_run",
        )
    elif not is_canonical or exec_mode == "pinn_train":
        overall_status = "unvalidated"
        overall_label = "Unvalidated Custom / On-Demand"
        scientifically_validated = False
        model_axis = ValidationAxisStatus(
            status="unvalidated",
            label="Unvalidated Model Run",
            summary="Custom physical specification or bounded on-demand training is not canonically validated.",
            evidence_scope="current_run",
        )
    elif any_gate_failed:
        overall_status = "fail"
        overall_label = "Canonical Validation Failed"
        scientifically_validated = False
        model_axis = ValidationAxisStatus(
            status="fail",
            label="Model Validation Failed",
            summary="One or more required canonical acceptance gates or live checks failed; do not treat as validated.",
            evidence_scope="hybrid" if execution_status == "completed" else "historical_canonical",
        )
    elif is_canon_ref or gates.get("reference_only"):
        overall_status = "reference_only"
        is_coarse_ref = reference_quality_kind == "coarse_on_grid_cn"
        overall_label = (
            "Canonical Reference Solver (Coarse Grid)"
            if is_coarse_ref
            else "Canonical Reference Solver"
        )
        # B2 Single Meaning: scientifically_validated == True strictly reserved for verified canonical PINN checkpoints
        scientifically_validated = False
        model_axis = ValidationAxisStatus(
            status="not_applicable",
            label="Reference-Only (No Canonical PINN)"
            if gates.get("reference_only")
            else ("Canonical Reference Run (Coarse Grid)" if is_coarse_ref else "Canonical Reference Run"),
            summary=(
                "Executed analytical/Crank-Nicolson reference solver (PINN validation gates do not apply; scientifically_validated=False)."
            ),
            evidence_scope="current_run" if execution_status != "not_started" else "none",
        )
    else:
        required_axes = (cfg_status, bc_axis, pde_axis, energy_axis, cmp_axis)
        missing_or_unvalidated = (
            evidence_error is not None
            or any(ax.status in ("insufficient_evidence", "not_run", "unvalidated") for ax in required_axes)
            or (execution_status == "completed" and ic_axis.status in ("insufficient_evidence", "not_run", "unvalidated"))
            or (execution_status == "completed" and exec_axis.status != "pass")
        )
        if missing_or_unvalidated:
            has_unvalidated = any(ax.status == "unvalidated" for ax in (*required_axes, ic_axis))
            overall_status = "unvalidated" if (has_unvalidated and evidence_error is None) else "insufficient_evidence"
            overall_label = "Insufficient Canonical Evidence" if overall_status == "insufficient_evidence" else "Mixed / Unvalidated Evidence"
            scientifically_validated = False
            model_axis = ValidationAxisStatus(
                status="insufficient_evidence" if overall_status == "insufficient_evidence" else "unvalidated",
                label="Insufficient Canonical Evidence",
                summary=(
                    f"Required canonical evidence is missing, incomplete, or mismatched ({evidence_error})."
                    if evidence_error
                    else "One or more required canonical axes lack verified evidence; cannot assert validation."
                ),
                evidence_scope="none",
            )
        else:
            has_limitations = (
                len(limitations) > 0
                or any(
                    ax.status in ("warning", "pass_with_limitations")
                    for ax in (ic_axis, bc_axis, pde_axis, energy_axis, cmp_axis)
                )
            )
            scientifically_validated = True
            if has_limitations:
                overall_status = "pass_with_limitations"
                overall_label = "Canonical Gates Passed (With Disclosed Limitations)"
                model_axis = ValidationAxisStatus(
                    status="pass_with_limitations",
                    label="Canonical Gates Passed (Caveats)",
                    summary="Required canonical L2, energy, PDE, and BC checks hold, with explicitly disclosed diagnostic limitations.",
                    evidence_scope="hybrid" if execution_status == "completed" else "historical_canonical",
                )
            else:
                overall_status = "pass"
                overall_label = "Canonical Validated — All Gates & Diagnostics Clean"
                model_axis = ValidationAxisStatus(
                    status="pass",
                    label="Canonical Validated",
                    summary="All canonical acceptance gates and diagnostic checks hold cleanly.",
                    evidence_scope="hybrid" if execution_status == "completed" else "historical_canonical",
                )

    hist_vs_live = (
        "Evaluated purely against canonical metrics.json & eval_manifest.json benchmark artifacts (no job executed yet)."
        if execution_status == "not_started"
        else (
            f"Combines canonical benchmark artifact gates with live metrics measured on this {nx}x{f'{ny}x' if ny else ''}{nt} run."
            if is_canon_pinn
            else "All metrics originate strictly from this newly executed simulation run (PINN canonical gates do not apply)."
        )
    )

    assessment = ValidationAssessment(
        overall_status=overall_status,
        overall_label=overall_label,
        is_canonical_resolution=at_val_grid,
        historical_vs_live_note=hist_vs_live,
        disclosed_limitations=limitations,
        model_validation=model_axis,
        initial_condition_compliance=ic_axis,
        boundary_condition_compliance=bc_axis,
        pde_residual_compliance=pde_axis,
        energy_conservation_compliance=energy_axis,
        reference_comparison_quality=cmp_axis,
        configuration_validity=cfg_status,
        execution_status=exec_axis,
    )
    return assessment, scientifically_validated


def build_compare_limitations(
    *,
    is_canonical: bool,
    is_step_discontinuous: bool,
    ref_cfg: dict[str, Any],
    ref_quality_kind: str,
    nx: int,
    ny: int | None,
    nt: int,
    dt: float,
    primary_is_prediction: bool,
    du_rel_diff: float | None,
) -> list[str]:
    """Caveats for a live /compare, shared by local and hybrid mode so both disclose the same limits."""
    grid = f"{nx}x{f'{ny}x' if ny is not None else ''}{nt}"
    limitations: list[str] = []
    if not is_canonical:
        limitations.append("Custom configuration: reference comparison measures numerical parity on the selected grid only; canonical acceptance gates do not apply.")
    if is_step_discontinuous:
        limitations.append("Step-discontinuous boundary data: energy imbalance comparison uses post-step window t > 0 to exclude t^{-1/2} startup singularity quadrature artifact (ADR-020).")
    if ref_cfg.get("interpolated_to_request_grid"):
        limitations.append(
            f"Validated 101x101x201 Crank-Nicolson reference was mapped onto request grid {nx}x{ny}x{nt} via {ref_cfg['interpolation_method']}; see coarse_reference_comparison for on-grid CN sensitivity."
        )
    if ref_quality_kind.startswith("validated_benchmark") and primary_is_prediction:
        # Only Case-2B has these kinds. Figures: experiments/pinn/case2b_reference_error.json (checked by tests/test_recorded_numbers.py).
        limitations.append(
            "Case-2B has no exact solution, and the reference is itself off by up to 3.1 K at the first time step and 1.7 K at 10 s near the heated wall (0.08 K on the checked y lines from 50 s on). "
            "The largest error shown is therefore mostly the reference's: against a finer solution the network's largest error is 0.7 K for t >= 5 s (0.86 K at t = 0 on the checked y lines; 0.91 K across all 101x101 points at t = 0)."
        )
    if ref_quality_kind == "coarse_on_grid_cn":
        limitations.append(
            f"Coarse/on-grid Crank-Nicolson reference ({grid}, dt={dt:.2f}s) includes discretization error and is NOT the validated canonical benchmark."
        )
    elif ref_quality_kind in ("non_authoritative_high_nt_cn", "unsupported_high_nt"):
        limitations.append(
            f"High-Nt comparison ({grid}, dt={dt:.2f}s) exceeds canonical 101x101x201 (dt=5.0s) validated methodology; solved CN directly at requested nt to avoid up to 25 K wall-step temporal interpolation error, and verdict is non-authoritative."
        )
    if not primary_is_prediction:
        limitations.append("Primary simulation itself was produced by a reference solver rather than a neural network prediction.")
    if du_rel_diff is None:
        limitations.append("delta_u_rel_diff_at_final is null because net stored-energy change of the reference is ~0 (adiabatic redistribution).")
    return limitations
