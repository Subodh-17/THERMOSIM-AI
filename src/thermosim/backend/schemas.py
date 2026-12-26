"""Strict Pydantic v2 request/response contracts with physical units and scientific provenance."""

from __future__ import annotations

import math
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _check_finite(val: float, name: str) -> float:
    if not math.isfinite(val):
        raise ValueError(f"{name} must be finite, got {val}.")
    return val


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Any | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    app_name: str
    app_version: str
    active_jobs: int
    queued_jobs: int
    cuda_available: bool
    compares_in_flight: int = 0
    store: Literal["ok", "disabled", "error"] = "disabled"
    recovered_interrupted_jobs: int = 0
    deployment_mode: str = "local"
    worker_status: str = "local"
    active_workers: int = 0
    worker_cuda_available: bool | None = None
    # Largest reference run the API solves itself, in grid points; 0 when it does not.
    server_solver_max_points: int = 0


class HybridReadinessResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    deployment_mode: str
    database: Literal["ok", "error"]
    artifact_store: Literal["ok", "error"]
    worker_status: str
    active_workers: int


class WorkerRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    worker_id: str = Field(..., min_length=3, max_length=128)
    display_name: str = Field(..., min_length=1, max_length=128)
    public_key_pem: str = Field(..., min_length=32, max_length=4096)

    @field_validator("public_key_pem")
    @classmethod
    def _require_ed25519(cls, v: str) -> str:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        from cryptography.hazmat.primitives.serialization import load_pem_public_key

        try:
            key = load_pem_public_key(v.encode("utf-8"))
        except Exception as exc:
            raise ValueError("public_key_pem is not a valid PEM public key.") from exc
        if not isinstance(key, Ed25519PublicKey):
            raise ValueError("public_key_pem must be an Ed25519 public key.")
        return v


class WorkerHeartbeatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    worker_id: str = Field(..., min_length=3, max_length=128)
    cuda_available: bool
    gpu_name: str | None = None
    vram_total_mb: int | None = Field(default=None, ge=0)
    checkpoint_hashes: dict[str, str] = Field(default_factory=dict)
    active_job_id: str | None = None
    active_attempt: int | None = Field(default=None, ge=1)
    stage: str = Field(default="idle", min_length=1, max_length=64)


class WorkerHeartbeatResponse(BaseModel):
    cancel_requested: bool
    checkpoints_valid: bool


class WorkerClaimResponse(BaseModel):
    job: dict[str, Any] | None = None


class WorkerUploadUrlRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attempt: int = Field(..., ge=1)
    result_bytes: int = Field(..., ge=1, le=33_554_432)
    result_sha256: str = Field(..., min_length=64, max_length=64, pattern=r"^[0-9a-fA-F]{64}$")


class WorkerUploadUrlResponse(BaseModel):
    put_url: str
    headers: dict[str, str]
    object_key: str
    expires_in_s: int


class WorkerCompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attempt: int = Field(..., ge=1)
    result_sha256: str = Field(..., min_length=64, max_length=64, pattern=r"^[0-9a-fA-F]{64}$")
    result_bytes: int = Field(..., ge=1, le=33_554_432)
    execution_time_s: float = Field(..., ge=0.0)
    validation_status: str = Field(..., min_length=1, max_length=64)
    validation_label: str = Field(..., min_length=1, max_length=256)
    scientifically_validated: bool
    metadata_json: dict[str, Any]
    snapshot_json: dict[str, Any]


class WorkerFailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attempt: int = Field(..., ge=1)
    error_code: str = Field(..., min_length=1, max_length=64)
    error_message: str = Field(..., min_length=1, max_length=512)
    execution_time_s: float | None = Field(default=None, ge=0.0)
    cancelled: bool = False


class ResourceLimitsInfo(BaseModel):
    max_total_grid_points: int
    max_canonical_2d_grid_points: int = 1_030_301
    max_spatial_dim: int
    max_time_steps: int
    max_response_points: int
    max_workers: int
    max_queued_jobs: int
    max_train_adam_steps: int
    max_train_collocation_points: int
    max_estimated_ram_mb: float = 512.0
    max_estimated_vram_mb: float = 1024.0
    max_storage_bytes: int = 891_289_600
    job_timeout_s: float


