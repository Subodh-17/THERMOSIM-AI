"""FastAPI application factory, lifespan manager, CORS, and structured error handlers."""

from __future__ import annotations

from contextlib import asynccontextmanager
import logging
import time
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import torch

from .api import router
from .core import BackendRuntime, BackendSettings
from .schemas import ErrorDetail, ErrorResponse
from .services import BackendError, SimulationManager
from .store import JobStore

log = logging.getLogger("thermosim.backend")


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
        if cfg.torch_threads is not None:
            torch.set_num_threads(cfg.torch_threads)
        store: JobStore | None = None
        recovered_interrupted = 0
        if cfg.runs_dir is not None:
            store = JobStore.open(cfg.runs_dir)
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
        app_inst.state.runtime = runtime
        app_inst.state.manager = manager
        log.info(
            "backend_startup app_name=%r version=%s runs_dir=%s outputs_dir=%s max_workers=%d max_queued_jobs=%d max_concurrent_compares=%d max_stored_jobs=%d max_job_history=%d job_timeout_s=%.1f shutdown_grace_s=%.1f torch_threads=%s log_level=%s recovered_interrupted_jobs=%d",
            cfg.app_name,
            cfg.app_version,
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


app = create_app(BackendSettings.from_env())
