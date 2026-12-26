"""Backend configuration, resource limits, checkpoint caching, and execution synchronization."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterable, Iterator, Sequence
import concurrent.futures
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
import hashlib
import io
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import sys
import threading
from typing import TYPE_CHECKING, Any, Literal, Protocol

import numpy as np

from thermosim.physics import ProblemSpec, get_canonical_case, resolve_step_lift_params

if TYPE_CHECKING:
    from thermosim.pinn import PINNConfig, PINNModel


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


_VALID_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})
_LOOPBACK_HOSTNAMES = frozenset({"localhost", "ip6-localhost"})
_HOSTNAME_RE = re.compile(
    r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*\.?$"
)


def _sanitize_for_error(raw: str, max_len: int = 64) -> str:
    """Return a single-line sanitized preview safe for configuration errors and logs."""
    cleaned = "".join("?" if (ord(ch) < 32 or ord(ch) == 127) else ch for ch in str(raw))
    if len(cleaned) > max_len:
        return cleaned[: max_len - 3] + "..."
    return cleaned


class BackendError(Exception):
    """Structured API error carrying HTTP status code and JSON error envelope."""

    def __init__(self, status_code: int, code: str, message: str, details: Any | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


def is_loopback_host(host: str) -> bool:
    """Validate bind host syntax and return True iff host resolves exclusively to loopback."""
    if not isinstance(host, str) or not host or host != host.strip():
        raise ValueError(f"Invalid bind host ({_sanitize_for_error(str(host))!r}): must be a non-empty host or IP.")
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in host):
        raise ValueError(f"Invalid bind host ({_sanitize_for_error(host)!r}): whitespace and control characters are disallowed.")
    if any(tok in host for tok in ("://", "/", "\\", "@", "?", "#")):
        raise ValueError(f"Invalid bind host ({_sanitize_for_error(host)!r}): URL schemes, paths, and userinfo are disallowed.")

    candidate = host
    bracketed = host.startswith("[") or host.endswith("]")
    if bracketed:
        if not (host.startswith("[") and host.endswith("]") and len(host) > 2):
            raise ValueError(f"Invalid bind host ({_sanitize_for_error(host)!r}): mismatched IPv6 brackets.")
        candidate = host[1:-1]

    ip_candidate = candidate
    if "%" in candidate:
        ip_candidate, zone = candidate.split("%", 1)
        if not zone or "%" in zone:
            raise ValueError(f"Invalid bind host ({_sanitize_for_error(host)!r}): invalid IPv6 zone identifier.")

    try:
        ip_obj = ipaddress.ip_address(ip_candidate)
    except ValueError:
        if bracketed or "%" in candidate or ":" in candidate:
            raise ValueError(
                f"Invalid bind host ({_sanitize_for_error(host)!r}): malformed IP literal or unexpected ':port' suffix."
            ) from None
        if len(candidate) > 253 or not _HOSTNAME_RE.match(candidate):
            raise ValueError(f"Invalid bind host ({_sanitize_for_error(host)!r}): invalid hostname syntax.") from None
        return candidate.rstrip(".").lower() in _LOOPBACK_HOSTNAMES

    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        return bool(ip_obj.ipv4_mapped.is_loopback)
    return bool(ip_obj.is_loopback)


def parse_allow_remote_env(raw: str | None) -> bool:
    """Parse THERMOSIM_ALLOW_REMOTE strictly ('0' or '1' when set)."""
    if raw is None:
        return False
    s = raw.strip()
    if s == "0":
        return False
    if s == "1":
        return True
    raise ValueError(
        f"THERMOSIM_ALLOW_REMOTE must be '0' or '1' when set, got {_sanitize_for_error(raw)!r}."
    )


def validate_bind_host(host: str, *, allow_remote: bool, source: str = "bind host") -> str:
    """Validate host syntax and block non-loopback binding unless THERMOSIM_ALLOW_REMOTE=1."""
    try:
        loopback = is_loopback_host(host)
    except ValueError as exc:
        raise ValueError(f"Invalid {source}: {exc}") from exc

    if not loopback and not allow_remote:
        raise ValueError(
            f"Refusing non-loopback {source} ({_sanitize_for_error(host)!r}) without THERMOSIM_ALLOW_REMOTE=1. "
            "THERMOSIM AI exposes an unauthenticated compute API and defaults to loopback-only binding "
            "(127.0.0.1 / ::1 / localhost). Set THERMOSIM_ALLOW_REMOTE=1 only when deployed behind TLS, "
            "authentication, and firewall controls."
        )
    return host


def extract_uvicorn_cli_host(argv: Sequence[str] | None = None) -> str | None:
    """Extract explicit --host option when invoked via uvicorn CLI, or return None."""
    args = list(sys.argv if argv is None else argv)
    if not args:
        return None
    if argv is None:
        prog = Path(args[0]).name.lower()
        full0 = args[0].lower()
        is_uvicorn_cli = prog.startswith("uvicorn") or (prog == "__main__.py" and "uvicorn" in full0)
        if not is_uvicorn_cli:
            return None

    host_val: str | None = None
    idx = 1
    while idx < len(args):
        tok = args[idx]
        if tok == "--":
            break
        if tok.startswith("--host="):
            host_val = tok.split("=", 1)[1]
            if not host_val:
                raise ValueError("uvicorn --host must not be empty.")
        elif tok == "--host":
            if idx + 1 >= len(args):
                raise ValueError("uvicorn --host requires a value.")
            host_val = args[idx + 1]
            if not host_val:
                raise ValueError("uvicorn --host must not be empty.")
            idx += 1
        idx += 1
    return host_val


def _parse_env_int(name: str, default: int, *, min_value: int = 1) -> int:
    raw = os.environ.get(name)
    if raw is None:
        return default
    s = raw.strip()
    if not s:
        raise ValueError(f"{name} must be an integer >= {min_value}, got {raw!r}.")
    try:
        val = int(s)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer >= {min_value}, got {raw!r}.") from exc
    if val < min_value:
        raise ValueError(f"{name} must be >= {min_value}, got {val}.")
    return val


def _parse_env_float(name: str, default: float, *, min_value: float = 0.0, allow_equal: bool = False) -> float:
    raw = os.environ.get(name)
    if raw is None:
        return default
    s = raw.strip()
    if not s:
        raise ValueError(f"{name} must be a finite float, got {raw!r}.")
    try:
        val = float(s)
    except ValueError as exc:
        raise ValueError(f"{name} must be a finite float, got {raw!r}.") from exc
    ok = math.isfinite(val) and (val >= min_value if allow_equal else val > min_value)
    if not ok:
        cmp_op = ">=" if allow_equal else ">"
        raise ValueError(f"{name} must be finite and {cmp_op} {min_value}, got {raw!r}.")
    return val


def _has_any_checkpoint(outputs_dir: Path) -> bool:
    if not outputs_dir.is_dir():
        return False
    return any(
        d.is_dir() and (d / "model.pt").is_file() and (d / "manifest.json").is_file()
        for d in outputs_dir.iterdir()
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


DEFAULT_MAX_STORAGE_BYTES = 850 * 1024 * 1024  # 850 MiB application soft cap (Supabase Free 1 GiB limit)


@dataclass(frozen=True)
class BackendSettings:
    """Resource caps, directory paths, CORS policy, deployment mode, and concurrency bounds."""

    app_name: str = "THERMOSIM AI Scientific Backend"
    app_version: str = "0.2.0"
    deployment_mode: Literal["local", "hybrid_api", "worker"] = "local"
    outputs_dir: Path = field(default_factory=lambda: _default_repo_root() / "experiments" / "pinn" / "outputs")
    runs_dir: Path | None = None
    cors_origins: tuple[str, ...] = field(default_factory=_parse_cors_origins)
    max_workers: int = 2
    max_queued_jobs: int = 16
    max_stored_jobs: int = 64
    max_job_history: int = 1000
    max_total_grid_points: int = 250_000
    max_canonical_2d_grid_points: int = 1_030_301
    max_spatial_dim: int = 401
    max_time_steps: int = 401
    max_response_points: int = 250_000
    max_train_adam_steps: int = 2000
    max_train_collocation_points: int = 4096
    max_estimated_ram_mb: float = 512.0
    max_estimated_vram_mb: float = 1024.0
    max_result_cache_mb: float = 32.0
    job_timeout_s: float = 120.0
    shutdown_grace_s: float = 10.0
    max_concurrent_compares: int = 2
    torch_threads: int | None = None
    log_level: str = "INFO"
    bind_host: str = "127.0.0.1"
    allow_remote: bool = False
    # Hybrid Cloud API configuration (unused in local mode)
    database_url: str | None = None
    oidc_issuer: str | None = None
    oidc_audience: str | None = None
    oidc_jwks_url: str | None = None
    oidc_default_role: str = "viewer"
    r2_endpoint_url: str | None = None
    r2_bucket: str | None = None
    r2_region: str = "auto"
    r2_access_key_id: str | None = None
    r2_secret_access_key: str | None = None
    max_request_body_bytes: int = 262_144
    max_user_active_jobs: int = 4
    max_storage_bytes: int = DEFAULT_MAX_STORAGE_BYTES
    max_user_storage_bytes: int | None = None
    worker_stale_after_s: float = 20.0
    worker_offline_after_s: float = 60.0
    worker_lease_s: float = 30.0
    # The Cloud API's own CPU solver for reference runs (hybrid mode). 0 points turns it off.
    server_solver_max_points: int = 100_000
    # Spatial unknowns cap (101 x 101) to bound 2D sparse LU (splu) memory on small hosts.
    server_solver_max_spatial_nodes: int = 10_201
    server_solver_timeout_s: float = 60.0
    allow_unconfigured_hybrid_for_tests: bool = False

    def __post_init__(self) -> None:
        if self.deployment_mode not in ("local", "hybrid_api", "worker"):
            raise ValueError(f"Unsupported deployment_mode: {self.deployment_mode!r}.")
        if self.max_workers < 1:
            raise ValueError(f"max_workers must be >= 1, got {self.max_workers}.")
        if self.max_queued_jobs < 1:
            raise ValueError(f"max_queued_jobs must be >= 1, got {self.max_queued_jobs}.")
        if self.max_stored_jobs < 1:
            raise ValueError(f"max_stored_jobs must be >= 1, got {self.max_stored_jobs}.")
        if self.max_job_history < 1:
            raise ValueError(f"max_job_history must be >= 1, got {self.max_job_history}.")
        if self.max_concurrent_compares < 1:
            raise ValueError(f"max_concurrent_compares must be >= 1, got {self.max_concurrent_compares}.")
        if not math.isfinite(self.job_timeout_s) or self.job_timeout_s <= 0.0:
            raise ValueError(f"job_timeout_s must be finite and > 0, got {self.job_timeout_s}.")
        if not math.isfinite(self.shutdown_grace_s) or self.shutdown_grace_s < 0.0:
            raise ValueError(f"shutdown_grace_s must be finite and >= 0, got {self.shutdown_grace_s}.")
        if self.torch_threads is not None and self.torch_threads < 1:
            raise ValueError(f"torch_threads must be >= 1 when set, got {self.torch_threads}.")
        if not isinstance(self.allow_remote, bool):
            raise ValueError(f"allow_remote must be a boolean, got {type(self.allow_remote).__name__}.")
        if not math.isfinite(self.max_result_cache_mb) or self.max_result_cache_mb < 0.0:
            raise ValueError(
                f"max_result_cache_mb must be finite and >= 0, got {self.max_result_cache_mb}."
            )
        if self.max_request_body_bytes < 1024:
            raise ValueError("max_request_body_bytes must be >= 1024.")
        if self.max_user_active_jobs < 1:
            raise ValueError("max_user_active_jobs must be >= 1.")
        if self.server_solver_max_points < 0:
            raise ValueError("server_solver_max_points must be >= 0 (0 turns the server solver off).")
        if self.server_solver_max_spatial_nodes < 1:
            raise ValueError("server_solver_max_spatial_nodes must be >= 1.")
        if not math.isfinite(self.server_solver_timeout_s) or self.server_solver_timeout_s <= 0.0:
            raise ValueError("server_solver_timeout_s must be finite and > 0.")
        if self.max_storage_bytes < 1:
            raise ValueError("max_storage_bytes must be >= 1.")
        if self.max_user_storage_bytes is not None:
            if self.max_user_storage_bytes < 1:
                raise ValueError("max_user_storage_bytes must be >= 1 when set.")
            if self.max_user_storage_bytes > self.max_storage_bytes:
                raise ValueError("max_user_storage_bytes must be <= max_storage_bytes.")
        # Local mode keeps strict loopback-only protection unless THERMOSIM_ALLOW_REMOTE=1;
        # hybrid_api deploys behind TLS proxy on container 0.0.0.0 with mandatory OIDC auth.
        validate_bind_host(
            self.bind_host,
            allow_remote=self.allow_remote or (self.deployment_mode == "hybrid_api"),
            source="bind_host",
        )
        norm_level = self.log_level.strip().upper()
        if norm_level not in _VALID_LOG_LEVELS:
            raise ValueError(f"log_level must be one of {sorted(_VALID_LOG_LEVELS)}, got {self.log_level!r}.")
        object.__setattr__(self, "log_level", norm_level)

    @property
    def max_result_cache_bytes(self) -> int:
        return max(0, int(round(self.max_result_cache_mb * 1024 * 1024)))

    @classmethod
    def from_env(cls) -> "BackendSettings":
        """Load settings from THERMOSIM_* environment variables with strict startup validation."""
        raw_mode = os.environ.get("THERMOSIM_DEPLOYMENT_MODE", "local").strip().lower()
        if raw_mode not in ("local", "hybrid_api", "worker"):
            raise ValueError(f"THERMOSIM_DEPLOYMENT_MODE must be local|hybrid_api|worker, got {raw_mode!r}.")
        deployment_mode: Literal["local", "hybrid_api", "worker"] = raw_mode  # type: ignore[assignment]
        allow_remote = parse_allow_remote_env(os.environ.get("THERMOSIM_ALLOW_REMOTE"))
        effective_allow_remote = allow_remote or (deployment_mode == "hybrid_api")

        raw_host = os.environ.get("THERMOSIM_HOST")
        bind_host = "0.0.0.0" if deployment_mode == "hybrid_api" else "127.0.0.1"
        if raw_host is not None:
            s_host = raw_host.strip()
            if not s_host:
                raise ValueError("THERMOSIM_HOST must not be empty when set.")
            bind_host = validate_bind_host(s_host, allow_remote=effective_allow_remote, source="THERMOSIM_HOST")

        raw_uv_host = os.environ.get("UVICORN_HOST")
        if raw_uv_host is not None:
            s_uv_host = raw_uv_host.strip()
            if not s_uv_host:
                raise ValueError("UVICORN_HOST must not be empty when set.")
            uv_validated = validate_bind_host(s_uv_host, allow_remote=effective_allow_remote, source="UVICORN_HOST")
            if raw_host is None:
                bind_host = uv_validated

        cli_host = extract_uvicorn_cli_host()
        if cli_host is not None:
            cli_validated = validate_bind_host(cli_host, allow_remote=effective_allow_remote, source="uvicorn --host")
            bind_host = cli_validated

        raw_outputs = os.environ.get("THERMOSIM_OUTPUTS_DIR")
        if raw_outputs is None:
            outputs_dir = _default_repo_root() / "experiments" / "pinn" / "outputs"
        else:
            s_out = raw_outputs.strip()
            if not s_out:
                raise ValueError("THERMOSIM_OUTPUTS_DIR must not be empty when set.")
            outputs_dir = Path(s_out).expanduser().resolve()

        if deployment_mode != "hybrid_api" and not _has_any_checkpoint(outputs_dir):
            raise ValueError(
                f"THERMOSIM_OUTPUTS_DIR ({outputs_dir}) does not exist or contains no canonical checkpoints."
            )

        raw_runs = os.environ.get("THERMOSIM_RUNS_DIR")
        if deployment_mode == "hybrid_api":
            runs_dir = None
        elif raw_runs is None:
            runs_dir = (_default_repo_root() / "runs" / "backend").resolve()
        elif not raw_runs.strip():
            runs_dir = None
        else:
            runs_dir = Path(raw_runs.strip()).expanduser().resolve()

        raw_threads = os.environ.get("THERMOSIM_TORCH_THREADS")
        torch_threads: int | None
        if raw_threads is None or not raw_threads.strip():
            torch_threads = None
        else:
            torch_threads = _parse_env_int("THERMOSIM_TORCH_THREADS", 1, min_value=1)

        raw_lvl = os.environ.get("THERMOSIM_LOG_LEVEL", "INFO")
        norm_lvl = raw_lvl.strip().upper()
        if norm_lvl not in _VALID_LOG_LEVELS:
            raise ValueError(
                f"THERMOSIM_LOG_LEVEL must be one of {sorted(_VALID_LOG_LEVELS)}, got {raw_lvl!r}."
            )

        def _opt_env(name: str) -> str | None:
            val = os.environ.get(name)
            return val.strip() if val and val.strip() else None

        database_url = _opt_env("THERMOSIM_DATABASE_URL")
        oidc_issuer = _opt_env("THERMOSIM_OIDC_ISSUER")
        oidc_audience = _opt_env("THERMOSIM_OIDC_AUDIENCE")
        oidc_jwks_url = _opt_env("THERMOSIM_OIDC_JWKS_URL")
        oidc_default_role = (_opt_env("THERMOSIM_OIDC_DEFAULT_ROLE") or "viewer").lower()
        if oidc_default_role not in ("viewer", "runner", "admin"):
            raise ValueError(f"THERMOSIM_OIDC_DEFAULT_ROLE must be viewer, runner or admin, got {oidc_default_role!r}.")
        r2_endpoint_url = _opt_env("THERMOSIM_R2_ENDPOINT_URL")
        r2_bucket = _opt_env("THERMOSIM_R2_BUCKET")
        r2_region = _opt_env("THERMOSIM_R2_REGION") or "auto"
        if not re.fullmatch(r"[A-Za-z0-9-]+", r2_region):
            raise ValueError(
                f"THERMOSIM_R2_REGION must contain only ASCII letters, digits, or hyphens, got {_sanitize_for_error(r2_region)!r}."
            )
        r2_access_key_id = _opt_env("THERMOSIM_R2_ACCESS_KEY_ID")
        r2_secret_access_key = _opt_env("THERMOSIM_R2_SECRET_ACCESS_KEY")

        if deployment_mode == "hybrid_api":
            missing = [
                env_name
                for env_name, val in (
                    ("THERMOSIM_DATABASE_URL", database_url),
                    ("THERMOSIM_OIDC_ISSUER", oidc_issuer),
                    ("THERMOSIM_OIDC_AUDIENCE", oidc_audience),
                    ("THERMOSIM_OIDC_JWKS_URL", oidc_jwks_url),
                    ("THERMOSIM_R2_ENDPOINT_URL", r2_endpoint_url),
                    ("THERMOSIM_R2_BUCKET", r2_bucket),
                    ("THERMOSIM_R2_ACCESS_KEY_ID", r2_access_key_id),
                    ("THERMOSIM_R2_SECRET_ACCESS_KEY", r2_secret_access_key),
                )
                if val is None
            ]
            if missing:
                raise ValueError(
                    "hybrid_api mode fails closed without required security/database/storage env vars: "
                    + ", ".join(missing)
                )

        raw_user_storage = os.environ.get("THERMOSIM_MAX_USER_STORAGE_BYTES")
        max_user_storage_bytes = (
            _parse_env_int("THERMOSIM_MAX_USER_STORAGE_BYTES", 1, min_value=1)
            if raw_user_storage is not None and raw_user_storage.strip()
            else None
        )

        return cls(
            deployment_mode=deployment_mode,
            outputs_dir=outputs_dir,
            runs_dir=runs_dir,
            cors_origins=_parse_cors_origins(),
            max_workers=_parse_env_int("THERMOSIM_MAX_WORKERS", 2, min_value=1),
            max_queued_jobs=_parse_env_int("THERMOSIM_MAX_QUEUED_JOBS", 16, min_value=1),
            max_stored_jobs=_parse_env_int("THERMOSIM_MAX_STORED_JOBS", 64, min_value=1),
            max_job_history=_parse_env_int("THERMOSIM_MAX_JOB_HISTORY", 1000, min_value=1),
            job_timeout_s=_parse_env_float("THERMOSIM_JOB_TIMEOUT_S", 120.0, min_value=0.0, allow_equal=False),
            shutdown_grace_s=_parse_env_float("THERMOSIM_SHUTDOWN_GRACE_S", 10.0, min_value=0.0, allow_equal=True),
            max_concurrent_compares=_parse_env_int("THERMOSIM_MAX_CONCURRENT_COMPARES", 2, min_value=1),
            max_result_cache_mb=_parse_env_float("THERMOSIM_MAX_RESULT_CACHE_MB", 32.0, min_value=0.0, allow_equal=True),
            torch_threads=torch_threads,
            log_level=norm_lvl,
            bind_host=bind_host,
            allow_remote=allow_remote,
            database_url=database_url,
            oidc_issuer=oidc_issuer,
            oidc_audience=oidc_audience,
            oidc_jwks_url=oidc_jwks_url,
            oidc_default_role=oidc_default_role,
            r2_endpoint_url=r2_endpoint_url,
            r2_bucket=r2_bucket,
            r2_region=r2_region,
            r2_access_key_id=r2_access_key_id,
            r2_secret_access_key=r2_secret_access_key,
            max_request_body_bytes=_parse_env_int("THERMOSIM_MAX_REQUEST_BODY_BYTES", 262_144, min_value=1024),
            max_user_active_jobs=_parse_env_int("THERMOSIM_MAX_USER_ACTIVE_JOBS", 4, min_value=1),
            max_storage_bytes=_parse_env_int("THERMOSIM_MAX_STORAGE_BYTES", DEFAULT_MAX_STORAGE_BYTES, min_value=1),
            max_user_storage_bytes=max_user_storage_bytes,
            worker_stale_after_s=_parse_env_float("THERMOSIM_WORKER_STALE_AFTER_S", 20.0, min_value=1.0, allow_equal=True),
            worker_offline_after_s=_parse_env_float("THERMOSIM_WORKER_OFFLINE_AFTER_S", 60.0, min_value=1.0, allow_equal=True),
            worker_lease_s=_parse_env_float("THERMOSIM_WORKER_LEASE_S", 30.0, min_value=5.0, allow_equal=True),
            server_solver_max_points=_parse_env_int("THERMOSIM_SERVER_SOLVER_MAX_POINTS", 100_000, min_value=0),
            server_solver_max_spatial_nodes=_parse_env_int("THERMOSIM_SERVER_SOLVER_MAX_SPATIAL_NODES", 10_201, min_value=1),
            server_solver_timeout_s=_parse_env_float("THERMOSIM_SERVER_SOLVER_TIMEOUT_S", 60.0, min_value=0.0, allow_equal=False),
        )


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
        import torch
        from thermosim.pinn import PINNConfig, StepLiftedHeatPINN, build_pinn_model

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
                    "step_biot": float(state["step_biot"].item()) if "step_biot" in state else None,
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
                    if not math.isclose(sp_from_state["step_biot"] or 0.0, expected.step_biot or 0.0, rel_tol=1e-6, abs_tol=1e-12):
                        raise ValueError(
                            f"Checkpoint step_biot={sp_from_state['step_biot']} disagrees with problem Biot={expected.step_biot}."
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
        import torch
        from thermosim.pinn import clone_pinn_model, enforce_tf32_off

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
        torch_mod = sys.modules.get("torch")
        if torch_mod is not None and torch_mod.cuda.is_available():
            torch_mod.cuda.empty_cache()


class CapabilityProvider(Protocol):
    """Abstract compute & checkpoint capability probe (local CUDA vs remote worker registry)."""

    def cuda_available(self) -> bool: ...

    def cuda_device_name(self) -> str | None: ...

    def checkpoint_exists(self, case_id: str) -> bool: ...


class LocalCapabilityProvider:
    """Workstation capability probe inspecting local PyTorch CUDA & local CheckpointCache."""

    def __init__(self, checkpoint_cache: CheckpointCache) -> None:
        self._checkpoint_cache = checkpoint_cache

    def cuda_available(self) -> bool:
        import torch

        return bool(torch.cuda.is_available())

    def cuda_device_name(self) -> str | None:
        import torch

        return torch.cuda.get_device_name(0) if torch.cuda.is_available() else None

    def checkpoint_exists(self, case_id: str) -> bool:
        return self._checkpoint_cache.checkpoint_exists(case_id)


CANONICAL_CHECKPOINT_CASES = frozenset({"Case-0", "Case-1A", "Case-1B", "Case-2A", "Case-2B"})


class WorkerCapabilityProvider:
    """Cloud API capability probe backed by live PostgreSQL worker fleet heartbeats (zero torch import)."""

    def __init__(self, get_fleet_status: Any) -> None:
        self._get_fleet_status = get_fleet_status

    def cuda_available(self) -> bool:
        fleet = self._get_fleet_status()
        return bool(fleet.get("worker_cuda_available", False))

    def cuda_device_name(self) -> str | None:
        fleet = self._get_fleet_status()
        name = fleet.get("worker_gpu_name")
        return str(name) if name is not None else None

    def checkpoint_exists(self, case_id: str) -> bool:
        if case_id not in CANONICAL_CHECKPOINT_CASES:
            return False
        fleet = self._get_fleet_status()
        # Allow catalog validation if no worker is connected yet, or enforce checkpoints_valid when active
        if fleet.get("active_workers", 0) == 0:
            return True
        return bool(fleet.get("checkpoints_valid", False))


@dataclass(frozen=True)
class FieldSnapshot:
    """Immutable coordinate and temperature array bundle held in BoundedFieldCache."""

    simulation_id: str
    x: np.ndarray
    y: np.ndarray | None
    t: np.ndarray
    T_field: np.ndarray
    nbytes: int


@dataclass
class _FieldCacheSlot:
    snapshot: FieldSnapshot
    pins: int = 0
    retired: bool = False


def compute_field_nbytes(
    *,
    x: np.ndarray,
    y: np.ndarray | None,
    t: np.ndarray,
    T_field: np.ndarray,
) -> int:
    """Return exact NumPy buffer bytes occupied by completed simulation arrays."""
    return int(x.nbytes + (y.nbytes if y is not None else 0) + t.nbytes + T_field.nbytes)


class BoundedFieldCache:
    """Thread-safe byte-bounded LRU cache for completed result arrays with pin protection."""

    def __init__(self, max_bytes: int) -> None:
        self._max_bytes = max(0, int(max_bytes))
        self._lock = threading.Lock()
        self._slots: OrderedDict[str, _FieldCacheSlot] = OrderedDict()
        self._retired_pinned: list[_FieldCacheSlot] = []
        self._evicted_ids: OrderedDict[str, None] = OrderedDict()
        self._total_bytes = 0

    def _record_evicted_locked(self, sim_id: str) -> None:
        self._evicted_ids[sim_id] = None
        self._evicted_ids.move_to_end(sim_id)
        while len(self._evicted_ids) > 4096:
            self._evicted_ids.popitem(last=False)

    @property
    def max_bytes(self) -> int:
        return self._max_bytes

    def stats(self) -> dict[str, int]:
        with self._lock:
            pinned_active = sum(1 for s in self._slots.values() if s.pins > 0)
            pinned_bytes = sum(s.snapshot.nbytes for s in self._slots.values() if s.pins > 0) + sum(
                s.snapshot.nbytes for s in self._retired_pinned
            )
            return {
                "entry_count": len(self._slots),
                "pinned_count": pinned_active + len(self._retired_pinned),
                "retired_pinned_count": len(self._retired_pinned),
                "cached_bytes": self._total_bytes,
                "pinned_bytes": pinned_bytes,
                "evictable_bytes": max(0, self._total_bytes - pinned_bytes),
                "max_bytes": self._max_bytes,
            }

    def contains(self, sim_id: str) -> bool:
        with self._lock:
            return sim_id in self._slots

    def peek_T_field(self, sim_id: str) -> np.ndarray | None:
        with self._lock:
            slot = self._slots.get(sim_id)
            return slot.snapshot.T_field if slot is not None else None

    def replace_T_field(self, sim_id: str, new_T_field: np.ndarray) -> bool:
        # Own buffer copy so non-contiguous slice views never pin a larger backing array past accounting.
        arr = np.array(new_T_field, dtype=np.float64, copy=True)
        with self._lock:
            slot = self._slots.get(sim_id)
            if slot is None:
                return False
            old_snap = slot.snapshot
            new_nbytes = compute_field_nbytes(x=old_snap.x, y=old_snap.y, t=old_snap.t, T_field=arr)
            if new_nbytes > self._max_bytes:
                self._retire_existing_locked(sim_id)
                self._record_evicted_locked(sim_id)
                self._evict_unpinned_locked()
                return False
            delta = new_nbytes - old_snap.nbytes
            slot.snapshot = FieldSnapshot(
                simulation_id=old_snap.simulation_id,
                x=old_snap.x,
                y=old_snap.y,
                t=old_snap.t,
                T_field=arr,
                nbytes=new_nbytes,
            )
            self._total_bytes += delta
            self._slots.move_to_end(sim_id)
            self._evict_unpinned_locked(exclude_id=sim_id)
            return True

    def was_evicted(self, sim_id: str) -> bool:
        with self._lock:
            return sim_id in self._evicted_ids

    def forget(self, sim_id: str) -> None:
        with self._lock:
            self._retire_existing_locked(sim_id)
            self._evicted_ids.pop(sim_id, None)

    def _retire_existing_locked(self, sim_id: str) -> None:
        old = self._slots.pop(sim_id, None)
        if old is None:
            return
        if old.pins > 0:
            old.retired = True
            self._retired_pinned.append(old)
        else:
            self._total_bytes -= old.snapshot.nbytes

    def _evict_unpinned_locked(self, *, exclude_id: str | None = None) -> list[str]:
        evicted: list[str] = []
        if self._total_bytes <= self._max_bytes:
            return evicted
        for sid in list(self._slots.keys()):
            if self._total_bytes <= self._max_bytes:
                break
            slot = self._slots[sid]
            if slot.pins > 0 or sid == exclude_id:
                continue
            del self._slots[sid]
            self._total_bytes -= slot.snapshot.nbytes
            self._record_evicted_locked(sid)
            evicted.append(sid)
        return evicted

    def _release_slot(self, slot: _FieldCacheSlot) -> None:
        with self._lock:
            slot.pins = max(0, slot.pins - 1)
            if slot.pins == 0 and slot.retired:
                try:
                    self._retired_pinned.remove(slot)
                except ValueError:
                    pass
                self._total_bytes -= slot.snapshot.nbytes
            self._evict_unpinned_locked()

    def put(
        self,
        sim_id: str,
        *,
        x: np.ndarray,
        y: np.ndarray | None,
        t: np.ndarray,
        T_field: np.ndarray,
    ) -> list[str]:
        nbytes = compute_field_nbytes(x=x, y=y, t=t, T_field=T_field)
        snap = FieldSnapshot(
            simulation_id=sim_id,
            x=x,
            y=y,
            t=t,
            T_field=T_field,
            nbytes=nbytes,
        )
        with self._lock:
            self._retire_existing_locked(sim_id)
            if nbytes > self._max_bytes:
                self._record_evicted_locked(sim_id)
                evicted = self._evict_unpinned_locked()
                if sim_id not in evicted:
                    evicted.append(sim_id)
                return evicted
            self._evicted_ids.pop(sim_id, None)
            self._slots[sim_id] = _FieldCacheSlot(snapshot=snap, pins=0, retired=False)
            self._slots.move_to_end(sim_id)
            self._total_bytes += nbytes
            return self._evict_unpinned_locked(exclude_id=sim_id)

    @contextmanager
    def borrow(self, sim_id: str) -> Iterator[FieldSnapshot | None]:
        with self._lock:
            slot = self._slots.get(sim_id)
            if slot is None:
                slot = None
            else:
                slot.pins += 1
                self._slots.move_to_end(sim_id)
        if slot is None:
            yield None
            return
        try:
            yield slot.snapshot
        finally:
            self._release_slot(slot)

    @contextmanager
    def pin_loaded(
        self,
        sim_id: str,
        *,
        x: np.ndarray,
        y: np.ndarray | None,
        t: np.ndarray,
        T_field: np.ndarray,
    ) -> Iterator[FieldSnapshot]:
        nbytes = compute_field_nbytes(x=x, y=y, t=t, T_field=T_field)
        snap = FieldSnapshot(
            simulation_id=sim_id,
            x=x,
            y=y,
            t=t,
            T_field=T_field,
            nbytes=nbytes,
        )
        slot: _FieldCacheSlot | None = None
        with self._lock:
            existing = self._slots.get(sim_id)
            if existing is not None:
                existing.pins += 1
                self._slots.move_to_end(sim_id)
                slot = existing
            elif nbytes <= self._max_bytes:
                self._evicted_ids.pop(sim_id, None)
                slot = _FieldCacheSlot(snapshot=snap, pins=1, retired=False)
                self._slots[sim_id] = slot
                self._slots.move_to_end(sim_id)
                self._total_bytes += nbytes
                self._evict_unpinned_locked(exclude_id=sim_id)
        if slot is None:
            # Oversize relative to cache budget (or 0 MB cache): hold only for active caller lifetime.
            yield snap
            return
        try:
            yield slot.snapshot
        finally:
            self._release_slot(slot)

    def remove_many(self, sim_ids: Iterable[str]) -> None:
        with self._lock:
            for sid in sim_ids:
                self._retire_existing_locked(sid)

    def clear(self) -> None:
        with self._lock:
            for sid in list(self._slots.keys()):
                self._retire_existing_locked(sid)
            self._evicted_ids.clear()


class BackendRuntime:
    """Lifecycle-managed pools, GPU mutex, and checkpoint/result caches for FastAPI app state."""

    def __init__(self, settings: BackendSettings | None = None) -> None:
        self.settings = settings or BackendSettings()
        self.cache = CheckpointCache(self.settings.outputs_dir)
        self.field_cache = BoundedFieldCache(self.settings.max_result_cache_bytes)
        self.gpu_lock = threading.Lock()
        self.compare_slots = threading.BoundedSemaphore(max(1, self.settings.max_concurrent_compares))
        self._compares_lock = threading.Lock()
        self._compares_in_flight = 0
        self.executor = ThreadPoolExecutor(
            max_workers=max(1, self.settings.max_workers),
            thread_name_prefix="thermosim-sim",
        )
        # Isolated bounded request executors keep FastAPI's event loop & /health unblocked under SQLite/I/O load.
        self.telemetry_executor = ThreadPoolExecutor(
            max_workers=4,
            thread_name_prefix="thermosim-telemetry",
        )
        self.control_executor = ThreadPoolExecutor(
            max_workers=8,
            thread_name_prefix="thermosim-control",
        )
        self.data_executor = ThreadPoolExecutor(
            max_workers=4,
            thread_name_prefix="thermosim-data",
        )

    def try_acquire_compare(self) -> bool:
        if not self.compare_slots.acquire(blocking=False):
            return False
        with self._compares_lock:
            self._compares_in_flight += 1
        return True

    def release_compare(self) -> None:
        with self._compares_lock:
            self._compares_in_flight = max(0, self._compares_in_flight - 1)
        self.compare_slots.release()

    @property
    def compares_in_flight(self) -> int:
        with self._compares_lock:
            return self._compares_in_flight

    def shutdown(
        self,
        grace_s: float | None = None,
        running_futures: list[Future[Any]] | None = None,
    ) -> None:
        timeout = self.settings.shutdown_grace_s if grace_s is None else max(0.0, float(grace_s))
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.telemetry_executor.shutdown(wait=False, cancel_futures=True)
        self.control_executor.shutdown(wait=False, cancel_futures=True)
        self.data_executor.shutdown(wait=False, cancel_futures=True)
        if running_futures:
            concurrent.futures.wait(running_futures, timeout=timeout)
        self.field_cache.clear()
        self.cache.clear()
