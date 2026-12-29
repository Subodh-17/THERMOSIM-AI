"""IR-MED-01: presigned uploads go through the real httpx PUT path against a local HTTP server.

Each try gets a fresh URL; a URL is never reused or started once known to be expired; transient
failures (5xx, timeout, connection refused, expired URL) retry, permanent rejections (401/403
signature or permission errors) fail at once with a clear code.
"""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import socket
import threading
import time
from typing import Any, Callable, Iterator

import httpx
import pytest

from thermosim.worker.client import WorkerAPIClient, WorkerAPIError
from thermosim.worker.crypto import generate_ed25519_keypair, load_private_key_pem
from thermosim.worker.runner import upload_with_fresh_urls

PAYLOAD = b"thermosim-npz-" * 4096
SHA = hashlib.sha256(PAYLOAD).hexdigest()

# Each entry is what the server does for the n-th PUT: (status, body, delay_s).
Behaviour = tuple[int, bytes, float]


class _Storage:
    def __init__(self, plan: list[Behaviour]) -> None:
        self.plan = plan
        self.requests: list[str] = []
        self.stored: dict[str, bytes] = {}


@pytest.fixture()
def storage() -> Iterator[Callable[[list[Behaviour]], tuple[_Storage, int]]]:
    servers: list[ThreadingHTTPServer] = []

    def _start(plan: list[Behaviour]) -> tuple[_Storage, int]:
        st = _Storage(plan)

        class _Handler(BaseHTTPRequestHandler):
            def do_PUT(self) -> None:  # noqa: N802
                body = self.rfile.read(int(self.headers["Content-Length"]))
                idx = len(st.requests)
                st.requests.append(self.path)
                status, resp, delay = st.plan[min(idx, len(st.plan) - 1)]
                if delay:
                    time.sleep(delay)
                if status < 300:
                    st.stored[self.path.split("?", 1)[0]] = body
                try:
                    self.send_response(status)
                    self.send_header("Content-Length", str(len(resp)))
                    self.end_headers()
                    self.wfile.write(resp)
                except OSError:
                    pass  # the client gave up (timeout test)

            def log_message(self, *_a: Any) -> None:
                return

        srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        servers.append(srv)
        return st, srv.server_address[1]

    yield _start
    for srv in servers:
        srv.shutdown()
        srv.server_close()


def _client(port: int, *, ttl: int = 30, timeout: float = 2.0) -> tuple[WorkerAPIClient, list[str]]:
    kp = generate_ed25519_keypair()
    client = WorkerAPIClient(
        base_url=f"http://127.0.0.1:{port}",
        worker_id="upload-test",
        private_key=load_private_key_pem(kp.private_key_pem),
        upload_timeout=httpx.Timeout(timeout),
    )
    issued: list[str] = []

    def _fresh_url(simulation_id: str, *, attempt: int, result_bytes: int, result_sha256: str) -> dict[str, Any]:
        assert result_bytes == len(PAYLOAD) and result_sha256 == SHA
        url = f"http://127.0.0.1:{port}/bucket/results/{simulation_id}/attempt_{attempt}.npz?sig={len(issued)}"
        issued.append(url)
        return {"put_url": url, "headers": {"Content-Length": str(len(PAYLOAD))}, "expires_in_s": ttl}

    client.request_upload_url = _fresh_url  # type: ignore[method-assign]
    return client, issued


def _upload(client: WorkerAPIClient) -> int:
    return upload_with_fresh_urls(
        client, simulation_id="sim1", attempt=1, result_bytes=len(PAYLOAD), result_sha256=SHA,
        npz_bytes=PAYLOAD, sleep=lambda _s: None,
    )


def _sent_urls(st: _Storage) -> list[str]:
    return st.requests


def test_success_first_try_stores_exact_bytes(storage) -> None:  # type: ignore[no-untyped-def]
    st, port = storage([(200, b"", 0.0)])
    client, issued = _client(port)
    assert _upload(client) == 1
    assert len(issued) == 1 and len(st.requests) == 1
    assert hashlib.sha256(st.stored["/bucket/results/sim1/attempt_1.npz"]).hexdigest() == SHA


def test_slow_upload_within_idle_timeout_succeeds(storage) -> None:  # type: ignore[no-untyped-def]
    st, port = storage([(200, b"", 0.6)])
    client, _issued = _client(port, timeout=2.0)
    assert _upload(client) == 1
    assert len(st.stored) == 1


@pytest.mark.parametrize("status", [500, 502, 503, 429])
def test_transient_status_retries_with_a_fresh_url(storage, status: int) -> None:  # type: ignore[no-untyped-def]
    st, port = storage([(status, b"try later", 0.0), (200, b"", 0.0)])
    client, issued = _client(port)
    assert _upload(client) == 2
    assert len(issued) == 2 and issued[0] != issued[1]
    assert [u.split("sig=")[1] for u in st.requests] == ["0", "1"]  # each URL used exactly once
    assert hashlib.sha256(next(iter(st.stored.values()))).hexdigest() == SHA


