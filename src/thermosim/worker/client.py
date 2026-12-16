"""Strictly outbound HTTPS client for worker control-plane and presigned artifact PUTs."""

from __future__ import annotations

import json
from typing import Any, Callable
from urllib.parse import urlparse

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import httpx

from .crypto import sign_worker_request


class WorkerAPIError(RuntimeError):
    """Sanitized Cloud API error raised on non-2xx worker protocol responses."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(f"HTTP {status_code} ({code}): {message}")
        self.status_code = status_code
        self.code = code
        self.message = message


class WorkerAPIClient:
    """Outbound-only signed HTTP/HTTPS worker client (zero listening sockets)."""

    def __init__(
        self,
        *,
        base_url: str,
        worker_id: str,
        private_key: Ed25519PrivateKey,
        timeout_s: float = 30.0,
        client: httpx.Client | None = None,
        upload_put_fn: Callable[[str, dict[str, str], bytes], None] | None = None,
        now_fn: Callable[[], float] | None = None,
    ) -> None:
        parsed = urlparse(base_url.rstrip("/"))
        if parsed.scheme not in ("https", "http"):
            raise ValueError(f"Unsupported Cloud API URL scheme: {parsed.scheme!r}.")
        if parsed.scheme == "http" and parsed.hostname not in ("127.0.0.1", "localhost", "testserver"):
            raise ValueError("Non-loopback Cloud API base_url MUST use HTTPS.")
        self.base_url = base_url.rstrip("/")
        self.worker_id = worker_id
        self._private_key = private_key
        self._owns_client = client is None
        self._http = client or httpx.Client(base_url=self.base_url, timeout=float(timeout_s))
        self._upload_put_fn = upload_put_fn
        self._now_fn = now_fn

    def close(self) -> None:
        if self._owns_client:
            self._http.close()

    def _signed_post(self, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        body = json.dumps(payload or {}, separators=(",", ":")).encode("utf-8")
        # Path signed is the URL path relative to base_url origin
        base_path = urlparse(self.base_url).path.rstrip("/")
        full_path = f"{base_path}{path}"
        headers = {
            "Content-Type": "application/json",
            **sign_worker_request(
                worker_id=self.worker_id,
                private_key=self._private_key,
                method="POST",
                path=full_path,
                body=body,
                now_fn=self._now_fn,
            ),
        }
        url = path if self._http.base_url else f"{self.base_url}{path}"
        resp = self._http.post(url, content=body, headers=headers)
        if resp.status_code >= 400:
            code = "api_error"
            msg = f"Status {resp.status_code}"
            try:
                err = resp.json().get("error") or {}
                code = str(err.get("code") or code)
                msg = str(err.get("message") or msg)
            except Exception:
                pass
            raise WorkerAPIError(resp.status_code, code, msg)
        return dict(resp.json())

    def heartbeat(
        self,
        *,
        cuda_available: bool,
        gpu_name: str | None,
        vram_total_mb: int | None,
        checkpoint_hashes: dict[str, str],
        active_job_id: str | None = None,
        active_attempt: int | None = None,
        stage: str = "idle",
    ) -> dict[str, Any]:
        return self._signed_post(
            "/api/internal/workers/heartbeat",
            {
                "worker_id": self.worker_id,
                "cuda_available": bool(cuda_available),
                "gpu_name": gpu_name,
                "vram_total_mb": vram_total_mb,
                "checkpoint_hashes": checkpoint_hashes,
                "active_job_id": active_job_id,
                "active_attempt": active_attempt,
                "stage": stage,
            },
        )

    def claim_job(self) -> dict[str, Any] | None:
        data = self._signed_post("/api/internal/workers/jobs/claim", {})
        return data.get("job")

    def request_upload_url(self, simulation_id: str, *, attempt: int, result_bytes: int, result_sha256: str) -> dict[str, Any]:
        return self._signed_post(
            f"/api/internal/workers/jobs/{simulation_id}/upload-url",
            {
                "attempt": int(attempt),
                "result_bytes": int(result_bytes),
                "result_sha256": result_sha256,
            },
        )

    def upload_presigned_npz(self, put_url: str, headers: dict[str, str], npz_bytes: bytes) -> None:
        if self._upload_put_fn is not None:
            self._upload_put_fn(put_url, headers, npz_bytes)
            return
        import time

        last_err: Exception | None = None
        for attempt_idx in range(3):
            try:
                with httpx.Client(timeout=60.0) as upload_client:
                    resp = upload_client.put(put_url, content=npz_bytes, headers=headers)
                    if resp.status_code < 400:
                        return
                    if 400 <= resp.status_code < 500:
                        raise WorkerAPIError(
                            resp.status_code,
                            "artifact_upload_failed",
                            f"Presigned PUT rejected ({resp.status_code}).",
                        )
                    last_err = WorkerAPIError(
                        resp.status_code,
                        "artifact_upload_failed",
                        f"Presigned PUT failed ({resp.status_code}).",
                    )
            except WorkerAPIError:
                raise
            except httpx.TransportError as exc:
                last_err = WorkerAPIError(502, "artifact_upload_failed", f"Presigned PUT transport error: {type(exc).__name__}")
            if attempt_idx < 2:
                time.sleep(0.25 * (attempt_idx + 1))
        assert last_err is not None
        raise last_err

    def complete_job(
        self,
        simulation_id: str,
        *,
        attempt: int,
        result_sha256: str,
        result_bytes: int,
        execution_time_s: float,
        validation_status: str,
        validation_label: str,
        scientifically_validated: bool,
        metadata_json: dict[str, Any],
        snapshot_json: dict[str, Any],
    ) -> dict[str, Any]:
        return self._signed_post(
            f"/api/internal/workers/jobs/{simulation_id}/complete",
            {
                "attempt": int(attempt),
                "result_sha256": result_sha256,
                "result_bytes": int(result_bytes),
                "execution_time_s": float(execution_time_s),
                "validation_status": validation_status,
                "validation_label": validation_label,
                "scientifically_validated": bool(scientifically_validated),
                "metadata_json": metadata_json,
                "snapshot_json": snapshot_json,
            },
        )

    def fail_job(
        self,
        simulation_id: str,
        *,
        attempt: int,
        error_code: str,
        error_message: str,
        execution_time_s: float | None = None,
        cancelled: bool = False,
    ) -> dict[str, Any]:
        return self._signed_post(
            f"/api/internal/workers/jobs/{simulation_id}/fail",
            {
                "attempt": int(attempt),
                "error_code": error_code[:64],
                "error_message": error_message[:512],
                "execution_time_s": execution_time_s,
                "cancelled": bool(cancelled),
            },
        )
