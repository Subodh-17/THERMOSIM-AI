"""The Cloud API's own CPU solver: small reference runs, one at a time, with no GPU worker and no PyTorch."""

from __future__ import annotations

import concurrent.futures
from concurrent.futures import Future, ThreadPoolExecutor
import dataclasses
import logging
import threading
from typing import TYPE_CHECKING, Any

from .artifacts import build_attempt_object_key, serialize_npz_uncompressed_bytes
from .auth import AuthenticatedWorker
from .core import BackendError, BackendRuntime
from .hybrid_repo import SERVER_WORKER_ID
from .schemas import SimulationRunRequest, WorkerCompleteRequest, WorkerFailRequest
from .services import SimulationManager, completion_snapshot_json

if TYPE_CHECKING:
    from .hybrid_service import HybridSimulationService

log = logging.getLogger("thermosim.backend.server_solver")

_HEARTBEAT_S = 5.0


class ServerSolver:
    """Claims the server's queued runs and solves them with the same code the GPU worker uses."""

    def __init__(self, svc: HybridSimulationService) -> None:
        self._svc = svc
        self._worker = AuthenticatedWorker(worker_id=SERVER_WORKER_ID, status="active")
        settings = dataclasses.replace(
            svc.settings,
            deployment_mode="worker",
            bind_host="127.0.0.1",
            max_workers=1,
            job_timeout_s=svc.settings.server_solver_timeout_s,
        )
        self._manager = SimulationManager(BackendRuntime(settings), store=None)
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="thermosim-server-solver")
        self._stop = threading.Event()
        self._last: Future[None] | None = None

    def ensure_registered(self) -> None:
        """The jobs table needs a worker row to point at. Its key is not a key, so nobody can sign requests with it."""
        row = self._svc.repo.get_worker(SERVER_WORKER_ID) or self._svc.repo.register_worker(
            worker_id=SERVER_WORKER_ID,
            display_name="Cloud API (CPU reference solver)",
            public_key_pem="none: runs inside the API and signs nothing",
            initial_status="active",
        )
        if row["status"] != "active":
            raise BackendError(503, "server_solver_off", "Solving on the server is turned off at the moment.")

    def wake(self) -> None:
        """Solve whatever is queued. Safe to call at any time: extra calls find an empty queue."""
        try:
            self._last = self._pool.submit(self._drain)
        except RuntimeError as exc:
            log.info("the queue was not started (%s)", type(exc).__name__)  # shutting down: the next process takes the queue

    def shutdown(self) -> None:
        """Stop without reporting: the lease runs out and the next process finishes the run."""
        self._stop.set()
        self._pool.shutdown(wait=False, cancel_futures=True)
        self._manager.shutdown()
        if self._last is not None:
            concurrent.futures.wait([self._last], timeout=self._svc.settings.shutdown_grace_s)

    def _drain(self) -> None:
        try:
            worker = self._svc.repo.get_worker(SERVER_WORKER_ID)
            if worker is None or worker["status"] != "active":
                return
            while not self._stop.is_set():
                job = self._svc.repo.claim_next_job(SERVER_WORKER_ID, lease_s=self._svc.settings.worker_lease_s)
                if job is None:
                    return
                self._run(job)
        except Exception:
            log.exception("server_solver_queue_error")

    def _heartbeat(self, sim_id: str, attempt: int) -> bool:
        """Renew the lease; return whether the user asked to cancel."""
        try:
            return bool(
                self._svc.repo.record_heartbeat(
                    worker_id=SERVER_WORKER_ID,
                    cuda_available=False,
                    gpu_name=None,
                    vram_total_mb=None,
                    checkpoint_hashes={},
                    checkpoints_valid=False,
                    active_job_id=sim_id,
                    active_attempt=attempt,
                    stage="solving_reference",
                    lease_s=self._svc.settings.worker_lease_s,
                )["cancel_requested"]
            )
        except Exception:
            log.warning("server_solver_heartbeat_failed job_id=%s", sim_id, exc_info=True)
            return False

    def _run(self, job: dict[str, Any]) -> None:
        sim_id, attempt = str(job["simulation_id"]), int(job["attempt"])
        local_id: str | None = None
        try:
            if self._svc.settings.server_solver_max_points == 0:
                raise BackendError(503, "server_solver_off", "Solving on the server was turned off before this run started.")
            local_id = self._manager.submit_simulation(SimulationRunRequest.model_validate(job["request_json"])).simulation_id
            local = self._manager._jobs[local_id]
            while True:
                if self._heartbeat(sim_id, attempt):
                    self._manager.cancel_simulation(local_id)
                if local.done_event.wait(_HEARTBEAT_S):
                    break
            if self._stop.is_set():
                return
            if local.status != "completed" or local.metadata is None:
                err = local.error
                raise BackendError(500, err.code if err else "execution_failed", err.message if err else "The run failed on the server.")
            with self._manager.runtime.field_cache.borrow(local_id) as snap:
                raw, sha256_hex, size = serialize_npz_uncompressed_bytes(x=snap.x, y=snap.y, t=snap.t, T_field=snap.T_field)
            settings = self._svc.settings
            object_key = build_attempt_object_key(str(job["owner_sub"]), sim_id, attempt)
            row = self._svc.repo.get_job_for_worker(sim_id, SERVER_WORKER_ID)
            if row is not None:
                self._svc.remove_earlier_upload(row, attempt)
            self._svc.repo.mark_uploading(
                simulation_id=sim_id,
                worker_id=SERVER_WORKER_ID,
                attempt=attempt,
                object_key=object_key,
                lease_s=settings.worker_lease_s + 30.0,  # storage may take its full 30 s timeout
                reserved_bytes=size,
                max_storage_bytes=settings.max_storage_bytes,
                max_user_storage_bytes=settings.max_user_storage_bytes,
            )
            self._svc.artifact_store.put_object(object_key, raw, sha256_hex=sha256_hex)
            # The same checks a workstation's result goes through: schema, trust policy, size, checksum and shape.
            self._svc.worker_complete_job(
                self._worker,
                sim_id,
                WorkerCompleteRequest(
                    attempt=attempt,
                    result_sha256=sha256_hex,
                    result_bytes=size,
                    execution_time_s=float(local.execution_time_s or 0.0),
                    validation_status=local.validation_status,
                    validation_label=local.validation_label,
                    scientifically_validated=local.scientifically_validated,
                    metadata_json=local.metadata.model_dump(mode="json"),
                    snapshot_json=completion_snapshot_json(local),
                ),
            )
            log.info("server_solver_job_completed job_id=%s attempt=%d bytes=%d", sim_id, attempt, size)
        except Exception as exc:
            code, message = (exc.code, exc.message) if isinstance(exc, BackendError) else ("execution_failed", "The run failed on the server.")
            log.warning("server_solver_job_failed job_id=%s code=%s", sim_id, code, exc_info=not isinstance(exc, BackendError))
            try:
                self._svc.worker_fail_job(
                    self._worker, sim_id, WorkerFailRequest(attempt=attempt, error_code=code[:64], error_message=message[:512])
                )
            except BackendError as fail_exc:
                log.warning("server_solver_fail_not_recorded job_id=%s code=%s", sim_id, fail_exc.code)
        finally:
            if local_id is not None:
                self._manager.runtime.field_cache.remove_many([local_id])
                with self._manager._jobs_lock:
                    self._manager._jobs.pop(local_id, None)