class SystemInfoResponse(BaseModel):
    app_name: str
    app_version: str
    python_version: str
    torch_version: str | None = None
    cuda_available: bool
    cuda_device_name: str | None
    cpu_physical_cores: int
    cpu_logical_cores: int
    supported_devices: list[str]
    supported_model_types: list[str]
    supported_execution_modes: list[str]
    allow_tf32: bool
    resource_limits: ResourceLimitsInfo
    deployment_mode: str = "local"
    worker_status: str = "local"


class MaterialInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="Custom Solid", min_length=1, max_length=100)
    k: float = Field(..., gt=0.0, description="Thermal conductivity [W/(m*K)]")
    rho: float = Field(..., gt=0.0, description="Density [kg/m^3]")
    cp: float = Field(..., gt=0.0, description="Specific heat capacity [J/(kg*K)]")

    @field_validator("k", "rho", "cp")
    @classmethod
    def _finite_positive(cls, v: float, info: Any) -> float:
        return _check_finite(v, info.field_name)


class GeometryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    Lx: float = Field(..., gt=0.0, description="Domain length along x [m]")
    Ly: float | None = Field(default=None, gt=0.0, description="Domain length along y [m] (2D only)")

    @field_validator("Lx", "Ly")
    @classmethod
    def _finite_dim(cls, v: float | None, info: Any) -> float | None:
        if v is not None:
            _check_finite(v, info.field_name)
        return v


class BoundaryConditionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["dirichlet", "neumann", "robin"]
    value: float | None = Field(
        default=None,
        description="Dirichlet temperature [K] or inward Neumann heat flux [W/m^2].",
    )
    h: float = Field(default=0.0, ge=0.0, description="Robin convective coefficient [W/(m^2*K)].")
    t_inf: float | None = Field(default=None, description="Robin ambient temperature [K].")

    @model_validator(mode="after")
    def _validate_bc(self) -> "BoundaryConditionInput":
        for fname in ("value", "t_inf"):
            v = getattr(self, fname)
            if v is not None:
                _check_finite(v, fname)
        _check_finite(self.h, "h")
        if self.kind == "dirichlet" and self.value is None:
            raise ValueError("Dirichlet boundary condition requires 'value'.")
        if self.kind == "neumann" and self.value is None:
            raise ValueError("Neumann boundary condition requires inward flux 'value'.")
        if self.kind == "robin" and self.t_inf is None:
            raise ValueError("Robin boundary condition requires 't_inf'.")
        return self


class InitialConditionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["uniform", "gaussian_hotspot", "sine"] = "uniform"
    t0_k: float = Field(default=300.0, description="Baseline temperature [K] (or dimensionless)")
    amplitude_k: float = Field(default=100.0, description="Perturbation amplitude [K]")
    center_x_m: float | None = Field(default=None, description="Gaussian hotspot x center [m]")
    center_y_m: float | None = Field(default=None, description="Gaussian hotspot y center [m] (2D)")
    sigma_m: float = Field(default=0.05, gt=0.0, description="Gaussian hotspot width [m]")

    @model_validator(mode="after")
    def _validate_ic(self) -> "InitialConditionInput":
        _check_finite(self.t0_k, "t0_k")
        _check_finite(self.amplitude_k, "amplitude_k")
        _check_finite(self.sigma_m, "sigma_m")
        if self.center_x_m is not None:
            _check_finite(self.center_x_m, "center_x_m")
        if self.center_y_m is not None:
            _check_finite(self.center_y_m, "center_y_m")
        return self


class TrainingOptionsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_type: Literal["mlp", "step_lifted"] = "mlp"
    hidden_layers: tuple[int, ...] = Field(default=(32, 32), min_length=1, max_length=6)
    activation: Literal["tanh", "silu"] = "tanh"
    adam_steps: int = Field(default=200, ge=10, le=2000)
    n_interior: int = Field(default=1024, ge=64, le=4096)
    n_ic: int = Field(default=128, ge=16, le=1024)
    n_bc_per_face: int = Field(default=128, ge=16, le=1024)
    seed: int = Field(default=42, ge=0, le=100_000)

    @field_validator("hidden_layers")
    @classmethod
    def _validate_widths(cls, v: tuple[int, ...]) -> tuple[int, ...]:
        for w in v:
            if w < 4 or w > 256:
                raise ValueError(f"Hidden layer width must be in [4, 256], got {w}.")
        return v


class SimulationRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str | None = Field(default="Case-2B", description="Canonical preset ID or null for fully custom.")
    execution_mode: Literal["pinn", "pinn_pretrained", "pinn_train", "reference"] = "pinn_pretrained"
    device: Literal["auto", "cpu", "cuda"] = "auto"
    parallel_backend: Literal["auto", "seq_cpu", "thread_cpu", "cuda_gpu"] = "auto"
    reference_solver: Literal["auto", "analytical", "crank_nicolson"] = "auto"

    nx: int | None = Field(default=None, ge=3, le=401, description="Odd spatial x grid count (>= 3)")
    ny: int | None = Field(default=None, ge=3, le=401, description="Odd spatial y grid count (>= 3, 2D)")
    nt: int = Field(default=51, ge=3, le=401, description="Odd temporal step count (>= 3)")

    # Optional physical overrides (never mutate canonical case definitions)
    dimension: Literal[1, 2] | None = None
    geometry: GeometryInput | None = None
    t_max: float | None = Field(default=None, gt=0.0, description="Simulation duration [s]")
    material: MaterialInput | None = None
    initial_temperature: InitialConditionInput | None = None
    boundary_conditions: dict[str, BoundaryConditionInput] | None = None
    training_options: TrainingOptionsInput | None = None

    wait_for_completion: bool = Field(
        default=False,
        description="Wait synchronously (up to job timeout) before returning; false runs asynchronously.",
    )

    @model_validator(mode="after")
    def _validate_request(self) -> "SimulationRunRequest":
        if self.t_max is not None:
            _check_finite(self.t_max, "t_max")
        if self.nt % 2 == 0:
            raise ValueError(f"nt must be an odd integer >= 3 for Simpson conservation quadrature, got {self.nt}.")
        if self.nx is not None and self.nx % 2 == 0:
            raise ValueError(f"nx must be an odd integer >= 3, got {self.nx}.")
        if self.ny is not None and self.ny % 2 == 0:
            raise ValueError(f"ny must be an odd integer >= 3, got {self.ny}.")
        if self.case_id is None and any(
            x is None
            for x in (
                self.dimension,
                self.geometry,
                self.t_max,
                self.material,
                self.initial_temperature,
                self.boundary_conditions,
            )
        ):
            raise ValueError(
                "Fully custom simulations (case_id=null) require dimension, geometry, t_max, material, "
                "initial_temperature, and boundary_conditions."
            )
        return self


class ValidationAxisStatus(BaseModel):
    status: Literal[
        "pass",
        "pass_with_limitations",
        "fail",
        "warning",
        "unvalidated",
        "insufficient_evidence",
        "not_run",
        "not_applicable",
    ]
    label: str
    summary: str
    evidence_scope: Literal["current_run", "historical_canonical", "hybrid", "none"]
    measured_value: float | None = None
    threshold: float | None = None
    units: str | None = None


class ValidationAssessment(BaseModel):
    overall_status: Literal["pass", "pass_with_limitations", "fail", "insufficient_evidence", "pending", "reference_only", "unvalidated"]
    overall_label: str
    is_canonical_resolution: bool
    historical_vs_live_note: str
    disclosed_limitations: list[str]
    model_validation: ValidationAxisStatus
    initial_condition_compliance: ValidationAxisStatus
    boundary_condition_compliance: ValidationAxisStatus
    pde_residual_compliance: ValidationAxisStatus
    energy_conservation_compliance: ValidationAxisStatus
    reference_comparison_quality: ValidationAxisStatus
    configuration_validity: ValidationAxisStatus
    execution_status: ValidationAxisStatus


