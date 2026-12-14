"""Scientific error metrics per REFERENCE_SOLVER_SPECIFICATION.md Sec. 3."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class ErrorMetrics:
    """Pointwise and spatiotemporal error summary comparing prediction against reference."""

    mae: float
    rmse: float
    relative_l2_abs: float
    relative_l2_delta_t: float
    l_inf: float
    rmse_vs_time: np.ndarray
    l_inf_vs_time: np.ndarray
    spatial_rmse: np.ndarray


def compute_error_metrics(
    pred: np.ndarray,
    ref: np.ndarray,
    t_base: float = 0.0,
    eps: float = 1e-12,
) -> ErrorMetrics:
    """Compute MAE, RMSE, relative L2 (abs and delta-T), L_inf, and error distributions."""
    if pred.shape != ref.shape:
        raise ValueError(f"Shape mismatch: pred {pred.shape} vs ref {ref.shape}.")
    if pred.ndim < 2:
        raise ValueError("Expected shape (Nt, Nx) or (Nt, Nx, Ny) with time on axis 0.")

    pred_f64 = np.asarray(pred, dtype=np.float64)
    ref_f64 = np.asarray(ref, dtype=np.float64)
    diff = pred_f64 - ref_f64
    abs_diff = np.abs(diff)
    mae = float(np.mean(abs_diff))
    rmse = float(np.sqrt(np.mean(diff**2)))
    l_inf = float(np.max(abs_diff))

    norm_diff = float(np.linalg.norm(diff))
    norm_ref = float(np.linalg.norm(ref_f64))
    norm_delta = float(np.linalg.norm(ref_f64 - t_base))

    relative_l2_abs = norm_diff / (norm_ref + eps)
    relative_l2_delta_t = norm_diff / (norm_delta + eps)

    spatial_axes = tuple(range(1, pred.ndim))
    rmse_vs_time = np.sqrt(np.mean(diff**2, axis=spatial_axes))
    l_inf_vs_time = np.max(abs_diff, axis=spatial_axes)
    spatial_rmse = np.sqrt(np.mean(diff**2, axis=0))

    return ErrorMetrics(
        mae=mae,
        rmse=rmse,
        relative_l2_abs=relative_l2_abs,
        relative_l2_delta_t=relative_l2_delta_t,
        l_inf=l_inf,
        rmse_vs_time=rmse_vs_time,
        l_inf_vs_time=l_inf_vs_time,
        spatial_rmse=spatial_rmse,
    )
