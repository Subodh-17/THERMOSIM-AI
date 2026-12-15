"""Dimensionless Physics-Informed Neural Network architectures and checkpoint loaders."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import Any, Union

import numpy as np
import torch
import torch.nn as nn

from thermosim.physics.problem import ProblemSpec
from .config import PINNConfig


class HeatPINN(nn.Module):
    """Fully-connected MLP mapping dimensionless (tilde_x, [tilde_y], tilde_t) -> dimensionless theta."""

    def __init__(
        self,
        dimension: int,
        hidden_layers: tuple[int, ...] = (64, 64, 64, 64),
        activation: str = "tanh",
    ) -> None:
        super().__init__()
        if dimension not in (1, 2):
            raise ValueError(f"HeatPINN supports dimension 1 or 2, got {dimension}.")
        self.dimension = dimension
        self.d_in = dimension + 1
        self.hidden_layers = tuple(hidden_layers)
        self.activation_name = activation

        act_cls: type[nn.Module]
        if activation == "tanh":
            act_cls = nn.Tanh
            gain = nn.init.calculate_gain("tanh")
        elif activation == "silu":
            act_cls = nn.SiLU
            gain = 1.0
        else:
            raise ValueError(f"Unsupported activation '{activation}'. Must be 'tanh' or 'silu'.")

        layers: list[nn.Module] = []
        in_dim = self.d_in
        for width in self.hidden_layers:
            lin = nn.Linear(in_dim, width)
            nn.init.xavier_normal_(lin.weight, gain=gain)
            nn.init.zeros_(lin.bias)
            layers.append(lin)
            layers.append(act_cls())
            in_dim = width
        out_lin = nn.Linear(in_dim, 1)
        nn.init.xavier_normal_(out_lin.weight, gain=1.0)
        nn.init.zeros_(out_lin.bias)
        layers.append(out_lin)
        self.net = nn.Sequential(*layers)

    def forward(self, z_tilde: torch.Tensor) -> torch.Tensor:
        """Forward pass on dimensionless coordinates (N, d_in) -> dimensionless theta (N, 1)."""
        return self.net(z_tilde)


@dataclass(frozen=True)
class StepLiftParams:
    """Problem-derived dimensionless parameters for step-Dirichlet similarity lifting."""

    fo_max: float
    delta_theta_step: float
    step_axis: int
    step_coord_tilde: float
    dist_sign: float
    face_name: str


def resolve_step_lift_params(problem: ProblemSpec) -> StepLiftParams:
    """Derive exact similarity step-lift geometry and amplitude from a validated ProblemSpec."""
    if not problem.is_step_discontinuous:
        raise ValueError(
            f"Case '{problem.case_id}' does not declare is_step_discontinuous=True; cannot build StepLiftedHeatPINN."
        )

    const_dirichlet = [
        (fname, bc)
        for fname, bc in problem.bcs.items()
        if bc.kind == "dirichlet" and bc.fn is None and bc.value is not None
    ]
    if len(const_dirichlet) != 1:
        raise ValueError(
            f"StepLiftedHeatPINN requires exactly one constant-temperature Dirichlet step face; "
            f"case '{problem.case_id}' has {[f for f, _ in const_dirichlet]}."
        )

    fname, bc = const_dirichlet[0]
    assert bc.value is not None
    sc = problem.compute_scaling()
    lx_tilde = problem.Lx / sc.L_ref

    if problem.dimension == 1:
        if fname not in ("left", "right"):
            raise ValueError(f"Invalid 1D step face '{fname}'.")
        x_face = 0.0 if fname == "left" else problem.Lx
        t0_face = problem.eval_ic(np.array([x_face], dtype=np.float64))
        step_axis = 0
        step_coord_tilde = 0.0 if fname == "left" else lx_tilde
        dist_sign = 1.0 if fname == "left" else -1.0
    else:
        assert problem.Ly is not None
        ly_tilde = float(problem.Ly) / sc.L_ref
        if fname in ("left", "right"):
            step_axis = 0
            x_face = 0.0 if fname == "left" else problem.Lx
            y_pts = np.linspace(0.0, float(problem.Ly), 65, dtype=np.float64)
            x_pts = np.full_like(y_pts, x_face)
            t0_face = problem.eval_ic(x_pts, y_pts)
            step_coord_tilde = 0.0 if fname == "left" else lx_tilde
            dist_sign = 1.0 if fname == "left" else -1.0
        elif fname in ("bottom", "top"):
            step_axis = 1
            y_face = 0.0 if fname == "bottom" else float(problem.Ly)
            x_pts = np.linspace(0.0, problem.Lx, 65, dtype=np.float64)
            y_pts = np.full_like(x_pts, y_face)
            t0_face = problem.eval_ic(x_pts, y_pts)
            step_coord_tilde = 0.0 if fname == "bottom" else ly_tilde
            dist_sign = 1.0 if fname == "bottom" else -1.0
        else:
            raise ValueError(f"Unknown 2D boundary face '{fname}'.")

    # Baseline IC along step wall (median captures constant far-wall baseline robustly vs small tail decay)
    t0_wall = float(np.median(t0_face))
    delta_theta_step = float((float(bc.value) - t0_wall) / sc.Delta_T_ref)
    return StepLiftParams(
        fo_max=float(sc.Fo_max),
        delta_theta_step=delta_theta_step,
        step_axis=step_axis,
        step_coord_tilde=float(step_coord_tilde),
        dist_sign=float(dist_sign),
        face_name=fname,
    )


class StepLiftedHeatPINN(nn.Module):
    """HeatPINN augmented with exact linear half-space erfc step-Dirichlet similarity lifting."""

    def __init__(
        self,
        dimension: int,
        hidden_layers: tuple[int, ...] = (128, 128, 128, 128),
        activation: str = "tanh",
        fo_max: float = 1.0,
        delta_theta_step: float = 0.0,
        step_axis: int = 0,
        step_coord_tilde: float = 0.0,
        dist_sign: float = 1.0,
    ) -> None:
        super().__init__()
        if dimension not in (1, 2):
            raise ValueError(f"StepLiftedHeatPINN supports dimension 1 or 2, got {dimension}.")
        if step_axis < 0 or step_axis >= dimension:
            raise ValueError(f"step_axis ({step_axis}) must be in [0, {dimension}).")
        if fo_max <= 0.0:
            raise ValueError(f"fo_max must be positive, got {fo_max}.")
        if abs(dist_sign) != 1.0:
            raise ValueError(f"dist_sign must be +1.0 or -1.0, got {dist_sign}.")

        self.dimension = dimension
        self.d_in = dimension + 1
        self.hidden_layers = tuple(hidden_layers)
        self.activation_name = activation
        self.residual_net = HeatPINN(dimension=dimension, hidden_layers=self.hidden_layers, activation=activation)

        # Register physical lifting constants as buffers so checkpoints are strictly self-contained
        self.register_buffer("fo_max", torch.tensor(float(fo_max), dtype=torch.float64))
        self.register_buffer("delta_theta_step", torch.tensor(float(delta_theta_step), dtype=torch.float64))
        self.register_buffer("step_coord_tilde", torch.tensor(float(step_coord_tilde), dtype=torch.float64))
        self.register_buffer("dist_sign", torch.tensor(float(dist_sign), dtype=torch.float64))
        self.register_buffer("step_axis", torch.tensor(int(step_axis), dtype=torch.int64))
        self._cached_step_axis: int = int(step_axis)

    def _load_from_state_dict(
        self,
        state_dict: dict[str, Any],
        prefix: str,
        local_metadata: dict[str, Any],
        strict: bool,
        missing_keys: list[str],
        unexpected_keys: list[str],
        error_msgs: list[str],
    ) -> None:
        super()._load_from_state_dict(
            state_dict, prefix, local_metadata, strict, missing_keys, unexpected_keys, error_msgs
        )
        self._cached_step_axis = int(self.step_axis.item())

    def export_step_params(self, face_name: str = "") -> dict[str, Any]:
        """Return JSON-serializable step-lift buffer metadata for manifest/worker propagation."""
        return {
            "fo_max": float(self.fo_max.item()),
            "delta_theta_step": float(self.delta_theta_step.item()),
            "step_axis": int(self.step_axis.item()),
            "step_coord_tilde": float(self.step_coord_tilde.item()),
            "dist_sign": float(self.dist_sign.item()),
            "face_name": face_name,
        }

    def forward(self, z_tilde: torch.Tensor) -> torch.Tensor:
        """Forward pass combining analytical step transient (t > 0) and smooth neural residual."""
        axis = self._cached_step_axis
        coord = z_tilde[:, axis : axis + 1]
        t_t = z_tilde[:, -1:]
        d_tilde = self.dist_sign.to(dtype=z_tilde.dtype) * (coord - self.step_coord_tilde.to(dtype=z_tilde.dtype))
        t_pos_mask = (t_t > 0.0).to(dtype=z_tilde.dtype)
        t_safe = torch.where(t_t > 0.0, t_t, torch.ones_like(t_t))
        fo = self.fo_max.to(dtype=z_tilde.dtype)
        amp = self.delta_theta_step.to(dtype=z_tilde.dtype)
        erfc_part = t_pos_mask * amp * torch.special.erfc(d_tilde / (2.0 * torch.sqrt(fo * t_safe)))
        return erfc_part + self.residual_net(z_tilde)


PINNModel = Union[HeatPINN, StepLiftedHeatPINN]


def build_pinn_model(
    dimension: int,
    cfg: PINNConfig,
    problem: ProblemSpec | None = None,
    step_params: StepLiftParams | dict[str, Any] | None = None,
) -> PINNModel:
    """Unified production model factory supporting 'mlp' (HeatPINN) and 'step_lifted' (StepLiftedHeatPINN)."""
    if cfg.model_type == "mlp":
        return HeatPINN(dimension=dimension, hidden_layers=cfg.hidden_layers, activation=cfg.activation)

    if cfg.model_type != "step_lifted":
        raise ValueError(f"Unsupported PINNConfig.model_type: '{cfg.model_type}'.")

    if isinstance(step_params, StepLiftParams):
        sp = asdict(step_params)
    elif isinstance(step_params, dict):
        sp = step_params
    elif problem is not None:
        sp = asdict(resolve_step_lift_params(problem))
    else:
        raise ValueError("model_type='step_lifted' requires either problem or explicit step_params.")

    return StepLiftedHeatPINN(
        dimension=dimension,
        hidden_layers=cfg.hidden_layers,
        activation=cfg.activation,
        fo_max=float(sp["fo_max"]),
        delta_theta_step=float(sp["delta_theta_step"]),
        step_axis=int(sp.get("step_axis", 0)),
        step_coord_tilde=float(sp.get("step_coord_tilde", 0.0)),
        dist_sign=float(sp.get("dist_sign", 1.0)),
    )


def clone_pinn_model(
    model: PINNModel,
    device: torch.device | str | None = None,
    dtype: torch.dtype = torch.float32,
) -> PINNModel:
    """Instantiate an architectural clone of an in-memory PINN model with cast weights/buffers."""
    if isinstance(model, StepLiftedHeatPINN):
        clone: PINNModel = StepLiftedHeatPINN(
            dimension=model.dimension,
            hidden_layers=model.hidden_layers,
            activation=model.activation_name,
            **{k: v for k, v in model.export_step_params().items() if k != "face_name"},
        )
    elif isinstance(model, HeatPINN):
        clone = HeatPINN(
            dimension=model.dimension,
            hidden_layers=model.hidden_layers,
            activation=model.activation_name,
        )
    else:
        raise TypeError(f"Unsupported model type for cloning: {type(model).__name__}.")

    cast_state: dict[str, torch.Tensor] = {}
    for k, v in model.state_dict().items():
        t_cpu = v.detach().cpu()
        cast_state[k] = t_cpu.to(dtype) if torch.is_floating_point(t_cpu) else t_cpu
    clone = clone.to(dtype=dtype)
    clone.load_state_dict(cast_state, strict=True)
    if device is not None:
        clone = clone.to(device=torch.device(device))
    return clone


def load_pinn_checkpoint(
    case_dir: str | Path,
    problem: ProblemSpec | None = None,
    device: torch.device | str | None = None,
    dtype: torch.dtype | None = None,
) -> tuple[PINNModel, PINNConfig, dict[str, Any]]:
    """Load saved HeatPINN or StepLiftedHeatPINN checkpoint strictly via manifest.json."""
    cdir = Path(case_dir)
    man_path = cdir / "manifest.json"
    ckpt_path = cdir / "model.pt"
    if not man_path.exists():
        raise FileNotFoundError(f"Missing manifest.json in {cdir}.")
    if not ckpt_path.exists():
        raise FileNotFoundError(f"Missing model.pt in {cdir}.")

    manifest = json.loads(man_path.read_text(encoding="utf-8"))
    if "pinn_config" not in manifest:
        raise ValueError(f"Manifest in {cdir} lacks required 'pinn_config' field.")
    raw_cfg = manifest["pinn_config"]
    has_explicit_model_type = "model_type" in raw_cfg
    cfg = PINNConfig(**raw_cfg)

    state: dict[str, torch.Tensor] = torch.load(ckpt_path, map_location="cpu", weights_only=True)
    has_residual_keys = any(k.startswith("residual_net.") for k in state)
    if (
        not has_explicit_model_type
        and has_residual_keys
        and str(manifest.get("candidate_name", "")).startswith("C3_")
    ):
        cfg = cfg.model_copy(update={"model_type": "step_lifted"})
    dim = int(manifest["case"]["dimension"]) if "case" in manifest else (problem.dimension if problem else 0)
    if dim not in (1, 2):
        raise ValueError(f"Invalid or missing spatial dimension ({dim}) in manifest/problem for {cdir}.")

    # Infer explicit architecture mismatch cleanly rather than stripping keys silently
    if cfg.model_type == "mlp" and has_residual_keys:
        raise ValueError(
            f"Checkpoint {ckpt_path} contains 'residual_net.*' keys (StepLiftedHeatPINN), "
            "but manifest pinn_config declares model_type='mlp'."
        )
    if cfg.model_type == "step_lifted" and not has_residual_keys:
        raise ValueError(
            f"Manifest in {cdir} declares model_type='step_lifted', "
            f"but checkpoint {ckpt_path} has plain HeatPINN keys."
        )

    sp_arg = manifest.get("step_lift_params")
    if cfg.model_type == "step_lifted":
        # Prefer explicit serialized buffers inside model.pt when present
        buffer_keys = ("fo_max", "delta_theta_step", "step_coord_tilde", "dist_sign", "step_axis")
        if all(k in state for k in buffer_keys):
            sp_from_state = {
                "fo_max": float(state["fo_max"].item()),
                "delta_theta_step": float(state["delta_theta_step"].item()),
                "step_coord_tilde": float(state["step_coord_tilde"].item()),
                "dist_sign": float(state["dist_sign"].item()),
                "step_axis": int(state["step_axis"].item()),
            }
            if problem is not None:
                expected = resolve_step_lift_params(problem)
                if not np.isclose(sp_from_state["fo_max"], expected.fo_max, rtol=1e-6, atol=1e-12):
                    raise ValueError(
                        f"Checkpoint fo_max={sp_from_state['fo_max']} disagrees with problem Fo_max={expected.fo_max}."
                    )
                if not np.isclose(sp_from_state["delta_theta_step"], expected.delta_theta_step, rtol=1e-3, atol=1e-3):
                    raise ValueError(
                        f"Checkpoint delta_theta_step={sp_from_state['delta_theta_step']} "
                        f"disagrees with problem step={expected.delta_theta_step}."
                    )
                if sp_from_state["step_axis"] != expected.step_axis:
                    raise ValueError(
                        f"Checkpoint step_axis={sp_from_state['step_axis']} disagrees with problem axis={expected.step_axis}."
                    )
                if not np.isclose(sp_from_state["step_coord_tilde"], expected.step_coord_tilde, rtol=1e-6, atol=1e-6):
                    raise ValueError(
                        f"Checkpoint step_coord_tilde={sp_from_state['step_coord_tilde']} "
                        f"disagrees with problem coord={expected.step_coord_tilde}."
                    )
                if not np.isclose(sp_from_state["dist_sign"], expected.dist_sign, rtol=1e-6, atol=1e-6):
                    raise ValueError(
                        f"Checkpoint dist_sign={sp_from_state['dist_sign']} disagrees with problem sign={expected.dist_sign}."
                    )
            sp_arg = sp_from_state

    target_dtype = dtype if dtype is not None else (
        torch.float64 if manifest.get("final_model_dtype") == "torch.float64" else torch.float32
    )
    model = build_pinn_model(dim, cfg, problem=problem, step_params=sp_arg).to(dtype=target_dtype)

    cast_state: dict[str, torch.Tensor] = {}
    for k, v in state.items():
        cast_state[k] = v.to(target_dtype) if torch.is_floating_point(v) else v

    if isinstance(model, StepLiftedHeatPINN) and not all(
        k in cast_state for k in ("fo_max", "delta_theta_step", "step_coord_tilde", "dist_sign", "step_axis")
    ):
        # Legacy bufferless Task 004F.6 candidate checkpoint: require exact match on residual_net.* keys
        expected_res_keys = set(model.residual_net.state_dict(prefix="residual_net.").keys())
        if set(cast_state.keys()) != expected_res_keys:
            raise ValueError(f"Key mismatch loading bufferless StepLiftedHeatPINN from {ckpt_path}.")
        model.residual_net.load_state_dict(
            {k[len("residual_net."):]: v for k, v in cast_state.items()}, strict=True
        )
        # Cast floating step buffers to target dtype
        for bname in ("fo_max", "delta_theta_step", "step_coord_tilde", "dist_sign"):
            setattr(model, bname, getattr(model, bname).to(target_dtype))
    else:
        model.load_state_dict(cast_state, strict=True)

    if device is not None:
        model = model.to(device=torch.device(device))
    return model.eval(), cfg, manifest