class CaseSummaryResponse(BaseModel):
    case_id: str
    description: str
    dimension: Literal[1, 2]
    units: str
    material_name: str
    Lx: float
    Ly: float | None
    t_max: float
    checkpoint_available: bool
    model_type: str | None
    supported_execution_modes: list[str]
    scientifically_validated: bool
    validated_resolution: dict[str, int | None] | None = None
    validation_summary_status: str | None = None


class CaseDetailResponse(BaseModel):
    case_id: str
    manifest: dict[str, Any]
    checkpoint_available: bool
    model_type: str | None
    checkpoint_sha256: str | None
    pinn_config: dict[str, Any] | None
    canonical_metrics: dict[str, Any] | None
    supported_execution_modes: list[str]
    scientifically_validated: bool
    validated_resolution: dict[str, int | None] | None = None
    validation_assessment: ValidationAssessment | None = None


class SimulationMetadataResponse(BaseModel):
    simulation_id: str
    case_id: str
    is_canonical: bool
    scientifically_validated: bool
    validation_disclaimer: str
    is_canonical_resolution: bool = False
    validated_resolution: dict[str, int | None] | None = None
    estimated_memory_mb: dict[str, float] | None = None
    governing_equation: str
    material: dict[str, Any]
    geometry: dict[str, Any]
    initial_conditions: dict[str, Any]
    boundary_conditions: dict[str, Any]
    time_interval: dict[str, Any]
    resolution: dict[str, Any]
    execution_mode: str
    model_type: str | None
    checkpoint_identity: dict[str, Any] | None
    compute_device: str
    allow_tf32: bool
    reference_solver: str | None
    reference_quality_kind: str | None = None
    metric_definitions: dict[str, str] = Field(default_factory=dict)
    numerical_tolerances: dict[str, Any] = Field(default_factory=dict)
    validation_assessment: ValidationAssessment | None = None
    # Hybrid mode: where the run was solved, set by the API from its own job record.
    executed_on: Literal["server", "workstation"] | None = None


class SimulationStatusResponse(BaseModel):
    simulation_id: str
    status: Literal["queued", "running", "completed", "failed", "cancelled"]
    stage: str
    created_at_utc: str
    started_at_utc: str | None
    completed_at_utc: str | None
    execution_time_s: float | None
    error: ErrorDetail | None = None
    is_canonical: bool
    scientifically_validated: bool = False
    validation_status: Literal["pending", "pass", "pass_with_limitations", "fail", "insufficient_evidence", "reference_only", "unvalidated"] = "pending"
    validation_label: str = "Pending Execution Completion"
    executed_on: Literal["server", "workstation"] | None = None


class SimulationDeleteResponse(BaseModel):
    simulation_id: str
    deleted: bool
    already_deleted: bool = False
    artifact_deleted: bool = False
    freed_bytes: int = 0
    status: Literal["deleted"] = "deleted"


class SimulationHistoryItem(BaseModel):
    simulation_id: str
    case_id: str
    execution_mode: str
    parallel_backend: str = "auto"
    status: Literal["queued", "running", "completed", "failed", "cancelled"]
    stage: str
    is_interrupted: bool = False
    is_canonical: bool
    scientifically_validated: bool = False
    validation_status: Literal["pending", "pass", "pass_with_limitations", "fail", "insufficient_evidence", "reference_only", "unvalidated"] = "pending"
    validation_label: str = "Pending Execution Completion"
    model_type: str | None = None
    compute_device: str = "cpu"
    nx: int | None = None
    ny: int | None = None
    nt: int | None = None
    execution_time_s: float | None = None
    created_at_utc: str
    started_at_utc: str | None = None
    completed_at_utc: str | None = None
    error: ErrorDetail | None = None
    results_available: bool = False
    results_status: Literal["available", "expired", "corrupt", "pending", "unavailable"] = "pending"
    # L3: a DELETE marked this run but could not remove its stored result yet; retrying DELETE is safe.
    deletion_pending: bool = False


