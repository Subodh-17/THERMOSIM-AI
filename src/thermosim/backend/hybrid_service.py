"""Cloud Control & Read Plane service for hybrid deployment mode (zero PyTorch/CUDA imports)."""

from __future__ import annotations

from collections import OrderedDict, deque
from datetime import datetime, timezone
import hmac
import json
import logging
import re
import os
import threading
import time
from typing import Any
import uuid

import numpy as np
from pydantic import ValidationError
import psutil

from thermosim.physics import (
    ProblemSpec,
    audit_energy_conservation,
    compute_error_metrics,
    energy_window_start,
)
from thermosim.reference import ANALYTICAL_CASE_IDS, evaluate_analytical, solve_reference

from .artifacts import (
    MAX_ARTIFACT_BYTES,
    ArtifactStore,
    build_attempt_object_key,
    validate_and_load_npz_bytes,
)
from .auth import AuthenticatedUser, AuthenticatedWorker, OIDCVerifier, WorkerSignatureVerifier, require_role
from .binary_protocol import DTypeName, encode_binary_envelope
from .catalog import CanonicalCaseCatalog
from .core import (
    CANONICAL_CHECKPOINT_CASES,
    BackendError,
    BackendRuntime,
    BackendSettings,
    WorkerCapabilityProvider,
)
from .hybrid_repo import SERVER_WORKER_ID, HybridJobRepository, project_public_status
from .problem_resolver import ProblemResolver
from .schemas import (
    CanonicalValidationBaseline,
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
    HybridReadinessResponse,
    PredictionProvenancePayload,
    ReferenceComparisonMetrics,
    ResourceLimitsInfo,
    SimulationHistoryItem,
    SimulationDeleteResponse,
    SimulationListResponse,
    SimulationMetadataResponse,
    SimulationResultsResponse,
    SimulationRunRequest,
    SimulationStatusResponse,
    SystemInfoResponse,
    TemperatureFieldPayload,
    WorkerClaimResponse,
    WorkerCompleteRequest,
    WorkerFailRequest,
    WorkerHeartbeatRequest,
    WorkerHeartbeatResponse,
    WorkerUploadUrlRequest,
    WorkerUploadUrlResponse,
)
from .server_solver import ServerSolver
from .validation import build_compare_limitations, build_validation_assessment, compute_auto_strides

log = logging.getLogger("thermosim.backend.hybrid")

_ALLOWED_VALIDATION_STATUSES = frozenset(
    {"pending", "pass", "pass_with_limitations", "fail", "insufficient_evidence", "reference_only", "unvalidated"}
)
_MAX_COMPLETION_JSON_BYTES = 1_048_576
_SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")
# Anyone may sign up as a viewer, so together viewers may fill only half of the shared storage, and each only this much.
_VIEWER_STORAGE_BYTES = 20 * 1024 * 1024


