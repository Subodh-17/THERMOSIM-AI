"""Simulation orchestration, validation, caching, concurrency control, and comparison services."""

from __future__ import annotations

import asyncio
from concurrent.futures import Future
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import logging
import math
import threading
import time
from typing import Any, Iterator, Literal
import uuid

import numpy as np
from scipy.interpolate import RegularGridInterpolator
import torch

from thermosim.parallel import (
    detect_cpu_topology,
    predict_cuda_gpu,
    predict_seq_cpu,
    predict_thread_cpu,
)
from thermosim.physics import (
    BoundaryCondition,
    MaterialProperties,
    ProblemSpec,
    audit_energy_conservation,
    compute_boundary_flux_mismatch,
    compute_error_metrics,
    get_canonical_case,
    list_canonical_cases,
)
from thermosim.pinn import (
    PINNConfig,
    PINNModel,
    compute_pinn_losses,
    energy_window_start,
    enforce_tf32_off,
    eval_boundary_normal_derivs,
    predict_T_grid,
    resolve_step_lift_params,
    sample_collocation_batch,
    train_pinn,
    validation_axes,
)
from thermosim.reference import ANALYTICAL_CASE_IDS, evaluate_analytical, solve_reference
from .core import BackendRuntime, BackendSettings, BoundedFieldCache, CANONICAL_VALIDATED_RESOLUTIONS, estimate_job_memory_mb
from .binary_protocol import DTypeName, encode_binary_envelope
from .store import JobStore, ResultCorruptError, ResultExpiredError
from .schemas import (
    BoundaryConditionInput,
    CanonicalValidationBaseline,
    CaseDetailResponse,
    CaseSummaryResponse,
    CoarseReferenceComparison,
    CompareRequest,
    CompareResponse,
    CoordinatesPayload,
    EnergyComparisonPayload,
    EnergyMetricsPayload,
    ErrorDetail,
    ExecutionTimingPayload,
    HealthResponse,
    InitialConditionInput,
    PredictionProvenancePayload,
    ReferenceComparisonMetrics,
    ResourceLimitsInfo,
    SimulationHistoryItem,
    SimulationListResponse,
    SimulationMetadataResponse,
    SimulationResultsResponse,
    SimulationRunRequest,
    SimulationStatusResponse,
    SystemInfoResponse,
    TemperatureFieldPayload,
)
from .validation import (
    AUTHORITATIVE_REFERENCE_KINDS,
    CANONICAL_THRESHOLDS,
    METRIC_DEFINITIONS,
    build_validation_assessment,
    compute_auto_strides,
    is_validated_resolution,
)

log = logging.getLogger("thermosim.backend")


class BackendError(Exception):
    """Structured API error carrying HTTP status code and JSON error envelope."""

    def __init__(self, status_code: int, code: str, message: str, details: Any | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class _ResolvedProblem:
    problem: ProblemSpec
    is_canonical: bool
    nx: int
    ny: int | None
    nt: int
    exec_mode: str
    target_device: str
    estimated_memory_mb: dict[str, float] = field(default_factory=dict)


@dataclass
class _SimulationJob:
    simulation_id: str
    created_at_utc: str
    is_canonical: bool
    case_id: str = "custom-problem"
    execution_mode: str = "pinn_pretrained"
    parallel_backend: str = "auto"
    compute_device: str = "cpu"
    model_type: str | None = None
    nx: int | None = None
    ny: int | None = None
    nt: int | None = None
    scientifically_validated: bool = False
    validation_status: str = "pending"
    validation_label: str = "Pending Execution Completion"
    status: str = "queued"
    stage: str = "queued"
    started_at_utc: str | None = None
    completed_at_utc: str | None = None
    execution_time_s: float | None = None
    error: ErrorDetail | None = None
    abort_reason: str | None = None
    deadline: float | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event)
    done_event: threading.Event = field(default_factory=threading.Event)
    future: Future[Any] | None = None

    # Populated upon completion
    problem: ProblemSpec | None = None
    metadata: SimulationMetadataResponse | None = None
    results_memory_expired: bool = False
    _field_cache: BoundedFieldCache | None = field(default=None, repr=False, compare=False)
    _inline_T_field: np.ndarray | None = field(default=None, repr=False, compare=False)

    @property
    def T_field(self) -> np.ndarray | None:
        if self._inline_T_field is not None:
            return self._inline_T_field
        if self._field_cache is not None:
            return self._field_cache.peek_T_field(self.simulation_id)
        return None

    @T_field.setter
    def T_field(self, value: np.ndarray | None) -> None:
        if value is None:
            self._inline_T_field = None
            return
        if self._field_cache is not None and self._field_cache.replace_T_field(self.simulation_id, value):
            self._inline_T_field = None
            return
        self._inline_T_field = value
    energy_payload: EnergyMetricsPayload | None = None
    max_energy_imbalance: float | None = None
    delta_u_final_J: float | None = None
    e_scale_J: float | None = None
    live_ic_l_inf: float | None = None
    live_pde_residual: float | None = None
    live_bc_residual: float | None = None
    canonical_metrics_ref: dict[str, Any] | None = None
    evidence_error_ref: str | None = None
    reference_quality_kind: str | None = None
    exec_mode_resolved: str = "pinn_pretrained"
    timing_payload: ExecutionTimingPayload | None = None
    provenance_payload: PredictionProvenancePayload | None = None


def _build_ic_callable(ic_in: InitialConditionInput, Lx: float, Ly: float | None, dim: int):
    cx = ic_in.center_x_m if ic_in.center_x_m is not None else 0.5 * Lx
    cy = ic_in.center_y_m if ic_in.center_y_m is not None else (0.5 * Ly if Ly is not None else 0.0)

    if ic_in.kind == "uniform":
        val = float(ic_in.t0_k)
        return (
            (lambda x: np.full_like(np.asarray(x, dtype=np.float64), val, dtype=np.float64))
            if dim == 1
            else (lambda x, y: np.full_like(np.asarray(x, dtype=np.float64), val, dtype=np.float64))
        )
    if ic_in.kind == "gaussian_hotspot":
        t0, amp, sig2 = float(ic_in.t0_k), float(ic_in.amplitude_k), float(ic_in.sigma_m) ** 2
        if dim == 1:
            return lambda x: t0 + amp * np.exp(-((np.asarray(x, dtype=np.float64) - cx) ** 2) / (2.0 * sig2))
        return lambda x, y: t0 + amp * np.exp(
            -(((np.asarray(x, dtype=np.float64) - cx) ** 2 + (np.asarray(y, dtype=np.float64) - cy) ** 2) / (2.0 * sig2))
        )
    # "sine"
    t0, amp = float(ic_in.t0_k), float(ic_in.amplitude_k)
    if dim == 1:
        return lambda x: t0 + amp * np.sin(math.pi * np.asarray(x, dtype=np.float64) / Lx)
    assert Ly is not None
    return lambda x, y: t0 + amp * np.sin(math.pi * np.asarray(x, dtype=np.float64) / Lx) * np.sin(
        math.pi * np.asarray(y, dtype=np.float64) / Ly
    )


def _has_t0_dirichlet_ic_mismatch(
    dim: int,
    lx: float,
    ly: float | None,
    ic_fn: Any,
    bcs: dict[str, BoundaryCondition],
) -> bool:
    """Return True iff any Dirichlet boundary face disagrees with initial condition at t = 0."""
    n_samples = 17
    if dim == 1:
        probes: tuple[tuple[str, np.ndarray], ...] = (
            ("left", np.array([0.0], dtype=np.float64)),
            ("right", np.array([lx], dtype=np.float64)),
        )
        for face, x_pt in probes:
            bc = bcs[face]
            if bc.kind != "dirichlet" or bc.value is None:
                continue
            ic_val = float(np.asarray(ic_fn(x_pt), dtype=np.float64).reshape(-1)[0])
            bc_val = float(bc.value)
            tol = 1e-6 * max(1.0, abs(ic_val), abs(bc_val))
            if abs(ic_val - bc_val) > tol:
                return True
        return False

    assert ly is not None
    xs = np.linspace(0.0, lx, n_samples, dtype=np.float64)
    ys = np.linspace(0.0, float(ly), n_samples, dtype=np.float64)
    probes_2d: tuple[tuple[str, np.ndarray, np.ndarray], ...] = (
        ("left", np.zeros_like(ys), ys),
        ("right", np.full_like(ys, lx), ys),
        ("bottom", xs, np.zeros_like(xs)),
        ("top", xs, np.full_like(xs, float(ly))),
    )
    for face, x_pts, y_pts in probes_2d:
        bc = bcs[face]
        if bc.kind != "dirichlet" or bc.value is None:
            continue
        ic_vals = np.asarray(ic_fn(x_pts, y_pts), dtype=np.float64)
        bc_val = float(bc.value)
        tol = 1e-6 * max(1.0, float(np.max(np.abs(ic_vals))), abs(bc_val))
        if float(np.max(np.abs(ic_vals - bc_val))) > tol:
            return True
    return False


def _bc_to_domain(bc_in: BoundaryConditionInput, is_si: bool) -> BoundaryCondition:
    if is_si and bc_in.kind == "dirichlet" and bc_in.value is not None and bc_in.value <= 0.0:
        raise BackendError(422, "invalid_physical_input", f"Dirichlet temperature must be > 0 K, got {bc_in.value}.")
    if is_si and bc_in.kind == "robin" and bc_in.t_inf is not None and bc_in.t_inf <= 0.0:
        raise BackendError(422, "invalid_physical_input", f"Robin ambient T_inf must be > 0 K, got {bc_in.t_inf}.")
    return BoundaryCondition(kind=bc_in.kind, value=bc_in.value, h=bc_in.h, t_inf=bc_in.t_inf)


