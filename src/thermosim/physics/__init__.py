"""Physics specifications, canonical test cases, metrics, and energy conservation auditing."""

from .cases import (
    get_canonical_case,
    list_canonical_cases,
    make_case_0,
    make_case_1a,
    make_case_1b,
    make_case_1c,
    make_case_2a,
    make_case_2b,
)
from .conservation import (
    EnergyBalanceResult,
    audit_energy_conservation,
    compute_boundary_flux_mismatch,
)
from .metrics import ErrorMetrics, compute_error_metrics
from .problem import BoundaryCondition, MaterialProperties, ProblemSpec, ScalingInfo
from .step_specs import StepLiftParams, energy_refinement_levels, energy_window_start, resolve_step_lift_params, validation_axes

__all__ = [
    "BoundaryCondition",
    "EnergyBalanceResult",
    "ErrorMetrics",
    "MaterialProperties",
    "ProblemSpec",
    "ScalingInfo",
    "StepLiftParams",
    "audit_energy_conservation",
    "compute_boundary_flux_mismatch",
    "compute_error_metrics",
    "energy_refinement_levels",
    "energy_window_start",
    "get_canonical_case",
    "list_canonical_cases",
    "make_case_0",
    "make_case_1a",
    "make_case_1b",
    "make_case_1c",
    "make_case_2a",
    "make_case_2b",
    "resolve_step_lift_params",
    "validation_axes",
]
