"""Backend configuration, resource limits, checkpoint caching, and execution synchronization."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import hashlib
import io
import json
import math
import os
from pathlib import Path
import threading
from typing import Any

import torch

from thermosim.physics import ProblemSpec, get_canonical_case
from thermosim.pinn import (
    PINNConfig,
    PINNModel,
    StepLiftedHeatPINN,
    build_pinn_model,
    clone_pinn_model,
    enforce_tf32_off,
    resolve_step_lift_params,
)


def _default_repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _parse_cors_origins() -> tuple[str, ...]:
    raw = os.environ.get("THERMOSIM_CORS_ORIGINS", "")
    if raw.strip():
        return tuple(o.strip() for o in raw.split(",") if o.strip())
    return (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    )


CANONICAL_VALIDATED_RESOLUTIONS: dict[str, dict[str, int | None]] = {
    "Case-0": {"nx": 101, "ny": None, "nt": 201, "total_points": 20_301},
    "Case-1A": {"nx": 101, "ny": None, "nt": 201, "total_points": 20_301},
    "Case-1B": {"nx": 101, "ny": None, "nt": 201, "total_points": 20_301},
    "Case-1C": {"nx": 101, "ny": None, "nt": 201, "total_points": 20_301},
    "Case-2A": {"nx": 101, "ny": 101, "nt": 101, "total_points": 1_030_301},
    "Case-2B": {"nx": 101, "ny": 101, "nt": 101, "total_points": 1_030_301},
}


def estimate_job_memory_mb(
    nx: int,
    ny: int | None,
    nt: int,
    exec_mode: str,
    target_device: str,
    n_collocation_total: int = 0,
) -> dict[str, float]:
    """Estimate host RAM and CUDA VRAM footprint (MB) prior to grid/tensor allocation."""
    spatial_pts = nx * (ny if ny is not None else 1)
    total_pts = spatial_pts * nt
    # T_field float64 + working meshgrid/audit/flux copies (~5x float64 worst case)
    field_mb = (total_pts * 8.0 * 5.0) / (1024.0**2)
    # 2D sparse Crank-Nicolson LU factorization fill-in O(N * log2(N))
    cn_lu_mb = 0.0
    if ny is not None and (exec_mode == "reference" or exec_mode == "pinn_pretrained"):
        nnz_est = float(spatial_pts) * max(12.0, 4.0 * math.log2(max(2, spatial_pts)))
        cn_lu_mb = (nnz_est * 24.0) / (1024.0**2)
    ram_mb = round(field_mb + cn_lu_mb + (48.0 if exec_mode == "pinn_train" else 24.0), 2)

    vram_mb = 0.0
    if target_device == "cuda":
        # Base PyTorch/CUDA context + model weights + chunked inference (batch <= 131,072) or training graph
        chunk = min(total_pts, 131_072)
        chunk_mb = (chunk * 32.0 * 8.0) / (1024.0**2)
        train_mb = (n_collocation_total * 64.0 * 8.0) / (1024.0**2) if exec_mode == "pinn_train" else 0.0
        vram_mb = round(180.0 + chunk_mb + train_mb, 2)

    return {"estimated_ram_mb": ram_mb, "estimated_vram_mb": vram_mb}


@dataclass(frozen=True)
class BackendSettings:
    """Resource caps, directory paths, CORS policy, and concurrency bounds."""

    app_name: str = "THERMOSIM AI Scientific Backend"
    app_version: str = "0.2.0"
    outputs_dir: Path = field(default_factory=lambda: _default_repo_root() / "experiments" / "pinn" / "outputs")
    cors_origins: tuple[str, ...] = field(default_factory=_parse_cors_origins)
    max_workers: int = 2
    max_queued_jobs: int = 16
    max_stored_jobs: int = 64
    max_total_grid_points: int = 250_000
    max_canonical_2d_grid_points: int = 1_030_301
    max_spatial_dim: int = 401
    max_time_steps: int = 401
    max_response_points: int = 250_000
    max_train_adam_steps: int = 2000
    max_train_collocation_points: int = 4096
    max_estimated_ram_mb: float = 512.0
    max_estimated_vram_mb: float = 1024.0
    job_timeout_s: float = 120.0


@dataclass(frozen=True)
class CachedCheckpoint:
    """Cached canonical PINN checkpoint entry ready for non-mutating inference."""

    case_id: str
    device: str
    model: PINNModel
    pinn_config: PINNConfig
    manifest: dict[str, Any]
    checkpoint_sha256: str
    manifest_sha256: str = ""


class CheckpointCache:
    """Thread-safe lazy cache preventing repeated checkpoint deserialization per request."""

    def __init__(self, outputs_dir: Path) -> None:
        self._outputs_dir = outputs_dir
        self._lock = threading.Lock()
        self._cpu_entries: dict[str, CachedCheckpoint] = {}
        self._device_entries: dict[tuple[str, str], CachedCheckpoint] = {}

    def checkpoint_exists(self, case_id: str) -> bool:
        cdir = self._outputs_dir / case_id
        return (cdir / "model.pt").is_file() and (cdir / "manifest.json").is_file()

    @staticmethod
    def _load_snapshot(
        pt_bytes: bytes,
        man_bytes: bytes,
        *,
        problem: ProblemSpec | None,
        source_label: str,
    ) -> tuple[PINNModel, PINNConfig, dict[str, Any]]:
        """Deserialize model & manifest strictly from one immutable in-memory byte snapshot (no re-open)."""
        manifest = json.loads(man_bytes.decode("utf-8"))
        if not isinstance(manifest, dict):
            raise ValueError(f"Manifest JSON in {source_label} must be an object.")
        if "pinn_config" not in manifest or not isinstance(manifest["pinn_config"], dict):
            raise ValueError(f"Manifest in {source_label} lacks required 'pinn_config' object.")

        raw_cfg = manifest["pinn_config"]
        has_explicit_model_type = "model_type" in raw_cfg
        cfg = PINNConfig(**raw_cfg)

        state = torch.load(io.BytesIO(pt_bytes), map_location="cpu", weights_only=True)
        if not isinstance(state, dict) or not all(isinstance(k, str) and isinstance(v, torch.Tensor) for k, v in state.items()):
            raise ValueError(f"Checkpoint payload in {source_label} must be a tensor state_dict.")

        has_residual_keys = any(k.startswith("residual_net.") for k in state)
        if (
            not has_explicit_model_type
            and has_residual_keys
            and str(manifest.get("candidate_name", "")).startswith("C3_")
        ):
            cfg = cfg.model_copy(update={"model_type": "step_lifted"})

        dim = int(manifest["case"]["dimension"]) if isinstance(manifest.get("case"), dict) and "dimension" in manifest["case"] else (problem.dimension if problem else 0)
        if dim not in (1, 2):
            raise ValueError(f"Invalid or missing spatial dimension ({dim}) in manifest/problem for {source_label}.")

        if cfg.model_type == "mlp" and has_residual_keys:
            raise ValueError(
                f"Checkpoint {source_label} contains 'residual_net.*' keys (StepLiftedHeatPINN), "
                "but manifest pinn_config declares model_type='mlp'."
            )
        if cfg.model_type == "step_lifted" and not has_residual_keys:
            raise ValueError(
                f"Manifest in {source_label} declares model_type='step_lifted', "
                f"but checkpoint {source_label} has plain HeatPINN keys."
            )

        sp_arg = manifest.get("step_lift_params")
        if cfg.model_type == "step_lifted":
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
                    if not math.isclose(sp_from_state["fo_max"], expected.fo_max, rel_tol=1e-6, abs_tol=1e-12):
                        raise ValueError(
                            f"Checkpoint fo_max={sp_from_state['fo_max']} disagrees with problem Fo_max={expected.fo_max}."
                        )
                    if not math.isclose(sp_from_state["delta_theta_step"], expected.delta_theta_step, rel_tol=1e-3, abs_tol=1e-3):
                        raise ValueError(
                            f"Checkpoint delta_theta_step={sp_from_state['delta_theta_step']} "
                            f"disagrees with problem step={expected.delta_theta_step}."
                        )
                    if sp_from_state["step_axis"] != expected.step_axis:
                        raise ValueError(
                            f"Checkpoint step_axis={sp_from_state['step_axis']} disagrees with problem axis={expected.step_axis}."
                        )
                    if not math.isclose(sp_from_state["step_coord_tilde"], expected.step_coord_tilde, rel_tol=1e-6, abs_tol=1e-6):
                        raise ValueError(
                            f"Checkpoint step_coord_tilde={sp_from_state['step_coord_tilde']} "
                            f"disagrees with problem coord={expected.step_coord_tilde}."
                        )
                    if not math.isclose(sp_from_state["dist_sign"], expected.dist_sign, rel_tol=1e-6, abs_tol=1e-6):
                        raise ValueError(
                            f"Checkpoint dist_sign={sp_from_state['dist_sign']} disagrees with problem sign={expected.dist_sign}."
                        )
                sp_arg = sp_from_state

        target_dtype = torch.float64 if manifest.get("final_model_dtype") == "torch.float64" else torch.float32
        model = build_pinn_model(dim, cfg, problem=problem, step_params=sp_arg).to(dtype=target_dtype)

        cast_state: dict[str, torch.Tensor] = {}
        for k, v in state.items():
            cast_state[k] = v.to(target_dtype) if torch.is_floating_point(v) else v

        if isinstance(model, StepLiftedHeatPINN) and not all(
            k in cast_state for k in ("fo_max", "delta_theta_step", "step_coord_tilde", "dist_sign", "step_axis")
        ):
            expected_res_keys = set(model.residual_net.state_dict(prefix="residual_net.").keys())
            if set(cast_state.keys()) != expected_res_keys:
                raise ValueError(f"Key mismatch loading bufferless StepLiftedHeatPINN from {source_label}.")
            model.residual_net.load_state_dict(
                {k[len("residual_net."):]: v for k, v in cast_state.items()}, strict=True
            )
            for bname in ("fo_max", "delta_theta_step", "step_coord_tilde", "dist_sign"):
                setattr(model, bname, getattr(model, bname).to(target_dtype))
        else:
            model.load_state_dict(cast_state, strict=True)

        return model.eval(), cfg, manifest

    def _evict_case_locked(self, case_id: str) -> None:
        self._cpu_entries.pop(case_id, None)
        self._device_entries.pop((case_id, "cpu"), None)
        self._device_entries.pop((case_id, "cuda"), None)

    def get(
        self,
        case_id: str,
        target_device: str,
        problem: ProblemSpec | None = None,
    ) -> CachedCheckpoint:
        """Load or retrieve cached canonical model on target_device ('cpu' or 'cuda') without TOCTOU."""
        if target_device not in ("cpu", "cuda"):
            raise ValueError(f"Unsupported checkpoint target_device '{target_device}'.")
        if target_device == "cuda" and not torch.cuda.is_available():
            raise RuntimeError("CUDA device requested, but torch.cuda.is_available() is False.")

        enforce_tf32_off()
        key = (case_id, target_device)
        with self._lock:
            cdir = self._outputs_dir / case_id
            pt_path = cdir / "model.pt"
            man_path = cdir / "manifest.json"
            if not pt_path.is_file() or not man_path.is_file():
                self._evict_case_locked(case_id)
                raise FileNotFoundError(f"No trained canonical checkpoint found for '{case_id}' at {cdir}.")

            try:
                pt_bytes = pt_path.read_bytes()
                man_bytes = man_path.read_bytes()
            except OSError:
                self._evict_case_locked(case_id)
                raise

            ckpt_sha = hashlib.sha256(pt_bytes).hexdigest()
            man_sha = hashlib.sha256(man_bytes).hexdigest()

            existing_cpu = self._cpu_entries.get(case_id)
            if existing_cpu is not None and (
                existing_cpu.checkpoint_sha256 != ckpt_sha or existing_cpu.manifest_sha256 != man_sha
            ):
                self._evict_case_locked(case_id)

            if key in self._device_entries:
                return self._device_entries[key]

            if case_id not in self._cpu_entries:
                try:
                    prob = problem or get_canonical_case(case_id)
                    model_cpu, cfg, manifest = self._load_snapshot(
                        pt_bytes,
                        man_bytes,
                        problem=prob,
                        source_label=str(cdir),
                    )
                except Exception:
                    self._evict_case_locked(case_id)
                    raise
                self._cpu_entries[case_id] = CachedCheckpoint(
                    case_id=case_id,
                    device="cpu",
                    model=model_cpu,
                    pinn_config=cfg,
                    manifest=manifest,
                    checkpoint_sha256=ckpt_sha,
                    manifest_sha256=man_sha,
                )

            cpu_entry = self._cpu_entries[case_id]
            if target_device == "cpu":
                self._device_entries[key] = cpu_entry
                return cpu_entry

            native_dtype = next(cpu_entry.model.parameters()).dtype
            gpu_model = clone_pinn_model(cpu_entry.model, device="cuda", dtype=native_dtype).eval()
            gpu_entry = CachedCheckpoint(
                case_id=case_id,
                device="cuda",
                model=gpu_model,
                pinn_config=cpu_entry.pinn_config,
                manifest=cpu_entry.manifest,
                checkpoint_sha256=cpu_entry.checkpoint_sha256,
                manifest_sha256=cpu_entry.manifest_sha256,
            )
            self._device_entries[key] = gpu_entry
            return gpu_entry

    def clear(self) -> None:
        with self._lock:
            self._device_entries.clear()
            self._cpu_entries.clear()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


class BackendRuntime:
    """Lifecycle-managed pools, GPU mutex, and checkpoint cache for FastAPI app state."""

    def __init__(self, settings: BackendSettings | None = None) -> None:
        self.settings = settings or BackendSettings()
        self.cache = CheckpointCache(self.settings.outputs_dir)
        self.gpu_lock = threading.Lock()
        self.executor = ThreadPoolExecutor(
            max_workers=max(1, self.settings.max_workers),
            thread_name_prefix="thermosim-sim",
        )

    def shutdown(self) -> None:
        self.executor.shutdown(wait=True, cancel_futures=True)
        self.cache.clear()
