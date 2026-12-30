"""FastAPI route definitions for THERMOSIM AI backend."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import functools
import logging
from typing import Any, Callable, Literal, TypeVar
from fastapi import APIRouter, Depends, Query, Request, Response

log = logging.getLogger("thermosim.backend")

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

from .binary_protocol import DTypeName
from .schemas import (
    CaseDetailResponse,
    CaseSummaryResponse,
    CompareRequest,
    CompareResponse,
    HealthResponse,
    SimulationListResponse,
    SimulationMetadataResponse,
    SimulationResultsResponse,
    SimulationRunRequest,
    SimulationStatusResponse,
    SystemInfoResponse,
)
from .services import BackendError, SimulationManager

router = APIRouter(prefix="/api", tags=["THERMOSIM AI"])


def get_manager(request: Request) -> SimulationManager:
    return request.app.state.manager


@router.get("/health", response_model=HealthResponse, summary="Backend health & queue telemetry")
async def get_health(manager: SimulationManager = Depends(get_manager)) -> HealthResponse:
    return await _run_in_pool(manager.runtime.telemetry_executor, manager.health)


@router.get("/health/live", summary="Process liveness probe")
async def get_health_live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/system/info", response_model=SystemInfoResponse, summary="Compute capability & resource bounds")
async def get_system_info(manager: SimulationManager = Depends(get_manager)) -> SystemInfoResponse:
    return await _run_in_pool(manager.runtime.telemetry_executor, manager.system_info)


@router.get("/simulations/cases", response_model=list[CaseSummaryResponse], summary="List canonical heat-transfer cases")
async def list_simulation_cases(manager: SimulationManager = Depends(get_manager)) -> list[CaseSummaryResponse]:
    return await _run_in_pool(manager.runtime.control_executor, manager.list_cases)


@router.get("/simulations", response_model=SimulationListResponse, summary="List paginated simulation history")
async def list_simulations(
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=2**31 - 1),
    manager: SimulationManager = Depends(get_manager),
) -> SimulationListResponse:
    return await _run_in_pool(manager.runtime.control_executor, manager.list_simulations, limit=limit, offset=offset)


@router.get("/simulations/cases/{case_id}", response_model=CaseDetailResponse, summary="Get canonical case specification & metrics")
async def get_simulation_case(case_id: str, manager: SimulationManager = Depends(get_manager)) -> CaseDetailResponse:
    return await _run_in_pool(manager.runtime.control_executor, manager.get_case, case_id)


@router.post("/simulations/run", response_model=SimulationStatusResponse, status_code=202, summary="Start validated PINN or reference simulation")
async def start_simulation(
    payload: SimulationRunRequest,
    manager: SimulationManager = Depends(get_manager),
) -> SimulationStatusResponse:
    wait_flag = payload.wait_for_completion
    # Submit non-blocking without holding event loop during worker execution
    req_dispatch = payload.model_copy(update={"wait_for_completion": False}) if wait_flag else payload
    status = await _run_in_pool(manager.runtime.control_executor, manager.submit_simulation, req_dispatch)
    if wait_flag:
        return await manager.wait_for(status.simulation_id)
    return status


@router.get("/simulations/{simulation_id}/status", response_model=SimulationStatusResponse, summary="Poll simulation execution status")
async def get_simulation_status(
    simulation_id: str,
    manager: SimulationManager = Depends(get_manager),
) -> SimulationStatusResponse:
    return await _run_in_pool(manager.runtime.control_executor, manager.get_status, simulation_id)


@router.post("/simulations/{simulation_id}/cancel", response_model=SimulationStatusResponse, summary="Request simulation cancellation")
async def cancel_simulation(
    simulation_id: str,
    manager: SimulationManager = Depends(get_manager),
) -> SimulationStatusResponse:
    return await _run_in_pool(manager.runtime.control_executor, manager.cancel_simulation, simulation_id)


@router.get("/simulations/{simulation_id}/metadata", response_model=SimulationMetadataResponse, summary="Get simulation scientific provenance & units")
async def get_simulation_metadata(
    simulation_id: str,
    manager: SimulationManager = Depends(get_manager),
) -> SimulationMetadataResponse:
    return await _run_in_pool(manager.runtime.control_executor, manager.get_metadata, simulation_id)


@router.get("/simulations/{simulation_id}/results", response_model=SimulationResultsResponse, summary="Retrieve temperature field, coordinates, and energy metrics")
async def get_simulation_results(
    simulation_id: str,
    t_stride: int = Query(default=1, ge=1, le=50, description="Temporal downsampling stride"),
    spatial_stride: int = Query(default=1, ge=1, le=20, description="Spatial downsampling stride"),
    auto_downsample: bool = Query(default=False, description="Automatically pick strides to fit max_response_points"),
    encoding: Literal["json", "binary"] = Query(default="json", description="Response encoding: nested JSON or TSIM v1 binary stream"),
    dtype: DTypeName = Query(default="float64", description="Binary tensor dtype when encoding=binary"),
    manager: SimulationManager = Depends(get_manager),
) -> SimulationResultsResponse | Response:
    if encoding == "binary":
        blob = await _run_in_pool(
            manager.runtime.data_executor,
            manager.get_results_binary,
            simulation_id,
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
        manager.runtime.data_executor,
        manager.get_results,
        simulation_id,
        t_stride,
        spatial_stride,
        auto_downsample,
    )


@router.post("/simulations/{simulation_id}/compare", response_model=CompareResponse, summary="Compare completed simulation against analytical or Crank-Nicolson reference")
async def compare_simulation(
    simulation_id: str,
    payload: CompareRequest | None = None,
    encoding: Literal["json", "binary"] = Query(default="json", description="Response encoding: nested JSON or TSIM v1 binary stream"),
    dtype: DTypeName = Query(default="float64", description="Binary tensor dtype when encoding=binary"),
    manager: SimulationManager = Depends(get_manager),
) -> CompareResponse | Response:
    req = payload or CompareRequest()
    if not manager.runtime.try_acquire_compare():
        log.warning(
            "compare_rejected reason=too_many_compares job_id=%s max_concurrent_compares=%d",
            simulation_id,
            manager.settings.max_concurrent_compares,
        )
        raise BackendError(
            429,
            "too_many_compares",
            f"Too many concurrent comparisons (max_concurrent_compares={manager.settings.max_concurrent_compares}).",
        )
    log.info(
        "compare_admitted job_id=%s solver=%s compares_in_flight=%d",
        simulation_id,
        req.reference_solver,
        manager.runtime.compares_in_flight,
    )
    try:
        if encoding == "binary":
            blob = await _run_in_pool(
                manager.runtime.data_executor, manager.compare_with_reference_binary, simulation_id, req, dtype
            )
            return Response(
                content=blob,
                media_type="application/octet-stream",
                headers={"X-ThermoSim-Encoding": f"tsim-v1-{dtype}"},
            )
        return await _run_in_pool(manager.runtime.data_executor, manager.compare_with_reference, simulation_id, req)
    finally:
        manager.runtime.release_compare()
