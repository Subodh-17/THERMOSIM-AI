"""Pure formatting, parsing, and snapshot-serialization helpers for simulation history and metadata."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import TYPE_CHECKING, Any, Callable, Literal

import numpy as np
from pydantic import ValidationError

from .schemas import ErrorDetail, SimulationHistoryItem

if TYPE_CHECKING:
    from thermosim.physics import ProblemSpec

ValidationDeriver = Callable[..., tuple[bool, str, str]]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def completion_snapshot_json(job: Any) -> dict[str, Any]:
    """The snapshot a finished job hands to the Cloud API, from the GPU worker or the API's own solver."""
    return {
        "energy_payload": job.energy_payload.model_dump(mode="json") if job.energy_payload else {},
        "timing_payload": job.timing_payload.model_dump(mode="json") if job.timing_payload else {},
        "provenance_payload": job.provenance_payload.model_dump(mode="json") if job.provenance_payload else {},
        "delta_u_final_J": job.delta_u_final_J,
        "e_scale_J": job.e_scale_J,
        "live_ic_l_inf": job.live_ic_l_inf,
        "live_pde_residual": job.live_pde_residual,
        "live_bc_residual": job.live_bc_residual,
        "exec_mode_resolved": job.exec_mode_resolved,
    }


def sanitize_history_error(err: ErrorDetail | None) -> ErrorDetail | None:
    if err is None:
        return None
    return ErrorDetail(code=err.code, message=err.message, details=None)


def parse_json_object(raw: str | None) -> tuple[dict[str, Any], bool]:
    if raw is None:
        return {}, False
    try:
        parsed = json.loads(raw)
    except (ValueError, TypeError):
        return {}, True
    if not isinstance(parsed, dict):
        return {}, True
    return parsed, False


def safe_optional_int(val: Any) -> tuple[int | None, bool]:
    if val is None or isinstance(val, bool):
        return (None, isinstance(val, bool))
    try:
        return int(val), False
    except (ValueError, TypeError):
        return None, True


def classify_reference_quality(
    prob: ProblemSpec,
    x: np.ndarray,
    y: np.ndarray | None,
    t: np.ndarray,
    ref_method: str,
    *,
    is_canonical: bool,
) -> str:
    if "analytical" in ref_method.lower():
        return "analytical_exact"
    nx, nt = int(x.shape[0]), int(t.shape[0])
    ny = int(y.shape[0]) if y is not None else None
    if is_canonical and prob.case_id == "Case-2B" and nx == 101 and ny == 101 and nt in (101, 201):
        return "validated_benchmark_exact"
    return "coarse_on_grid_cn"


