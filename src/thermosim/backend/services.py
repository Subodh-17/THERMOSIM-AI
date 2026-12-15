"""Simulation orchestration, validation, caching, concurrency control, and comparison services."""

from __future__ import annotations

from concurrent.futures import Future
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import math
import threading
import time
from typing import Any
import uuid

import numpy as np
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
    enforce_tf32_off,
    resolve_step_lift_params,
    train_pinn,
)
from thermosim.pinn.evaluate import (
    _energy_window_start,
    _eval_boundary_normal_derivs,
    _predict_T_grid,
    _validation_axes,
)
from thermosim.reference import evaluate_analytical, solve_reference
from .core import BackendRuntime, BackendSettings
from .schemas import (
    BoundaryConditionInput,
    CaseDetailResponse,
    CaseSummaryResponse,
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
    SimulationMetadataResponse,
    SimulationResultsResponse,
    SimulationRunRequest,
    SimulationStatusResponse,
    SystemInfoResponse,
    TemperatureFieldPayload,
)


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
    scientifically_validated: bool
    validation_disclaimer: str
    nx: int
    ny: int | None
    nt: int
    exec_mode: str
    target_device: str


@dataclass
class _SimulationJob:
    simulation_id: str
    created_at_utc: str
    is_canonical: bool
    scientifically_validated: bool
    status: str = "queued"
    stage: str = "queued"
    started_at_utc: str | None = None
    completed_at_utc: str | None = None
    execution_time_s: float | None = None
    error: ErrorDetail | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event)
    done_event: threading.Event = field(default_factory=threading.Event)
    future: Future[Any] | None = None

    # Populated upon completion
    problem: ProblemSpec | None = None
    metadata: SimulationMetadataResponse | None = None
    x: np.ndarray | None = None
    y: np.ndarray | None = None
    t: np.ndarray | None = None
    T_field: np.ndarray | None = None
    energy_payload: EnergyMetricsPayload | None = None
    max_energy_imbalance: float | None = None
    delta_u_final_J: float | None = None
    e_scale_J: float | None = None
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


def _bc_to_domain(bc_in: BoundaryConditionInput, is_si: bool) -> BoundaryCondition:
    if is_si and bc_in.kind == "dirichlet" and bc_in.value is not None and bc_in.value <= 0.0:
        raise BackendError(422, "invalid_physical_input", f"Dirichlet temperature must be > 0 K, got {bc_in.value}.")
    if is_si and bc_in.kind == "robin" and bc_in.t_inf is not None and bc_in.t_inf <= 0.0:
        raise BackendError(422, "invalid_physical_input", f"Robin ambient T_inf must be > 0 K, got {bc_in.t_inf}.")
    return BoundaryCondition(kind=bc_in.kind, value=bc_in.value, h=bc_in.h, t_inf=bc_in.t_inf)


