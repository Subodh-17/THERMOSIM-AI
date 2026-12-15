"""Physics-Informed Neural Network (PINN) engine for transient heat conduction."""

from .config import PINNConfig, enforce_tf32_off, set_seed
from .evaluate import (
    PINNEvaluationResult,
    audit_pinn_energy_convergence,
    evaluate_pinn_against_reference,
    load_prediction_fields_npz,
    plot_pinn_diagnostics,
    save_prediction_fields_npz,
)
from .losses import compute_pinn_losses, compute_spatial_grad_and_laplacian
from .model import (
    HeatPINN,
    PINNModel,
    StepLiftParams,
    StepLiftedHeatPINN,
    build_pinn_model,
    clone_pinn_model,
    load_pinn_checkpoint,
    resolve_step_lift_params,
)
from .sampling import CollocationBatch, sample_collocation_batch
from .trainer import PINNTrainResult, train_pinn

__all__ = [
    "CollocationBatch",
    "HeatPINN",
    "PINNModel",
    "StepLiftParams",
    "StepLiftedHeatPINN",
    "build_pinn_model",
    "clone_pinn_model",
    "load_pinn_checkpoint",
    "resolve_step_lift_params",
    "PINNConfig",
    "PINNEvaluationResult",
    "PINNTrainResult",
    "audit_pinn_energy_convergence",
    "compute_pinn_losses",
    "compute_spatial_grad_and_laplacian",
    "evaluate_pinn_against_reference",
    "enforce_tf32_off",
    "load_prediction_fields_npz",
    "plot_pinn_diagnostics",
    "sample_collocation_batch",
    "save_prediction_fields_npz",
    "set_seed",
    "train_pinn",
]
