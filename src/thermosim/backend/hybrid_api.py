"""FastAPI hybrid router isolating OIDC user routes, admin routes, and signed worker endpoints."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import functools
from typing import Any, Callable, Literal, TypeVar

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse

from .auth import AuthenticatedUser, AuthenticatedWorker, require_role
from .binary_protocol import DTypeName
from .core import BackendError
from .hybrid_service import HybridSimulationService
from .schemas import (
    CaseDetailResponse,
    CaseSummaryResponse,
    CompareRequest,
    CompareResponse,
    HealthResponse,
    HybridReadinessResponse,
    SimulationListResponse,
    SimulationDeleteResponse,
    SimulationMetadataResponse,
    SimulationResultsResponse,
    SimulationRunRequest,
    SimulationStatusResponse,
    SystemInfoResponse,
    WorkerClaimResponse,
    WorkerCompleteRequest,
    WorkerFailRequest,
    WorkerHeartbeatRequest,
    WorkerHeartbeatResponse,
    WorkerRegisterRequest,
    WorkerUploadUrlRequest,
    WorkerUploadUrlResponse,
)

_T = TypeVar("_T")


async def _run_in_pool(
    pool: ThreadPoolExecutor,
    func: Callable[..., _T],
    *args: Any,
    **kwargs: Any,
) -> _T:
    loop = asyncio.get_running_loop()
    call = functools.partial(func, *args, **kwargs) if (args or kwargs) else func
    return await loop.run_in_executor(pool, call)


hybrid_router = APIRouter(prefix="/api", tags=["THERMOSIM AI Hybrid"])


def get_hybrid_service(request: Request) -> HybridSimulationService:
    return request.app.state.hybrid_service


def require_user(
    request: Request,
    authorization: str | None = Header(default=None),
    svc: HybridSimulationService = Depends(get_hybrid_service),
) -> AuthenticatedUser:
    # Strict plane isolation: reject worker signing headers on user routes
    if request.headers.get("x-worker-signature") or request.headers.get("x-worker-id"):
        raise BackendError(403, "forbidden", "Worker credentials cannot access user endpoints.")
    return svc.oidc_verifier.verify_bearer_header(authorization)


async def require_worker(
    request: Request,
    svc: HybridSimulationService = Depends(get_hybrid_service),
) -> AuthenticatedWorker:
    body = await request.body()
    headers = dict(request.headers.items())
    return await _run_in_pool(
        svc.runtime.control_executor,
        lambda: svc.worker_verifier.verify_request(
            headers=headers,
            method=request.method,
            path=request.url.path,
            body=body,
        ),
    )


# --- Public Read-Only Health, System Info & Canonical Catalog (ADR-032) ---


@hybrid_router.get("/health", response_model=HealthResponse)
async def get_health(svc: HybridSimulationService = Depends(get_hybrid_service)) -> HealthResponse:
    return await _run_in_pool(svc.runtime.telemetry_executor, svc.health)


@hybrid_router.get("/health/live")
async def get_health_live() -> dict[str, str]:
    return {"status": "ok"}


@hybrid_router.get("/health/ready", response_model=HybridReadinessResponse)
async def get_health_ready(svc: HybridSimulationService = Depends(get_hybrid_service)) -> JSONResponse:
    code, body = await _run_in_pool(svc.runtime.telemetry_executor, svc.readiness)
    return JSONResponse(status_code=code, content=body.model_dump())


@hybrid_router.get("/system/info", response_model=SystemInfoResponse)
async def get_system_info(svc: HybridSimulationService = Depends(get_hybrid_service)) -> SystemInfoResponse:
    return await _run_in_pool(svc.runtime.telemetry_executor, svc.system_info)


@hybrid_router.get("/simulations/cases", response_model=list[CaseSummaryResponse])
async def list_cases(svc: HybridSimulationService = Depends(get_hybrid_service)) -> list[CaseSummaryResponse]:
    return await _run_in_pool(svc.runtime.control_executor, svc.list_cases)


@hybrid_router.get("/simulations/cases/{case_id}", response_model=CaseDetailResponse)
async def get_case(case_id: str, svc: HybridSimulationService = Depends(get_hybrid_service)) -> CaseDetailResponse:
    return await _run_in_pool(svc.runtime.control_executor, svc.get_case, case_id)


# --- Authenticated User Compute, History & Artifact Plane ---


@hybrid_router.get("/simulations", response_model=SimulationListResponse)
async def list_simulations(
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=2**31 - 1),
    user: AuthenticatedUser = Depends(require_user),
    svc: HybridSimulationService = Depends(get_hybrid_service),
) -> SimulationListResponse:
    return await _run_in_pool(svc.runtime.control_executor, svc.list_simulations, user, limit=limit, offset=offset)


@hybrid_router.post("/simulations/run", response_model=SimulationStatusResponse, status_code=202)
async def run_simulation(
    payload: SimulationRunRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=128),
    user: AuthenticatedUser = Depends(require_user),
    svc: HybridSimulationService = Depends(get_hybrid_service),
) -> SimulationStatusResponse:
    return await _run_in_pool(
        svc.runtime.control_executor,
        svc.submit_simulation,
        payload,
        user,
        idempotency_key=idempotency_key,
    )


@hybrid_router.get("/simulations/{simulation_id}/status", response_model=SimulationStatusResponse)
async def get_status(
    simulation_id: str,
    user: AuthenticatedUser = Depends(require_user),
    svc: HybridSimulationService = Depends(get_hybrid_service),
) -> SimulationStatusResponse:
    return await _run_in_pool(svc.runtime.control_executor, svc.get_status, simulation_id, user)


@hybrid_router.post("/simulations/{simulation_id}/cancel", response_model=SimulationStatusResponse)
async def cancel_simulation(
    simulation_id: str,
    user: AuthenticatedUser = Depends(require_user),
    svc: HybridSimulationService = Depends(get_hybrid_service),
) -> SimulationStatusResponse:
    return await _run_in_pool(svc.runtime.control_executor, svc.cancel_simulation, simulation_id, user)


@hybrid_router.delete("/simulations/{simulation_id}", response_model=SimulationDeleteResponse)
async def delete_simulation(
    simulation_id: str,
    user: AuthenticatedUser = Depends(require_user),
    svc: HybridSimulationService = Depends(get_hybrid_service),
) -> SimulationDeleteResponse:
    return await _run_in_pool(svc.runtime.control_executor, svc.delete_simulation, simulation_id, user)


@hybrid_router.get("/simulations/{simulation_id}/metadata", response_model=SimulationMetadataResponse)
async def get_metadata(
    simulation_id: str,
    user: AuthenticatedUser = Depends(require_user),
    svc: HybridSimulationService = Depends(get_hybrid_service),
) -> SimulationMetadataResponse:
    return await _run_in_pool(svc.runtime.control_executor, svc.get_metadata, simulation_id, user)


@hybrid_router.get("/simulations/{simulation_id}/results", response_model=SimulationResultsResponse)
async def get_results(
    simulation_id: str,
    t_stride: int = Query(default=1, ge=1, le=50),
    spatial_stride: int = Query(default=1, ge=1, le=20),
    auto_downsample: bool = Query(default=False),
    encoding: Literal["json", "binary"] = Query(default="json"),
    dtype: DTypeName = Query(default="float64"),
    user: AuthenticatedUser = Depends(require_user),
    svc: HybridSimulationService = Depends(get_hybrid_service),
) -> SimulationResultsResponse | Response:
    if encoding == "binary":
        blob = await _run_in_pool(
            svc.runtime.data_executor,
            svc.get_results_binary,
            simulation_id,
            user,
            t_stride,
            spatial_stride,
            auto_downsample,
            dtype,
        )
        return Response(
            content=blob,
            media_type="application/octet-stream",
            headers={"X-ThermoSim-Encoding": f"tsim-v1-{dtype}"},
        )
    return await _run_in_pool(
        svc.runtime.data_executor,
        svc.get_results,
        simulation_id,
        user,
        t_stride,
        spatial_stride,
        auto_downsample,
    )


@hybrid_router.post("/simulations/{simulation_id}/compare", response_model=CompareResponse)
async def compare_simulation(
    simulation_id: str,
    payload: CompareRequest | None = None,
    encoding: Literal["json", "binary"] = Query(default="json"),
    dtype: DTypeName = Query(default="float64"),
    user: AuthenticatedUser = Depends(require_user),
    svc: HybridSimulationService = Depends(get_hybrid_service),
) -> CompareResponse | Response:
    req = payload or CompareRequest()
    if not svc.runtime.try_acquire_compare():
        raise BackendError(
            429,
            "too_many_compares",
            f"Too many concurrent comparisons (max_concurrent_compares={svc.settings.max_concurrent_compares}).",
        )
    try:
        if encoding == "binary":
            blob = await _run_in_pool(
                svc.runtime.data_executor,
                svc.compare_with_reference_binary,
                simulation_id,
                user,
                req,
                dtype,
            )
            return Response(
                content=blob,
                media_type="application/octet-stream",
                headers={"X-ThermoSim-Encoding": f"tsim-v1-{dtype}"},
            )
        return await _run_in_pool(
            svc.runtime.data_executor,
            svc.compare_with_reference,
            simulation_id,
            user,
            req,
        )
    finally:
        svc.runtime.release_compare()


# --- Admin Worker Enrollment / Revocation Plane (admin JWT required) ---


@hybrid_router.post("/admin/workers/register")
async def admin_register_worker(
    payload: WorkerRegisterRequest,
    user: AuthenticatedUser = Depends(require_user),
    svc: HybridSimulationService = Depends(get_hybrid_service),
) -> dict[str, Any]:
    require_role(user, ("admin",))
    return await _run_in_pool(
        svc.runtime.control_executor,
        lambda: svc.repo.register_worker(
            worker_id=payload.worker_id,
            display_name=payload.display_name,
            public_key_pem=payload.public_key_pem,
            initial_status="pending",
        ),
    )


@hybrid_router.post("/admin/workers/{worker_id}/{status}")
async def admin_set_worker_status(
    worker_id: str,
    status: Literal["pending", "active", "revoked"],
    user: AuthenticatedUser = Depends(require_user),
    svc: HybridSimulationService = Depends(get_hybrid_service),
) -> dict[str, Any]:
    require_role(user, ("admin",))
    return await _run_in_pool(svc.runtime.control_executor, svc.repo.set_worker_status, worker_id, status, user.sub)


# --- Internal Outbound-Worker Plane (/api/internal/workers/*, Ed25519 Signed Only) ---


@hybrid_router.post("/internal/workers/heartbeat", response_model=WorkerHeartbeatResponse)
async def worker_heartbeat(
    payload: WorkerHeartbeatRequest,
    worker: AuthenticatedWorker = Depends(require_worker),
    svc: HybridSimulationService = Depends(get_hybrid_service),
) -> WorkerHeartbeatResponse:
    return await _run_in_pool(svc.runtime.telemetry_executor, svc.worker_heartbeat, worker, payload)


@hybrid_router.post("/internal/workers/jobs/claim", response_model=WorkerClaimResponse)
async def worker_claim_job(
    worker: AuthenticatedWorker = Depends(require_worker),
    svc: HybridSimulationService = Depends(get_hybrid_service),
) -> WorkerClaimResponse:
    return await _run_in_pool(svc.runtime.control_executor, svc.worker_claim_job, worker)


@hybrid_router.post("/internal/workers/jobs/{simulation_id}/upload-url", response_model=WorkerUploadUrlResponse)
async def worker_upload_url(
    simulation_id: str,
    payload: WorkerUploadUrlRequest,
    worker: AuthenticatedWorker = Depends(require_worker),
    svc: HybridSimulationService = Depends(get_hybrid_service),
) -> WorkerUploadUrlResponse:
    return await _run_in_pool(svc.runtime.control_executor, svc.worker_upload_url, worker, simulation_id, payload)


@hybrid_router.post("/internal/workers/jobs/{simulation_id}/complete", response_model=SimulationStatusResponse)
async def worker_complete_job(
    simulation_id: str,
    payload: WorkerCompleteRequest,
    worker: AuthenticatedWorker = Depends(require_worker),
    svc: HybridSimulationService = Depends(get_hybrid_service),
) -> SimulationStatusResponse:
    return await _run_in_pool(svc.runtime.data_executor, svc.worker_complete_job, worker, simulation_id, payload)


@hybrid_router.post("/internal/workers/jobs/{simulation_id}/fail", response_model=SimulationStatusResponse)
async def worker_fail_job(
    simulation_id: str,
    payload: WorkerFailRequest,
    worker: AuthenticatedWorker = Depends(require_worker),
    svc: HybridSimulationService = Depends(get_hybrid_service),
) -> SimulationStatusResponse:
    return await _run_in_pool(svc.runtime.control_executor, svc.worker_fail_job, worker, simulation_id, payload)