class SimulationManager:
    """Thread-safe scientific simulation lifecycle manager and case registry."""

    def __init__(self, runtime: BackendRuntime) -> None:
        self.runtime = runtime
        self.settings: BackendSettings = runtime.settings
        self._jobs_lock = threading.Lock()
        self._jobs: dict[str, _SimulationJob] = {}
        self._canonical_metrics_cache: dict[str, dict[str, Any]] = {}

    def _read_canonical_metrics(self, case_id: str) -> dict[str, Any] | None:
        if case_id in self._canonical_metrics_cache:
            return self._canonical_metrics_cache[case_id]
        mpath = self.settings.outputs_dir / case_id / "metrics.json"
        if not mpath.is_file():
            return None
        import json

        data = json.loads(mpath.read_text(encoding="utf-8"))
        self._canonical_metrics_cache[case_id] = data
        return data

    def _case_checkpoint_info(self, case_id: str) -> tuple[bool, str | None, str | None, dict[str, Any] | None]:
        cdir = self.settings.outputs_dir / case_id
        man_p = cdir / "manifest.json"
        pt_p = cdir / "model.pt"
        if not (man_p.is_file() and pt_p.is_file()):
            return False, None, None, None
        import json

        manifest = json.loads(man_p.read_text(encoding="utf-8"))
        pinn_cfg = manifest.get("pinn_config") or {}
        mtype = str(pinn_cfg.get("model_type", "mlp"))
        sha = hashlib.sha256(pt_p.read_bytes()).hexdigest()
        return True, mtype, sha, pinn_cfg

    def health(self) -> HealthResponse:
        with self._jobs_lock:
            active = sum(1 for j in self._jobs.values() if j.status == "running")
            queued = sum(1 for j in self._jobs.values() if j.status == "queued")
        return HealthResponse(
            status="ok",
            app_name=self.settings.app_name,
            app_version=self.settings.app_version,
            active_jobs=active,
            queued_jobs=queued,
            cuda_available=torch.cuda.is_available(),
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
                max_spatial_dim=self.settings.max_spatial_dim,
                max_time_steps=self.settings.max_time_steps,
                max_response_points=self.settings.max_response_points,
                max_workers=self.settings.max_workers,
                max_queued_jobs=self.settings.max_queued_jobs,
                max_train_adam_steps=self.settings.max_train_adam_steps,
                max_train_collocation_points=self.settings.max_train_collocation_points,
                job_timeout_s=self.settings.job_timeout_s,
            ),
        )

    def list_cases(self) -> list[CaseSummaryResponse]:
        summaries: list[CaseSummaryResponse] = []
        for cid in list_canonical_cases():
            prob = get_canonical_case(cid)
            has_ckpt, mtype, _sha, _cfg = self._case_checkpoint_info(cid)
            modes = ["pinn_pretrained", "pinn_train", "reference"] if has_ckpt else ["pinn_train", "reference"]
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
                    scientifically_validated=has_ckpt,
                )
            )
        return summaries

    def get_case(self, case_id: str) -> CaseDetailResponse:
        try:
            prob = get_canonical_case(case_id)
        except KeyError as exc:
            raise BackendError(404, "case_not_found", str(exc)) from exc
        has_ckpt, mtype, sha, pinn_cfg = self._case_checkpoint_info(case_id)
        metrics = self._read_canonical_metrics(case_id)
        modes = ["pinn_pretrained", "pinn_train", "reference"] if has_ckpt else ["pinn_train", "reference"]
        return CaseDetailResponse(
            case_id=prob.case_id,
            manifest=prob.case_manifest(),
            checkpoint_available=has_ckpt,
            model_type=mtype,
            checkpoint_sha256=sha,
            pinn_config=pinn_cfg,
            canonical_metrics=metrics,
            supported_execution_modes=modes,
            scientifically_validated=has_ckpt,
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

            has_dirichlet = any(bc.kind == "dirichlet" for bc in bcs.values())
            is_step = bool(base_prob.is_step_discontinuous) if (base_prob and req.boundary_conditions is None and req.initial_temperature is None) else has_dirichlet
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
        if total_pts > self.settings.max_total_grid_points:
            raise BackendError(
                422,
                "resource_limit_exceeded",
                f"Requested grid ({total_pts:,} points) exceeds max_total_grid_points={self.settings.max_total_grid_points:,}.",
            )

        exec_mode = "pinn_pretrained" if req.execution_mode == "pinn" else req.execution_mode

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

        if exec_mode == "pinn_train":
            topts = req.training_options
            if topts is not None:
                if topts.adam_steps > self.settings.max_train_adam_steps:
                    raise BackendError(
                        422,
                        "resource_limit_exceeded",
                        f"adam_steps={topts.adam_steps} exceeds max_train_adam_steps={self.settings.max_train_adam_steps}.",
                    )
                total_coll = topts.n_interior + topts.n_ic + (2 if dim == 1 else 4) * topts.n_bc_per_face
                if total_coll > self.settings.max_train_collocation_points:
                    raise BackendError(
                        422,
                        "resource_limit_exceeded",
                        f"Collocation points ({total_coll}) exceed max_train_collocation_points={self.settings.max_train_collocation_points}.",
                    )
                if topts.model_type == "step_lifted":
                    try:
                        resolve_step_lift_params(prob)
                    except ValueError as exc:
                        raise BackendError(422, "step_lifted_inapplicable", str(exc)) from exc

        if exec_mode == "reference" and req.reference_solver == "analytical":
            if not is_canonical or prob.case_id not in ("Case-0", "Case-1A", "Case-1B", "Case-1C", "Case-2A"):
                raise BackendError(
                    422,
                    "analytical_unavailable",
                    "Analytical solver is only available for unmodified Case-0, Case-1A, Case-1B, Case-1C, Case-2A; use 'crank_nicolson' or 'auto'.",
                )

        validated = bool(is_canonical and exec_mode in ("pinn_pretrained", "reference"))
        disclaimer = (
            "Executed using canonical specification."
            if is_canonical and exec_mode == "pinn_pretrained"
            else (
                "Reference numerical/analytical solution for canonical specification."
                if is_canonical and exec_mode == "reference"
                else "Custom/on-demand run: NOT scientifically validated against canonical benchmark gates."
            )
        )
        return _ResolvedProblem(
            problem=prob,
            is_canonical=is_canonical,
            scientifically_validated=validated,
            validation_disclaimer=disclaimer,
            nx=nx,
            ny=ny,
            nt=nt,
            exec_mode=exec_mode,
            target_device=target_device,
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

    def submit_simulation(self, req: SimulationRunRequest) -> SimulationStatusResponse:
        resolved = self._resolve_problem_and_validate(req)
        sim_id = uuid.uuid4().hex[:16]
        job = _SimulationJob(
            simulation_id=sim_id,
            created_at_utc=_utc_now_iso(),
            is_canonical=resolved.is_canonical,
            scientifically_validated=resolved.scientifically_validated,
        )

        with self._jobs_lock:
            pending = sum(1 for j in self._jobs.values() if j.status in ("queued", "running"))
            if pending >= self.settings.max_queued_jobs:
                raise BackendError(
                    429,
                    "too_many_jobs",
                    f"Job queue full ({pending} active/queued >= max_queued_jobs={self.settings.max_queued_jobs}).",
                )
            self._evict_finished_if_needed_locked()
            self._jobs[sim_id] = job
            job.future = self.runtime.executor.submit(self._execute_job, job, req, resolved)

        if req.wait_for_completion:
            finished = job.done_event.wait(timeout=self.settings.job_timeout_s)
            if not finished:
                job.cancel_event.set()
        return self.get_status(sim_id)

    def _check_abort(self, job: _SimulationJob, t_start: float) -> None:
        if job.cancel_event.is_set():
            raise InterruptedError("Simulation cancelled by request.")
        if (time.perf_counter() - t_start) > self.settings.job_timeout_s:
            raise TimeoutError(f"Simulation exceeded job_timeout_s={self.settings.job_timeout_s}s.")

    def _execute_job(self, job: _SimulationJob, req: SimulationRunRequest, res: _ResolvedProblem) -> None:
        enforce_tf32_off()
        t_start = time.perf_counter()
        job.started_at_utc = _utc_now_iso()
        job.status = "running"
        job.stage = "preparing"
        prob = res.problem

        try:
            self._check_abort(job, t_start)
            x, y, t = _validation_axes(prob, res.nx, res.ny, res.nt)
            sc = prob.compute_scaling()

            t_load_s = 0.0
            t_solve0 = time.perf_counter()
            model: PINNModel | None = None
            model_type: str | None = None
            ckpt_identity: dict[str, Any] | None = None
            ref_solver_name: str | None = None
            is_prediction = res.exec_mode != "reference"

            if res.exec_mode == "pinn_pretrained":
                job.stage = "loading_checkpoint"
                t_l0 = time.perf_counter()
                cached = self.runtime.cache.get(prob.case_id, res.target_device, problem=prob)
                t_load_s = time.perf_counter() - t_l0
                self._check_abort(job, t_start)
                model = cached.model
                model_type = cached.pinn_config.model_type
                ckpt_identity = {
                    "checkpoint_sha256": cached.checkpoint_sha256,
                    "init_weights_sha256": cached.manifest.get("init_weights_sha256"),
                    "checkpoint_source": f"canonical:{prob.case_id}",
                    "step_lift_params": cached.manifest.get("step_lift_params"),
                    "final_model_dtype": str(next(model.parameters()).dtype),
                }
                job.stage = "running_inference"
                T_field = self._predict_on_grid(model, prob, x, y, t, res.target_device, req.parallel_backend)
                source_label = f"PINN Prediction ({type(model).__name__})"

            elif res.exec_mode == "pinn_train":
                job.stage = "training_pinn"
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
                    with self.runtime.gpu_lock:
                        train_res = train_pinn(prob, cfg, output_dir=None, cancel_check=job.cancel_event.is_set)
                else:
                    train_res = train_pinn(prob, cfg, output_dir=None, cancel_check=job.cancel_event.is_set)
                self._check_abort(job, t_start)
                model = train_res.model
                model_type = cfg.model_type
                ckpt_identity = {
                    "checkpoint_sha256": None,
                    "init_weights_sha256": train_res.manifest.get("init_weights_sha256"),
                    "checkpoint_source": f"on_demand_trained:{cfg.adam_steps}_steps",
                    "step_lift_params": train_res.manifest.get("step_lift_params"),
                    "final_model_dtype": str(next(model.parameters()).dtype),
                }
                job.stage = "running_inference"
                T_field = self._predict_on_grid(model, prob, x, y, t, res.target_device, req.parallel_backend)
                source_label = f"PINN Prediction ({type(model).__name__}, on-demand trained)"

            else:  # reference solver
                job.stage = "solving_reference"
                T_field, ref_solver_name = self._solve_reference_grid(prob, x, y, t, req.reference_solver)
                source_label = f"Reference Solver ({ref_solver_name})"

            t_solve_s = time.perf_counter() - t_solve0
            self._check_abort(job, t_start)

            # First-Law Energy Conservation Audit
            job.stage = "auditing_energy"
            t_e0 = time.perf_counter()
            dT_dn_bdry = None
            if model is not None:
                dev = next(model.parameters()).device
                dtp = next(model.parameters()).dtype
                if dev.type == "cuda":
                    with self.runtime.gpu_lock:
                        dT_dn_bdry = _eval_boundary_normal_derivs(model, prob, x, t, y, dev, dtp)
                else:
                    dT_dn_bdry = _eval_boundary_normal_derivs(model, prob, x, t, y, dev, dtp)

            full_eb = audit_energy_conservation(prob, x, t, T_field, y=y, dT_dn_bdry=dT_dn_bdry)
            start_idx, win_note = _energy_window_start(prob, t)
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

            cm = prob.case_manifest()
            meta = SimulationMetadataResponse(
                simulation_id=job.simulation_id,
                case_id=prob.case_id,
                is_canonical=res.is_canonical,
                scientifically_validated=res.scientifically_validated,
                validation_disclaimer=res.validation_disclaimer,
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

            job.problem = prob
            job.metadata = meta
            job.x = x
            job.y = y
            job.t = t
            job.T_field = T_field
            job.energy_payload = energy_payload
            job.max_energy_imbalance = float(eb.max_imbalance)
            job.delta_u_final_J = float(full_eb.delta_U[-1])
            job.e_scale_J = float(full_eb.E_scale)
            job.timing_payload = ExecutionTimingPayload(
                total_elapsed_s=round(total_s, 6),
                inference_or_solve_elapsed_s=round(t_solve_s, 6),
                energy_audit_elapsed_s=round(t_energy_s, 6),
                model_load_elapsed_s=round(t_load_s, 6),
            )
            job.provenance_payload = PredictionProvenancePayload(
                is_prediction=is_prediction,
                source_label=source_label,
            )
            job.execution_time_s = round(total_s, 6)
            job.completed_at_utc = _utc_now_iso()
            job.stage = "completed"
            job.status = "completed"

        except InterruptedError as exc:
            job.status = "cancelled"
            job.stage = "cancelled"
            job.completed_at_utc = _utc_now_iso()
            job.execution_time_s = round(time.perf_counter() - t_start, 6)
            job.error = ErrorDetail(code="simulation_cancelled", message=str(exc))
        except TimeoutError as exc:
            job.status = "failed"
            job.stage = "timeout"
            job.completed_at_utc = _utc_now_iso()
            job.execution_time_s = round(time.perf_counter() - t_start, 6)
            job.error = ErrorDetail(code="simulation_timeout", message=str(exc))
        except Exception as exc:
            job.status = "failed"
            job.stage = "failed"
            job.completed_at_utc = _utc_now_iso()
            job.execution_time_s = round(time.perf_counter() - t_start, 6)
            job.error = ErrorDetail(code="execution_failed", message=f"{type(exc).__name__}: {exc}")
        finally:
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
                with self.runtime.gpu_lock:
                    return _predict_T_grid(model, prob, x, y, t, dev, dtp)
            return _predict_T_grid(model, prob, x, y, t, dev, dtp)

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
            with self.runtime.gpu_lock:
                run = predict_cuda_gpu(model, z_grid)
        else:
            raise ValueError(f"Unsupported parallel_backend '{parallel_backend}'.")
        return sc.T_ref + sc.Delta_T_ref * run.theta.astype(np.float64).reshape(shape)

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
            solver_choice == "auto" and prob.case_id in ("Case-0", "Case-1A", "Case-1B", "Case-1C", "Case-2A")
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

    def _get_job(self, sim_id: str) -> _SimulationJob:
        with self._jobs_lock:
            job = self._jobs.get(sim_id)
        if job is None:
            raise BackendError(404, "simulation_not_found", f"Unknown simulation_id '{sim_id}'.")
        return job

    def get_status(self, sim_id: str) -> SimulationStatusResponse:
        job = self._get_job(sim_id)
        return SimulationStatusResponse(
            simulation_id=job.simulation_id,
            status=job.status,  # type: ignore[arg-type]
            stage=job.stage,
            created_at_utc=job.created_at_utc,
            started_at_utc=job.started_at_utc,
            completed_at_utc=job.completed_at_utc,
            execution_time_s=job.execution_time_s,
            error=job.error,
            is_canonical=job.is_canonical,
            scientifically_validated=job.scientifically_validated,
        )

    def cancel_simulation(self, sim_id: str) -> SimulationStatusResponse:
        job = self._get_job(sim_id)
        job.cancel_event.set()
        if job.status == "queued" and job.future is not None and job.future.cancel():
            job.status = "cancelled"
            job.stage = "cancelled"
            job.completed_at_utc = _utc_now_iso()
            job.error = ErrorDetail(code="simulation_cancelled", message="Cancelled before execution.")
            job.done_event.set()
        return self.get_status(sim_id)

    def get_metadata(self, sim_id: str) -> SimulationMetadataResponse:
        job = self._get_job(sim_id)
        if job.status != "completed" or job.metadata is None:
            raise BackendError(
                409,
                "simulation_not_ready",
                f"Simulation '{sim_id}' has status '{job.status}'; metadata requires 'completed'.",
            )
        return job.metadata

    def get_results(
        self,
        sim_id: str,
        t_stride: int = 1,
        spatial_stride: int = 1,
    ) -> SimulationResultsResponse:
        if t_stride < 1 or spatial_stride < 1:
            raise BackendError(422, "invalid_stride", "t_stride and spatial_stride must be >= 1.")
        job = self._get_job(sim_id)
        if job.status != "completed" or job.T_field is None or job.metadata is None:
            raise BackendError(
                409,
                "simulation_not_ready",
                f"Simulation '{sim_id}' has status '{job.status}'; results require 'completed'.",
            )
        assert job.x is not None and job.t is not None and job.energy_payload is not None
        assert job.timing_payload is not None and job.provenance_payload is not None

        t_sl = job.t[::t_stride]
        x_sl = job.x[::spatial_stride]
        if job.y is None:
            T_sl = job.T_field[::t_stride, ::spatial_stride]
            y_list = None
        else:
            y_sl = job.y[::spatial_stride]
            T_sl = job.T_field[::t_stride, ::spatial_stride, ::spatial_stride]
            y_list = [float(v) for v in y_sl]

        if T_sl.size > self.settings.max_response_points:
            raise BackendError(
                422,
                "response_size_exceeded",
                f"Result array ({T_sl.size:,} points) exceeds max_response_points={self.settings.max_response_points:,}; pass t_stride or spatial_stride.",
            )

        is_dimless = job.metadata.material["units"]["k"] == "dimensionless"
        temp_u = "dimensionless" if is_dimless else "K"
        return SimulationResultsResponse(
            simulation_id=job.simulation_id,
            status="completed",
            metadata=job.metadata,
            coordinates=CoordinatesPayload(
                x=[float(v) for v in x_sl],
                y=y_list,
                t=[float(v) for v in t_sl],
                units={
                    "space": job.metadata.geometry["units"],
                    "time": job.metadata.time_interval["units"],
                    "temperature": temp_u,
                },
            ),
            temperature_field=TemperatureFieldPayload(
                data=T_sl.tolist(),
                shape=list(T_sl.shape),
                t_stride=t_stride,
                spatial_stride=spatial_stride,
                downsampled=(t_stride > 1 or spatial_stride > 1),
                temperature_min=float(np.min(T_sl)),
                temperature_max=float(np.max(T_sl)),
            ),
            energy_metrics=job.energy_payload,
            execution_timing=job.timing_payload,
            prediction_provenance=job.provenance_payload,
        )

    def compare_with_reference(self, sim_id: str, req: CompareRequest) -> CompareResponse:
        job = self._get_job(sim_id)
        if job.status != "completed" or job.T_field is None or job.problem is None:
            raise BackendError(
                409,
                "simulation_not_ready",
                f"Simulation '{sim_id}' has status '{job.status}'; comparison requires 'completed'.",
            )
        assert job.x is not None and job.t is not None and job.metadata is not None
        assert job.max_energy_imbalance is not None and job.delta_u_final_J is not None and job.e_scale_J is not None
        assert job.provenance_payload is not None

        prob = job.problem
        x, y, t = job.x, job.y, job.t
        if req.reference_solver == "analytical" and (
            not job.is_canonical or prob.case_id not in ("Case-0", "Case-1A", "Case-1B", "Case-1C", "Case-2A")
        ):
            raise BackendError(
                422,
                "analytical_unavailable",
                "Analytical reference comparison is unavailable for this configuration; use 'crank_nicolson' or 'auto'.",
            )

        T_ref, ref_method = self._solve_reference_grid(prob, x, y, t, req.reference_solver)
        sc = prob.compute_scaling()
        metrics = compute_error_metrics(job.T_field, T_ref, t_base=sc.T_base)

        ref_full_eb = audit_energy_conservation(prob, x, t, T_ref, y=y)
        start_idx, _win_note = _energy_window_start(prob, t)
        ref_eb = audit_energy_conservation(prob, x, t[start_idx:], T_ref[start_idx:], y=y) if start_idx > 0 else ref_full_eb

        du_ref_final = float(ref_full_eb.delta_U[-1])
        if abs(du_ref_final) > 1e-9 * job.e_scale_J:
            du_rel_diff: float | None = abs(job.delta_u_final_J - du_ref_final) / abs(du_ref_final)
        else:
            du_rel_diff = None  # Inapplicable when reference net Delta U ~ 0 (e.g. Case-1B adiabatic)

        limitations: list[str] = []
        if not job.is_canonical:
            limitations.append("Custom configuration: reference comparison measures numerical parity on the selected grid only; canonical acceptance gates do not apply.")
        if prob.is_step_discontinuous:
            limitations.append("Step-discontinuous boundary data: energy imbalance comparison uses post-step window t > 0 to exclude t^{-1/2} startup singularity quadrature artifact (ADR-020).")
        if not job.provenance_payload.is_prediction:
            limitations.append("Primary simulation itself was produced by a reference solver rather than a neural network prediction.")
        if du_rel_diff is None:
            limitations.append("delta_u_rel_diff_at_final is null because net stored-energy change of the reference is ~0 (adiabatic redistribution).")

        is_dimless = job.metadata.material["units"]["k"] == "dimensionless"
        temp_u = "dimensionless" if is_dimless else "K"
        abs_err = np.abs(job.T_field - T_ref)
        ref_cfg = {
            "nx": int(x.shape[0]),
            "ny": int(y.shape[0]) if y is not None else None,
            "nt": int(t.shape[0]),
            "dx": float(x[1] - x[0]),
            "dy": float(y[1] - y[0]) if y is not None else None,
            "dt": float(t[1] - t[0]),
            "rannacher_startup": bool(prob.is_step_discontinuous and "Crank-Nicolson" in ref_method),
        }
        return CompareResponse(
            simulation_id=sim_id,
            primary_source=job.provenance_payload.source_label,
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
                primary_max_imbalance=job.max_energy_imbalance,
                reference_max_imbalance=float(ref_eb.max_imbalance),
                delta_u_final_primary_J=job.delta_u_final_J,
                delta_u_final_reference_J=du_ref_final,
                delta_u_rel_diff_at_final=du_rel_diff,
            ),
            rmse_vs_time=[float(v) for v in metrics.rmse_vs_time],
            l_inf_vs_time=[float(v) for v in metrics.l_inf_vs_time],
            reference_temperature_field=T_ref.tolist() if req.include_fields else None,
            abs_error_field=abs_err.tolist() if req.include_fields else None,
            limitations=limitations,
        )