class SimulationListResponse(BaseModel):
    items: list[SimulationHistoryItem]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
    has_more: bool
    store: Literal["ok", "disabled"]
    recovered_interrupted_jobs: int = Field(default=0, ge=0)


class CoordinatesPayload(BaseModel):
    x: list[float]
    y: list[float] | None
    t: list[float]
    units: dict[str, str]


class TemperatureFieldPayload(BaseModel):
    data: list[Any]
    shape: list[int]
    original_shape: list[int] | None = None
    t_stride: int
    spatial_stride: int
    downsampled: bool
    temperature_min: float
    temperature_max: float


class EnergyMetricsPayload(BaseModel):
    E_scale_J: float
    max_imbalance: float
    final_imbalance: float
    window_note: str
    full_interval_max_imbalance: float | None
    delta_U_J: list[float]
    Q_bdry_net_J: list[float]
    imbalance_ratio: list[float]
    boundary_flux_mismatch: dict[str, float] | None


class ExecutionTimingPayload(BaseModel):
    total_elapsed_s: float
    inference_or_solve_elapsed_s: float
    energy_audit_elapsed_s: float
    model_load_elapsed_s: float


class PredictionProvenancePayload(BaseModel):
    is_prediction: bool
    source_label: str


class SimulationResultsResponse(BaseModel):
    simulation_id: str
    status: Literal["completed"]
    metadata: SimulationMetadataResponse
    coordinates: CoordinatesPayload
    temperature_field: TemperatureFieldPayload
    energy_metrics: EnergyMetricsPayload
    execution_timing: ExecutionTimingPayload
    prediction_provenance: PredictionProvenancePayload


class CompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reference_solver: Literal["auto", "analytical", "crank_nicolson"] = "auto"
    expected_simulation_id: str | None = None
    include_fields: bool = False
    t_stride: int = Field(default=1, ge=1, le=50)
    spatial_stride: int = Field(default=1, ge=1, le=20)
    auto_downsample: bool = False


class ReferenceComparisonMetrics(BaseModel):
    relative_l2_delta_t: float
    relative_l2_abs: float
    mae: float
    rmse: float
    l_inf: float
    units: str


class CoarseReferenceComparison(BaseModel):
    label: str
    reference_method: str
    reference_config: dict[str, Any]
    metrics: ReferenceComparisonMetrics
    discretization_gap_rel_l2: float | None = None


class CanonicalValidationBaseline(BaseModel):
    label: str
    source: str
    checkpoint_sha256: str | None
    validated_grid: str
    relative_l2_delta_t: float | None
    l_inf: float | None
    converged_eps_e_nt401: float | None  # name kept for API clients; the value is at Nt = 801 for Case-1A (ADR-038)
    heldout_pde_residual: float | None
    delta_u_vs_ref_max_rel: float | None


class EnergyComparisonPayload(BaseModel):
    primary_max_imbalance: float
    reference_max_imbalance: float
    delta_u_final_primary_J: float
    delta_u_final_reference_J: float
    delta_u_rel_diff_at_final: float | None


class CompareResponse(BaseModel):
    simulation_id: str
    primary_source: str
    reference_method: str
    reference_config: dict[str, Any]
    metrics: ReferenceComparisonMetrics
    energy_comparison: EnergyComparisonPayload
    rmse_vs_time: list[float]
    l_inf_vs_time: list[float]
    reference_temperature_field: list[Any] | None = None
    abs_error_field: list[Any] | None = None
    fields_downsampled: bool = False
    fields_shape: list[int] | None = None
    coarse_reference_comparison: CoarseReferenceComparison | None = None
    canonical_validation_baseline: CanonicalValidationBaseline | None = None
    provenance: dict[str, Any] = Field(default_factory=dict)
    validation_assessment: ValidationAssessment | None = None
    job_validation_status: Literal["pending", "pass", "pass_with_limitations", "fail", "insufficient_evidence", "reference_only", "unvalidated"] = "unvalidated"
    job_validation_label: str = "Unvalidated"
    job_scientifically_validated: bool = False
    job_validation_assessment: ValidationAssessment | None = None
    limitations: list[str]