def test_expired_url_rejection_retries_with_a_fresh_url(storage) -> None:  # type: ignore[no-untyped-def]
    expired = b"<Error><Code>AccessDenied</Code><Message>Request has expired</Message></Error>"
    st, port = storage([(403, expired, 0.0), (200, b"", 0.0)])
    client, issued = _client(port)
    assert _upload(client) == 2
    assert issued[0] != issued[1] and len(st.requests) == 2


def test_timeout_retries_with_a_fresh_url(storage) -> None:  # type: ignore[no-untyped-def]
    st, port = storage([(200, b"", 1.5), (200, b"", 0.0)])
    client, issued = _client(port, timeout=0.4)
    assert _upload(client) == 2
    assert len(issued) == 2 and len(st.requests) == 2


def test_connection_refused_retries_then_reports_exhaustion() -> None:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]  # closed again before use: nothing listens
    client, issued = _client(port)
    with pytest.raises(WorkerAPIError) as ei:
        _upload(client)
    assert ei.value.code == "artifact_upload_failed" and ei.value.status_code == 502
    assert "3 tries" in ei.value.message
    assert len(issued) == 3 and len(set(issued)) == 3


def test_retry_exhaustion_uses_three_distinct_urls(storage) -> None:  # type: ignore[no-untyped-def]
    st, port = storage([(503, b"", 0.0)])
    client, issued = _client(port)
    with pytest.raises(WorkerAPIError) as ei:
        _upload(client)
    assert ei.value.code == "artifact_upload_failed"
    assert len(st.requests) == 3 and len(set(st.requests)) == 3 and not st.stored


@pytest.mark.parametrize(
    "status,body",
    [
        (403, b"<Error><Code>SignatureDoesNotMatch</Code></Error>"),
        (401, b"<Error><Code>InvalidAccessKeyId</Code></Error>"),
        (400, b"<Error><Code>BadDigest</Code></Error>"),
    ],
)
def test_permanent_rejection_fails_once_without_retry(storage, status: int, body: bytes) -> None:  # type: ignore[no-untyped-def]
    st, port = storage([(status, body, 0.0)])
    client, issued = _client(port)
    with pytest.raises(WorkerAPIError) as ei:
        _upload(client)
    assert ei.value.code == "artifact_upload_rejected"
    # 502, not the storage's 401/403: the runner must not mistake it for the Cloud API revoking the worker.
    assert ei.value.status_code == 502
    assert str(status) in ei.value.message and "sig=" not in ei.value.message
    assert len(issued) == 1 and len(st.requests) == 1


def test_known_expired_url_is_never_sent(storage) -> None:  # type: ignore[no-untyped-def]
    st, port = storage([(200, b"", 0.0)])
    client, issued = _client(port, ttl=1)  # within the 2 s safety margin: already unusable
    with pytest.raises(WorkerAPIError) as ei:
        _upload(client)
    assert ei.value.code == "artifact_upload_failed"
    assert len(issued) == 3 and st.requests == []


def test_api_error_while_requesting_a_url_is_not_retried(storage) -> None:  # type: ignore[no-untyped-def]
    _st, port = storage([(200, b"", 0.0)])
    client, _issued = _client(port)
    calls: list[int] = []

    def _lease_lost(*_a: Any, **_kw: Any) -> dict[str, Any]:
        calls.append(1)
        raise WorkerAPIError(409, "lease_lost", "Worker does not hold active lease for simulation.")

    client.request_upload_url = _lease_lost  # type: ignore[method-assign]
    with pytest.raises(WorkerAPIError) as ei:
        _upload(client)
    assert ei.value.code == "lease_lost" and calls == [1]


@pytest.mark.parametrize("refusals", [2, 3])
def test_an_earlier_file_that_is_not_deleted_yet_is_waited_for(storage, refusals: int) -> None:  # type: ignore[no-untyped-def]
    st, port = storage([(200, b"", 0.0)])
    client, _issued = _client(port)
    fresh, calls = client.request_upload_url, []

    def _busy(*a: Any, **kw: Any) -> dict[str, Any]:
        calls.append(1)
        if len(calls) <= refusals:
            raise WorkerAPIError(503, "earlier_upload_not_removed", "still there")
        return fresh(*a, **kw)

    client.request_upload_url = _busy  # type: ignore[method-assign]
    if refusals < 3:
        assert _upload(client) == 3 and len(st.stored) == 1
    else:
        with pytest.raises(WorkerAPIError) as ei:
            _upload(client)
        assert ei.value.code == "earlier_upload_not_removed" and not st.stored
    assert len(calls) == 3
