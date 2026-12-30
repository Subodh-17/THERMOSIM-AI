"""Outbound-only GPU execution worker reusing verified local scientific SimulationManager."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import logging
from pathlib import Path
import threading
import time
from typing import Any, Callable

from thermosim.backend.artifacts import MAX_ARTIFACT_BYTES, serialize_npz_uncompressed_bytes
from thermosim.backend.core import CANONICAL_CHECKPOINT_CASES, BackendRuntime, BackendSettings
from thermosim.backend.schemas import SimulationRunRequest
from thermosim.backend.services import SimulationManager, completion_snapshot_json

from .client import WorkerAPIClient, WorkerAPIError

log = logging.getLogger("thermosim.worker")


@dataclass(frozen=True)
class WorkerConfig:
    """Configuration for outbound-only Zone 3 RTX 5070 worker."""

    worker_id: str
    cloud_api_url: str
    outputs_dir: Path
    heartbeat_interval_s: float = 10.0
    poll_interval_s: float = 2.0
    max_concurrent_jobs: int = 1
    job_timeout_s: float = 120.0

    def __post_init__(self) -> None:
        if self.max_concurrent_jobs != 1:
            raise ValueError("The GPU worker runs one job at a time: max_concurrent_jobs must be 1.")
        if self.heartbeat_interval_s <= 0 or self.poll_interval_s <= 0:
            raise ValueError("Intervals must be > 0.")


def compute_canonical_checkpoint_hashes(outputs_dir: Path) -> dict[str, str]:
    """Compute SHA-256 digests of canonical model.pt checkpoints in outputs_dir."""
    out: dict[str, str] = {}
    root = Path(outputs_dir).resolve()
    for cid in sorted(CANONICAL_CHECKPOINT_CASES):
        pt = root / cid / "model.pt"
        if pt.is_file():
            out[cid] = hashlib.sha256(pt.read_bytes()).hexdigest()
    return out


def probe_local_cuda() -> tuple[bool, str | None, int | None]:
    """Probe local PyTorch CUDA availability, GPU device name, and total VRAM [MB]."""
    import torch

    if not torch.cuda.is_available():
        return False, None, None
    props = torch.cuda.get_device_properties(0)
    vram_mb = int(props.total_memory // (1024 * 1024))
    return True, str(props.name), vram_mb


UPLOAD_MAX_TRIES = 3


def upload_with_fresh_urls(
    client: WorkerAPIClient,
    *,
    simulation_id: str,
    attempt: int,
    result_bytes: int,
    result_sha256: str,
    npz_bytes: bytes,
    max_tries: int = UPLOAD_MAX_TRIES,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Upload with a fresh presigned URL for every try (IR-MED-01); return the number of tries used.

    The URL lives no longer than the lease (L1), so a URL is never reused. Re-requesting a URL for the same
    attempt targets the same object key and re-sets (not adds) the quota reservation, so retries cannot
    duplicate the artifact or double-count storage. Permanent rejections and API errors are raised at once, except that
    the file of an earlier attempt could not be deleted yet: that is asked again.
    """
    last: WorkerAPIError | None = None
    for try_idx in range(max_tries):
        try:
            up = client.request_upload_url(simulation_id, attempt=attempt, result_bytes=result_bytes, result_sha256=result_sha256)
        except WorkerAPIError as exc:
            if exc.code != "earlier_upload_not_removed" or try_idx == max_tries - 1:
                raise
            sleep(2.0 * (try_idx + 1))
            continue
        ttl = float(up.get("expires_in_s") or 0)
        expires_at = time.monotonic() + ttl if ttl > 0 else None
        try:
            client.upload_presigned_npz(up["put_url"], up["headers"], npz_bytes, expires_at=expires_at)
            return try_idx + 1
        except WorkerAPIError as exc:
            if exc.code != "artifact_upload_failed":
                raise
            last = exc
            log.warning("artifact_upload_retry_fresh_url simulation_id=%s try=%d reason=%s", simulation_id, try_idx + 1, exc.message)
            if try_idx < max_tries - 1:
                sleep(0.5 * (try_idx + 1))
    assert last is not None
    raise WorkerAPIError(502, "artifact_upload_failed", f"Upload failed after {max_tries} tries, each with a fresh URL: {last.message}")


