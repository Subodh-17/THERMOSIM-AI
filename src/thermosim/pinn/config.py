"""PINN configuration, seeding, and TF32 precision controls."""

from __future__ import annotations

import random
from typing import Literal

import numpy as np
import torch
from pydantic import BaseModel, ConfigDict, Field, model_validator

from thermosim.physics.problem import ProblemSpec


def enforce_tf32_off() -> None:
    """Disable TF32 and verify highest fp32 matmul precision per PINN_TRAINING_SPECIFICATION.md Sec. 4.3."""
    torch.backends.cuda.matmul.allow_tf32 = False
    cudnn_avail = torch.backends.cudnn.is_available()
    if cudnn_avail:
        torch.backends.cudnn.allow_tf32 = False
    torch.set_float32_matmul_precision("highest")
    if torch.backends.cuda.matmul.allow_tf32 is not False:
        raise RuntimeError("Failed to disable torch.backends.cuda.matmul.allow_tf32.")
    if cudnn_avail and torch.backends.cudnn.allow_tf32 is not False:
        raise RuntimeError("Failed to disable torch.backends.cudnn.allow_tf32.")
    if torch.get_float32_matmul_precision() != "highest":
        raise RuntimeError("Failed to set float32_matmul_precision='highest'.")


def set_seed(seed: int = 42) -> None:
    """Set deterministic Python, NumPy, and PyTorch CPU/CUDA seeds."""
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def resolve_device(device: str = "auto") -> torch.device:
    """Resolve target PyTorch device ('auto', 'cpu', or 'cuda')."""
    if device == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    dev = torch.device(device)
    if dev.type == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA device requested, but torch.cuda.is_available() is False.")
    return dev


class PINNConfig(BaseModel):
    """Configuration for MVA dimensionless heat-conduction PINN training."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    model_type: Literal["mlp", "step_lifted"] = "mlp"
    hidden_layers: tuple[int, ...] = (64, 64, 64, 64)
    activation: Literal["tanh", "silu"] = "tanh"
    n_interior: int = Field(default=4096, ge=64)
    n_ic: int = Field(default=256, ge=16)
    n_bc_per_face: int = Field(default=256, ge=16)
    w_pde: float = Field(default=1.0, gt=0.0)
    w_ic: float = Field(default=5.0, gt=0.0)
    w_bc: float = Field(default=5.0, gt=0.0)
    adam_steps: int = Field(default=5000, ge=1)
    lr: float = Field(default=1e-3, gt=0.0)
    eta_min: float = Field(default=1e-5, gt=0.0)
    grad_clip_norm: float = Field(default=5.0, gt=0.0)
    lbfgs_mode: Literal["auto", "always", "never"] = "auto"
    lbfgs_residual_threshold: float = Field(default=0.015, ge=0.0)
    lbfgs_max_iter: int = Field(default=500, ge=1)
    seed: int = Field(default=42, ge=0)
    device: Literal["auto", "cpu", "cuda"] = "auto"
    dtype: Literal["float32", "float64"] = "float32"
    log_interval: int = Field(default=500, ge=1)
    # Interior & boundary collocation time is drawn as t~ = u**p; p > 1 concentrates points near t = 0
    # (step-data startup layer, audit F-01). p = 1 is the original uniform Sobol sampling, bit for bit.
    t_sample_power: float = Field(default=1.0, ge=1.0)

    @model_validator(mode="after")
    def _validate_lr_schedule(self) -> "PINNConfig":
        if self.eta_min > self.lr:
            raise ValueError(f"eta_min ({self.eta_min}) must not exceed lr ({self.lr}).")
        return self

    @classmethod
    def for_problem(cls, problem: ProblemSpec, **overrides: object) -> "PINNConfig":
        """Build dimension-aware default config per PINN_TRAINING_SPECIFICATION.md."""
        defaults: dict[str, object] = {}
        if problem.dimension == 2:
            defaults = {
                "hidden_layers": (128, 128, 128, 128),
                "n_interior": 16384,
                "n_ic": 1024,
                "n_bc_per_face": 512,
                "adam_steps": 8000,
            }
        defaults.update(overrides)
        return cls(**defaults)  # type: ignore[arg-type]