class SimulationManager:
    """Thread-safe scientific simulation lifecycle manager and case registry."""

    def __init__(
        self,
        runtime: BackendRuntime,
        store: JobStore | None = None,
        recovered_interrupted_jobs: int = 0,
    ) -> None:
        self.runtime = runtime
        self.settings: BackendSettings = runtime.settings
        self.store = store
        self._recovered_interrupted_jobs = int(recovered_interrupted_jobs)
        self._jobs_lock = threading.Lock()
        self._worker_local = threading.local()
        self._jobs: dict[str, _SimulationJob] = {}
        self._last_queue_counts: tuple[int, int] = (0, 0)
        self._evidence_lock = threading.Lock()
        # Content-addressed cache keyed on ((len, sha256) of metrics, (len, sha256) of eval_manifest)
        self._canonical_metrics_cache: dict[
            str,
            tuple[tuple[tuple[int, str], tuple[int, str] | None], dict[str, Any] | None, str | None, str | None],
        ] = {}
        self._validated_2b_lock = threading.Lock()
        self._validated_2b_ref_cache: tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray] | None = None
        self._high_nt_2b_ref_cache: dict[int, tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]] = {}

    def _read_canonical_evidence(
        self,
        case_id: str,
        expected_ckpt_sha: str | None = None,
    ) -> tuple[dict[str, Any] | None, str | None]:
        """Load canonical metrics.json + verify eval_manifest.json and model.pt SHA-256 content identity."""
        import json

        cdir = self.settings.outputs_dir / case_id
        mpath = cdir / "metrics.json"
        epath = cdir / "eval_manifest.json"
        ptpath = cdir / "model.pt"

        if not mpath.is_file():
            with self._evidence_lock:
                self._canonical_metrics_cache.pop(case_id, None)
            return None, "metrics_missing"

        try:
            m_bytes = mpath.read_bytes()
        except OSError:
            with self._evidence_lock:
                self._canonical_metrics_cache.pop(case_id, None)
            return None, "corrupt_json"
        m_digest = (len(m_bytes), hashlib.sha256(m_bytes).hexdigest())

        e_bytes: bytes | None = None
        e_digest: tuple[int, str] | None = None
        if epath.is_file():
            try:
                e_bytes = epath.read_bytes()
                e_digest = (len(e_bytes), hashlib.sha256(e_bytes).hexdigest())
            except OSError:
                e_bytes = None
                e_digest = (-1, "")

        actual_sha: str | None = None
        if expected_ckpt_sha is None and ptpath.is_file():
            try:
                actual_sha = hashlib.sha256(ptpath.read_bytes()).hexdigest()
            except OSError:
                actual_sha = None
        elif expected_ckpt_sha is not None and not ptpath.is_file():
            actual_sha = None

        content_key = (m_digest, e_digest)
        with self._evidence_lock:
            cached = self._canonical_metrics_cache.get(case_id)
            if cached is not None and cached[0] == content_key:
                _ck, data, eval_sha, parse_err = cached
            else:
                parse_err = None
                data = None
                eval_sha = None
                try:
                    raw_m = json.loads(m_bytes.decode("utf-8"))
                    if not isinstance(raw_m, dict):
                        parse_err = "invalid_metrics_schema"
                    else:
                        data = raw_m
                except (UnicodeDecodeError, json.JSONDecodeError):
                    parse_err = "corrupt_json"

                if parse_err is None:
                    if not epath.is_file():
                        parse_err = "eval_manifest_missing"
                    elif e_bytes is None:
                        parse_err = "corrupt_json"
                    else:
                        try:
                            raw_e = json.loads(e_bytes.decode("utf-8"))
                            if not isinstance(raw_e, dict):
                                parse_err = "invalid_metrics_schema"
                            else:
                                sh = raw_e.get("checkpoint_sha256")
                                eval_sha = sh if isinstance(sh, str) else None
                        except (UnicodeDecodeError, json.JSONDecodeError):
                            parse_err = "corrupt_json"

                self._canonical_metrics_cache[case_id] = (content_key, data, eval_sha, parse_err)

        if parse_err is not None:
            return data, parse_err

        ckpt_sha = expected_ckpt_sha or actual_sha
        if ckpt_sha is None:
            return data, "checkpoint_missing"
        if eval_sha is None or ckpt_sha != eval_sha:
            return data, "checkpoint_hash_mismatch"
        return data, None

    def _read_canonical_metrics(self, case_id: str) -> dict[str, Any] | None:
        data, _err = self._read_canonical_evidence(case_id)
        return data

    def _case_checkpoint_info(self, case_id: str) -> tuple[bool, str | None, str | None, dict[str, Any] | None]:
        cdir = self.settings.outputs_dir / case_id
        man_p = cdir / "manifest.json"
        pt_p = cdir / "model.pt"
        if not (man_p.is_file() and pt_p.is_file()):
            return False, None, None, None
        import json

        try:
            manifest = json.loads(man_p.read_text(encoding="utf-8"))
            if not isinstance(manifest, dict):
                return False, None, None, None
            pinn_cfg = manifest.get("pinn_config")
            if not isinstance(pinn_cfg, dict):
                pinn_cfg = {}
            mtype = str(pinn_cfg.get("model_type", "mlp"))
            sha = hashlib.sha256(pt_p.read_bytes()).hexdigest()
            return True, mtype, sha, pinn_cfg
        except (OSError, json.JSONDecodeError, ValueError):
            return False, None, None, None

    def shutdown(self, grace_s: float | None = None) -> None:
        """Signal running jobs, cancel queued futures as job_interrupted, and bound executor wait."""
        running_futures: list[Future[Any]] = []
        with self._jobs_lock:
            for job in self._jobs.values():
                if job.status in ("queued", "running"):
                    job.abort_reason = "shutdown"
                    job.cancel_event.set()
                    if job.status == "queued" and job.future is not None and job.future.cancel():
                        err = ErrorDetail(
                            code="job_interrupted",
                            message="Simulation interrupted by backend shutdown.",
                        )
                        completed_at = _utc_now_iso()
                        self._transition_locked(
                            job,
                            status="failed",
                            stage="interrupted",
                            scientifically_validated=False,
                            validation_status="fail",
                            validation_label="Not Validated (Execution Failed)",
                            completed_at_utc=completed_at,
                            error=err,
                        )
                        job.done_event.set()
                        log.warning(
                            "job_interrupted job_id=%s stage=interrupted status=failed error_code=job_interrupted",
                            job.simulation_id,
                        )
                    elif job.future is not None and not job.future.done():
                        running_futures.append(job.future)
        t_sd0 = time.perf_counter()
        log.info("shutdown_started running_futures=%d grace_s=%s", len(running_futures), grace_s)
        self.runtime.shutdown(grace_s=grace_s, running_futures=running_futures)
        log.info("shutdown_completed duration_s=%.6f", time.perf_counter() - t_sd0)

    def health(self) -> HealthResponse:
        acquired = self._jobs_lock.acquire(timeout=0.01)
        if acquired:
            try:
                active = sum(1 for j in self._jobs.values() if j.status == "running")
                queued = sum(1 for j in self._jobs.values() if j.status == "queued")
                self._last_queue_counts = (active, queued)
            finally:
                self._jobs_lock.release()
        else:
            active, queued = self._last_queue_counts
        store_state: Literal["ok", "disabled", "error"] = "disabled"
        if self.store is not None:
            store_state = self.store.ping_status()  # type: ignore[assignment]
        return HealthResponse(
            status="ok",
            app_name=self.settings.app_name,
            app_version=self.settings.app_version,
            active_jobs=active,
            queued_jobs=queued,
            cuda_available=torch.cuda.is_available(),
            compares_in_flight=self.runtime.compares_in_flight,
            store=store_state,
            recovered_interrupted_jobs=self._recovered_interrupted_jobs,
        )

    def system_info(self) -> SystemInfoResponse:
        import sys

        topo = detect_cpu_topology()
        cuda_ok = torch.cuda.is_available()
        gpu_name = torch.cuda.get_device_name(0) if cuda_ok else None
        devices = ["cpu", "cuda"] if cuda_ok else ["cpu"]
        return SystemInfoResponse(
            app_name=self.settings.app_name,
            app_version=self.settings.app_version,
            python_version=sys.version.split()[0],
            torch_version=torch.__version__,
            cuda_available=cuda_ok,
            cuda_device_name=gpu_name,
            cpu_physical_cores=topo.physical_cores,
            cpu_logical_cores=topo.logical_cores,
            supported_devices=devices,
            supported_model_types=["mlp", "step_lifted"],
            supported_execution_modes=["pinn", "pinn_pretrained", "pinn_train", "reference"],
            allow_tf32=False,
            resource_limits=ResourceLimitsInfo(
                max_total_grid_points=self.settings.max_total_grid_points,
                max_canonical_2d_grid_points=self.settings.max_canonical_2d_grid_points,
                max_spatial_dim=self.settings.max_spatial_dim,
                max_time_steps=self.settings.max_time_steps,
                max_response_points=self.settings.max_response_points,
                max_workers=self.settings.max_workers,
                max_queued_jobs=self.settings.max_queued_jobs,
                max_train_adam_steps=self.settings.max_train_adam_steps,
                max_train_collocation_points=self.settings.max_train_collocation_points,
                max_estimated_ram_mb=self.settings.max_estimated_ram_mb,
                max_estimated_vram_mb=self.settings.max_estimated_vram_mb,
                job_timeout_s=self.settings.job_timeout_s,
            ),
        )

    def list_cases(self) -> list[CaseSummaryResponse]:
        summaries: list[CaseSummaryResponse] = []
        for cid in list_canonical_cases():
            prob = get_canonical_case(cid)
            has_ckpt, mtype, sha, _cfg = self._case_checkpoint_info(cid)
            gates = CANONICAL_THRESHOLDS.get(cid, {})
            is_ref_only = bool(gates.get("reference_only", False))
            modes = ["pinn_pretrained", "pinn_train", "reference"] if has_ckpt else ["pinn_train", "reference"]
            val_res = CANONICAL_VALIDATED_RESOLUTIONS.get(cid)
            if is_ref_only:
                metrics, ev_err = None, None
                assess_mode = "reference"
            elif not has_ckpt:
                metrics, ev_err = None, "checkpoint_missing"
                assess_mode = "pinn_pretrained"
            else:
                metrics, ev_err = self._read_canonical_evidence(cid, expected_ckpt_sha=sha)
                assess_mode = "pinn_pretrained"
            temp_u = "dimensionless" if prob.units.startswith("Dimensionless") else "K"
            assess, sci_ok = build_validation_assessment(
                case_id=cid,
                is_canonical=True,
                exec_mode=assess_mode,
                execution_status="not_started",
                nx=int(val_res["nx"]) if val_res and val_res["nx"] else 101,
                ny=int(val_res["ny"]) if val_res and val_res["ny"] else None,
                nt=int(val_res["nt"]) if val_res and val_res["nt"] else 101,
                temp_unit=temp_u,
                canonical_metrics=metrics,
                evidence_error=ev_err,
            )
            summaries.append(
                CaseSummaryResponse(
                    case_id=prob.case_id,
                    description=prob.description,
                    dimension=prob.dimension,
                    units=prob.units,
                    material_name=prob.material.name,
                    Lx=prob.Lx,
                    Ly=prob.Ly,
                    t_max=prob.t_max,
                    checkpoint_available=has_ckpt,
                    model_type=mtype,
                    supported_execution_modes=modes,
                    scientifically_validated=bool(has_ckpt and not is_ref_only and sci_ok),
                    validated_resolution=val_res,
                    validation_summary_status=assess.overall_status,
                )
            )
        return summaries

    def get_case(self, case_id: str) -> CaseDetailResponse:
        try:
            prob = get_canonical_case(case_id)
        except KeyError as exc:
            raise BackendError(404, "case_not_found", str(exc)) from exc
        has_ckpt, mtype, sha, pinn_cfg = self._case_checkpoint_info(case_id)
        gates = CANONICAL_THRESHOLDS.get(case_id, {})
        is_ref_only = bool(gates.get("reference_only", False))
        modes = ["pinn_pretrained", "pinn_train", "reference"] if has_ckpt else ["pinn_train", "reference"]
        val_res = CANONICAL_VALIDATED_RESOLUTIONS.get(case_id)
        if is_ref_only:
            metrics, ev_err = None, None
            assess_mode = "reference"
        elif not has_ckpt:
            metrics, ev_err = None, "checkpoint_missing"
            assess_mode = "pinn_pretrained"
        else:
            metrics, ev_err = self._read_canonical_evidence(case_id, expected_ckpt_sha=sha)
            assess_mode = "pinn_pretrained"
        temp_u = "dimensionless" if prob.units.startswith("Dimensionless") else "K"
        assess, sci_ok = build_validation_assessment(
            case_id=case_id,
            is_canonical=True,
            exec_mode=assess_mode,
            execution_status="not_started",
            nx=int(val_res["nx"]) if val_res and val_res["nx"] else 101,
            ny=int(val_res["ny"]) if val_res and val_res["ny"] else None,
            nt=int(val_res["nt"]) if val_res and val_res["nt"] else 101,
            temp_unit=temp_u,
            canonical_metrics=metrics,
            evidence_error=ev_err,
        )
        return CaseDetailResponse(
            case_id=prob.case_id,
            manifest=prob.case_manifest(),
            checkpoint_available=has_ckpt,
            model_type=mtype,
            checkpoint_sha256=sha,
            pinn_config=pinn_cfg,
            canonical_metrics=metrics,
            supported_execution_modes=modes,
            scientifically_validated=bool(has_ckpt and not is_ref_only and sci_ok),
            validated_resolution=val_res,
            validation_assessment=assess,
        )

    def _resolve_problem_and_validate(self, req: SimulationRunRequest) -> _ResolvedProblem:
        base_prob: ProblemSpec | None = None
        if req.case_id is not None:
            try:
                base_prob = get_canonical_case(req.case_id)
            except KeyError as exc:
                raise BackendError(404, "case_not_found", str(exc)) from exc

        has_overrides = any(
            x is not None
            for x in (
                req.dimension,
                req.geometry,
                req.t_max,
                req.material,
                req.initial_temperature,
                req.boundary_conditions,
            )
        )

        if not has_overrides and base_prob is not None:
            prob = base_prob
            is_canonical = True
        else:
            is_canonical = False
            dim = req.dimension or (base_prob.dimension if base_prob else 1)
            lx = req.geometry.Lx if req.geometry else (base_prob.Lx if base_prob else 0.4)
            ly = (req.geometry.Ly if req.geometry else (base_prob.Ly if base_prob else 0.3)) if dim == 2 else None
            if dim == 2 and ly is None:
                raise BackendError(422, "invalid_geometry", "2D custom configuration requires geometry.Ly > 0.")
            if dim == 1 and req.geometry is not None and req.geometry.Ly is not None:
                raise BackendError(422, "invalid_geometry", "1D simulation must not specify geometry.Ly.")
            if req.dimension is not None and base_prob is not None and req.dimension != base_prob.dimension:
                if req.boundary_conditions is None or req.initial_temperature is None:
                    raise BackendError(
                        422,
                        "incompatible_overrides",
                        "Changing spatial dimension requires explicit boundary_conditions and initial_temperature.",
                    )

            t_max = req.t_max if req.t_max is not None else (base_prob.t_max if base_prob else 1000.0)
            is_si = (base_prob is None) or (base_prob.units != "Dimensionless (DeepXDE parity)")

            if req.material is not None:
                mat = MaterialProperties(
                    name=req.material.name,
                    k=req.material.k,
                    rho=req.material.rho,
                    cp=req.material.cp,
                    source_citation="User-supplied via backend API",
                )
            else:
                assert base_prob is not None
                mat = base_prob.material

            if req.initial_temperature is not None:
                if is_si and req.initial_temperature.t0_k <= 0.0:
                    raise BackendError(
                        422,
                        "invalid_physical_input",
                        f"Initial temperature baseline t0_k must be > 0 K, got {req.initial_temperature.t0_k}.",
                    )
                if is_si and (req.initial_temperature.t0_k + min(0.0, req.initial_temperature.amplitude_k)) <= 0.0:
                    raise BackendError(
                        422,
                        "invalid_physical_input",
                        "Initial temperature perturbation produces non-positive absolute Kelvin temperature.",
                    )
                ic_fn = _build_ic_callable(req.initial_temperature, lx, ly, dim)
                ic_desc = (
                    f"Custom {req.initial_temperature.kind} IC (T0={req.initial_temperature.t0_k} K, "
                    f"amp={req.initial_temperature.amplitude_k} K)"
                )
            else:
                assert base_prob is not None
                ic_fn = base_prob.ic_fn
                ic_desc = base_prob.ic_description

            if req.boundary_conditions is not None:
                expected_faces = {"left", "right"} if dim == 1 else {"left", "right", "bottom", "top"}
                if set(req.boundary_conditions.keys()) != expected_faces:
                    raise BackendError(
                        422,
                        "invalid_boundary_conditions",
                        f"{dim}D problem requires exact boundary keys {sorted(expected_faces)}, "
                        f"got {sorted(req.boundary_conditions.keys())}.",
                    )
                bcs = {k: _bc_to_domain(v, is_si=is_si) for k, v in req.boundary_conditions.items()}
            else:
                assert base_prob is not None
                bcs = dict(base_prob.bcs)

            if base_prob and req.boundary_conditions is None and req.initial_temperature is None:
                is_step = bool(base_prob.is_step_discontinuous)
            else:
                is_step = _has_t0_dirichlet_ic_mismatch(dim, lx, ly, ic_fn, bcs)
            cid = f"custom-{base_prob.case_id if base_prob else 'problem'}"
            try:
                prob = ProblemSpec(
                    case_id=cid,
                    description=f"Custom configuration based on {base_prob.case_id}" if base_prob else "Custom heat conduction setup",
                    dimension=dim,
                    Lx=lx,
                    Ly=ly,
                    t_max=t_max,
                    material=mat,
                    ic_fn=ic_fn,
                    bcs=bcs,
                    is_step_discontinuous=is_step,
                    units=base_prob.units if (base_prob and req.material is None and not is_si) else "SI (m, s, K, W, kg, J)",
                    ic_description=ic_desc,
                    source_method="Backend custom specification (unvalidated)",
                )
            except Exception as exc:
                raise BackendError(422, "invalid_problem_spec", str(exc)) from exc

        # Resolve grid sizes BEFORE any allocation
        dim = prob.dimension
        nx = req.nx if req.nx is not None else (101 if dim == 1 else 51)
        if dim == 1:
            if req.ny is not None:
                raise BackendError(422, "invalid_grid", "1D simulation cannot specify 'ny'.")
            ny = None
        else:
            ny = req.ny if req.ny is not None else 51
        nt = req.nt

        exec_mode = "pinn_pretrained" if req.execution_mode == "pinn" else req.execution_mode

        if nx > self.settings.max_spatial_dim or (ny is not None and ny > self.settings.max_spatial_dim):
            raise BackendError(
                422,
                "resource_limit_exceeded",
                f"Spatial grid size exceeds max_spatial_dim={self.settings.max_spatial_dim}.",
            )
        if nt > self.settings.max_time_steps:
            raise BackendError(
                422,
                "resource_limit_exceeded",
                f"Temporal step count exceeds max_time_steps={self.settings.max_time_steps}.",
            )
        total_pts = nt * nx * (ny if ny is not None else 1)
        canonical_2d_admissible = (
            is_canonical
            and dim == 2
            and exec_mode in ("pinn_pretrained", "reference")
            and self.settings.max_total_grid_points >= 250_000
            and nx <= 101
            and (ny is not None and ny <= 101)
            and nt <= 101
            and total_pts <= self.settings.max_canonical_2d_grid_points
        )
        effective_grid_cap = (
            self.settings.max_canonical_2d_grid_points if canonical_2d_admissible else self.settings.max_total_grid_points
        )
        if total_pts > effective_grid_cap:
            msg = (
                f"Requested grid ({total_pts:,} points) exceeds canonical validated limit={effective_grid_cap:,}."
                if canonical_2d_admissible
                else (
                    f"Requested grid ({total_pts:,} points) exceeds general/custom limit="
                    f"{self.settings.max_total_grid_points:,} points"
                    + (
                        " (canonical 2D validated grid 101x101x101 is permitted only for unmodified Case-2A/2B in pinn_pretrained/reference mode)."
                        if dim == 2
                        else "."
                    )
                )
            )
            raise BackendError(422, "resource_limit_exceeded", msg)

        if req.device == "cuda" and not torch.cuda.is_available():
            raise BackendError(422, "cuda_unavailable", "CUDA device requested, but CUDA is not available.")
        if req.parallel_backend == "cuda_gpu" and not torch.cuda.is_available():
            raise BackendError(422, "cuda_unavailable", "cuda_gpu parallel_backend requested, but CUDA is unavailable.")
        if req.parallel_backend == "cuda_gpu" and req.device == "cpu":
            raise BackendError(422, "conflicting_device", "Cannot combine device='cpu' with parallel_backend='cuda_gpu'.")
        if req.parallel_backend in ("seq_cpu", "thread_cpu") and req.device == "cuda":
            raise BackendError(422, "conflicting_device", "Cannot combine device='cuda' with CPU parallel_backend.")

        target_device = (
            "cuda"
            if (req.device == "cuda" or req.parallel_backend == "cuda_gpu")
            else ("cpu" if (req.device == "cpu" or req.parallel_backend in ("seq_cpu", "thread_cpu") or exec_mode == "reference") else ("cuda" if torch.cuda.is_available() else "cpu"))
        )

        if exec_mode == "pinn_pretrained":
            if not is_canonical:
                raise BackendError(
                    422,
                    "custom_pretrained_mismatch",
                    "Canonical pretrained weights cannot be applied to modified physical inputs; use execution_mode='pinn_train' or 'reference'.",
                )
            if not self.runtime.cache.checkpoint_exists(prob.case_id):
                raise BackendError(
                    422,
                    "checkpoint_unavailable",
                    f"No canonical PINN checkpoint exists for '{prob.case_id}'; use execution_mode='reference' or 'pinn_train'.",
                )

        n_coll_total = 0
        if exec_mode == "pinn_train":
            topts = req.training_options
            if topts is not None:
                if topts.adam_steps > self.settings.max_train_adam_steps:
                    raise BackendError(
                        422,
                        "resource_limit_exceeded",
                        f"adam_steps={topts.adam_steps} exceeds max_train_adam_steps={self.settings.max_train_adam_steps}.",
                    )
                n_coll_total = topts.n_interior + topts.n_ic + (2 if dim == 1 else 4) * topts.n_bc_per_face
                if n_coll_total > self.settings.max_train_collocation_points:
                    raise BackendError(
                        422,
                        "resource_limit_exceeded",
                        f"Collocation points ({n_coll_total}) exceed max_train_collocation_points={self.settings.max_train_collocation_points}.",
                    )
                if topts.model_type == "step_lifted":
                    try:
                        resolve_step_lift_params(prob)
                    except ValueError as exc:
                        raise BackendError(422, "step_lifted_inapplicable", str(exc)) from exc

        mem_est = estimate_job_memory_mb(
            nx=nx,
            ny=ny,
            nt=nt,
            exec_mode=exec_mode,
            target_device=target_device,
            n_collocation_total=n_coll_total,
        )
        if mem_est["estimated_ram_mb"] > self.settings.max_estimated_ram_mb:
            raise BackendError(
                422,
                "memory_budget_exceeded",
                f"Estimated host RAM ({mem_est['estimated_ram_mb']:.1f} MB) exceeds max_estimated_ram_mb={self.settings.max_estimated_ram_mb:.1f} MB.",
            )
        if mem_est["estimated_vram_mb"] > self.settings.max_estimated_vram_mb:
            raise BackendError(
                422,
                "memory_budget_exceeded",
                f"Estimated CUDA VRAM ({mem_est['estimated_vram_mb']:.1f} MB) exceeds max_estimated_vram_mb={self.settings.max_estimated_vram_mb:.1f} MB.",
            )

        if exec_mode == "reference" and req.reference_solver == "analytical":
            if not is_canonical or prob.case_id not in ANALYTICAL_CASE_IDS:
                raise BackendError(
                    422,
                    "analytical_unavailable",
                    f"Analytical solver is only available for unmodified {', '.join(ANALYTICAL_CASE_IDS)}; use 'crank_nicolson' or 'auto'.",
                )

        return _ResolvedProblem(
            problem=prob,
            is_canonical=is_canonical,
            nx=nx,
            ny=ny,
            nt=nt,
            exec_mode=exec_mode,
            target_device=target_device,
            estimated_memory_mb=mem_est,
        )

    def _evict_finished_if_needed_locked(self) -> None:
        if len(self._jobs) < self.settings.max_stored_jobs:
            return
        finished_ids = [
            jid
            for jid, j in self._jobs.items()
            if j.status in ("completed", "failed", "cancelled")
        ]
        for jid in finished_ids[: max(0, len(self._jobs) - self.settings.max_stored_jobs + 1)]:
            del self._jobs[jid]
            if self.store is None:
                self.runtime.field_cache.forget(jid)

    def submit_simulation(self, req: SimulationRunRequest) -> SimulationStatusResponse:
        resolved = self._resolve_problem_and_validate(req)
        sim_id = uuid.uuid4().hex[:16]
        init_model_type = (
            req.training_options.model_type
            if resolved.exec_mode == "pinn_train" and req.training_options is not None
            else None
        )
        job = _SimulationJob(
            simulation_id=sim_id,
            created_at_utc=_utc_now_iso(),
            is_canonical=resolved.is_canonical,
            case_id=resolved.problem.case_id or "custom-problem",
            execution_mode=resolved.exec_mode,
            parallel_backend=req.parallel_backend,
            compute_device=resolved.target_device,
            model_type=init_model_type,
            nx=resolved.nx,
            ny=resolved.ny,
            nt=resolved.nt,
            scientifically_validated=False,
            validation_status="pending",
            validation_label="Pending Execution Completion",
            _field_cache=self.runtime.field_cache,
        )

        with self._jobs_lock:
            pending = sum(1 for j in self._jobs.values() if j.status in ("queued", "running"))
            if pending >= self.settings.max_queued_jobs:
                log.warning(
                    "admission_rejected reason=too_many_jobs pending=%d max_queued_jobs=%d",
                    pending,
                    self.settings.max_queued_jobs,
                )
                raise BackendError(
                    429,
                    "too_many_jobs",
                    f"Job queue full ({pending} active/queued >= max_queued_jobs={self.settings.max_queued_jobs}).",
                )
            self._evict_finished_if_needed_locked()
            if self.store is not None:
                self.store.insert_job(
                    {
                        "simulation_id": sim_id,
                        "status": job.status,
                        "stage": job.stage,
                        "created_at_utc": job.created_at_utc,
                        "is_canonical": job.is_canonical,
                        "scientifically_validated": job.scientifically_validated,
                        "validation_status": job.validation_status,
                        "validation_label": job.validation_label,
                        "request_json": req.model_dump_json(),
                    }
                )
            self._jobs[sim_id] = job
            job.future = self.runtime.executor.submit(self._execute_job, job, req, resolved)

        log.info(
            "job_submitted job_id=%s case=%s mode=%s device=%s nx=%s ny=%s nt=%s",
            sim_id,
            resolved.problem.case_id,
            resolved.exec_mode,
            resolved.target_device,
            resolved.nx,
            resolved.ny,
            resolved.nt,
        )
        return self.get_status(sim_id)

    _STORE_TRANSITION_FIELDS = frozenset(
        {
            "status",
            "stage",
            "started_at_utc",
            "completed_at_utc",
            "execution_time_s",
            "validation_status",
            "validation_label",
            "scientifically_validated",
        }
    )

    def _transition_locked(
        self,
        job: _SimulationJob,
        _store_only: dict[str, Any] | None = None,
        **fields: Any,
    ) -> None:
        for key, value in fields.items():
            setattr(job, key, value)
        if self.store is not None:
            db_fields: dict[str, Any] = {
                k: v for k, v in fields.items() if k in self._STORE_TRANSITION_FIELDS
            }
            if "error" in fields:
                err_obj = fields["error"]
                db_fields["error_json"] = err_obj.model_dump_json() if err_obj is not None else None
            if _store_only:
                db_fields.update(_store_only)
            if db_fields:
                self.store.transition(job.simulation_id, ("queued", "running"), **db_fields)

    def _evict_store(self) -> None:
        if self.store is not None:
            evicted_ids: list[str] = []
            self.store.evict(
                max_results=self.settings.max_stored_jobs,
                max_history=self.settings.max_job_history,
                out_evicted_ids=evicted_ids,
            )
            if evicted_ids:
                self.runtime.field_cache.remove_many(evicted_ids)

    def _transition(self, job: _SimulationJob, **fields: Any) -> None:
        with self._jobs_lock:
            self._transition_locked(job, **fields)

    def _abort_requested(self, job: _SimulationJob) -> bool:
        if job.cancel_event.is_set():
            return True
        if job.deadline is not None and time.perf_counter() > job.deadline:
            if job.abort_reason is None:
                job.abort_reason = "timeout"
            job.cancel_event.set()
            return True
        return False

    def _raise_for_abort(self, job: _SimulationJob) -> None:
        reason = job.abort_reason
        if reason == "timeout":
            raise TimeoutError(f"Simulation exceeded job_timeout_s={self.settings.job_timeout_s}s.")
        if reason == "shutdown":
            raise InterruptedError("Simulation interrupted by backend shutdown.")
        raise InterruptedError("Simulation cancelled by request.")

    def _check_abort(self, job: _SimulationJob, *, check_deadline: bool = True) -> None:
        if check_deadline:
            if self._abort_requested(job):
                self._raise_for_abort(job)
        else:
            # Final commit re-checks cancel/shutdown only so completed work isn't discarded on post-audit deadline overrun.
            if job.abort_reason in ("cancel", "shutdown") or (
                job.cancel_event.is_set() and job.abort_reason != "timeout"
            ):
                self._raise_for_abort(job)

    @contextmanager
    def _gpu(self, job: _SimulationJob | None = None):
        active_job = job if job is not None else getattr(self._worker_local, "job", None)
        while True:
            if active_job is not None:
                self._check_abort(active_job)
            if self.runtime.gpu_lock.acquire(timeout=0.1):
                break
        try:
            yield
        finally:
            self.runtime.gpu_lock.release()

    def _execute_job(self, job: _SimulationJob, req: SimulationRunRequest, res: _ResolvedProblem) -> None:
        enforce_tf32_off()
        self._worker_local.job = job
        t_start = time.perf_counter()
        self._transition(
            job,
            started_at_utc=_utc_now_iso(),
            status="running",
            stage="preparing",
            deadline=t_start + self.settings.job_timeout_s,
        )
        prob = res.problem
        log.info(
            "job_started job_id=%s case=%s mode=%s device=%s",
            job.simulation_id,
            prob.case_id,
            res.exec_mode,
            res.target_device,
        )

        try:
            self._check_abort(job)
            x, y, t = validation_axes(prob, res.nx, res.ny, res.nt)
            sc = prob.compute_scaling()

            t_load_s = 0.0
            t_solve0 = time.perf_counter()
            model: PINNModel | None = None
            model_type: str | None = None
            ckpt_identity: dict[str, Any] | None = None
            ref_solver_name: str | None = None
            is_prediction = res.exec_mode != "reference"

            if res.exec_mode == "pinn_pretrained":
                self._transition(job, stage="loading_checkpoint")
                t_l0 = time.perf_counter()
                cached = self.runtime.cache.get(prob.case_id, res.target_device, problem=prob)
                t_load_s = time.perf_counter() - t_l0
                self._check_abort(job)
                model = cached.model
                model_type = cached.pinn_config.model_type
                ckpt_identity = {
                    "checkpoint_sha256": cached.checkpoint_sha256,
                    "init_weights_sha256": cached.manifest.get("init_weights_sha256"),
                    "checkpoint_source": f"canonical:{prob.case_id}",
                    "step_lift_params": cached.manifest.get("step_lift_params"),
                    "final_model_dtype": str(next(model.parameters()).dtype),
                }
                self._transition(job, stage="running_inference")
                T_field = self._predict_on_grid(
                    model, prob, x, y, t, res.target_device, req.parallel_backend
                )
                source_label = f"PINN Prediction ({type(model).__name__})"

            elif res.exec_mode == "pinn_train":
                self._transition(job, stage="training_pinn")
                topts = req.training_options
                mtype = topts.model_type if topts else "mlp"
                hlayers = topts.hidden_layers if topts else (32, 32)
                act = topts.activation if topts else "tanh"
                steps = topts.adam_steps if topts else 200
                n_int = topts.n_interior if topts else 1024
                n_ic = topts.n_ic if topts else 128
                n_bc = topts.n_bc_per_face if topts else 128
                seed = topts.seed if topts else 42
                cfg = PINNConfig.for_problem(
                    prob,
                    model_type=mtype,
                    hidden_layers=hlayers,
                    activation=act,
                    adam_steps=steps,
                    n_interior=n_int,
                    n_ic=n_ic,
                    n_bc_per_face=n_bc,
                    lbfgs_mode="never",
                    device=res.target_device,
                    seed=seed,
                )
                if res.target_device == "cuda":
                    with self._gpu(job):
                        train_res = train_pinn(
                            prob, cfg, output_dir=None, cancel_check=lambda: self._abort_requested(job)
                        )
                else:
                    train_res = train_pinn(
                        prob, cfg, output_dir=None, cancel_check=lambda: self._abort_requested(job)
                    )
                self._check_abort(job)
                model = train_res.model
                model_type = cfg.model_type
                ckpt_identity = {
                    "checkpoint_sha256": None,
                    "init_weights_sha256": train_res.manifest.get("init_weights_sha256"),
                    "checkpoint_source": f"on_demand_trained:{cfg.adam_steps}_steps",
                    "step_lift_params": train_res.manifest.get("step_lift_params"),
                    "final_model_dtype": str(next(model.parameters()).dtype),
                }
                self._transition(job, stage="running_inference")
                T_field = self._predict_on_grid(
                    model, prob, x, y, t, res.target_device, req.parallel_backend
                )
                source_label = f"PINN Prediction ({type(model).__name__}, on-demand trained)"

            else:  # reference solver
                self._transition(job, stage="solving_reference")
                T_field, ref_solver_name = self._solve_reference_grid(prob, x, y, t, req.reference_solver)
                ref_quality_kind = self._classify_reference_quality(
                    prob, x, y, t, ref_solver_name, is_canonical=res.is_canonical
                )
                source_label = f"Reference Solver ({ref_solver_name})"

            t_solve_s = time.perf_counter() - t_solve0
            self._check_abort(job)

            # First-Law Energy Conservation Audit
            self._transition(job, stage="auditing_energy")
            t_e0 = time.perf_counter()
            dT_dn_bdry = None
            if model is not None:
                dev = next(model.parameters()).device
                dtp = next(model.parameters()).dtype
                if dev.type == "cuda":
                    with self._gpu(job):
                        dT_dn_bdry = eval_boundary_normal_derivs(model, prob, x, t, y, dev, dtp)
                else:
                    dT_dn_bdry = eval_boundary_normal_derivs(model, prob, x, t, y, dev, dtp)

            full_eb = audit_energy_conservation(prob, x, t, T_field, y=y, dT_dn_bdry=dT_dn_bdry)
            start_idx, win_note = energy_window_start(prob, t)
            if start_idx > 0:
                dn_win = {k: v[start_idx:] for k, v in dT_dn_bdry.items()} if dT_dn_bdry is not None else None
                eb = audit_energy_conservation(prob, x, t[start_idx:], T_field[start_idx:], y=y, dT_dn_bdry=dn_win)
            else:
                dn_win = dT_dn_bdry
                eb = full_eb
            flux_mismatch = (
                compute_boundary_flux_mismatch(prob, x, t[start_idx:], T_field[start_idx:], dn_win, y=y)
                if dn_win is not None
                else None
            )
            t_energy_s = time.perf_counter() - t_e0
            total_s = time.perf_counter() - t_start

            # Live initial-condition L_inf check against exact prob.eval_ic
            if y is None:
                T0_exact = prob.eval_ic(x)
            else:
                X_ic, Y_ic = np.meshgrid(x, y, indexing="ij")
                T0_exact = prob.eval_ic(X_ic, Y_ic)
            live_ic_l_inf = float(np.max(np.abs(T_field[0] - T0_exact)))

            # Live held-out PDE/BC diagnostic for on-demand trained PINN
            live_pde_res: float | None = None
            live_bc_res: float | None = None
            if res.exec_mode == "pinn_train" and model is not None:
                dev_m = next(model.parameters()).device
                dtp_m = next(model.parameters()).dtype
                hold_cfg = PINNConfig.for_problem(
                    prob,
                    model_type=model_type or "mlp",
                    n_interior=256,
                    n_ic=64,
                    n_bc_per_face=64,
                )
                hold_batch = sample_collocation_batch(
                    prob,
                    n_interior=256,
                    n_ic=64,
                    n_bc_per_face=64,
                    seed=10042,
                    scaling=sc,
                    t_power=hold_cfg.t_sample_power,
                ).to(device=dev_m, dtype=dtp_m)
                if dev_m.type == "cuda":
                    with self._gpu(job):
                        _tot, comps = compute_pinn_losses(model, hold_batch, sc.Fo_max, hold_cfg)
                else:
                    _tot, comps = compute_pinn_losses(model, hold_batch, sc.Fo_max, hold_cfg)
                live_pde_res = float(comps["pde"].detach().cpu())
                live_bc_res = float(comps["bc"].detach().cpu())

            cm = prob.case_manifest()
            is_dimless = cm["material"]["units"]["k"] == "dimensionless"
            temp_u = "dimensionless" if is_dimless else "K"
            actual_ckpt_sha = ckpt_identity.get("checkpoint_sha256") if ckpt_identity else None
            if res.is_canonical and res.exec_mode == "pinn_pretrained":
                canon_metrics, ev_err = self._read_canonical_evidence(
                    prob.case_id, expected_ckpt_sha=actual_ckpt_sha
                )
            else:
                canon_metrics, ev_err = (None, None)
            val_res = CANONICAL_VALIDATED_RESOLUTIONS.get(prob.case_id)
            run_ref_kind = ref_quality_kind if res.exec_mode == "reference" else None
            assessment, validated_flag = build_validation_assessment(
                case_id=prob.case_id,
                is_canonical=res.is_canonical,
                exec_mode=res.exec_mode,
                execution_status="completed",
                nx=int(x.shape[0]),
                ny=int(y.shape[0]) if y is not None else None,
                nt=int(t.shape[0]),
                temp_unit=temp_u,
                canonical_metrics=canon_metrics,
                live_ic_l_inf=live_ic_l_inf,
                live_eps_e=float(eb.max_imbalance),
                live_pde_residual=live_pde_res,
                live_bc_residual=live_bc_res,
                evidence_error=ev_err,
                reference_quality_kind=run_ref_kind,
            )

            meta = SimulationMetadataResponse(
                simulation_id=job.simulation_id,
                case_id=prob.case_id,
                is_canonical=res.is_canonical,
                scientifically_validated=validated_flag,
                validation_disclaimer=assessment.overall_label,
                is_canonical_resolution=assessment.is_canonical_resolution,
                validated_resolution=val_res,
                estimated_memory_mb=res.estimated_memory_mb,
                governing_equation=cm["governing_equation"],
                material=cm["material"],
                geometry=cm["geometry"],
                initial_conditions=cm["initial_temperature"],
                boundary_conditions=cm["boundary_conditions"],
                time_interval={"t_min": 0.0, "t_max": prob.t_max, "units": cm["time_units"]},
                resolution={
                    "nx": int(x.shape[0]),
                    "ny": int(y.shape[0]) if y is not None else None,
                    "nt": int(t.shape[0]),
                    "total_points": int(T_field.size),
                },
                execution_mode=res.exec_mode,
                model_type=model_type,
                checkpoint_identity=ckpt_identity,
                compute_device=res.target_device,
                allow_tf32=False,
                reference_solver=ref_solver_name,
                reference_quality_kind=run_ref_kind,
                metric_definitions=METRIC_DEFINITIONS,
                numerical_tolerances=CANONICAL_THRESHOLDS.get(prob.case_id, {}),
                validation_assessment=assessment,
            )

            energy_payload = EnergyMetricsPayload(
                E_scale_J=float(eb.E_scale),
                max_imbalance=float(eb.max_imbalance),
                final_imbalance=float(eb.imbalance_ratio[-1]),
                window_note=win_note,
                full_interval_max_imbalance=float(full_eb.max_imbalance) if start_idx > 0 else float(eb.max_imbalance),
                delta_U_J=[float(v) for v in eb.delta_U],
                Q_bdry_net_J=[float(v) for v in eb.Q_bdry_net],
                imbalance_ratio=[float(v) for v in eb.imbalance_ratio],
                boundary_flux_mismatch=flux_mismatch,
            )

            timing_payload = ExecutionTimingPayload(
                total_elapsed_s=round(total_s, 6),
                inference_or_solve_elapsed_s=round(t_solve_s, 6),
                energy_audit_elapsed_s=round(t_energy_s, 6),
                model_load_elapsed_s=round(t_load_s, 6),
            )
            prov_payload = PredictionProvenancePayload(
                is_prediction=is_prediction,
                source_label=source_label,
            )

            snapshot_json_str = json.dumps(
                {
                    "energy_payload": energy_payload.model_dump(),
                    "max_energy_imbalance": float(eb.max_imbalance),
                    "delta_u_final_J": float(full_eb.delta_U[-1]),
                    "e_scale_J": float(full_eb.E_scale),
                    "live_ic_l_inf": live_ic_l_inf,
                    "live_pde_residual": live_pde_res,
                    "live_bc_residual": live_bc_res,
                    "canonical_metrics_ref": canon_metrics,
                    "evidence_error_ref": ev_err,
                    "reference_quality_kind": run_ref_kind,
                    "exec_mode_resolved": res.exec_mode,
                    "timing_payload": timing_payload.model_dump(),
                    "provenance_payload": prov_payload.model_dump(),
                }
            )
            store_only_commit: dict[str, Any] = {
                "metadata_json": meta.model_dump_json(),
                "snapshot_json": snapshot_json_str,
            }

            self._check_abort(job, check_deadline=False)
            rel_res_path: str | None = None
            if self.store is not None:
                rel_res_path, res_sha, res_bytes = self.store.put_result(
                    job.simulation_id,
                    x=x,
                    y=y,
                    t=t,
                    T_field=T_field,
                )
                store_only_commit.update(
                    {
                        "result_path": rel_res_path,
                        "result_sha256": res_sha,
                        "result_bytes": res_bytes,
                    }
                )

            # Atomic commit under _jobs_lock with late-cancel/shutdown guard (deadline not re-checked here)
            try:
                with self._jobs_lock:
                    self._check_abort(job, check_deadline=False)
                    self._transition_locked(
                        job,
                        _store_only=store_only_commit,
                        problem=prob,
                        metadata=meta,
                        model_type=model_type,
                        scientifically_validated=validated_flag,
                        validation_status=assessment.overall_status,
                        validation_label=assessment.overall_label,
                        energy_payload=energy_payload,
                        max_energy_imbalance=float(eb.max_imbalance),
                        delta_u_final_J=float(full_eb.delta_U[-1]),
                        e_scale_J=float(full_eb.E_scale),
                        live_ic_l_inf=live_ic_l_inf,
                        live_pde_residual=live_pde_res,
                        live_bc_residual=live_bc_res,
                        canonical_metrics_ref=canon_metrics,
                        evidence_error_ref=ev_err,
                        reference_quality_kind=run_ref_kind,
                        exec_mode_resolved=res.exec_mode,
                        timing_payload=timing_payload,
                        provenance_payload=prov_payload,
                        execution_time_s=round(total_s, 6),
                        completed_at_utc=_utc_now_iso(),
                        stage="completed",
                        status="completed",
                    )
                    evicted_mem = self.runtime.field_cache.put(
                        job.simulation_id,
                        x=x,
                        y=y,
                        t=t,
                        T_field=T_field,
                    )
                    if self.store is None and evicted_mem:
                        for ev_id in evicted_mem:
                            ev_job = self._jobs.get(ev_id)
                            if ev_job is not None and ev_job.status == "completed":
                                ev_job.results_memory_expired = True
            except BaseException:
                if self.store is not None and rel_res_path is not None:
                    (self.store.runs_dir / rel_res_path).unlink(missing_ok=True)
                raise
            self._evict_store()
            log.info(
                "job_completed job_id=%s case=%s mode=%s device=%s stage=completed status=completed duration_s=%.6f validation_status=%s",
                job.simulation_id,
                prob.case_id,
                res.exec_mode,
                res.target_device,
                total_s,
                assessment.overall_status,
            )

        except InterruptedError as exc:
            dur_s = round(time.perf_counter() - t_start, 6)
            with self._jobs_lock:
                reason = job.abort_reason
                if reason == "timeout":
                    self._transition_locked(
                        job,
                        status="failed",
                        stage="timeout",
                        scientifically_validated=False,
                        validation_status="fail",
                        validation_label="Not Validated (Execution Failed)",
                        completed_at_utc=_utc_now_iso(),
                        execution_time_s=dur_s,
                        error=ErrorDetail(
                            code="simulation_timeout",
                            message=f"Simulation exceeded job_timeout_s={self.settings.job_timeout_s}s.",
                        ),
                    )
                    log.warning(
                        "job_timeout job_id=%s case=%s mode=%s device=%s stage=timeout status=failed duration_s=%.6f error_code=simulation_timeout",
                        job.simulation_id,
                        prob.case_id,
                        res.exec_mode,
                        res.target_device,
                        dur_s,
                    )
                elif reason == "shutdown":
                    self._transition_locked(
                        job,
                        status="failed",
                        stage="interrupted",
                        scientifically_validated=False,
                        validation_status="fail",
                        validation_label="Not Validated (Execution Failed)",
                        completed_at_utc=_utc_now_iso(),
                        execution_time_s=dur_s,
                        error=ErrorDetail(
                            code="job_interrupted",
                            message="Simulation interrupted by backend shutdown.",
                        ),
                    )
                    log.warning(
                        "job_interrupted job_id=%s case=%s mode=%s device=%s stage=interrupted status=failed duration_s=%.6f error_code=job_interrupted",
                        job.simulation_id,
                        prob.case_id,
                        res.exec_mode,
                        res.target_device,
                        dur_s,
                    )
                else:
                    self._transition_locked(
                        job,
                        status="cancelled",
                        stage="cancelled",
                        scientifically_validated=False,
                        validation_status="fail",
                        validation_label="Not Validated (Execution Cancelled)",
                        completed_at_utc=_utc_now_iso(),
                        execution_time_s=dur_s,
                        error=ErrorDetail(code="simulation_cancelled", message=str(exc)),
                    )
                    log.info(
                        "job_cancelled job_id=%s case=%s mode=%s device=%s stage=cancelled status=cancelled duration_s=%.6f error_code=simulation_cancelled",
                        job.simulation_id,
                        prob.case_id,
                        res.exec_mode,
                        res.target_device,
                        dur_s,
                    )
        except TimeoutError as exc:
            dur_s = round(time.perf_counter() - t_start, 6)
            with self._jobs_lock:
                self._transition_locked(
                    job,
                    status="failed",
                    stage="timeout",
                    scientifically_validated=False,
                    validation_status="fail",
                    validation_label="Not Validated (Execution Failed)",
                    completed_at_utc=_utc_now_iso(),
                    execution_time_s=dur_s,
                    error=ErrorDetail(code="simulation_timeout", message=str(exc)),
                )
            log.warning(
                "job_timeout job_id=%s case=%s mode=%s device=%s stage=timeout status=failed duration_s=%.6f error_code=simulation_timeout",
                job.simulation_id,
                prob.case_id,
                res.exec_mode,
                res.target_device,
                dur_s,
            )
        except Exception as exc:
            dur_s = round(time.perf_counter() - t_start, 6)
            log.exception(
                "job_failed job_id=%s case=%s mode=%s device=%s stage=failed status=failed duration_s=%.6f error_code=execution_failed exc_type=%s",
                job.simulation_id,
                prob.case_id,
                res.exec_mode,
                res.target_device,
                dur_s,
                type(exc).__name__,
            )
            with self._jobs_lock:
                self._transition_locked(
                    job,
                    status="failed",
                    stage="failed",
                    scientifically_validated=False,
                    validation_status="fail",
                    validation_label="Not Validated (Execution Failed)",
                    completed_at_utc=_utc_now_iso(),
                    execution_time_s=dur_s,
                    error=ErrorDetail(
                        code="execution_failed",
                        message=f"Simulation failed: {type(exc).__name__}. See server log for job {job.simulation_id}.",
                    ),
                )
        finally:
            self._worker_local.job = None
            if job.status in ("failed", "cancelled"):
                self._evict_store()
            job.done_event.set()

    def _predict_on_grid(
        self,
        model: PINNModel,
        prob: ProblemSpec,
        x: np.ndarray,
        y: np.ndarray | None,
        t: np.ndarray,
        target_device: str,
        parallel_backend: str,
    ) -> np.ndarray:
        sc = prob.compute_scaling()
        if parallel_backend == "auto":
            dev = next(model.parameters()).device
            dtp = next(model.parameters()).dtype
            if dev.type == "cuda":
                with self._gpu():
                    return predict_T_grid(model, prob, x, y, t, dev, dtp)
            return predict_T_grid(model, prob, x, y, t, dev, dtp)

        if y is None:
            T_m, X_m = np.meshgrid(t / prob.t_max, x / sc.L_ref, indexing="ij")
            z_grid = np.column_stack([X_m.reshape(-1), T_m.reshape(-1)]).astype(np.float32)
            shape: tuple[int, ...] = (t.shape[0], x.shape[0])
        else:
            T_m, X_m, Y_m = np.meshgrid(t / prob.t_max, x / sc.L_ref, y / sc.L_ref, indexing="ij")
            z_grid = np.column_stack([X_m.reshape(-1), Y_m.reshape(-1), T_m.reshape(-1)]).astype(np.float32)
            shape = (t.shape[0], x.shape[0], y.shape[0])

        if parallel_backend == "seq_cpu":
            run = predict_seq_cpu(model, z_grid)
        elif parallel_backend == "thread_cpu":
            run = predict_thread_cpu(model, z_grid)
        elif parallel_backend == "cuda_gpu":
            with self._gpu():
                run = predict_cuda_gpu(model, z_grid)
        else:
            raise ValueError(f"Unsupported parallel_backend '{parallel_backend}'.")
        return sc.T_ref + sc.Delta_T_ref * run.theta.astype(np.float64).reshape(shape)

    def _classify_reference_quality(
        self,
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

    def _solve_reference_grid(
        self,
        prob: ProblemSpec,
        x: np.ndarray,
        y: np.ndarray | None,
        t: np.ndarray,
        solver_choice: str,
    ) -> tuple[np.ndarray, str]:
        nx, nt = int(x.shape[0]), int(t.shape[0])
        ny = int(y.shape[0]) if y is not None else None
        use_analytical = solver_choice == "analytical" or (
            solver_choice == "auto" and prob.case_id in ANALYTICAL_CASE_IDS
        )
        if use_analytical:
            if prob.case_id == "Case-1C" and nt > 2 and float(t[1]) < 0.5:
                if solver_choice == "analytical":
                    raise BackendError(
                        422,
                        "analytical_step_window_violation",
                        "Case-1C analytical series requires t[1] >= 0.5 s; use 'crank_nicolson' or smaller nt.",
                    )
            else:
                return evaluate_analytical(prob, x, t, y=y), f"Closed-form analytical ({prob.case_id})"

        if prob.case_id == "Case-2B" and nt == 101:
            sol = solve_reference(prob, nx=nx, ny=ny, nt=201)
            return sol.T[::2], str(sol.metadata["solver"])
        sol = solve_reference(prob, nx=nx, ny=ny, nt=nt)
        return sol.T, str(sol.metadata["solver"])

    def _get_job_or_none(self, simulation_id: str) -> _SimulationJob | None:
        with self._jobs_lock:
            return self._jobs.get(simulation_id)

    async def wait_for(
        self,
        simulation_id: str,
        *,
        timeout_s: float | None = None,
        poll_interval_s: float = 0.05,
    ) -> SimulationStatusResponse:
        """Wait asynchronously for a submitted job to reach completion or timeout_s."""
        loop = asyncio.get_running_loop()
        job = await loop.run_in_executor(self.runtime.control_executor, self._get_job_or_none, simulation_id)
        if job is None:
            return await loop.run_in_executor(self.runtime.control_executor, self.get_status, simulation_id)
        wait_bound = self.settings.job_timeout_s if timeout_s is None else max(0.0, float(timeout_s))
        wait_deadline = loop.time() + wait_bound
        while not job.done_event.is_set():
            remaining = wait_deadline - loop.time()
            if remaining <= 0.0:
                break
            await asyncio.sleep(min(poll_interval_s, remaining))
        return await loop.run_in_executor(self.runtime.control_executor, self.get_status, simulation_id)

    def _get_job(self, sim_id: str) -> _SimulationJob:
        with self._jobs_lock:
            job = self._jobs.get(sim_id)
        if job is None:
            raise BackendError(404, "simulation_not_found", f"Unknown simulation_id '{sim_id}'.")
        return job

    _ALLOWED_HISTORY_VALIDATION = frozenset(
        {
            "pending",
            "pass",
            "pass_with_limitations",
            "fail",
            "insufficient_evidence",
            "reference_only",
            "unvalidated",
        }
    )

    @classmethod
    def _derive_read_time_validation(
        cls,
        *,
        status: str,
        scientifically_validated: bool,
        validation_status: str,
        validation_label: str,
    ) -> tuple[bool, str, str]:
        # Read-time lifecycle derivation (B5): incomplete/failed/cancelled jobs are NEVER validated
        if status in ("queued", "running"):
            return False, "pending", "Pending Execution Completion"
        if status == "cancelled":
            return False, "fail", "Not Validated (Execution Cancelled)"
        if status == "failed":
            return False, "fail", "Not Validated (Execution Failed)"
        safe_status = validation_status if validation_status in cls._ALLOWED_HISTORY_VALIDATION else "insufficient_evidence"
        return bool(scientifically_validated), safe_status, validation_label

    def _status_from_fields(
        self,
        *,
        simulation_id: str,
        status: str,
        stage: str,
        created_at_utc: str,
        started_at_utc: str | None,
        completed_at_utc: str | None,
        execution_time_s: float | None,
        error: ErrorDetail | None,
        is_canonical: bool,
        scientifically_validated: bool,
        validation_status: str,
        validation_label: str,
    ) -> SimulationStatusResponse:
        sci_val, val_status, val_label = self._derive_read_time_validation(
            status=status,
            scientifically_validated=scientifically_validated,
            validation_status=validation_status,
            validation_label=validation_label,
        )
        return SimulationStatusResponse(
            simulation_id=simulation_id,
            status=status,  # type: ignore[arg-type]
            stage=stage,
            created_at_utc=created_at_utc,
            started_at_utc=started_at_utc,
            completed_at_utc=completed_at_utc,
            execution_time_s=execution_time_s,
            error=error,
            is_canonical=is_canonical,
            scientifically_validated=sci_val,
            validation_status=val_status,  # type: ignore[arg-type]
            validation_label=val_label,
        )

    def get_status(self, sim_id: str) -> SimulationStatusResponse:
        with self._jobs_lock:
            job = self._jobs.get(sim_id)
            if job is not None:
                return self._status_from_fields(
                    simulation_id=job.simulation_id,
                    status=job.status,
                    stage=job.stage,
                    created_at_utc=job.created_at_utc,
                    started_at_utc=job.started_at_utc,
                    completed_at_utc=job.completed_at_utc,
                    execution_time_s=job.execution_time_s,
                    error=job.error,
                    is_canonical=job.is_canonical,
                    scientifically_validated=job.scientifically_validated,
                    validation_status=job.validation_status,
                    validation_label=job.validation_label,
                )
        if self.store is not None:
            row = self.store.get(sim_id)
            if row is not None:
                err = ErrorDetail.model_validate_json(row["error_json"]) if row.get("error_json") else None
                return self._status_from_fields(
                    simulation_id=row["simulation_id"],
                    status=row["status"],
                    stage=row["stage"],
                    created_at_utc=row["created_at_utc"],
                    started_at_utc=row.get("started_at_utc"),
                    completed_at_utc=row.get("completed_at_utc"),
                    execution_time_s=row.get("execution_time_s"),
                    error=err,
                    is_canonical=bool(row["is_canonical"]),
                    scientifically_validated=bool(row["scientifically_validated"]),
                    validation_status=row["validation_status"],
                    validation_label=row["validation_label"],
                )
        raise BackendError(404, "simulation_not_found", f"Unknown simulation_id '{sim_id}'.")

    @staticmethod
    def _sanitize_history_error(err: ErrorDetail | None) -> ErrorDetail | None:
        if err is None:
            return None
        return ErrorDetail(code=err.code, message=err.message, details=None)

    @staticmethod
    def _parse_json_object(raw: str | None) -> tuple[dict[str, Any], bool]:
        if raw is None:
            return {}, False
        try:
            parsed = json.loads(raw)
        except (ValueError, TypeError):
            return {}, True
        if not isinstance(parsed, dict):
            return {}, True
        return parsed, False

    @staticmethod
    def _safe_optional_int(val: Any) -> tuple[int | None, bool]:
        if val is None or isinstance(val, bool):
            return (None, isinstance(val, bool))
        try:
            return int(val), False
        except (ValueError, TypeError):
            return None, True

    def _history_item_from_store_row(self, row: dict[str, Any]) -> SimulationHistoryItem:
        status = str(row.get("status") or "failed")
        if status not in ("queued", "running", "completed", "failed", "cancelled"):
            status = "failed"
        stage = str(row.get("stage") or "unknown")

        req_dict, req_corrupt = self._parse_json_object(row.get("request_json"))
        meta_raw = row.get("metadata_json")
        meta_dict, meta_corrupt = self._parse_json_object(meta_raw) if meta_raw is not None else ({}, False)
        row_corrupt = req_corrupt or meta_corrupt

        err_obj: ErrorDetail | None = None
        err_raw = row.get("error_json")
        if err_raw is not None:
            try:
                parsed_err = ErrorDetail.model_validate_json(err_raw)
                err_obj = self._sanitize_history_error(parsed_err)
            except Exception:
                row_corrupt = True
                err_obj = ErrorDetail(
                    code="corrupt_record",
                    message="Recorded job metadata is incomplete or unreadable.",
                    details=None,
                )

        is_interrupted = stage == "interrupted" or (err_obj is not None and err_obj.code == "job_interrupted")
        sci_val, val_status, val_label = self._derive_read_time_validation(
            status=status,
            scientifically_validated=bool(row.get("scientifically_validated", False)),
            validation_status=str(row.get("validation_status") or "insufficient_evidence"),
            validation_label=str(row.get("validation_label") or "Status Unavailable"),
        )

        res_dict = meta_dict.get("resolution") if isinstance(meta_dict.get("resolution"), dict) else {}
        nx_val, nx_bad = self._safe_optional_int(res_dict.get("nx") if res_dict.get("nx") is not None else req_dict.get("nx"))
        ny_val, ny_bad = self._safe_optional_int(res_dict.get("ny") if "ny" in res_dict else req_dict.get("ny"))
        nt_val, nt_bad = self._safe_optional_int(res_dict.get("nt") if res_dict.get("nt") is not None else req_dict.get("nt"))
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

    def _history_item_from_job(self, job: _SimulationJob) -> SimulationHistoryItem:
        sci_val, val_status, val_label = self._derive_read_time_validation(
            status=job.status,
            scientifically_validated=job.scientifically_validated,
            validation_status=job.validation_status,
            validation_label=job.validation_label,
        )
        err_obj = self._sanitize_history_error(job.error)
        is_interrupted = job.stage == "interrupted" or (err_obj is not None and err_obj.code == "job_interrupted")
        if job.status in ("queued", "running"):
            results_available = False
            results_status: Literal["available", "expired", "corrupt", "pending", "unavailable"] = "pending"
        elif job.status == "completed":
            if job.metadata is not None and self.runtime.field_cache.contains(job.simulation_id):
                results_available = True
                results_status = "available"
            elif job.results_memory_expired or self.runtime.field_cache.was_evicted(job.simulation_id):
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

    def list_simulations(self, *, limit: int = 25, offset: int = 0) -> SimulationListResponse:
        safe_limit = max(1, min(int(limit), 100))
        safe_offset = max(0, int(offset))
        if self.store is not None:
            rows, total = self.store.list_summaries(limit=safe_limit, offset=safe_offset)
            items = [self._history_item_from_store_row(row) for row in rows]
            return SimulationListResponse(
                items=items,
                total=total,
                limit=safe_limit,
                offset=safe_offset,
                has_more=(safe_offset + len(items)) < total,
                store="ok",
                recovered_interrupted_jobs=self._recovered_interrupted_jobs,
            )
        with self._jobs_lock:
            ordered = list(reversed(list(self._jobs.values())))
            total = len(ordered)
            page = ordered[safe_offset : safe_offset + safe_limit]
            items = [self._history_item_from_job(job) for job in page]
        return SimulationListResponse(
            items=items,
            total=total,
            limit=safe_limit,
            offset=safe_offset,
            has_more=(safe_offset + len(items)) < total,
            store="disabled",
            recovered_interrupted_jobs=self._recovered_interrupted_jobs,
        )

    def cancel_simulation(self, sim_id: str) -> SimulationStatusResponse:
        evict_after = False
        with self._jobs_lock:
            job = self._jobs.get(sim_id)
            if job is not None:
                if job.status in ("queued", "running") and job.abort_reason in (None, "timeout"):
                    job.abort_reason = "cancel"
                job.cancel_event.set()
                if job.status == "queued" and job.future is not None and job.future.cancel():
                    self._transition_locked(
                        job,
                        status="cancelled",
                        stage="cancelled",
                        scientifically_validated=False,
                        validation_status="fail",
                        validation_label="Not Validated (Execution Cancelled)",
                        completed_at_utc=_utc_now_iso(),
                        error=ErrorDetail(code="simulation_cancelled", message="Cancelled before execution."),
                    )
                    job.done_event.set()
                    evict_after = True
                    log.info(
                        "job_cancelled job_id=%s stage=cancelled status=cancelled duration_s=0.0 error_code=simulation_cancelled",
                        job.simulation_id,
                    )
        if evict_after:
            self._evict_store()
        return self.get_status(sim_id)

    def get_metadata(self, sim_id: str) -> SimulationMetadataResponse:
        with self._jobs_lock:
            job = self._jobs.get(sim_id)
            if job is not None:
                if job.status != "completed" or job.metadata is None:
                    raise BackendError(
                        409,
                        "simulation_not_ready",
                        f"Simulation '{sim_id}' has status '{job.status}'; metadata requires 'completed'.",
                    )
                return job.metadata
        if self.store is not None:
            row = self.store.get(sim_id)
            if row is not None:
                if row["status"] != "completed" or not row.get("metadata_json"):
                    raise BackendError(
                        409,
                        "simulation_not_ready",
                        f"Simulation '{sim_id}' has status '{row['status']}'; metadata requires 'completed'.",
                    )
                return SimulationMetadataResponse.model_validate_json(row["metadata_json"])
        raise BackendError(404, "simulation_not_found", f"Unknown simulation_id '{sim_id}'.")

    @contextmanager
    def _open_completed_snapshot(self, sim_id: str, *, need_problem: bool = False) -> Iterator[dict[str, Any]]:
        """Pin and yield completed job metadata + arrays from bounded RAM cache or SHA-verified JobStore."""
        mem_snap: dict[str, Any] | None = None
        mem_expired = False
        with self._jobs_lock:
            job = self._jobs.get(sim_id)
            if job is not None:
                if job.status != "completed" or job.metadata is None:
                    raise BackendError(
                        409,
                        "simulation_not_ready",
                        f"Simulation '{sim_id}' has status '{job.status}'; results require 'completed'.",
                    )
                assert job.energy_payload is not None
                assert job.timing_payload is not None and job.provenance_payload is not None
                if need_problem and job.problem is None:
                    raise BackendError(409, "simulation_not_ready", f"Simulation '{sim_id}' lacks ProblemSpec.")
                mem_expired = job.results_memory_expired
                mem_snap = {
                    "in_memory": True,
                    "problem": job.problem,
                    "metadata": job.metadata,
                    "energy_payload": job.energy_payload,
                    "timing_payload": job.timing_payload,
                    "provenance_payload": job.provenance_payload,
                    "is_canonical": job.is_canonical,
                    "max_energy_imbalance": job.max_energy_imbalance,
                    "delta_u_final_J": job.delta_u_final_J,
                    "e_scale_J": job.e_scale_J,
                    "canonical_metrics_ref": job.canonical_metrics_ref,
                    "evidence_error_ref": job.evidence_error_ref,
                    "exec_mode_resolved": job.exec_mode_resolved,
                    "reference_quality_kind": job.reference_quality_kind,
                    "live_ic_l_inf": job.live_ic_l_inf,
                    "live_pde_residual": job.live_pde_residual,
                    "live_bc_residual": job.live_bc_residual,
                    "status": job.status,
                    "validation_status": job.validation_status,
                    "validation_label": job.validation_label,
                    "scientifically_validated": bool(job.scientifically_validated),
                }

        if mem_snap is not None:
            if self.store is not None:
                try:
                    self.store.verify_result_integrity(sim_id)
                except KeyError as exc:
                    self.runtime.field_cache.remove_many((sim_id,))
                    raise BackendError(404, "simulation_not_found", f"Unknown simulation_id '{sim_id}'.") from exc
                except ResultExpiredError as exc:
                    self.runtime.field_cache.remove_many((sim_id,))
                    raise BackendError(410, "simulation_results_expired", str(exc)) from exc
                except ResultCorruptError as exc:
                    self.runtime.field_cache.remove_many((sim_id,))
                    raise BackendError(409, "simulation_results_corrupt", str(exc)) from exc

            with self.runtime.field_cache.borrow(sim_id) as cached:
                if cached is not None:
                    yield {
                        **mem_snap,
                        "x": cached.x,
                        "y": cached.y,
                        "t": cached.t,
                        "T_field": cached.T_field,
                    }
                    return

            if self.store is None:
                with self._jobs_lock:
                    cur_job = self._jobs.get(sim_id)
                    is_expired = (
                        (cur_job is not None and cur_job.results_memory_expired)
                        or self.runtime.field_cache.was_evicted(sim_id)
                        or mem_expired
                    )
                    if cur_job is not None and is_expired:
                        cur_job.results_memory_expired = True
                if is_expired:
                    raise BackendError(
                        410,
                        "simulation_results_expired",
                        f"In-memory results for simulation '{sim_id}' were evicted past max_result_cache_mb={self.settings.max_result_cache_mb:g}.",
                    )
                raise BackendError(
                    409,
                    "simulation_results_corrupt",
                    f"Completed simulation '{sim_id}' lacks result arrays in memory.",
                )

            try:
                arrays = self.store.load_result(sim_id)
            except ResultExpiredError as exc:
                raise BackendError(410, "simulation_results_expired", str(exc)) from exc
            except ResultCorruptError as exc:
                raise BackendError(409, "simulation_results_corrupt", str(exc)) from exc
            assert arrays["x"] is not None and arrays["t"] is not None and arrays["T_field"] is not None
            with self.runtime.field_cache.pin_loaded(
                sim_id,
                x=arrays["x"],
                y=arrays["y"],
                t=arrays["t"],
                T_field=arrays["T_field"],
            ) as pinned:
                yield {
                    **mem_snap,
                    "in_memory": False,
                    "x": pinned.x,
                    "y": pinned.y,
                    "t": pinned.t,
                    "T_field": pinned.T_field,
                }
            return

        if self.store is None:
            raise BackendError(404, "simulation_not_found", f"Unknown simulation_id '{sim_id}'.")

        row = self.store.get(sim_id)
        if row is None:
            raise BackendError(404, "simulation_not_found", f"Unknown simulation_id '{sim_id}'.")
        if row["status"] != "completed":
            raise BackendError(
                409,
                "simulation_not_ready",
                f"Simulation '{sim_id}' has status '{row['status']}'; results require 'completed'.",
            )
        if int(row["results_expired"]) == 1:
            self.runtime.field_cache.remove_many((sim_id,))
            raise BackendError(
                410,
                "simulation_results_expired",
                f"Stored results for simulation '{sim_id}' have expired past max_stored_jobs={self.settings.max_stored_jobs}.",
            )

        try:
            meta = SimulationMetadataResponse.model_validate_json(row["metadata_json"])
            snap = json.loads(row["snapshot_json"])
            energy_payload = EnergyMetricsPayload.model_validate(snap["energy_payload"])
            timing_payload = ExecutionTimingPayload.model_validate(snap["timing_payload"])
            prov_payload = PredictionProvenancePayload.model_validate(snap["provenance_payload"])
            prob = None
            if need_problem:
                req_orig = SimulationRunRequest.model_validate_json(row["request_json"])
                prob = self._resolve_problem_and_validate(req_orig).problem
        except BackendError:
            raise
        except Exception as exc:
            raise BackendError(
                409,
                "simulation_results_corrupt",
                f"Corrupt stored metadata or snapshot payload for '{sim_id}'.",
            ) from exc

        base_snap = {
            "in_memory": False,
            "problem": prob,
            "metadata": meta,
            "energy_payload": energy_payload,
            "timing_payload": timing_payload,
            "provenance_payload": prov_payload,
            "is_canonical": bool(row["is_canonical"]),
            "max_energy_imbalance": snap["max_energy_imbalance"],
            "delta_u_final_J": snap["delta_u_final_J"],
            "e_scale_J": snap["e_scale_J"],
            "canonical_metrics_ref": snap.get("canonical_metrics_ref"),
            "evidence_error_ref": snap.get("evidence_error_ref"),
            "exec_mode_resolved": snap["exec_mode_resolved"],
            "reference_quality_kind": snap.get("reference_quality_kind"),
            "live_ic_l_inf": snap.get("live_ic_l_inf"),
            "live_pde_residual": snap.get("live_pde_residual"),
            "live_bc_residual": snap.get("live_bc_residual"),
            "status": row["status"],
            "validation_status": row["validation_status"],
            "validation_label": row["validation_label"],
            "scientifically_validated": bool(row["scientifically_validated"]),
        }

        try:
            self.store.verify_result_integrity(sim_id)
        except KeyError as exc:
            self.runtime.field_cache.remove_many((sim_id,))
            raise BackendError(404, "simulation_not_found", f"Unknown simulation_id '{sim_id}'.") from exc
        except ResultExpiredError as exc:
            self.runtime.field_cache.remove_many((sim_id,))
            raise BackendError(410, "simulation_results_expired", str(exc)) from exc
        except ResultCorruptError as exc:
            self.runtime.field_cache.remove_many((sim_id,))
            raise BackendError(409, "simulation_results_corrupt", str(exc)) from exc

        with self.runtime.field_cache.borrow(sim_id) as cached:
            if cached is not None:
                yield {
                    **base_snap,
                    "x": cached.x,
                    "y": cached.y,
                    "t": cached.t,
                    "T_field": cached.T_field,
                }
                return

        try:
            arrays = self.store.load_result(sim_id)
        except ResultExpiredError as exc:
            raise BackendError(410, "simulation_results_expired", str(exc)) from exc
        except ResultCorruptError as exc:
            raise BackendError(409, "simulation_results_corrupt", str(exc)) from exc
        assert arrays["x"] is not None and arrays["t"] is not None and arrays["T_field"] is not None
        with self.runtime.field_cache.pin_loaded(
            sim_id,
            x=arrays["x"],
            y=arrays["y"],
            t=arrays["t"],
            T_field=arrays["T_field"],
        ) as pinned:
            yield {
                **base_snap,
                "x": pinned.x,
                "y": pinned.y,
                "t": pinned.t,
                "T_field": pinned.T_field,
            }

    def _prepare_results_payload(
        self,
        sim_id: str,
        t_stride: int = 1,
        spatial_stride: int = 1,
        auto_downsample: bool = False,
        *,
        max_points: int,
        include_list_data: bool,
    ) -> tuple[SimulationResultsResponse, np.ndarray]:
        if t_stride < 1 or spatial_stride < 1:
            raise BackendError(422, "invalid_stride", "t_stride and spatial_stride must be >= 1.")
        with self._open_completed_snapshot(sim_id, need_problem=False) as snap:
            return self._build_results_from_snapshot(
                sim_id,
                snap,
                t_stride=t_stride,
                spatial_stride=spatial_stride,
                auto_downsample=auto_downsample,
                max_points=max_points,
                include_list_data=include_list_data,
            )

    def _build_results_from_snapshot(
        self,
        sim_id: str,
        snap: dict[str, Any],
        *,
        t_stride: int,
        spatial_stride: int,
        auto_downsample: bool,
        max_points: int,
        include_list_data: bool,
    ) -> tuple[SimulationResultsResponse, np.ndarray]:
        snap_meta = snap["metadata"]
        snap_x, snap_y, snap_t, snap_T = snap["x"], snap["y"], snap["t"], snap["T_field"]
        snap_energy = snap["energy_payload"]
        snap_timing = snap["timing_payload"]
        snap_prov = snap["provenance_payload"]

        if auto_downsample and t_stride == 1 and spatial_stride == 1 and snap_T.size > self.settings.max_response_points:
            t_stride, spatial_stride = compute_auto_strides(
                int(snap_x.shape[0]),
                int(snap_y.shape[0]) if snap_y is not None else None,
                int(snap_t.shape[0]),
                self.settings.max_response_points,
            )

        t_sl = snap_t[::t_stride]
        x_sl = snap_x[::spatial_stride]
        if snap_y is None:
            T_sl = snap_T[::t_stride, ::spatial_stride]
            y_list = None
        else:
            y_sl = snap_y[::spatial_stride]
            T_sl = snap_T[::t_stride, ::spatial_stride, ::spatial_stride]
            y_list = [float(v) for v in y_sl]

        if T_sl.size > max_points:
            raise BackendError(
                422,
                "response_size_exceeded",
                f"Result array ({T_sl.size:,} points) exceeds max_response_points={max_points:,}; pass t_stride or spatial_stride (or auto_downsample=true).",
            )

        expected_shape = [int(t_sl.shape[0]), int(x_sl.shape[0])] + ([int(len(y_list))] if y_list is not None else [])
        if list(T_sl.shape) != expected_shape:
            raise BackendError(
                500,
                "shape_mismatch",
                f"Sliced temperature array shape {list(T_sl.shape)} disagrees with coordinate axes {expected_shape}.",
            )

        is_dimless = snap_meta.material["units"]["k"] == "dimensionless"
        temp_u = "dimensionless" if is_dimless else "K"
        resp = SimulationResultsResponse(
            simulation_id=sim_id,
            status="completed",
            metadata=snap_meta,
            coordinates=CoordinatesPayload(
                x=[float(v) for v in x_sl],
                y=y_list,
                t=[float(v) for v in t_sl],
                units={
                    "space": snap_meta.geometry["units"],
                    "time": snap_meta.time_interval["units"],
                    "temperature": temp_u,
                },
            ),
            temperature_field=TemperatureFieldPayload(
                data=T_sl.tolist() if include_list_data else [],
                shape=list(T_sl.shape),
                original_shape=list(snap_T.shape),
                t_stride=t_stride,
                spatial_stride=spatial_stride,
                downsampled=(t_stride > 1 or spatial_stride > 1),
                temperature_min=float(np.min(T_sl)),
                temperature_max=float(np.max(T_sl)),
            ),
            energy_metrics=snap_energy,
            execution_timing=snap_timing,
            prediction_provenance=snap_prov,
        )
        return resp, T_sl

    def get_results(
        self,
        sim_id: str,
        t_stride: int = 1,
        spatial_stride: int = 1,
        auto_downsample: bool = False,
    ) -> SimulationResultsResponse:
        resp, _T_sl = self._prepare_results_payload(
            sim_id,
            t_stride=t_stride,
            spatial_stride=spatial_stride,
            auto_downsample=auto_downsample,
            max_points=self.settings.max_response_points,
            include_list_data=True,
        )
        return resp

    def get_results_binary(
        self,
        sim_id: str,
        t_stride: int = 1,
        spatial_stride: int = 1,
        auto_downsample: bool = False,
        dtype: DTypeName = "float64",
    ) -> bytes:
        max_binary_points = max(self.settings.max_response_points, self.settings.max_canonical_2d_grid_points)
        resp, T_sl = self._prepare_results_payload(
            sim_id,
            t_stride=t_stride,
            spatial_stride=spatial_stride,
            auto_downsample=auto_downsample,
            max_points=max_binary_points,
            include_list_data=False,
        )
        return encode_binary_envelope(
            kind=1,
            dtype=dtype,
            metadata_dict=resp.model_dump(mode="json"),
            arrays=[("temperature_field", T_sl)],
        )

    def _resolve_validated_case2b_reference(
        self,
        job: _SimulationJob | None,
        prob: ProblemSpec,
        x: np.ndarray,
        y: np.ndarray,
        t: np.ndarray,
    ) -> tuple[np.ndarray, str, dict[str, Any]]:
        """Evaluate authoritative Case-2B Crank-Nicolson (101x101, full nt_cn=201, dt=5.0 s) onto (t, x, y).

        For nt > 201 (t[1] < 5.0 s), linear temporal upsampling across the t=0 left-wall step
        introduces up to 25 K error; therefore solve high-Nt CN directly on (101, 101, nt) and
        classify it strictly as non-authoritative ('non_authoritative_high_nt_cn').
        """
        del job  # Reference cache is shared read-only across SimulationManager (F-L4)

        def _aligned_step(sub: np.ndarray, full: np.ndarray) -> int | None:
            if sub.shape[0] < 2 or (full.shape[0] - 1) % (sub.shape[0] - 1) != 0:
                return None
            step = (full.shape[0] - 1) // (sub.shape[0] - 1)
            return step if np.allclose(sub, full[::step], atol=1e-9, rtol=1e-9) else None

        req_nt = int(t.shape[0])
        if req_nt > 201:
            if req_nt > self.settings.max_time_steps:
                raise BackendError(
                    422,
                    "unsupported_high_nt",
                    f"Case-2B comparison at nt={req_nt} exceeds max_time_steps={self.settings.max_time_steps} and cannot be reliably interpolated across t=0 wall step.",
                )
            with self._validated_2b_lock:
                cached_hi = self._high_nt_2b_ref_cache.get(req_nt)
            if cached_hi is None:
                sol_hi = solve_reference(prob, nx=101, ny=101, nt=req_nt)
                sol_hi.T.setflags(write=False)
                with self._validated_2b_lock:
                    if req_nt not in self._high_nt_2b_ref_cache:
                        if len(self._high_nt_2b_ref_cache) >= 2:
                            oldest_nt = next(iter(self._high_nt_2b_ref_cache))
                            del self._high_nt_2b_ref_cache[oldest_nt]
                        self._high_nt_2b_ref_cache[req_nt] = (sol_hi.x, sol_hi.y, sol_hi.t, sol_hi.T)
                    cached_hi = self._high_nt_2b_ref_cache[req_nt]
            x_h, y_h, t_h, T_h = cached_hi
            if not np.allclose(t, t_h, atol=1e-9, rtol=1e-9):
                raise BackendError(
                    422,
                    "unsupported_high_nt",
                    "Requested temporal coordinates do not match uniform high-Nt Crank-Nicolson grid.",
                )
            xs = _aligned_step(x, x_h)
            ys = _aligned_step(y, y_h)
            if xs is not None and ys is not None:
                T_out = T_h[:, ::xs, ::ys]
                interpolated = not (xs == 1 and ys == 1)
                interp_method = "exact_time_high_nt_cn" if not interpolated else "exact_time_spatial_subgrid_high_nt_cn"
            else:
                rgi_xy = RegularGridInterpolator((x_h, y_h), np.moveaxis(T_h, 0, -1), method="linear", bounds_error=True)
                Xg2, Yg2 = np.meshgrid(x, y, indexing="ij")
                pts2 = np.column_stack([Xg2.reshape(-1), Yg2.reshape(-1)])
                T_out = np.moveaxis(rgi_xy(pts2).reshape((x.shape[0], y.shape[0], req_nt)), -1, 0)
                interpolated = True
                interp_method = "exact_time_spatial_linear_high_nt_cn"

            ref_cfg_hi: dict[str, Any] = {
                "nx": int(x.shape[0]),
                "ny": int(y.shape[0]),
                "nt": req_nt,
                "dx": float(x[1] - x[0]),
                "dy": float(y[1] - y[0]),
                "dt": float(t[1] - t[0]),
                "ref_solve_nx": 101,
                "ref_solve_ny": 101,
                "ref_solve_nt": req_nt,
                "ref_solve_dt": float(t_h[1] - t_h[0]),
                "rannacher_startup": True,
                "interpolated_to_request_grid": interpolated,
                "interpolation_method": interp_method,
                "reference_kind": "non_authoritative_high_nt_cn",
            }
            return (
                T_out,
                f"2D Sparse Crank-Nicolson (splu, Non-Authoritative High-Nt 101x101x{req_nt})",
                ref_cfg_hi,
            )

        with self._validated_2b_lock:
            if self._validated_2b_ref_cache is None:
                sol = solve_reference(prob, nx=101, ny=101, nt=201)
                sol.T.setflags(write=False)
                self._validated_2b_ref_cache = (sol.x, sol.y, sol.t, sol.T)
            x_v, y_v, t_v, T_v = self._validated_2b_ref_cache

        ts = _aligned_step(t, t_v)
        xs = _aligned_step(x, x_v)
        ys = _aligned_step(y, y_v)
        if ts is not None and xs is not None and ys is not None:
            T_out = T_v[::ts, ::xs, ::ys]
            is_exact_canonical_101 = (
                x.shape[0] == 101 and y.shape[0] == 101 and t.shape[0] == 101 and ts == 2 and xs == 1 and ys == 1
            )
            if is_exact_canonical_101 or (ts == 1 and xs == 1 and ys == 1):
                interpolated = False
                interp_method = "exact_identity"
                q_kind = "validated_benchmark_exact"
            else:
                interpolated = True
                interp_method = "exact_aligned_subgrid"
                q_kind = "validated_benchmark_subgrid"
        else:
            # Verify no interior post-step point t[1] falls strictly before t_v[1]=5.0s across wall discontinuity
            if float(t[1]) < float(t_v[1]) - 1e-9:
                raise BackendError(
                    422,
                    "unsupported_high_nt",
                    "Requested temporal grid samples inside the t=(0, 5.0)s wall-step startup interval.",
                )
            rgi = RegularGridInterpolator((t_v, x_v, y_v), T_v, method="linear", bounds_error=True)
            Tg, Xg, Yg = np.meshgrid(t, x, y, indexing="ij")
            pts = np.column_stack([Tg.reshape(-1), Xg.reshape(-1), Yg.reshape(-1)])
            T_out = rgi(pts).reshape((t.shape[0], x.shape[0], y.shape[0]))
            interpolated = True
            interp_method = "RegularGridInterpolator(linear)"
            q_kind = "validated_benchmark_interpolated"

        ref_cfg: dict[str, Any] = {
            "nx": int(x.shape[0]),
            "ny": int(y.shape[0]),
            "nt": int(t.shape[0]),
            "dx": float(x[1] - x[0]),
            "dy": float(y[1] - y[0]),
            "dt": float(t[1] - t[0]),
            "ref_solve_nx": 101,
            "ref_solve_ny": 101,
            "ref_solve_nt": 201,
            "ref_solve_dt": 5.0,
            "rannacher_startup": True,
            "interpolated_to_request_grid": interpolated,
            "interpolation_method": interp_method,
            "reference_kind": q_kind,
        }
        return T_out, "2D Sparse Crank-Nicolson (splu, Validated 101x101x201 Methodology)", ref_cfg

    def _prepare_comparison_payload(
        self,
        sim_id: str,
        req: CompareRequest,
        *,
        max_points: int,
        include_list_data: bool,
    ) -> tuple[CompareResponse, np.ndarray | None, np.ndarray | None]:
        if req.expected_simulation_id is not None and req.expected_simulation_id != sim_id:
            raise BackendError(
                409,
                "simulation_id_mismatch",
                f"Comparison payload simulation_id '{req.expected_simulation_id}' does not match path '{sim_id}'.",
            )
        with self._open_completed_snapshot(sim_id, need_problem=True) as snap:
            return self._compute_comparison_from_snapshot(
                sim_id,
                req,
                snap,
                max_points=max_points,
                include_list_data=include_list_data,
            )

    def _compute_comparison_from_snapshot(
        self,
        sim_id: str,
        req: CompareRequest,
        snap: dict[str, Any],
        *,
        max_points: int,
        include_list_data: bool,
    ) -> tuple[CompareResponse, np.ndarray | None, np.ndarray | None]:
        prob = snap["problem"]
        x, y, t = snap["x"], snap["y"], snap["t"]
        T_field = snap["T_field"]
        snap_meta = snap["metadata"]
        snap_is_canonical = snap["is_canonical"]
        snap_max_imb = snap["max_energy_imbalance"]
        snap_du_final = snap["delta_u_final_J"]
        snap_escale = snap["e_scale_J"]
        snap_canon_ref = snap["canonical_metrics_ref"]
        snap_ev_err = snap["evidence_error_ref"]
        snap_exec_mode = snap["exec_mode_resolved"]
        snap_ref_quality_kind = snap["reference_quality_kind"]
        snap_live_ic = snap["live_ic_l_inf"]
        snap_live_pde = snap["live_pde_residual"]
        snap_live_bc = snap["live_bc_residual"]
        snap_prov = snap["provenance_payload"]
        snap_status = snap["status"]
        snap_val_status = snap["validation_status"]
        snap_val_label = snap["validation_label"]
        snap_sci_ok = snap["scientifically_validated"]
        t_cmp0 = time.perf_counter()
        log.info("compare_started job_id=%s solver=%s", sim_id, req.reference_solver)

        if req.reference_solver == "analytical" and (
            not snap_is_canonical or prob.case_id not in ANALYTICAL_CASE_IDS
        ):
            raise BackendError(
                422,
                "analytical_unavailable",
                "Analytical reference comparison is unavailable for this configuration; use 'crank_nicolson' or 'auto'.",
            )

        is_dimless = snap_meta.material["units"]["k"] == "dimensionless"
        temp_u = "dimensionless" if is_dimless else "K"
        sc = prob.compute_scaling()
        coarse_cmp: CoarseReferenceComparison | None = None

        if prob.case_id == "Case-2B" and snap_is_canonical and req.reference_solver in ("auto", "crank_nicolson"):
            assert y is not None
            T_ref, ref_method, ref_cfg = self._resolve_validated_case2b_reference(None, prob, x, y, t)
            ref_quality_kind = str(ref_cfg["reference_kind"])
            metrics = compute_error_metrics(T_field, T_ref, t_base=sc.T_base)
            # If requested grid is coarser than validated (101x101x101), also report on-grid CN separately
            if x.shape[0] != 101 or y.shape[0] != 101 or t.shape[0] != 101:
                T_coarse, c_method = self._solve_reference_grid(prob, x, y, t, req.reference_solver)
                c_metrics = compute_error_metrics(T_field, T_coarse, t_base=sc.T_base)
                coarse_cmp = CoarseReferenceComparison(
                    label="Coarse On-Grid Crank-Nicolson (includes coarse CN discretization error — not the validated benchmark)",
                    reference_method=c_method,
                    reference_config={
                        "nx": int(x.shape[0]),
                        "ny": int(y.shape[0]),
                        "nt": int(t.shape[0]),
                        "dt": float(t[1] - t[0]),
                        "rannacher_startup": True,
                    },
                    metrics=ReferenceComparisonMetrics(
                        relative_l2_delta_t=float(c_metrics.relative_l2_delta_t),
                        relative_l2_abs=float(c_metrics.relative_l2_abs),
                        mae=float(c_metrics.mae),
                        rmse=float(c_metrics.rmse),
                        l_inf=float(c_metrics.l_inf),
                        units=temp_u,
                    ),
                    discretization_gap_rel_l2=float(c_metrics.relative_l2_delta_t - metrics.relative_l2_delta_t),
                )
        else:
            T_ref, ref_method = self._solve_reference_grid(prob, x, y, t, req.reference_solver)
            ref_quality_kind = self._classify_reference_quality(
                prob, x, y, t, ref_method, is_canonical=snap_is_canonical
            )
            metrics = compute_error_metrics(T_field, T_ref, t_base=sc.T_base)
            ref_cfg = {
                "nx": int(x.shape[0]),
                "ny": int(y.shape[0]) if y is not None else None,
                "nt": int(t.shape[0]),
                "dx": float(x[1] - x[0]),
                "dy": float(y[1] - y[0]) if y is not None else None,
                "dt": float(t[1] - t[0]),
                "ref_solve_nx": int(x.shape[0]),
                "ref_solve_ny": int(y.shape[0]) if y is not None else None,
                "ref_solve_nt": int(t.shape[0]),
                "ref_solve_dt": float(t[1] - t[0]),
                "rannacher_startup": bool(prob.is_step_discontinuous and "Crank-Nicolson" in ref_method),
                "interpolated_to_request_grid": False,
                "interpolation_method": "exact_on_grid",
                "reference_kind": ref_quality_kind,
            }

        ref_full_eb = audit_energy_conservation(prob, x, t, T_ref, y=y)
        start_idx, _win_note = energy_window_start(prob, t)
        ref_eb = audit_energy_conservation(prob, x, t[start_idx:], T_ref[start_idx:], y=y) if start_idx > 0 else ref_full_eb

        du_ref_final = float(ref_full_eb.delta_U[-1])
        if abs(du_ref_final) > 1e-9 * snap_escale:
            du_rel_diff: float | None = abs(snap_du_final - du_ref_final) / abs(du_ref_final)
        else:
            du_rel_diff = None  # Inapplicable when reference net Delta U ~ 0 (e.g. Case-1B adiabatic)
        pinn_full_eb = audit_energy_conservation(prob, x, t, T_field, y=y)
        du_mask = np.abs(ref_full_eb.delta_U) > 0.01 * ref_full_eb.E_scale
        du_max_rel_diff: float | None = (
            float(np.max(np.abs(pinn_full_eb.delta_U[du_mask] - ref_full_eb.delta_U[du_mask]) / np.abs(ref_full_eb.delta_U[du_mask])))
            if du_mask.any()
            else None
        )

        limitations: list[str] = []
        if not snap_is_canonical:
            limitations.append("Custom configuration: reference comparison measures numerical parity on the selected grid only; canonical acceptance gates do not apply.")
        if prob.is_step_discontinuous:
            limitations.append("Step-discontinuous boundary data: energy imbalance comparison uses post-step window t > 0 to exclude t^{-1/2} startup singularity quadrature artifact (ADR-020).")
        if ref_cfg.get("interpolated_to_request_grid"):
            limitations.append(
                f"Validated 101x101x201 Crank-Nicolson reference was mapped onto request grid {x.shape[0]}x{y.shape[0]}x{t.shape[0]} via {ref_cfg['interpolation_method']}; see coarse_reference_comparison for on-grid CN sensitivity."
            )
        if ref_quality_kind == "coarse_on_grid_cn":
            limitations.append(
                f"Coarse/on-grid Crank-Nicolson reference ({x.shape[0]}x{f'{y.shape[0]}x' if y is not None else ''}{t.shape[0]}, dt={float(t[1] - t[0]):.2f}s) includes discretization error and is NOT the validated canonical benchmark."
            )
        elif ref_quality_kind in ("non_authoritative_high_nt_cn", "unsupported_high_nt"):
            limitations.append(
                f"High-Nt comparison ({x.shape[0]}x{f'{y.shape[0]}x' if y is not None else ''}{t.shape[0]}, dt={float(t[1] - t[0]):.2f}s) exceeds canonical 101x101x201 (dt=5.0s) validated methodology; solved CN directly at requested nt to avoid up to 25 K wall-step temporal interpolation error, and verdict is non-authoritative."
            )
        if not snap_prov.is_prediction:
            limitations.append("Primary simulation itself was produced by a reference solver rather than a neural network prediction.")
        if du_rel_diff is None:
            limitations.append("delta_u_rel_diff_at_final is null because net stored-energy change of the reference is ~0 (adiabatic redistribution).")

        # Historical canonical baseline artifact (distinct from live comparison!)
        canon_baseline: CanonicalValidationBaseline | None = None
        if snap_is_canonical and isinstance(snap_canon_ref, dict):
            cm_ref = snap_canon_ref
            val_grid_spec = CANONICAL_VALIDATED_RESOLUTIONS.get(prob.case_id)
            if val_grid_spec:
                ny_val = val_grid_spec["ny"]
                ny_part = f"{ny_val}x" if ny_val else ""
                grid_lbl = f"{val_grid_spec['nx']}x{ny_part}{val_grid_spec['nt']}" + (
                    " (CN nt=201)" if prob.case_id == "Case-2B" else ""
                )
            else:
                grid_lbl = "canonical"
            canon_baseline = CanonicalValidationBaseline(
                label=f"Historical Canonical Artifact ({prob.case_id}/metrics.json)",
                source=str(cm_ref.get("reference_source", "metrics.json")),
                checkpoint_sha256=(snap_meta.checkpoint_identity or {}).get("checkpoint_sha256"),
                validated_grid=grid_lbl,
                relative_l2_delta_t=float(cm_ref["relative_l2_delta_t"]) if isinstance(cm_ref.get("relative_l2_delta_t"), (int, float)) and not isinstance(cm_ref.get("relative_l2_delta_t"), bool) else None,
                l_inf=float(cm_ref["l_inf"]) if isinstance(cm_ref.get("l_inf"), (int, float)) and not isinstance(cm_ref.get("l_inf"), bool) else None,
                converged_eps_e_nt401=(
                    float(cm_ref["energy_convergence"]["gated_value"])
                    if isinstance(cm_ref.get("energy_convergence"), dict)
                    and isinstance(cm_ref["energy_convergence"].get("gated_value"), (int, float))
                    and not isinstance(cm_ref["energy_convergence"].get("gated_value"), bool)
                    else None
                ),
                heldout_pde_residual=(
                    float(cm_ref["heldout_residuals"]["pde"])
                    if isinstance(cm_ref.get("heldout_residuals"), dict)
                    and isinstance(cm_ref["heldout_residuals"].get("pde"), (int, float))
                    and not isinstance(cm_ref["heldout_residuals"].get("pde"), bool)
                    else None
                ),
                delta_u_vs_ref_max_rel=(
                    float(cm_ref["delta_u_vs_ref_max_rel"])
                    if isinstance(cm_ref.get("delta_u_vs_ref_max_rel"), (int, float))
                    and not isinstance(cm_ref.get("delta_u_vs_ref_max_rel"), bool)
                    else None
                ),
            )

        primary_ref_kind = snap_ref_quality_kind if snap_exec_mode == "reference" else ref_quality_kind
        updated_assess, compare_sci_ok = build_validation_assessment(
            case_id=prob.case_id,
            is_canonical=snap_is_canonical,
            exec_mode=snap_exec_mode,
            execution_status=snap_status,
            nx=int(x.shape[0]),
            ny=int(y.shape[0]) if y is not None else None,
            nt=int(t.shape[0]),
            temp_unit=temp_u,
            canonical_metrics=snap_canon_ref,
            live_ic_l_inf=snap_live_ic,
            live_eps_e=snap_max_imb,
            live_pde_residual=snap_live_pde,
            live_bc_residual=snap_live_bc,
            live_compare_rel_l2=float(metrics.relative_l2_delta_t),
            live_compare_is_coarse=(ref_quality_kind == "coarse_on_grid_cn"),
            live_du_rel_diff=du_max_rel_diff,
            evidence_error=snap_ev_err,
            reference_quality_kind=primary_ref_kind,
            comparison_reference_quality_kind=ref_quality_kind,
        )

        @staticmethod
        def _monotonic_compare_outcome(
            *,
            current_status: str,
            current_label: str,
            current_sci_ok: bool,
            primary_ref_quality_kind: str | None,
            snap_exec_mode: str,
            updated_assess: Any,
            compare_sci_ok: bool,
            is_authoritative_ref: bool,
        ) -> tuple[bool, str, str, bool, Any | None]:
            if current_status == "fail" or not is_authoritative_ref:
                return False, current_status, current_label, bool(current_sci_ok), None

            target_status = updated_assess.overall_status
            target_label = updated_assess.overall_label
            target_sci_ok = compare_sci_ok
            # Never allow comparison write-back to erase primary coarse-grid label/caveat (F-M1)
            if snap_exec_mode == "reference" and primary_ref_quality_kind == "coarse_on_grid_cn":
                target_label = current_label
                target_sci_ok = False
            if target_status != "fail":
                if current_status == "insufficient_evidence":
                    target_status = "insufficient_evidence"
                    target_label = current_label
                    target_sci_ok = False
                elif current_status == "pass_with_limitations" and target_status == "pass":
                    target_status = "pass_with_limitations"
                    target_label = current_label
                    target_sci_ok = True
            new_assess = updated_assess.model_copy(
                update={
                    "overall_status": target_status,
                    "overall_label": target_label,
                }
            )
            return True, target_status, target_label, target_sci_ok, new_assess

        # Atomic monotonic write-back (B4, Package 2R/2S, M-1) serialized across in-memory
        # and store-reloaded/evicted jobs so sticky fail and monotonicity always hold.
        is_authoritative_ref = ref_quality_kind in AUTHORITATIVE_REFERENCE_KINDS
        with self._jobs_lock:
            job = self._jobs.get(sim_id)
            if job is not None and job.status == "completed" and job.metadata is not None:
                changed, target_status, target_label, target_sci_ok, new_assess = _monotonic_compare_outcome(
                    current_status=job.validation_status,
                    current_label=job.validation_label,
                    current_sci_ok=bool(job.scientifically_validated),
                    primary_ref_quality_kind=job.reference_quality_kind,
                    snap_exec_mode=snap_exec_mode,
                    updated_assess=updated_assess,
                    compare_sci_ok=compare_sci_ok,
                    is_authoritative_ref=is_authoritative_ref,
                )
                if changed and new_assess is not None:
                    job.validation_status = target_status
                    job.validation_label = target_label
                    job.scientifically_validated = target_sci_ok
                    job.metadata = job.metadata.model_copy(
                        update={
                            "scientifically_validated": target_sci_ok,
                            "validation_disclaimer": target_label,
                            "validation_assessment": new_assess,
                        }
                    )
                    if self.store is not None:
                        self.store.update_validation(
                            sim_id,
                            validation_status=target_status,
                            validation_label=target_label,
                            scientifically_validated=target_sci_ok,
                            metadata_json=job.metadata.model_dump_json(),
                        )
                stored_val_status = job.validation_status
                stored_val_label = job.validation_label
                stored_sci_ok = bool(job.scientifically_validated)
                meta_for_prov = job.metadata or snap_meta
                stored_val_assess = meta_for_prov.validation_assessment
            elif self.store is not None:
                latest_row = self.store.get(sim_id)
                if latest_row is not None and latest_row["status"] == "completed" and latest_row.get("metadata_json"):
                    latest_meta = SimulationMetadataResponse.model_validate_json(latest_row["metadata_json"])
                    changed, target_status, target_label, target_sci_ok, new_assess = _monotonic_compare_outcome(
                        current_status=latest_row["validation_status"],
                        current_label=latest_row["validation_label"],
                        current_sci_ok=bool(latest_row["scientifically_validated"]),
                        primary_ref_quality_kind=latest_meta.reference_quality_kind or snap_ref_quality_kind,
                        snap_exec_mode=snap_exec_mode,
                        updated_assess=updated_assess,
                        compare_sci_ok=compare_sci_ok,
                        is_authoritative_ref=is_authoritative_ref,
                    )
                    if changed and new_assess is not None:
                        latest_meta = latest_meta.model_copy(
                            update={
                                "scientifically_validated": target_sci_ok,
                                "validation_disclaimer": target_label,
                                "validation_assessment": new_assess,
                            }
                        )
                        self.store.update_validation(
                            sim_id,
                            validation_status=target_status,
                            validation_label=target_label,
                            scientifically_validated=target_sci_ok,
                            metadata_json=latest_meta.model_dump_json(),
                        )
                        stored_val_status = target_status
                        stored_val_label = target_label
                        stored_sci_ok = target_sci_ok
                    else:
                        stored_val_status = latest_row["validation_status"]
                        stored_val_label = latest_row["validation_label"]
                        stored_sci_ok = bool(latest_row["scientifically_validated"])
                    meta_for_prov = latest_meta
                    stored_val_assess = latest_meta.validation_assessment
                else:
                    stored_val_status = snap_val_status
                    stored_val_label = snap_val_label
                    stored_sci_ok = bool(snap_sci_ok)
                    meta_for_prov = snap_meta
                    stored_val_assess = snap_meta.validation_assessment
            else:
                stored_val_status = snap_val_status
                stored_val_label = snap_val_label
                stored_sci_ok = bool(snap_sci_ok)
                meta_for_prov = snap_meta
                stored_val_assess = snap_meta.validation_assessment

        abs_err = np.abs(T_field - T_ref)
        ref_out: list[Any] | None = None
        err_out: list[Any] | None = None
        ref_arr: np.ndarray | None = None
        err_arr: np.ndarray | None = None
        fields_ds = False
        fields_shape: list[int] | None = None
        if req.include_fields:
            ts, ss = req.t_stride, req.spatial_stride
            if req.auto_downsample and ts == 1 and ss == 1 and T_ref.size > self.settings.max_response_points:
                ts, ss = compute_auto_strides(
                    int(x.shape[0]), int(y.shape[0]) if y is not None else None, int(t.shape[0]), self.settings.max_response_points
                )
            T_ref_sl = T_ref[::ts, ::ss] if y is None else T_ref[::ts, ::ss, ::ss]
            err_sl = abs_err[::ts, ::ss] if y is None else abs_err[::ts, ::ss, ::ss]
            if T_ref_sl.size > max_points:
                raise BackendError(
                    422,
                    "response_size_exceeded",
                    f"Comparison field array ({T_ref_sl.size:,} points) exceeds max_response_points={max_points:,}; pass strides or auto_downsample=true.",
                )
            if include_list_data:
                ref_out = T_ref_sl.tolist()
                err_out = err_sl.tolist()
            else:
                ref_arr = T_ref_sl
                err_arr = err_sl
            fields_ds = ts > 1 or ss > 1
            fields_shape = list(T_ref_sl.shape)

        provenance_block: dict[str, Any] = {
            "case_id": meta_for_prov.case_id,
            "is_canonical": meta_for_prov.is_canonical,
            "is_canonical_resolution": meta_for_prov.is_canonical_resolution,
            "execution_mode": meta_for_prov.execution_mode,
            "model_type": meta_for_prov.model_type,
            "checkpoint_identity": meta_for_prov.checkpoint_identity,
            "reference_solver": ref_method,
            "reference_quality_kind": ref_quality_kind,
            "reference_config": ref_cfg,
            "resolution": meta_for_prov.resolution,
            "material": meta_for_prov.material,
            "geometry": meta_for_prov.geometry,
            "initial_conditions": meta_for_prov.initial_conditions,
            "boundary_conditions": meta_for_prov.boundary_conditions,
            "metric_definitions": meta_for_prov.metric_definitions,
            "numerical_tolerances": meta_for_prov.numerical_tolerances,
            "allow_tf32": meta_for_prov.allow_tf32,
        }

        log.info(
            "compare_completed job_id=%s method=%s status=completed validation_status=%s duration_s=%.4f",
            sim_id,
            ref_method,
            stored_val_status,
            time.perf_counter() - t_cmp0,
        )
        resp = CompareResponse(
            simulation_id=sim_id,
            primary_source=snap_prov.source_label,
            reference_method=ref_method,
            reference_config=ref_cfg,
            metrics=ReferenceComparisonMetrics(
                relative_l2_delta_t=float(metrics.relative_l2_delta_t),
                relative_l2_abs=float(metrics.relative_l2_abs),
                mae=float(metrics.mae),
                rmse=float(metrics.rmse),
                l_inf=float(metrics.l_inf),
                units=temp_u,
            ),
            energy_comparison=EnergyComparisonPayload(
                primary_max_imbalance=snap_max_imb,
                reference_max_imbalance=float(ref_eb.max_imbalance),
                delta_u_final_primary_J=snap_du_final,
                delta_u_final_reference_J=du_ref_final,
                delta_u_rel_diff_at_final=du_rel_diff,
            ),
            rmse_vs_time=[float(v) for v in metrics.rmse_vs_time],
            l_inf_vs_time=[float(v) for v in metrics.l_inf_vs_time],
            reference_temperature_field=ref_out,
            abs_error_field=err_out,
            fields_downsampled=fields_ds,
            fields_shape=fields_shape,
            coarse_reference_comparison=coarse_cmp,
            canonical_validation_baseline=canon_baseline,
            provenance=provenance_block,
            validation_assessment=updated_assess,
            job_validation_status=stored_val_status,  # type: ignore[arg-type]
            job_validation_label=stored_val_label,
            job_scientifically_validated=stored_sci_ok,
            job_validation_assessment=stored_val_assess,
            limitations=limitations,
        )
        return resp, ref_arr, err_arr

    def compare_with_reference(self, sim_id: str, req: CompareRequest) -> CompareResponse:
        resp, _ref_arr, _err_arr = self._prepare_comparison_payload(
            sim_id,
            req,
            max_points=self.settings.max_response_points,
            include_list_data=True,
        )
        return resp

    def compare_with_reference_binary(
        self,
        sim_id: str,
        req: CompareRequest,
        dtype: DTypeName = "float64",
    ) -> bytes:
        max_binary_points = max(self.settings.max_response_points, self.settings.max_canonical_2d_grid_points)
        resp, ref_arr, err_arr = self._prepare_comparison_payload(
            sim_id,
            req,
            max_points=max_binary_points,
            include_list_data=False,
        )
        arrays: list[tuple[str, np.ndarray]] = []
        if ref_arr is not None and err_arr is not None:
            arrays = [
                ("reference_temperature_field", ref_arr),
                ("abs_error_field", err_arr),
            ]
        return encode_binary_envelope(
            kind=2,
            dtype=dtype,
            metadata_dict=resp.model_dump(mode="json"),
            arrays=arrays,
        )
