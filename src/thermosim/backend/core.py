"""Backend configuration, resource limits, checkpoint caching, and execution synchronization."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
import threading
from typing import Any

import torch

from thermosim.physics import ProblemSpec, get_canonical_case
from thermosim.pinn import PINNConfig, PINNModel, clone_pinn_model, enforce_tf32_off, load_pinn_checkpoint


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
    max_spatial_dim: int = 401
    max_time_steps: int = 401
    max_response_points: int = 250_000
    max_train_adam_steps: int = 2000
    max_train_collocation_points: int = 4096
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

    def get(
        self,
        case_id: str,
        target_device: str,
        problem: ProblemSpec | None = None,
    ) -> CachedCheckpoint:
        """Load or retrieve cached canonical model on target_device ('cpu' or 'cuda')."""
        if target_device not in ("cpu", "cuda"):
            raise ValueError(f"Unsupported checkpoint target_device '{target_device}'.")
        if target_device == "cuda" and not torch.cuda.is_available():
            raise RuntimeError("CUDA device requested, but torch.cuda.is_available() is False.")

        enforce_tf32_off()
        key = (case_id, target_device)
        with self._lock:
            if key in self._device_entries:
                return self._device_entries[key]

            if case_id not in self._cpu_entries:
                cdir = self._outputs_dir / case_id
                if not (cdir / "model.pt").is_file() or not (cdir / "manifest.json").is_file():
                    raise FileNotFoundError(f"No trained canonical checkpoint found for '{case_id}' at {cdir}.")
                prob = problem or get_canonical_case(case_id)
                ckpt_sha = hashlib.sha256((cdir / "model.pt").read_bytes()).hexdigest()
                model_cpu, cfg, manifest = load_pinn_checkpoint(cdir, problem=prob, device="cpu")
                model_cpu.eval()
                self._cpu_entries[case_id] = CachedCheckpoint(
                    case_id=case_id,
                    device="cpu",
                    model=model_cpu,
                    pinn_config=cfg,
                    manifest=manifest,
                    checkpoint_sha256=ckpt_sha,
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
