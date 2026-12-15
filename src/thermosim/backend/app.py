"""FastAPI application factory, lifespan manager, CORS, and structured error handlers."""

from __future__ import annotations

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api import router
from .core import BackendRuntime, BackendSettings
from .schemas import ErrorDetail, ErrorResponse
from .services import BackendError, SimulationManager


def create_app(settings: BackendSettings | None = None) -> FastAPI:
    """Create configured FastAPI app bound to a managed BackendRuntime and SimulationManager."""
    cfg = settings or BackendSettings()

    @asynccontextmanager
    async def lifespan(app_inst: FastAPI):
        runtime = BackendRuntime(cfg)
        app_inst.state.runtime = runtime
        app_inst.state.manager = SimulationManager(runtime)
        try:
            yield
        finally:
            runtime.shutdown()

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


app = create_app()