def build_history_item_from_store_row(
    row: dict[str, Any],
    *,
    derive_validation: ValidationDeriver,
) -> SimulationHistoryItem:
    status = str(row.get("status") or "failed")
    if status not in ("queued", "running", "completed", "failed", "cancelled"):
        status = "failed"
    stage = str(row.get("stage") or "unknown")

    req_dict, req_corrupt = parse_json_object(row.get("request_json"))
    meta_raw = row.get("metadata_json")
    meta_dict, meta_corrupt = parse_json_object(meta_raw) if meta_raw is not None else ({}, False)
    row_corrupt = req_corrupt or meta_corrupt

    err_obj: ErrorDetail | None = None
    err_raw = row.get("error_json")
    if err_raw is not None:
        try:
            parsed_err = ErrorDetail.model_validate_json(err_raw)
            err_obj = sanitize_history_error(parsed_err)
        except (ValidationError, ValueError, TypeError):
            row_corrupt = True
            err_obj = ErrorDetail(
                code="corrupt_record",
                message="Recorded job metadata is incomplete or unreadable.",
                details=None,
            )

    is_interrupted = stage == "interrupted" or (err_obj is not None and err_obj.code == "job_interrupted")
    sci_val, val_status, val_label = derive_validation(
        status=status,
        scientifically_validated=bool(row.get("scientifically_validated", False)),
        validation_status=str(row.get("validation_status") or "insufficient_evidence"),
        validation_label=str(row.get("validation_label") or "Status Unavailable"),
    )

    res_dict = meta_dict.get("resolution") if isinstance(meta_dict.get("resolution"), dict) else {}
    nx_val, nx_bad = safe_optional_int(res_dict.get("nx") if res_dict.get("nx") is not None else req_dict.get("nx"))
    ny_val, ny_bad = safe_optional_int(res_dict.get("ny") if "ny" in res_dict else req_dict.get("ny"))
    nt_val, nt_bad = safe_optional_int(res_dict.get("nt") if res_dict.get("nt") is not None else req_dict.get("nt"))
    if nx_bad or ny_bad or nt_bad:
        row_corrupt = True

    topts = req_dict.get("training_options") if isinstance(req_dict.get("training_options"), dict) else {}
    exec_mode = str(meta_dict.get("execution_mode") or req_dict.get("execution_mode") or "unknown")
    model_type = meta_dict.get("model_type")
    if model_type is None and exec_mode == "pinn_train":
        model_type = topts.get("model_type")

    case_id = meta_dict.get("case_id")
    if case_id is None:
        case_id = req_dict.get("case_id")
    case_label = str(case_id) if case_id else "custom-problem"

    expired = bool(row.get("results_expired", False))
    if status in ("queued", "running"):
        results_available = False
        results_status: Literal["available", "expired", "corrupt", "pending", "unavailable"] = "pending"
    elif status in ("failed", "cancelled"):
        results_available = False
        results_status = "unavailable"
    elif expired:
        results_available = False
        results_status = "expired"
    elif row_corrupt or meta_raw is None or not bool(row.get("result_file_valid", False)):
        results_available = False
        results_status = "corrupt"
        if err_obj is None:
            err_obj = ErrorDetail(
                code="simulation_results_corrupt",
                message="Persisted simulation output files are missing or unreadable.",
                details=None,
            )
    else:
        results_available = True
        results_status = "available"

    return SimulationHistoryItem(
        simulation_id=str(row["simulation_id"]),
        case_id=case_label,
        execution_mode=exec_mode,
        parallel_backend=str(req_dict.get("parallel_backend") or "auto"),
        status=status,  # type: ignore[arg-type]
        stage=stage,
        is_interrupted=is_interrupted,
        is_canonical=bool(row.get("is_canonical", False)),
        scientifically_validated=sci_val,
        validation_status=val_status,  # type: ignore[arg-type]
        validation_label=val_label,
        model_type=str(model_type) if model_type is not None else None,
        compute_device=str(meta_dict.get("compute_device") or req_dict.get("device") or "cpu"),
        nx=nx_val,
        ny=ny_val,
        nt=nt_val,
        execution_time_s=row.get("execution_time_s"),
        created_at_utc=str(row.get("created_at_utc") or ""),
        started_at_utc=row.get("started_at_utc"),
        completed_at_utc=row.get("completed_at_utc"),
        error=err_obj,
        results_available=results_available,
        results_status=results_status,
    )


def build_history_item_from_job(
    job: Any,
    *,
    field_cache: Any,
    derive_validation: ValidationDeriver,
) -> SimulationHistoryItem:
    sci_val, val_status, val_label = derive_validation(
        status=job.status,
        scientifically_validated=job.scientifically_validated,
        validation_status=job.validation_status,
        validation_label=job.validation_label,
    )
    err_obj = sanitize_history_error(job.error)
    is_interrupted = job.stage == "interrupted" or (err_obj is not None and err_obj.code == "job_interrupted")
    if job.status in ("queued", "running"):
        results_available = False
        results_status: Literal["available", "expired", "corrupt", "pending", "unavailable"] = "pending"
    elif job.status == "completed":
        if job.metadata is not None and field_cache.contains(job.simulation_id):
            results_available = True
            results_status = "available"
        elif job.results_memory_expired or field_cache.was_evicted(job.simulation_id):
            job.results_memory_expired = True
            results_available = False
            results_status = "expired"
        else:
            results_available = False
            results_status = "unavailable"
    else:
        results_available = False
        results_status = "unavailable"
    return SimulationHistoryItem(
        simulation_id=job.simulation_id,
        case_id=job.case_id or "custom-problem",
        execution_mode=job.execution_mode,
        parallel_backend=job.parallel_backend,
        status=job.status,  # type: ignore[arg-type]
        stage=job.stage,
        is_interrupted=is_interrupted,
        is_canonical=job.is_canonical,
        scientifically_validated=sci_val,
        validation_status=val_status,  # type: ignore[arg-type]
        validation_label=val_label,
        model_type=job.metadata.model_type if job.metadata is not None else job.model_type,
        compute_device=job.metadata.compute_device if job.metadata is not None else job.compute_device,
        nx=job.nx,
        ny=job.ny,
        nt=job.nt,
        execution_time_s=job.execution_time_s,
        created_at_utc=job.created_at_utc,
        started_at_utc=job.started_at_utc,
        completed_at_utc=job.completed_at_utc,
        error=err_obj,
        results_available=results_available,
        results_status=results_status,
    )