class WorkerRunner:
    """Single-job outbound GPU worker loop with cooperative heartbeats and graceful shutdown."""

    def __init__(
        self,
        *,
        config: WorkerConfig,
        client: WorkerAPIClient,
        local_manager: SimulationManager | None = None,
    ) -> None:
        self.config = config
        self.client = client
        self.checkpoint_hashes = compute_canonical_checkpoint_hashes(config.outputs_dir)
        self.cuda_available, self.gpu_name, self.vram_total_mb = probe_local_cuda()
        self._owns_manager = local_manager is None
        if local_manager is not None:
            self._manager = local_manager
        else:
            # Force single-worker ephemeral runtime (never stores unrequested sqlite history on worker)
            settings = BackendSettings(
                deployment_mode="worker",
                outputs_dir=config.outputs_dir,
                runs_dir=None,
                max_workers=1,
                job_timeout_s=config.job_timeout_s,
                max_result_cache_mb=128.0,
            )
            self._manager = SimulationManager(BackendRuntime(settings), store=None)
        self.stop_event = threading.Event()
        self._active_lock = threading.Lock()
        self._active_remote_id: str | None = None
        self._active_attempt: int | None = None
        self._active_local_id: str | None = None
        self._active_stage: str = "idle"

    def close(self) -> None:
        self.stop_event.set()
        if self._owns_manager:
            self._manager.shutdown()
            self._manager.runtime.shutdown()
        torch_mod = __import__("sys").modules.get("torch")
        if torch_mod is not None and torch_mod.cuda.is_available():
            torch_mod.cuda.empty_cache()

    def send_heartbeat(self) -> dict[str, Any]:
        with self._active_lock:
            remote_id = self._active_remote_id
            attempt = self._active_attempt
            local_id = self._active_local_id
            stage = self._active_stage
        if local_id is not None:
            with self._manager._jobs_lock:
                ljob = self._manager._jobs.get(local_id)
                if ljob is not None:
                    stage = ljob.stage
        res = self.client.heartbeat(
            cuda_available=self.cuda_available,
            gpu_name=self.gpu_name,
            vram_total_mb=self.vram_total_mb,
            checkpoint_hashes=self.checkpoint_hashes,
            active_job_id=remote_id,
            active_attempt=attempt,
            stage=stage,
        )
        if res.get("cancel_requested") and local_id is not None:
            try:
                self._manager.cancel_simulation(local_id)
            except Exception as exc:
                log.warning("worker_cancel_failed job_id=%s err=%s", remote_id, type(exc).__name__)
        return res

    def _run_claimed_job(self, claimed: dict[str, Any]) -> None:
        remote_id = str(claimed["simulation_id"])
        attempt = int(claimed["attempt"])
        local_id: str | None = None
        stop_hb = threading.Event()
        hb_thread: threading.Thread | None = None

        try:
            req = SimulationRunRequest.model_validate(claimed["request_json"])
            req_local = req.model_copy(update={"wait_for_completion": False})

            local_status = self._manager.submit_simulation(req_local)
            local_id = local_status.simulation_id
            with self._active_lock:
                self._active_remote_id = remote_id
                self._active_attempt = attempt
                self._active_local_id = local_id
                self._active_stage = "preparing"

            # Immediately transition DB state from 'claimed' -> 'running' (fast-job safe)
            try:
                self.send_heartbeat()
            except Exception as exc:
                log.warning("worker_initial_heartbeat_failed job_id=%s err=%s", remote_id, type(exc).__name__)

            def _hb_loop() -> None:
                while not stop_hb.wait(self.config.heartbeat_interval_s):
                    if self.stop_event.is_set():
                        try:
                            if local_id is not None:
                                self._manager.cancel_simulation(local_id)
                        except Exception as exc:
                            log.warning("worker_cancel_failed job_id=%s err=%s", remote_id, type(exc).__name__)
                        break
                    try:
                        self.send_heartbeat()
                    except WorkerAPIError as api_err:
                        if api_err.status_code in (403, 409):
                            try:
                                if local_id is not None:
                                    self._manager.cancel_simulation(local_id)
                            except Exception as exc:
                                log.warning("worker_cancel_failed job_id=%s err=%s", remote_id, type(exc).__name__)
                            break
                        log.warning("worker_heartbeat_rejected job_id=%s status=%d", remote_id, api_err.status_code)
                    except Exception as exc:  # the next beat tries again; three missed beats lose the lease
                        log.warning("worker_heartbeat_failed job_id=%s err=%s", remote_id, type(exc).__name__)

            hb_thread = threading.Thread(target=_hb_loop, name=f"worker-hb-{remote_id}", daemon=True)
            hb_thread.start()

            with self._manager._jobs_lock:
                ljob = self._manager._jobs[local_id]
            while not ljob.done_event.wait(timeout=0.1):
                if self.stop_event.is_set():
                    try:
                        self._manager.cancel_simulation(local_id)
                    except Exception as exc:
                        log.warning("worker_cancel_failed job_id=%s err=%s", remote_id, type(exc).__name__)

            # Keep heartbeating (lease renewal) through serialization, upload and /complete: a 32 MiB upload on a
            # home uplink can outlast the 30 s lease. The `finally` below stops it.
            with self._active_lock:
                self._active_local_id = None
                self._active_stage = "uploading"

            if ljob.status == "cancelled":
                self.client.fail_job(
                    remote_id,
                    attempt=attempt,
                    error_code="simulation_cancelled",
                    error_message="Simulation cancelled by request or shutdown.",
                    execution_time_s=ljob.execution_time_s,
                    cancelled=True,
                )
                return

            if ljob.status != "completed" or ljob.metadata is None:
                err_code = ljob.error.code if ljob.error else "worker_execution_failed"
                err_msg = ljob.error.message if ljob.error else "Simulation failed on GPU worker."
                self.client.fail_job(
                    remote_id,
                    attempt=attempt,
                    error_code=err_code,
                    error_message=err_msg,
                    execution_time_s=ljob.execution_time_s,
                    cancelled=False,
                )
                return

            with self._manager.runtime.field_cache.borrow(local_id) as snap:
                npz_bytes, sha256_hex, size_bytes = serialize_npz_uncompressed_bytes(
                    x=snap.x,
                    y=snap.y,
                    t=snap.t,
                    T_field=snap.T_field,
                )
            if size_bytes > MAX_ARTIFACT_BYTES:
                self.client.fail_job(
                    remote_id,
                    attempt=attempt,
                    error_code="artifact_too_large",
                    error_message=f"Serialized artifact ({size_bytes} B) exceeds 32 MiB limit.",
                    execution_time_s=ljob.execution_time_s,
                )
                return

            meta_json = ljob.metadata.model_dump(mode="json")
            meta_json["simulation_id"] = remote_id
            snap_json = completion_snapshot_json(ljob)

            upload_with_fresh_urls(
                self.client,
                simulation_id=remote_id,
                attempt=attempt,
                result_bytes=size_bytes,
                result_sha256=sha256_hex,
                npz_bytes=npz_bytes,
            )
            for comp_attempt in range(3):
                try:
                    self.client.complete_job(
                        remote_id,
                        attempt=attempt,
                        result_sha256=sha256_hex,
                        result_bytes=size_bytes,
                        execution_time_s=float(ljob.execution_time_s or 0.0),
                        validation_status=ljob.validation_status,
                        validation_label=ljob.validation_label,
                        scientifically_validated=bool(ljob.scientifically_validated),
                        metadata_json=meta_json,
                        snapshot_json=snap_json,
                    )
                    break
                except WorkerAPIError as comp_exc:
                    if comp_exc.status_code in (500, 502, 503, 504) and comp_attempt < 2:
                        time.sleep(0.25 * (comp_attempt + 1))
                        continue
                    raise
            log.info("worker_job_committed job_id=%s attempt=%d bytes=%d", remote_id, attempt, size_bytes)
        except WorkerAPIError as exc:
            log.warning("worker_job_api_rejected job_id=%s code=%s status=%d", remote_id, exc.code, exc.status_code)
            if exc.status_code not in (409, 403):
                try:
                    self.client.fail_job(
                        remote_id,
                        attempt=attempt,
                        error_code=exc.code,
                        error_message=exc.message,
                    )
                except Exception as report_exc:
                    log.warning("worker_fail_report_not_sent job_id=%s err=%s", remote_id, type(report_exc).__name__)
        except Exception as exc:
            log.warning("worker_job_exception job_id=%s err_type=%s", remote_id, type(exc).__name__)
            try:
                self.client.fail_job(
                    remote_id,
                    attempt=attempt,
                    error_code="worker_execution_error",
                    error_message=f"Worker execution failed ({type(exc).__name__}).",
                )
            except Exception as report_exc:
                log.warning("worker_fail_report_not_sent job_id=%s err=%s", remote_id, type(report_exc).__name__)
        finally:
            stop_hb.set()
            if hb_thread is not None and hb_thread.is_alive():
                hb_thread.join(timeout=2.0)
            with self._active_lock:
                self._active_remote_id = None
                self._active_attempt = None
                self._active_local_id = None
                self._active_stage = "idle"
            if local_id is not None:
                self._manager.runtime.field_cache.remove_many([local_id])
                with self._manager._jobs_lock:
                    self._manager._jobs.pop(local_id, None)

    def run_once(self) -> bool:
        """Send one heartbeat, attempt to claim at most one job, and execute it cleanly."""
        self.send_heartbeat()
        job = self.client.claim_job()
        if job is None:
            return False
        self._run_claimed_job(job)
        return True

    def run_forever(self, *, max_iterations: int | None = None) -> None:
        """Main outbound poll loop cleanly respecting stop_event."""
        iters = 0
        while not self.stop_event.is_set():
            if max_iterations is not None and iters >= max_iterations:
                break
            iters += 1
            try:
                ran = self.run_once()
                if not ran:
                    self.stop_event.wait(timeout=self.config.poll_interval_s)
            except WorkerAPIError as exc:
                log.warning("worker_poll_rejected code=%s status=%d", exc.code, exc.status_code)
                self.stop_event.wait(timeout=self.config.poll_interval_s)
            except Exception as exc:
                log.warning("worker_poll_error err_type=%s", type(exc).__name__)
                self.stop_event.wait(timeout=self.config.poll_interval_s)