def _validate_and_normalize_completion(
    *,
    simulation_id: str,
    job_row: dict[str, Any],
    payload: WorkerCompleteRequest,
    expected_checkpoint_hashes: dict[str, str] | None = None,
) -> tuple[dict[str, Any], dict[str, Any], str, str, bool]:
    """Validate completion schemas/sizes (M4) and enforce server-side scientific trust policy (M3)."""
    raw_status = str(payload.validation_status or "").strip()
    if raw_status not in _ALLOWED_VALIDATION_STATUSES:
        raise BackendError(422, "invalid_validation_status", f"Unsupported validation_status '{raw_status}'.")

    raw_meta = dict(payload.metadata_json or {})
    raw_meta["simulation_id"] = simulation_id
    try:
        meta_bytes = len(json.dumps(raw_meta, allow_nan=False).encode("utf-8"))
        snap_bytes = len(json.dumps(payload.snapshot_json or {}, allow_nan=False).encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise BackendError(422, "invalid_completion_payload", f"Completion JSON must be valid and finite: {type(exc).__name__}.") from exc
    if meta_bytes > _MAX_COMPLETION_JSON_BYTES or snap_bytes > _MAX_COMPLETION_JSON_BYTES:
        raise BackendError(422, "completion_payload_too_large", f"Completion metadata/snapshot exceeds {_MAX_COMPLETION_JSON_BYTES} bytes.")

    try:
        meta_model = SimulationMetadataResponse.model_validate(raw_meta)
    except ValidationError as exc:
        raise BackendError(422, "invalid_completion_metadata", f"metadata_json failed schema validation ({exc.error_count()} errors).") from exc

    res_dict = meta_model.resolution
    try:
        res_nt = int(res_dict["nt"])
        res_nx = int(res_dict["nx"])
        res_ny_raw = res_dict.get("ny")
        res_ny = int(res_ny_raw) if res_ny_raw is not None else None
        if res_nt < 1 or res_nx < 1 or (res_ny is not None and res_ny < 1):
            raise ValueError("Resolution dimensions must be positive.")
    except (KeyError, TypeError, ValueError) as exc:
        raise BackendError(422, "invalid_completion_metadata", "metadata_json.resolution must contain positive integer nx/nt (and optional ny).") from exc

    snap_in = payload.snapshot_json or {}
    if not isinstance(snap_in, dict):
        raise BackendError(422, "invalid_completion_snapshot", "snapshot_json must be a JSON object.")
    try:
        energy_model = EnergyMetricsPayload.model_validate(snap_in["energy_payload"])
        timing_model = ExecutionTimingPayload.model_validate(snap_in["timing_payload"])
        prov_model = PredictionProvenancePayload.model_validate(snap_in["provenance_payload"])
    except (KeyError, ValidationError, TypeError) as exc:
        raise BackendError(422, "invalid_completion_snapshot", f"snapshot_json failed schema validation ({type(exc).__name__}).") from exc

    normalized_meta = meta_model.model_dump(mode="json")
    normalized_snap = dict(snap_in)
    normalized_snap["energy_payload"] = energy_model.model_dump(mode="json")
    normalized_snap["timing_payload"] = timing_model.model_dump(mode="json")
    normalized_snap["provenance_payload"] = prov_model.model_dump(mode="json")

    req_json = job_row.get("request_json") or {}
    req_case_id = req_json.get("case_id")
    req_exec_mode = req_json.get("execution_mode")
    db_is_canonical = bool(job_row.get("is_canonical"))

    if req_case_id is not None:
        if db_is_canonical:
            if meta_model.case_id != req_case_id:
                raise BackendError(422, "metadata_mismatch", "Completion metadata case_id disagrees with canonical job record.")
        else:
            allowed_custom_ids = {req_case_id, f"custom-{req_case_id}"}
            if meta_model.case_id not in allowed_custom_ids and not meta_model.case_id.startswith("custom-"):
                raise BackendError(422, "metadata_mismatch", "Completion metadata case_id disagrees with custom job record.")
    elif not db_is_canonical and not meta_model.case_id.startswith("custom-"):
        raise BackendError(422, "metadata_mismatch", "Custom job completion metadata must use a 'custom-' case_id.")
    if req_exec_mode is not None and meta_model.execution_mode != req_exec_mode:
        raise BackendError(422, "metadata_mismatch", "Completion metadata execution_mode disagrees with job record.")
    # Reject forged canonical upgrades outright; allow conservative False downgrades (clamping scientifically_validated=False).
    if bool(meta_model.is_canonical) and not db_is_canonical:
        raise BackendError(422, "metadata_mismatch", "Completion metadata cannot claim is_canonical=True for a non-canonical job.")

    # Enforce server-side scientific honesty boundary: never trust worker booleans blindly.
    val_status = raw_status
    val_label = payload.validation_label
    sci_valid = bool(payload.scientifically_validated)

    ckpt_id = meta_model.checkpoint_identity
    ckpt_sha = ckpt_id.get("checkpoint_sha256") if isinstance(ckpt_id, dict) else None
    expected_sha = (expected_checkpoint_hashes or {}).get(str(req_case_id)) if req_case_id is not None else None
    has_trusted_ckpt_sha = (
        isinstance(ckpt_sha, str)
        and bool(_SHA256_HEX_RE.fullmatch(ckpt_sha))
        and isinstance(expected_sha, str)
        and bool(_SHA256_HEX_RE.fullmatch(expected_sha))
        and hmac.compare_digest(ckpt_sha.lower(), expected_sha.lower())
    )

    if req_case_id == "Case-1C" or req_exec_mode == "reference":
        sci_valid = False
        if val_status != "fail":
            val_status = "reference_only"
            if "validated" in val_label.lower() and "not validated" not in val_label.lower():
                val_label = "Reference Only (Not a PINN Validation)"
    elif not db_is_canonical or req_exec_mode != "pinn_pretrained" or req_case_id not in CANONICAL_CHECKPOINT_CASES:
        sci_valid = False
        if val_status in ("pass", "pass_with_limitations"):
            val_status = "unvalidated"
            val_label = "Unvalidated (Server-Side Policy)"
            normalized_meta["validation_assessment"] = None
    else:
        if not (
            bool(meta_model.is_canonical)
            and val_status in ("pass", "pass_with_limitations")
            and has_trusted_ckpt_sha
            and bool(meta_model.scientifically_validated)
        ):
            sci_valid = False
            if val_status in ("pass", "pass_with_limitations"):
                val_status = "unvalidated"
                val_label = "Unvalidated (Checkpoint Verification Failed)"
                normalized_meta["validation_assessment"] = None

    normalized_meta["scientifically_validated"] = sci_valid
    return normalized_meta, normalized_snap, val_status, val_label, sci_valid


def _derive_read_validation(row: dict[str, Any], public_status: str) -> tuple[bool, str, str]:
    if public_status in ("queued", "running"):
        return False, "pending", "Pending Execution Completion"
    if public_status == "cancelled":
        return False, "fail", "Not Validated (Execution Cancelled)"
    if public_status == "failed":
        return False, "fail", "Not Validated (Execution Failed)"
    vs = str(row.get("validation_status") or "insufficient_evidence")
    if vs not in _ALLOWED_VALIDATION_STATUSES:
        vs = "insufficient_evidence"
    return bool(row.get("scientifically_validated", False)), vs, str(row.get("validation_label") or "Unvalidated")


def _executed_on(row: dict[str, Any]) -> str | None:
    worker_id = row.get("claimed_by_worker_id")
    return None if worker_id is None else ("server" if worker_id == SERVER_WORKER_ID else "workstation")


def _iso_or_none(val: Any) -> str | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.astimezone(timezone.utc).isoformat(timespec="seconds")
    return str(val)


def _classify_reference_quality_cpu(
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


def _solve_reference_cpu(
    prob: ProblemSpec,
    x: np.ndarray,
    y: np.ndarray | None,
    t: np.ndarray,
    solver_choice: str,
) -> tuple[np.ndarray, str, int]:
    """Pure NumPy/SciPy reference solver matching local SimulationManager._solve_reference_grid."""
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
            T_ref = evaluate_analytical(prob, x, t, y=y)
            return np.asarray(T_ref, dtype=np.float64), f"Closed-form analytical ({prob.case_id})", nt

    solve_nt = 201 if (prob.case_id == "Case-2B" and nt == 101) else nt
    sol = solve_reference(prob, nx=nx, ny=ny, nt=solve_nt)
    T_arr = sol.T[::2] if (prob.case_id == "Case-2B" and nt == 101) else sol.T
    return np.asarray(T_arr, dtype=np.float64), str(sol.metadata["solver"]), solve_nt


class HybridSimulationService:
    """Stateless Cloud API control & read plane coordinating workers over PostgreSQL + R2."""

    def __init__(
        self,
        *,
        runtime: BackendRuntime,
        repo: HybridJobRepository,
        artifact_store: ArtifactStore,
        oidc_verifier: OIDCVerifier,
        worker_verifier: WorkerSignatureVerifier | None = None,
        catalog: CanonicalCaseCatalog | None = None,
    ) -> None:
        self.runtime = runtime
        self.settings: BackendSettings = runtime.settings
        self.repo = repo
        self.artifact_store = artifact_store
        self.oidc_verifier = oidc_verifier
        self.worker_verifier = worker_verifier or WorkerSignatureVerifier(
            get_worker=self.repo.get_worker,
            consume_nonce=self.repo.consume_worker_nonce,
        )
        self.catalog = catalog or CanonicalCaseCatalog(self.settings.outputs_dir, require_weights_on_disk=False)
        self.capability = WorkerCapabilityProvider(self.get_fleet_status)
        self.problem_resolver = ProblemResolver(self.settings, capability=self.capability)
        self._canonical_hashes = self._load_expected_checkpoint_hashes()
        self.server_solver = ServerSolver(self)
        self._rate_lock = threading.Lock()
        self._rate_buckets: OrderedDict[tuple[str, str], deque[float]] = OrderedDict()
        self._rate_limit_per_min = max(1, int(os.environ.get("THERMOSIM_RATE_LIMIT_PER_MIN", "60")))
        self._rate_max_keys = max(1, int(os.environ.get("THERMOSIM_RATE_MAX_KEYS", "10000")))
        self._rate_last_prune = time.monotonic()

    def _check_rate_limit(self, owner_sub: str, action: str) -> None:
        key = (owner_sub, action)
        with self._rate_lock:
            now_m = time.monotonic()
            cutoff = now_m - 60.0
            if (now_m - self._rate_last_prune) >= 60.0 or now_m < self._rate_last_prune:
                stale = [k for k, dq in self._rate_buckets.items() if not dq or dq[-1] <= cutoff]
                for k in stale:
                    self._rate_buckets.pop(k, None)
                self._rate_last_prune = now_m
            q = self._rate_buckets.get(key)
            if q is not None:
                while q and q[0] <= cutoff:
                    q.popleft()
                if not q:
                    self._rate_buckets.pop(key, None)
                    q = None
            if q is None:
                if len(self._rate_buckets) >= self._rate_max_keys:
                    stale = [k for k, dq in self._rate_buckets.items() if not dq or dq[-1] <= cutoff]
                    for k in stale:
                        self._rate_buckets.pop(k, None)
                    while len(self._rate_buckets) >= self._rate_max_keys:
                        self._rate_buckets.popitem(last=False)
                q = deque()
                self._rate_buckets[key] = q
            else:
                self._rate_buckets.move_to_end(key)
            if len(q) >= self._rate_limit_per_min:
                raise BackendError(
                    429,
                    "rate_limit_exceeded",
                    f"Rate limit exceeded for {action} ({self._rate_limit_per_min} requests/min).",
                )
            q.append(now_m)

    def _load_expected_checkpoint_hashes(self) -> dict[str, str]:
        expected: dict[str, str] = {}
        for cid in sorted(CANONICAL_CHECKPOINT_CASES):
            _has, _mtype, ckpt_sha, _ = self.catalog.case_checkpoint_info(cid)
            if ckpt_sha:
                expected[cid] = ckpt_sha
                continue
            ev_path = self.settings.outputs_dir / cid / "eval_manifest.json"
            if ev_path.is_file():
                import json

                data = json.loads(ev_path.read_text(encoding="utf-8"))
                if isinstance(data, dict) and isinstance(data.get("checkpoint_sha256"), str):
                    expected[cid] = data["checkpoint_sha256"]
        return expected

    def get_fleet_status(self) -> dict[str, Any]:
        return self.repo.get_worker_fleet_status(
            stale_after_s=self.settings.worker_stale_after_s,
            offline_after_s=self.settings.worker_offline_after_s,
        )

    def health(self) -> HealthResponse:
        db_ok = self.repo.ping()
        fleet = (
            self.get_fleet_status()
            if db_ok
            else {"worker_status": "offline", "active_workers": 0, "worker_cuda_available": False}
        )
        queued_jobs, active_jobs = self.repo.count_jobs() if db_ok else (0, 0)
        return HealthResponse(
            status="ok",
            app_name=self.settings.app_name,
            app_version=self.settings.app_version,
            active_jobs=active_jobs,
            queued_jobs=queued_jobs,
            cuda_available=bool(fleet.get("worker_cuda_available", False)),
            compares_in_flight=self.runtime.compares_in_flight,
            store="ok" if db_ok else "error",
            recovered_interrupted_jobs=0,
            deployment_mode="hybrid_api",
            worker_status=str(fleet.get("worker_status", "offline")),
            active_workers=int(fleet.get("active_workers", 0)),
            worker_cuda_available=bool(fleet.get("worker_cuda_available", False)),
            server_solver_max_points=self.settings.server_solver_max_points,
        )

    def readiness(self) -> tuple[int, HybridReadinessResponse]:
        db_ok = self.repo.ping()
        art_ok = self.artifact_store.ping()
        fleet = self.get_fleet_status() if db_ok else {"worker_status": "offline", "active_workers": 0}
        ready = db_ok and art_ok
        body = HybridReadinessResponse(
            status="ready" if ready else "not_ready",
            deployment_mode="hybrid_api",
            database="ok" if db_ok else "error",
            artifact_store="ok" if art_ok else "error",
            worker_status=str(fleet.get("worker_status", "offline")),
            active_workers=int(fleet.get("active_workers", 0)),
        )
        return (200 if ready else 503), body

    def system_info(self) -> SystemInfoResponse:
        import sys

        fleet = self.get_fleet_status()
        cuda_ok = bool(fleet.get("worker_cuda_available", False))
        phys = psutil.cpu_count(logical=False) or 1
        logical = os.cpu_count() or phys
        return SystemInfoResponse(
            app_name=self.settings.app_name,
            app_version=self.settings.app_version,
            python_version=sys.version.split()[0],
            torch_version=None,
            cuda_available=cuda_ok,
            cuda_device_name=fleet.get("worker_gpu_name"),
            cpu_physical_cores=int(phys),
            cpu_logical_cores=int(logical),
            supported_devices=["cpu", "cuda"] if cuda_ok else ["cpu"],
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
                max_storage_bytes=self.settings.max_storage_bytes,
                job_timeout_s=self.settings.job_timeout_s,
            ),
            deployment_mode="hybrid_api",
            worker_status=str(fleet.get("worker_status", "offline")),
        )

    def list_cases(self) -> list[CaseSummaryResponse]:
        return self.catalog.list_cases()

    def get_case(self, case_id: str) -> CaseDetailResponse:
        try:
            return self.catalog.get_case(case_id)
        except KeyError as exc:
            raise BackendError(404, "case_not_found", str(exc)) from exc

    def _row_to_status(self, row: dict[str, Any]) -> SimulationStatusResponse:
        pub_status = project_public_status(str(row["status"]))
        sci_val, val_status, val_label = _derive_read_validation(row, pub_status)
        err_raw = row.get("error_json")
        err = ErrorDetail.model_validate(err_raw) if err_raw else None
        return SimulationStatusResponse(
            simulation_id=str(row["simulation_id"]),
            status=pub_status,  # type: ignore[arg-type]
            stage=str(row["stage"]),
            created_at_utc=_iso_or_none(row.get("created_at_utc")) or "",
            started_at_utc=_iso_or_none(row.get("started_at_utc")),
            completed_at_utc=_iso_or_none(row.get("completed_at_utc")),
            execution_time_s=row.get("execution_time_s"),
            error=err,
            is_canonical=bool(row.get("is_canonical", False)),
            scientifically_validated=sci_val,
            validation_status=val_status,  # type: ignore[arg-type]
            validation_label=val_label,
            executed_on=_executed_on(row),  # type: ignore[arg-type]
        )

    def submit_simulation(
        self,
        req: SimulationRunRequest,
        user: AuthenticatedUser,
        *,
        idempotency_key: str | None = None,
    ) -> SimulationStatusResponse:
        is_viewer = user.role == "viewer"
        server_can_solve = req.execution_mode == "reference" and self.settings.server_solver_max_points > 0
        if not (is_viewer and server_can_solve):
            require_role(user, ("runner", "admin"))
        self._check_rate_limit(user.sub, "submit")
        if req.wait_for_completion:
            raise BackendError(
                422,
                "wait_not_supported_in_hybrid_mode",
                "Blocking wait_for_completion=true is unsupported in hybrid Cloud API mode; poll GET /status.",
            )
        fleet = self.get_fleet_status()
        worker_offline = fleet["worker_status"] == "offline"
        on_server = server_can_solve and (is_viewer or worker_offline)
        if worker_offline and not on_server:
            raise BackendError(
                503,
                "worker_unavailable",
                "Local GPU workstation worker is offline; cannot execute simulation.",
            )
        res = self.problem_resolver.resolve(req)
        if on_server:
            spatial_nodes = res.nx * (res.ny or 1)
            if spatial_nodes > self.settings.server_solver_max_spatial_nodes:
                raise BackendError(
                    422,
                    "server_grid_limit",
                    f"This run has {spatial_nodes:,} spatial grid nodes; the server solves up to "
                    f"{self.settings.server_solver_max_spatial_nodes:,}. Choose a coarser spatial grid.",
                )
            effective_nt = 201 if (res.problem.case_id == "Case-2B" and res.nt == 101) else res.nt
            points = spatial_nodes * effective_nt
            if points > self.settings.server_solver_max_points:
                detail = (
                    f" (Case-2B solves nt={effective_nt} internally)"
                    if effective_nt != res.nt
                    else ""
                )
                raise BackendError(
                    422,
                    "server_grid_limit",
                    f"This run has {points:,} grid points{detail}; the server solves up to {self.settings.server_solver_max_points:,}. "
                    "Choose a coarser grid or fewer time steps.",
                )
            self.server_solver.ensure_registered()
        # Preserve original req.case_id (None or canonical preset ID) so worker & /compare never look up "custom-*"
        req_dict = req.model_dump(mode="json")
        req_dict["execution_mode"] = res.exec_mode
        sim_id = uuid.uuid4().hex[:16]
        row, _created = self.repo.enqueue_job(
            simulation_id=sim_id,
            owner_sub=user.sub,
            idempotency_key=idempotency_key,
            is_canonical=res.is_canonical,
            request_json=req_dict,
            max_user_active=1 if is_viewer else self.settings.max_user_active_jobs,
            max_global_active=self.settings.max_queued_jobs,
            max_storage_bytes=self.settings.max_storage_bytes // 2 if is_viewer else self.settings.max_storage_bytes,
            max_user_storage_bytes=(
                min(_VIEWER_STORAGE_BYTES, self.settings.max_user_storage_bytes or _VIEWER_STORAGE_BYTES)
                if is_viewer
                else self.settings.max_user_storage_bytes
            ),
            assigned_worker_id=SERVER_WORKER_ID if on_server else None,
        )
        if on_server:
            self.server_solver.wake()
        return self._row_to_status(row)

    def list_simulations(self, user: AuthenticatedUser, *, limit: int = 25, offset: int = 0) -> SimulationListResponse:
        require_role(user, ("viewer", "runner", "admin"))
        self._check_rate_limit(user.sub, "list")
        rows, total = self.repo.list_jobs_for_owner(user.sub, limit=limit, offset=offset)
        items: list[SimulationHistoryItem] = []
        for row in rows:
            pub_status = project_public_status(str(row["status"]))
            sci_val, val_status, val_label = _derive_read_validation(row, pub_status)
            req = row.get("request_json") or {}
            meta = row.get("metadata_json") or {}
            snap = row.get("snapshot_json") or {}
            err = None
            if row.get("error_json"):
                parsed_err = ErrorDetail.model_validate(row["error_json"])
                err = ErrorDetail(code=parsed_err.code, message=parsed_err.message, details=None)
            expired_flag = bool(row.get("results_expired", False))
            deleting_flag = row.get("deletion_requested_at") is not None
            res_avail = (pub_status == "completed") and (not expired_flag) and (not deleting_flag)
            res_status = (
                "expired"
                if (pub_status == "completed" and expired_flag)
                else ("unavailable" if deleting_flag else ("available" if res_avail else ("pending" if pub_status in ("queued", "running") else "unavailable")))
            )
            res_block = meta.get("resolution") if isinstance(meta, dict) else {}
            items.append(
                SimulationHistoryItem(
                    simulation_id=str(row["simulation_id"]),
                    case_id=str((meta.get("case_id") if isinstance(meta, dict) else None) or req.get("case_id") or "custom-problem"),
                    execution_mode=str(snap.get("exec_mode_resolved") or req.get("execution_mode") or "pinn_pretrained"),
                    parallel_backend=str(req.get("parallel_backend") or "auto"),
                    status=pub_status,  # type: ignore[arg-type]
                    stage=str(row["stage"]),
                    is_interrupted=(row.get("stage") == "worker_lost"),
                    is_canonical=bool(row.get("is_canonical", False)),
                    scientifically_validated=sci_val,
                    validation_status=val_status,  # type: ignore[arg-type]
                    validation_label=val_label,
                    model_type=meta.get("model_type") if isinstance(meta, dict) else None,
                    compute_device=str((meta.get("compute_device") if isinstance(meta, dict) else None) or req.get("device") or "cpu"),
                    nx=res_block.get("nx") if isinstance(res_block, dict) else None,
                    ny=res_block.get("ny") if isinstance(res_block, dict) else None,
                    nt=res_block.get("nt") if isinstance(res_block, dict) else None,
                    execution_time_s=row.get("execution_time_s"),
                    created_at_utc=_iso_or_none(row.get("created_at_utc")) or "",
                    started_at_utc=_iso_or_none(row.get("started_at_utc")),
                    completed_at_utc=_iso_or_none(row.get("completed_at_utc")),
                    error=err,
                    results_available=res_avail,
                    results_status=res_status,  # type: ignore[arg-type]
                    deletion_pending=deleting_flag,
                )
            )
        return SimulationListResponse(
            items=items,
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + len(items) < total),
            store="ok",
        )

    def _require_owner_job(self, simulation_id: str, user: AuthenticatedUser) -> dict[str, Any]:
        row = self.repo.get_job_for_owner(simulation_id, user.sub)
        if row is None:
            raise BackendError(404, "simulation_not_found", f"Unknown simulation_id '{simulation_id}'.")
        return row

    def get_status(self, simulation_id: str, user: AuthenticatedUser) -> SimulationStatusResponse:
        require_role(user, ("viewer", "runner", "admin"))
        return self._row_to_status(self._require_owner_job(simulation_id, user))

    def _require_run_control(self, simulation_id: str, user: AuthenticatedUser) -> None:
        """Runners and admins control their runs; a viewer only those of their own that the server solves."""
        if user.role == "viewer":
            row = self.repo.get_job_for_owner(simulation_id, user.sub)
            if row is not None and _executed_on(row) == "server":
                return
        require_role(user, ("runner", "admin"))

    def cancel_simulation(self, simulation_id: str, user: AuthenticatedUser) -> SimulationStatusResponse:
        self._require_run_control(simulation_id, user)
        row = self.repo.request_cancel(simulation_id, user.sub)
        return self._row_to_status(row)

    def delete_simulation(self, simulation_id: str, user: AuthenticatedUser) -> SimulationDeleteResponse:
        self._require_run_control(simulation_id, user)
        self._check_rate_limit(user.sub, "delete")
        prep = self.repo.begin_delete_job(simulation_id, user.sub)
        if prep.get("already_deleted"):
            return SimulationDeleteResponse(
                simulation_id=simulation_id,
                deleted=True,
                already_deleted=True,
                artifact_deleted=False,
                freed_bytes=0,
            )
        object_key = prep.get("object_key")
        artifact_deleted = False
        attempts = int(prep["row"]["attempt"])
        if attempts:
            # Execute external object deletion OUTSIDE the DB lock; if it fails, deletion_requested_at stays set
            # and storage quota keeps accounting for the artifact so retrying DELETE is completely safe.
            # Every attempt, also when the row names no file: an upload that was under way when its lease ran out can
            # still arrive after the clean-up, and this is the last moment its name is known.
            try:
                for attempt in range(1, attempts + 1):
                    self.artifact_store.delete_object(build_attempt_object_key(user.sub, simulation_id, attempt))
            except BackendError as exc:
                if exc.code == "artifact_store_auth_error":
                    # Bad or rotated storage credentials: retrying cannot help until an operator fixes them (IR-LOW-02).
                    log.error("deletion_blocked_storage_auth simulation_id=%s", simulation_id)
                    raise BackendError(
                        503,
                        "deletion_blocked_storage_access",
                        "The run is marked for deletion, but storage refused to remove its result because of a "
                        "credentials or permission problem on the server. Nothing else was changed. Retrying will not "
                        "help until the operator fixes storage access; after that, deleting again finishes the job.",
                        details={"deletion_pending": True, "retry_safe": False, "operator_action_required": True, "cause": exc.code},
                    ) from None
                log.warning("deletion_pending simulation_id=%s cause=%s", simulation_id, exc.code)
                raise BackendError(
                    exc.status_code if exc.status_code >= 500 else 502,
                    "deletion_retry_required",
                    "The run is marked for deletion but its stored result could not be removed yet. "
                    "Nothing else was changed; retry the deletion.",
                    details={"deletion_pending": True, "retry_safe": True, "cause": exc.code},
                ) from None
            artifact_deleted = bool(object_key)
        fin = self.repo.finalize_delete_job(simulation_id, user.sub, artifact_deleted=artifact_deleted)
        return SimulationDeleteResponse(
            simulation_id=simulation_id,
            deleted=True,
            already_deleted=bool(fin.get("already_deleted", False)),
            artifact_deleted=bool(fin.get("artifact_deleted", False)),
            freed_bytes=int(fin.get("freed_bytes", 0)),
        )

    def get_metadata(self, simulation_id: str, user: AuthenticatedUser) -> SimulationMetadataResponse:
        require_role(user, ("viewer", "runner", "admin"))
        row = self._require_owner_job(simulation_id, user)
        if row.get("deletion_requested_at") is not None:
            raise BackendError(409, "deletion_in_progress", f"Simulation '{simulation_id}' is being deleted.")
        if row["status"] != "completed" or not row.get("metadata_json"):
            raise BackendError(409, "simulation_not_completed", f"Simulation '{simulation_id}' has not completed yet.")
        return self._metadata(row)

    @staticmethod
    def _metadata(row: dict[str, Any]) -> SimulationMetadataResponse:
        return SimulationMetadataResponse.model_validate({**row["metadata_json"], "executed_on": _executed_on(row)})

    def _load_completed_arrays(self, row: dict[str, Any]) -> tuple[np.ndarray, np.ndarray | None, np.ndarray, np.ndarray]:
        sim_id = str(row["simulation_id"])
        if row.get("deletion_requested_at") is not None:
            raise BackendError(409, "deletion_in_progress", f"Simulation '{sim_id}' is being deleted.")
        if row["status"] != "completed" or not row.get("metadata_json") or not row.get("result_object_key"):
            raise BackendError(409, "simulation_not_completed", f"Simulation '{sim_id}' has not completed.")
        if bool(row.get("results_expired")):
            raise BackendError(410, "results_expired", f"Results for '{sim_id}' expired.")
        raw = self.artifact_store.read_object_bounded(str(row["result_object_key"]), max_bytes=MAX_ARTIFACT_BYTES)
        meta = row["metadata_json"]
        res_meta = meta["resolution"]
        nt, nx, ny = int(res_meta["nt"]), int(res_meta["nx"]), res_meta.get("ny")
        exp_shape = (nt, nx, int(ny)) if ny is not None else (nt, nx)
        arrays = validate_and_load_npz_bytes(
            raw,
            expected_bytes=row.get("result_bytes"),
            expected_sha256=row.get("result_sha256"),
            expected_shape=exp_shape,
            require_y=(ny is not None),
        )
        return arrays["x"], arrays["y"], arrays["t"], arrays["T_field"]  # type: ignore[return-value]

    def _prepare_results_payload(
        self,
        row: dict[str, Any],
        *,
        t_stride: int,
        spatial_stride: int,
        auto_downsample: bool,
        max_points: int,
        include_list_data: bool,
    ) -> tuple[SimulationResultsResponse, np.ndarray]:
        x, y, t, T_field = self._load_completed_arrays(row)
        meta = self._metadata(row)
        snap = row.get("snapshot_json") or {}
        if auto_downsample and t_stride == 1 and spatial_stride == 1 and T_field.size > max_points:
            t_stride, spatial_stride = compute_auto_strides(
                int(x.shape[0]),
                int(y.shape[0]) if y is not None else None,
                int(t.shape[0]),
                max_points,
            )
        t_sl = t[::t_stride]
        x_sl = x[::spatial_stride]
        if y is None:
            T_sl = T_field[::t_stride, ::spatial_stride]
            y_list = None
        else:
            y_sl = y[::spatial_stride]
            T_sl = T_field[::t_stride, ::spatial_stride, ::spatial_stride]
            y_list = [float(v) for v in y_sl]
        if T_sl.size > max_points:
            raise BackendError(422, "response_size_exceeded", f"Downsampled field size {T_sl.size} exceeds {max_points}.")

        is_dimless = meta.material["units"]["k"] == "dimensionless"
        temp_u = "dimensionless" if is_dimless else "K"
        resp = SimulationResultsResponse(
            simulation_id=str(row["simulation_id"]),
            status="completed",
            metadata=meta,
            coordinates=CoordinatesPayload(
                x=[float(v) for v in x_sl],
                y=y_list,
                t=[float(v) for v in t_sl],
                units={
                    "space": meta.geometry["units"],
                    "time": meta.time_interval["units"],
                    "temperature": temp_u,
                },
            ),
            temperature_field=TemperatureFieldPayload(
                data=T_sl.tolist() if include_list_data else [],
                shape=list(T_sl.shape),
                original_shape=list(T_field.shape),
                t_stride=t_stride,
                spatial_stride=spatial_stride,
                downsampled=(t_stride > 1 or spatial_stride > 1),
                temperature_min=float(np.min(T_sl)),
                temperature_max=float(np.max(T_sl)),
            ),
            energy_metrics=EnergyMetricsPayload.model_validate(snap["energy_payload"]),
            execution_timing=ExecutionTimingPayload.model_validate(snap["timing_payload"]),
            prediction_provenance=PredictionProvenancePayload.model_validate(snap["provenance_payload"]),
        )
        return resp, T_sl

    def get_results(
        self,
        simulation_id: str,
        user: AuthenticatedUser,
        t_stride: int = 1,
        spatial_stride: int = 1,
        auto_downsample: bool = False,
    ) -> SimulationResultsResponse:
        require_role(user, ("viewer", "runner", "admin"))
        self._check_rate_limit(user.sub, "results")
        row = self._require_owner_job(simulation_id, user)
        resp, _T_sl = self._prepare_results_payload(
            row,
            t_stride=t_stride,
            spatial_stride=spatial_stride,
            auto_downsample=auto_downsample,
            max_points=self.settings.max_response_points,
            include_list_data=True,
        )
        return resp

    def get_results_binary(
        self,
        simulation_id: str,
        user: AuthenticatedUser,
        t_stride: int = 1,
        spatial_stride: int = 1,
        auto_downsample: bool = False,
        dtype: DTypeName = "float64",
    ) -> bytes:
        require_role(user, ("viewer", "runner", "admin"))
        self._check_rate_limit(user.sub, "results")
        row = self._require_owner_job(simulation_id, user)
        max_binary = max(self.settings.max_response_points, self.settings.max_canonical_2d_grid_points)
        resp, T_sl = self._prepare_results_payload(
            row,
            t_stride=t_stride,
            spatial_stride=spatial_stride,
            auto_downsample=auto_downsample,
            max_points=max_binary,
            include_list_data=False,
        )
        return encode_binary_envelope(
            kind=1,
            dtype=dtype,
            metadata_dict=resp.model_dump(mode="json"),
            arrays=[("temperature_field", T_sl)],
        )

    def _prepare_comparison_payload(
        self,
        simulation_id: str,
        user: AuthenticatedUser,
        req: CompareRequest,
        *,
        max_points: int,
        include_list_data: bool,
    ) -> tuple[CompareResponse, np.ndarray | None, np.ndarray | None]:
        row = self._require_owner_job(simulation_id, user)
        x, y, t, T_field = self._load_completed_arrays(row)
        meta = SimulationMetadataResponse.model_validate(row["metadata_json"])
        run_req = SimulationRunRequest.model_validate(row["request_json"])
        prob, _ = self.problem_resolver.build_problem_spec(run_req)
        sc = prob.compute_scaling()
        snap = row.get("snapshot_json") or {}
        snap_du = float(snap.get("delta_u_final_J") or 0.0)
        snap_escale = float(snap.get("e_scale_J") or 1.0)
        snap_max_imb = float((snap.get("energy_payload") or {}).get("max_imbalance") or 0.0)
        snap_canon = bool(row.get("is_canonical", False))
        snap_exec_mode = str(snap.get("exec_mode_resolved") or run_req.execution_mode)

        T_ref, ref_method, solve_nt = _solve_reference_cpu(prob, x, y, t, req.reference_solver)
        abs_err = np.abs(T_field - T_ref)
        metrics = compute_error_metrics(T_field, T_ref, t_base=sc.T_base)
        ref_full_eb = audit_energy_conservation(prob, x, t, T_ref, y=y)
        start_idx, _ = energy_window_start(prob, t)
        ref_eb = audit_energy_conservation(prob, x, t[start_idx:], T_ref[start_idx:], y=y) if start_idx > 0 else ref_full_eb
        du_ref_final = float(ref_full_eb.delta_U[-1])
        du_rel_diff = abs(snap_du - du_ref_final) / abs(du_ref_final) if abs(du_ref_final) > 1e-9 * snap_escale else None
        pinn_full_eb = audit_energy_conservation(prob, x, t, T_field, y=y)
        du_mask = np.abs(ref_full_eb.delta_U) > 0.01 * ref_full_eb.E_scale
        du_max_rel_diff: float | None = (
            float(
                np.max(
                    np.abs(pinn_full_eb.delta_U[du_mask] - ref_full_eb.delta_U[du_mask])
                    / np.abs(ref_full_eb.delta_U[du_mask])
                )
            )
            if du_mask.any()
            else None
        )

        cm = prob.case_manifest()
        temp_u = "dimensionless" if cm["material"]["units"]["k"] == "dimensionless" else "K"
        ref_quality_kind = _classify_reference_quality_cpu(
            prob, x, y, t, ref_method, is_canonical=snap_canon
        )
        ckpt_sha_meta = (meta.checkpoint_identity or {}).get("checkpoint_sha256")
        canon_ref_metrics: dict[str, Any] | None = None
        ev_err: str | None = None
        if snap_canon and snap_exec_mode == "pinn_pretrained":
            canon_ref_metrics, ev_err = self.catalog.read_canonical_evidence(
                prob.case_id,
                expected_ckpt_sha=ckpt_sha_meta,
            )

        canon_baseline: CanonicalValidationBaseline | None = None
        if canon_ref_metrics is not None:
            canon_baseline = CanonicalValidationBaseline(
                label=f"Historical Canonical Artifact ({prob.case_id}/metrics.json)",
                source=str(canon_ref_metrics.get("reference_source", "metrics.json")),
                checkpoint_sha256=ckpt_sha_meta,
                validated_grid=(
                    f"{x.shape[0]}x{f'{y.shape[0]}x' if y is not None else ''}{solve_nt}"
                    + (" (CN nt=201)" if prob.case_id == "Case-2B" else "")
                ),
                relative_l2_delta_t=canon_ref_metrics.get("relative_l2_delta_t"),
                l_inf=canon_ref_metrics.get("l_inf"),
                converged_eps_e_nt401=(canon_ref_metrics.get("energy_convergence") or {}).get("gated_value")
                if isinstance(canon_ref_metrics.get("energy_convergence"), dict)
                else None,
                heldout_pde_residual=(canon_ref_metrics.get("heldout_residuals") or {}).get("pde")
                if isinstance(canon_ref_metrics.get("heldout_residuals"), dict)
                else None,
                delta_u_vs_ref_max_rel=canon_ref_metrics.get("delta_u_vs_ref_max_rel"),
            )

        primary_ref_kind = meta.reference_quality_kind if snap_exec_mode == "reference" else ref_quality_kind
        updated_assess, _ = build_validation_assessment(
            case_id=prob.case_id,
            is_canonical=snap_canon,
            exec_mode=snap_exec_mode,
            execution_status="completed",
            nx=int(x.shape[0]),
            ny=int(y.shape[0]) if y is not None else None,
            nt=int(t.shape[0]),
            temp_unit=temp_u,
            canonical_metrics=canon_ref_metrics,
            live_ic_l_inf=snap.get("live_ic_l_inf"),
            live_eps_e=snap_max_imb,
            live_pde_residual=snap.get("live_pde_residual"),
            live_bc_residual=snap.get("live_bc_residual"),
            live_compare_rel_l2=float(metrics.relative_l2_delta_t),
            live_compare_is_coarse=(ref_quality_kind == "coarse_on_grid_cn"),
            live_du_rel_diff=du_max_rel_diff,
            evidence_error=ev_err,
            reference_quality_kind=primary_ref_kind,
            comparison_reference_quality_kind=ref_quality_kind,
        )

        ref_cfg = {
            "nx": int(x.shape[0]),
            "ny": int(y.shape[0]) if y is not None else None,
            "nt": int(t.shape[0]),
            "dx": float(x[1] - x[0]),
            "dy": float(y[1] - y[0]) if y is not None else None,
            "dt": float(t[1] - t[0]),
            "ref_solve_nx": int(x.shape[0]),
            "ref_solve_ny": int(y.shape[0]) if y is not None else None,
            "ref_solve_nt": int(solve_nt),
            "ref_solve_dt": float(prob.t_max / (solve_nt - 1)),
            "rannacher_startup": bool(prob.is_step_discontinuous and "Crank-Nicolson" in ref_method),
            "interpolated_to_request_grid": False,
            "interpolation_method": "exact_on_grid",
            "reference_kind": ref_quality_kind,
        }

        ref_out: list[Any] | None = None
        err_out: list[Any] | None = None
        ref_arr: np.ndarray | None = None
        err_arr: np.ndarray | None = None
        fields_ds = False
        fields_shape: list[int] | None = None
        if req.include_fields:
            ts, ss = req.t_stride, req.spatial_stride
            if req.auto_downsample and ts == 1 and ss == 1 and T_ref.size > max_points:
                ts, ss = compute_auto_strides(
                    int(x.shape[0]), int(y.shape[0]) if y is not None else None, int(t.shape[0]), max_points
                )
            T_ref_sl = T_ref[::ts, ::ss] if y is None else T_ref[::ts, ::ss, ::ss]
            err_sl = abs_err[::ts, ::ss] if y is None else abs_err[::ts, ::ss, ::ss]
            if T_ref_sl.size > max_points:
                raise BackendError(422, "response_size_exceeded", f"Comparison field size {T_ref_sl.size} exceeds {max_points}.")
            if include_list_data:
                ref_out = T_ref_sl.tolist()
                err_out = err_sl.tolist()
            else:
                ref_arr = T_ref_sl
                err_arr = err_sl
            fields_ds = ts > 1 or ss > 1
            fields_shape = list(T_ref_sl.shape)

        prov_payload = PredictionProvenancePayload.model_validate(snap["provenance_payload"])
        provenance_block = {
            "case_id": meta.case_id,
            "is_canonical": meta.is_canonical,
            "is_canonical_resolution": meta.is_canonical_resolution,
            "execution_mode": meta.execution_mode,
            "model_type": meta.model_type,
            "checkpoint_identity": meta.checkpoint_identity,
            "reference_solver": ref_method,
            "reference_quality_kind": ref_quality_kind,
            "reference_config": ref_cfg,
            "resolution": meta.resolution,
            "material": meta.material,
            "geometry": meta.geometry,
            "initial_conditions": meta.initial_conditions,
            "boundary_conditions": meta.boundary_conditions,
            "metric_definitions": meta.metric_definitions,
            "numerical_tolerances": meta.numerical_tolerances,
            "allow_tf32": meta.allow_tf32,
        }
        resp = CompareResponse(
            simulation_id=simulation_id,
            primary_source=prov_payload.source_label,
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
                delta_u_final_primary_J=snap_du,
                delta_u_final_reference_J=du_ref_final,
                delta_u_rel_diff_at_final=du_rel_diff,
            ),
            rmse_vs_time=[float(v) for v in metrics.rmse_vs_time],
            l_inf_vs_time=[float(v) for v in metrics.l_inf_vs_time],
            reference_temperature_field=ref_out,
            abs_error_field=err_out,
            fields_downsampled=fields_ds,
            fields_shape=fields_shape,
            coarse_reference_comparison=None,
            canonical_validation_baseline=canon_baseline,
            provenance=provenance_block,
            validation_assessment=updated_assess,
            job_validation_status=row["validation_status"],  # type: ignore[arg-type]
            job_validation_label=row["validation_label"],
            job_scientifically_validated=bool(row.get("scientifically_validated", False)),
            job_validation_assessment=meta.validation_assessment,
            limitations=build_compare_limitations(
                is_canonical=snap_canon,
                post_step_window=start_idx > 0,
                ref_cfg=ref_cfg,
                ref_quality_kind=ref_quality_kind,
                nx=int(x.shape[0]),
                ny=int(y.shape[0]) if y is not None else None,
                nt=int(t.shape[0]),
                dt=float(t[1] - t[0]),
                primary_is_prediction=bool(prov_payload.is_prediction),
                du_rel_diff=du_rel_diff,
            ),
        )
        return resp, ref_arr, err_arr

    def compare_with_reference(
        self,
        simulation_id: str,
        user: AuthenticatedUser,
        req: CompareRequest,
    ) -> CompareResponse:
        require_role(user, ("viewer", "runner", "admin"))
        self._check_rate_limit(user.sub, "compare")
        resp, _ref, _err = self._prepare_comparison_payload(
            simulation_id,
            user,
            req,
            max_points=self.settings.max_response_points,
            include_list_data=True,
        )
        return resp

    def compare_with_reference_binary(
        self,
        simulation_id: str,
        user: AuthenticatedUser,
        req: CompareRequest,
        dtype: DTypeName = "float64",
    ) -> bytes:
        require_role(user, ("viewer", "runner", "admin"))
        self._check_rate_limit(user.sub, "compare")
        max_bin = max(self.settings.max_response_points, self.settings.max_canonical_2d_grid_points)
        resp, ref_arr, err_arr = self._prepare_comparison_payload(
            simulation_id,
            user,
            req,
            max_points=max_bin,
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

    # --- Internal Worker Plane (/api/internal/workers/*) ---

    def worker_heartbeat(self, worker: AuthenticatedWorker, payload: WorkerHeartbeatRequest) -> WorkerHeartbeatResponse:
        if payload.worker_id != worker.worker_id:
            raise BackendError(403, "worker_id_mismatch", "Body worker_id does not match X-Worker-Id.")
        ckpts_valid = bool(
            self._canonical_hashes
            and all(payload.checkpoint_hashes.get(k) == v for k, v in self._canonical_hashes.items())
        )
        res = self.repo.record_heartbeat(
            worker_id=worker.worker_id,
            cuda_available=payload.cuda_available,
            gpu_name=payload.gpu_name,
            vram_total_mb=payload.vram_total_mb,
            checkpoint_hashes=payload.checkpoint_hashes,
            checkpoints_valid=ckpts_valid,
            active_job_id=payload.active_job_id,
            active_attempt=payload.active_attempt,
            stage=payload.stage,
            lease_s=self.settings.worker_lease_s,
        )
        return WorkerHeartbeatResponse(
            cancel_requested=bool(res["cancel_requested"]),
            checkpoints_valid=bool(res["checkpoints_valid"]),
        )

    def worker_claim_job(self, worker: AuthenticatedWorker) -> WorkerClaimResponse:
        job = self.repo.claim_next_job(worker.worker_id, lease_s=self.settings.worker_lease_s)
        return WorkerClaimResponse(job=job)

    def remove_earlier_upload(self, job_row: dict[str, Any], attempt: int) -> None:
        """Delete a lost attempt's file before this attempt uploads: the job row can name one file only.

        If storage refuses, the row keeps naming the old file, so mark_uploading rejects the upload and the reaper tries again.
        """
        simulation_id, earlier = str(job_row["simulation_id"]), job_row.get("result_object_key")
        if (
            not earlier
            or int(job_row["attempt"]) != int(attempt)  # a late request of a lost attempt must not delete the current file
            or earlier == build_attempt_object_key(str(job_row["owner_sub"]), simulation_id, attempt)
        ):
            return
        try:
            self.artifact_store.delete_object(str(earlier))
        except Exception as exc:
            log.warning("orphan_artifact_cleanup_failed object_key=%s err=%s", earlier, type(exc).__name__)
            return
        self.repo.clear_leftover_object_key(simulation_id, str(earlier))

    def worker_upload_url(
        self,
        worker: AuthenticatedWorker,
        simulation_id: str,
        payload: WorkerUploadUrlRequest,
    ) -> WorkerUploadUrlResponse:
        job_row = self.repo.get_job_for_worker(simulation_id, worker.worker_id)
        if job_row is None:
            raise BackendError(409, "lease_lost", "Worker does not hold active lease for simulation.")
        obj_key = build_attempt_object_key(str(job_row["owner_sub"]), simulation_id, payload.attempt)
        self.remove_earlier_upload(job_row, payload.attempt)
        self.repo.mark_uploading(
            simulation_id=simulation_id,
            worker_id=worker.worker_id,
            attempt=payload.attempt,
            object_key=obj_key,
            lease_s=self.settings.worker_lease_s,
            reserved_bytes=payload.result_bytes,
            max_storage_bytes=self.settings.max_storage_bytes,
            max_user_storage_bytes=self.settings.max_user_storage_bytes,
        )
        try:
            put = self.artifact_store.create_presigned_put(
                obj_key,
                content_length=payload.result_bytes,
                sha256_hex=payload.result_sha256,
                expires_in_s=int(min(120.0, self.settings.worker_lease_s)),  # a lost lease must not leave a live upload URL
            )
        except Exception:
            self.repo.release_upload_reservation(
                simulation_id=simulation_id,
                worker_id=worker.worker_id,
                attempt=payload.attempt,
            )
            raise
        return WorkerUploadUrlResponse(
            put_url=put.url,
            headers=put.headers,
            object_key=put.object_key,
            expires_in_s=put.expires_in_s,
        )

    def worker_complete_job(
        self,
        worker: AuthenticatedWorker,
        simulation_id: str,
        payload: WorkerCompleteRequest,
    ) -> SimulationStatusResponse:
        job_row = self.repo.get_job_for_worker(simulation_id, worker.worker_id)
        if job_row is None:
            raise BackendError(409, "lease_lost", "Worker does not hold active lease for simulation.")
        obj_key = build_attempt_object_key(str(job_row["owner_sub"]), simulation_id, payload.attempt)
        if (
            job_row["status"] == "completed"
            and int(job_row["attempt"]) == int(payload.attempt)
            and job_row.get("result_object_key") == obj_key
            and job_row.get("result_sha256") == payload.result_sha256
            and int(job_row.get("result_bytes") or -1) == int(payload.result_bytes)
        ):
            return self._row_to_status(job_row)

        normalized_meta, normalized_snap, val_status, val_label, sci_valid = _validate_and_normalize_completion(
            simulation_id=simulation_id,
            job_row=job_row,
            payload=payload,
            expected_checkpoint_hashes=self._canonical_hashes,
        )
        try:
            head_len = self.artifact_store.head_object_length(obj_key)
            if head_len > MAX_ARTIFACT_BYTES or head_len != int(payload.result_bytes):
                raise BackendError(
                    409,
                    "artifact_size_mismatch",
                    f"Stored object size {head_len} disagrees with {payload.result_bytes}.",
                )
            raw = self.artifact_store.read_object_bounded(obj_key, max_bytes=MAX_ARTIFACT_BYTES)
            meta_res = normalized_meta["resolution"]
            nt = int(meta_res["nt"])
            nx = int(meta_res["nx"])
            ny = meta_res.get("ny")
            exp_shape = (nt, nx, int(ny)) if ny is not None else (nt, nx)
            validate_and_load_npz_bytes(
                raw,
                expected_bytes=payload.result_bytes,
                expected_sha256=payload.result_sha256,
                expected_shape=exp_shape,
                require_y=(ny is not None),
            )
            row = self.repo.complete_job(
                simulation_id=simulation_id,
                worker_id=worker.worker_id,
                attempt=payload.attempt,
                object_key=obj_key,
                result_sha256=payload.result_sha256,
                result_bytes=payload.result_bytes,
                execution_time_s=payload.execution_time_s,
                validation_status=val_status,
                validation_label=val_label,
                scientifically_validated=sci_valid,
                metadata_json=normalized_meta,
                snapshot_json=normalized_snap,
                max_storage_bytes=self.settings.max_storage_bytes,
                max_user_storage_bytes=self.settings.max_user_storage_bytes,
            )
            return self._row_to_status(row)
        except BackendError as exc:
            # Clean up uncommitted/invalid/cancelled attempt artifact so poisoned blobs never linger in R2
            if exc.code in {
                "artifact_size_mismatch",
                "artifact_checksum_mismatch",
                "artifact_size_invalid",
                "artifact_schema_invalid",
                "artifact_compression_forbidden",
                "artifact_zip_bomb_rejected",
                "artifact_corrupt",
                "artifact_load_failed",
                "artifact_shape_invalid",
                "artifact_non_finite",
                "simulation_cancelled",
                "simulation_deleted",
                "storage_quota_exceeded",
            }:
                try:
                    self.artifact_store.delete_object(obj_key)
                    if exc.code == "simulation_cancelled":
                        self.repo.clear_leftover_object_key(simulation_id, obj_key)
                    elif exc.code == "storage_quota_exceeded":
                        self.repo.release_upload_reservation(
                            simulation_id=simulation_id,
                            worker_id=worker.worker_id,
                            attempt=payload.attempt,
                        )
                except Exception:
                    log.warning("orphan_artifact_cleanup_failed object_key=%s", obj_key)
            raise

    def worker_fail_job(
        self,
        worker: AuthenticatedWorker,
        simulation_id: str,
        payload: WorkerFailRequest,
    ) -> SimulationStatusResponse:
        # Transition status inside the DB lock FIRST so a losing /fail can NEVER delete a committed artifact.
        row = self.repo.fail_job(
            simulation_id=simulation_id,
            worker_id=worker.worker_id,
            attempt=payload.attempt,
            error_code=payload.error_code,
            error_message=payload.error_message,
            execution_time_s=payload.execution_time_s,
            cancelled=payload.cancelled,
            clear_object_key=False,
        )
        obj_key = row.get("result_object_key")
        if obj_key:
            try:
                self.artifact_store.delete_object(str(obj_key))
                self.repo.clear_leftover_object_key(simulation_id, str(obj_key))
                row = {**row, "result_object_key": None, "reserved_upload_bytes": 0}
            except Exception:
                # Keep result_object_key & reserved bytes counted in storage quota until deletion succeeds.
                log.warning("orphan_artifact_cleanup_failed object_key=%s", obj_key)
        return self._row_to_status(row)
