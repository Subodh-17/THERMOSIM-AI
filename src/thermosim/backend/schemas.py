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


class ResourceLimitsInfo(BaseModel):
    max_total_grid_points: int
    max_spatial_dim: int
    max_time_steps: int
    max_response_points: int
    max_workers: int
    max_queued_jobs: int
    max_train_adam_steps: int
    max_train_collocation_points: int
    job_timeout_s: float


class SystemInfoResponse(BaseModel):
    app_name: str
    app_version: str
    python_version: str
    torch_version: str
    cuda_available: bool
    cuda_device_name: str | None
    cpu_physical_cores: int
    cpu_logical_cores: int
    supported_devices: list[str]
    supported_model_types: list[str]
    supported_execution_modes: list[str]
    allow_tf32: bool
    resource_limits: ResourceLimitsInfo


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


class SimulationMetadataResponse(BaseModel):
    simulation_id: str
    case_id: str
    is_canonical: bool
    scientifically_validated: bool
    validation_disclaimer: str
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
    scientifically_validated: bool


class CoordinatesPayload(BaseModel):
    x: list[float]
    y: list[float] | None
    t: list[float]
    units: dict[str, str]


class TemperatureFieldPayload(BaseModel):
    data: list[Any]
    shape: list[int]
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
    include_fields: bool = False


class ReferenceComparisonMetrics(BaseModel):
    relative_l2_delta_t: float
    relative_l2_abs: float
    mae: float
    rmse: float
    l_inf: float
    units: str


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
    limitations: list[str]
