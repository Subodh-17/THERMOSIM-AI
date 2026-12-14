"""Physics-Informed Neural Network (PINN) engine for transient heat conduction."""

from .config import PINNConfig, enforce_tf32_off, set_seed
from .evaluate import (
    PINNEvaluationResult,
    evaluate_pinn_against_reference,
    load_prediction_fields_npz,
    plot_pinn_diagnostics,
    save_prediction_fields_npz,
)
from .losses import compute_pinn_losses, compute_spatial_grad_and_laplacian
from .model import HeatPINN
from .sampling import CollocationBatch, sample_collocation_batch
from .trainer import PINNTrainResult, train_pinn

__all__ = [
    "CollocationBatch",
    "HeatPINN",
    "PINNConfig",
    "PINNEvaluationResult",
    "PINNTrainResult",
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
