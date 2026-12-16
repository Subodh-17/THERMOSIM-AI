"""FastAPI application factory, lifespan manager, CORS, and structured error handlers."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from contextlib import asynccontextmanager
from dataclasses import replace
import inspect
import logging
import os
import sys
import time
from typing import Any
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import torch

from .api import router
from .core import (
    BackendRuntime,
    BackendSettings,
    is_loopback_host,
    parse_allow_remote_env,
    validate_bind_host,
)
from .schemas import ErrorDetail, ErrorResponse
from .services import BackendError, SimulationManager
from .store import JobStore

log = logging.getLogger("thermosim.backend")


def _detect_uvicorn_server_config() -> Any | None:
    """Inspect active frames for a Uvicorn Server/LifespanOn Config, if launched via Uvicorn."""
    frame = inspect.currentframe()
    try:
        depth = 0
        while frame is not None and depth < 32:
            self_obj = frame.f_locals.get("self")
            cfg_obj = getattr(self_obj, "config", None) if self_obj is not None else None
            if (
                cfg_obj is not None
                and hasattr(cfg_obj, "host")
                and hasattr(cfg_obj, "port")
                and hasattr(cfg_obj, "uds")
                and hasattr(cfg_obj, "fd")
                and type(cfg_obj).__module__.startswith("uvicorn")
            ):
                return cfg_obj
            frame = frame.f_back
            depth += 1
    finally:
        del frame
    return None


def _configure_backend_logging(level_name: str) -> None:
    """Attach a single StreamHandler to thermosim.backend when launched outside root logging."""
    log.setLevel(getattr(logging, level_name))
    if any(getattr(h, "_thermosim_backend_handler", False) for h in log.handlers):
        return
    root_has_stream = any(isinstance(h, logging.StreamHandler) for h in logging.getLogger().handlers)
    if not log.handlers and not root_has_stream:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))
        handler._thermosim_backend_handler = True  # type: ignore[attr-defined]
        log.addHandler(handler)


def create_app(settings: BackendSettings | None = None) -> FastAPI:
    """Create configured FastAPI app bound to a managed BackendRuntime and SimulationManager."""
    cfg = settings or BackendSettings()

    @asynccontextmanager
    async def lifespan(app_inst: FastAPI):
        _configure_backend_logging(cfg.log_level)
        allow_remote_effective = cfg.allow_remote or parse_allow_remote_env(os.environ.get("THERMOSIM_ALLOW_REMOTE"))
        effective_bind_host = validate_bind_host(
            cfg.bind_host,
            allow_remote=allow_remote_effective,
            source="bind_host",
        )
        uv_cfg = _detect_uvicorn_server_config()
        if uv_cfg is not None and getattr(uv_cfg, "uds", None) is None and getattr(uv_cfg, "fd", None) is None:
            try:
                effective_bind_host = validate_bind_host(
                    str(uv_cfg.host),
                    allow_remote=allow_remote_effective,
                    source="uvicorn Server host",
                )
            except ValueError as exc:
                log.error("bind_guard_blocked error=%s", exc)
                raise

        if not is_loopback_host(effective_bind_host):
            log.warning(
                "remote_bind_enabled host=%s allow_remote=True — THERMOSIM AI exposes an unauthenticated "
                "compute API; deploy behind TLS termination, authentication, and firewall controls.",
                effective_bind_host,
            )

        if cfg.torch_threads is not None:
            torch.set_num_threads(cfg.torch_threads)
        store: JobStore | None = None
        recovered_interrupted = 0
        if cfg.runs_dir is not None:
            store = JobStore.open(cfg.runs_dir)
        try:
            if store is not None:
                rec = store.recover()
                recovered_interrupted = rec["recovered_interrupted"]
                if recovered_interrupted or rec["orphans_removed"]:
                    log.warning(
                        "store_recovery recovered_interrupted=%d orphans_removed=%d runs_dir=%s",
                        recovered_interrupted,
                        rec["orphans_removed"],
                        str(cfg.runs_dir),
                    )
            runtime = BackendRuntime(cfg)
            manager = SimulationManager(
                runtime,
                store=store,
                recovered_interrupted_jobs=recovered_interrupted,
            )
        except BaseException:
            # Release the single-instance lock if startup fails after the store opened (Package 3 L-4).
            if store is not None:
                store.close()
            raise
        app_inst.state.runtime = runtime
        app_inst.state.manager = manager
        log.info(
            "backend_startup app_name=%r version=%s bind_host=%s allow_remote=%s runs_dir=%s outputs_dir=%s max_workers=%d max_queued_jobs=%d max_concurrent_compares=%d max_stored_jobs=%d max_job_history=%d job_timeout_s=%.1f shutdown_grace_s=%.1f torch_threads=%s log_level=%s recovered_interrupted_jobs=%d",
            cfg.app_name,
            cfg.app_version,
            effective_bind_host,
            allow_remote_effective,
            str(cfg.runs_dir) if cfg.runs_dir is not None else "disabled",
            str(cfg.outputs_dir),
            cfg.max_workers,
            cfg.max_queued_jobs,
            cfg.max_concurrent_compares,
            cfg.max_stored_jobs,
            cfg.max_job_history,
            cfg.job_timeout_s,
            cfg.shutdown_grace_s,
            cfg.torch_threads,
            cfg.log_level,
            recovered_interrupted,
        )
        try:
            yield
        finally:
            t_app_sd0 = time.perf_counter()
            log.info("backend_shutdown_started")
            try:
                try:
                    manager.shutdown()
                finally:
                    runtime.shutdown()
            finally:
                if store is not None:
                    store.close()
                log.info(
                    "backend_shutdown_completed duration_s=%.6f store_closed=%s",
                    time.perf_counter() - t_app_sd0,
                    store is not None,
                )

    app_inst = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description=(
            "FastAPI scientific backend exposing THERMOSIM AI validated HeatPINN, StepLiftedHeatPINN, "
            "analytical/Crank-Nicolson reference solvers, and First-Law energy conservation auditing."
        ),
        lifespan=lifespan,
    )

    app_inst.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["X-ThermoSim-Encoding"],
    )

    @app_inst.exception_handler(BackendError)
    async def _backend_error_handler(_req: Request, exc: BackendError) -> JSONResponse:
        body = ErrorResponse(error=ErrorDetail(code=exc.code, message=exc.message, details=exc.details))
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    @app_inst.exception_handler(RequestValidationError)
    async def _validation_error_handler(_req: Request, exc: RequestValidationError) -> JSONResponse:
        body = ErrorResponse(
            error=ErrorDetail(
                code="request_validation_error",
                message="Invalid request parameters.",
                details=jsonable_encoder(exc.errors()),
            )
        )
        return JSONResponse(status_code=422, content=body.model_dump())

    @app_inst.exception_handler(Exception)
    async def _unhandled_error_handler(_req: Request, exc: Exception) -> JSONResponse:
        log.exception(
            "unhandled_exception method=%s path=%s exc_type=%s",
            _req.method,
            _req.url.path,
            type(exc).__name__,
        )
        body = ErrorResponse(
            error=ErrorDetail(
                code="internal_server_error",
                message="An unexpected internal server error occurred.",
                details=type(exc).__name__,
            )
        )
        return JSONResponse(status_code=500, content=body.model_dump())

    app_inst.include_router(router)
    return app_inst


def serve(
    *,
    host: str | None = None,
    port: int = 8000,
    log_level: str | None = None,
    settings: BackendSettings | None = None,
) -> None:
    """Validate bind safety early and run Uvicorn server for THERMOSIM AI backend."""
    if not isinstance(port, int) or isinstance(port, bool) or not (1 <= port <= 65535):
        raise ValueError(f"port must be an integer in [1, 65535], got {port!r}.")

    cfg = settings or BackendSettings.from_env()
    target_host = cfg.bind_host if host is None else validate_bind_host(host, allow_remote=cfg.allow_remote, source="--host")
    effective_log_level = cfg.log_level if log_level is None else log_level.strip().upper()
    effective_cfg = replace(cfg, bind_host=target_host, log_level=effective_log_level)

    import uvicorn

    app_inst = create_app(effective_cfg)
    uvicorn.run(
        app_inst,
        host=target_host,
        port=port,
        log_level=effective_cfg.log_level.lower(),
    )


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint (`python -m thermosim.backend`) defaulting safely to 127.0.0.1:8000."""
    parser = argparse.ArgumentParser(
        prog="python -m thermosim.backend",
        description="Launch the THERMOSIM AI scientific FastAPI server (loopback-only by default).",
    )
    parser.add_argument(
        "--host",
        default=None,
        help="Bind host (defaults to THERMOSIM_HOST or 127.0.0.1). Non-loopback hosts require THERMOSIM_ALLOW_REMOTE=1.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="TCP listen port (defaults to THERMOSIM_PORT or 8000).",
    )
    parser.add_argument(
        "--log-level",
        default=None,
        help="Backend log level (DEBUG, INFO, WARNING, ERROR, CRITICAL).",
    )
    ns = parser.parse_args(list(argv) if argv is not None else None)

    try:
        if ns.port is not None:
            port = ns.port
        else:
            raw_port = os.environ.get("THERMOSIM_PORT")
            if raw_port is None:
                port = 8000
            else:
                s_port = raw_port.strip()
                if not s_port:
                    raise ValueError("THERMOSIM_PORT must be an integer in [1, 65535] when set.")
                try:
                    port = int(s_port)
                except ValueError as exc:
                    raise ValueError("THERMOSIM_PORT must be an integer in [1, 65535].") from exc

        serve(host=ns.host, port=port, log_level=ns.log_level)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 0


app = create_app(BackendSettings.from_env())
