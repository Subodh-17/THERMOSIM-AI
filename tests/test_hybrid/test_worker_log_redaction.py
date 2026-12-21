"""Regression tests proving worker logs never expose presigned URLs, signatures, or credentials."""

from __future__ import annotations

import hashlib
import io
import logging
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from thermosim.worker.__main__ import _SensitiveLogFilter, configure_worker_logging, redact_sensitive_text
from thermosim.worker.client import WorkerAPIClient
from thermosim.worker.crypto import generate_ed25519_keypair, load_private_key_pem


def test_worker_logging_suppresses_httpx_presigned_put_and_keeps_app_logs() -> None:
    received: dict[str, bytes | str] = {}

    class _UploadHandler(BaseHTTPRequestHandler):
        def do_PUT(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            received["path"] = self.path
            received["body"] = self.rfile.read(length)
            received["checksum"] = self.headers.get("x-amz-checksum-sha256", "")
            self.send_response(200)
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

    server = HTTPServer(("127.0.0.1", 0), _UploadHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    buf = io.StringIO()
    handler = logging.StreamHandler(buf)
    handler.setFormatter(logging.Formatter("%(levelname)s [%(name)s] %(message)s"))
    handler.addFilter(_SensitiveLogFilter())

    root = logging.getLogger()
    old_level = root.level
    old_httpx_level = logging.getLogger("httpx").level
    old_httpcore_level = logging.getLogger("httpcore").level
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    configure_worker_logging(logging.INFO)

    try:
        kp = generate_ed25519_keypair()
        priv = load_private_key_pem(kp.private_key_pem)
        client = WorkerAPIClient(base_url=f"http://127.0.0.1:{port}", worker_id="test-worker", private_key=priv)
        payload = b"thermosim-test-npz-bytes"
        fake_sig = "deadbeef" * 8
        fake_cred = "FAKEACCESSKEYID12345/20261221/ap-south-1/s3/aws4_request"
        put_url = (
            f"http://127.0.0.1:{port}/thermosim-artifacts-private/results/owner/job/attempt_1.npz"
            f"?X-Amz-Algorithm=AWS4-HMAC-SHA256"
            f"&X-Amz-Credential={fake_cred}"
            f"&X-Amz-Date=20261221T053842Z"
            f"&X-Amz-Expires=120"
            f"&X-Amz-SignedHeaders=content-length%3Bhost%3Bx-amz-checksum-sha256"
            f"&X-Amz-Signature={fake_sig}"
        )
        client.upload_presigned_npz(put_url, {"Content-Length": str(len(payload)), "x-amz-checksum-sha256": "abc="}, payload)
        logging.getLogger("thermosim.worker").info("worker_job_committed job_id=test123 attempt=1 bytes=%d", len(payload))
        logging.getLogger("thermosim.worker").warning("worker_job_api_rejected job_id=test123 code=bad status=400")
        client.close()
    finally:
        root.removeHandler(handler)
        root.setLevel(old_level)
        logging.getLogger("httpx").setLevel(old_httpx_level)
        logging.getLogger("httpcore").setLevel(old_httpcore_level)
        server.shutdown()
        server.server_close()

    assert received["body"] == payload
    assert hashlib.sha256(bytes(received["body"])).hexdigest() == hashlib.sha256(payload).hexdigest()

    output = buf.getvalue()
    assert "worker_job_committed job_id=test123 attempt=1" in output
    assert "worker_job_api_rejected job_id=test123 code=bad status=400" in output
    assert fake_sig not in output
    assert "FAKEACCESSKEYID12345" not in output
    assert "X-Amz-Signature" not in output
    assert "X-Amz-Credential" not in output
    assert "HTTP Request:" not in output


def test_redact_sensitive_text_handles_headers_queries_and_private_keys() -> None:
    raw = (
        "PUT https://example.supabase.co/storage/v1/s3/b/k"
        "?X-Amz-Credential=SECRETCRED&X-Amz-Signature=SECRETSIG&code=AUTHCODE "
        "'Authorization': 'Bearer SUPERSECRETJWT' X-Worker-Signature=SIGHEX "
        "-----BEGIN PRIVATE KEY-----\nABCDEF\n-----END PRIVATE KEY-----"
    )
    redacted = redact_sensitive_text(raw)
    for forbidden in ("SECRETCRED", "SECRETSIG", "AUTHCODE", "SUPERSECRETJWT", "SIGHEX", "ABCDEF"):
        assert forbidden not in redacted
    assert "[REDACTED]" in redacted
    assert "[REDACTED_PRIVATE_KEY]" in redacted


def test_filter_redacts_exception_tracebacks_chains_and_nested_errors() -> None:
    buf = io.StringIO()
    handler = logging.StreamHandler(buf)
    handler.setFormatter(logging.Formatter("%(levelname)s [%(name)s] %(message)s"))
    handler.addFilter(_SensitiveLogFilter())
    logger = logging.getLogger("thermosim.worker.test_exc_redaction")
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.ERROR)

    fake_sig = "c0ffee12" * 8
    fake_cred = "REALKEYID98765/20261221/ap-south-1/s3/aws4_request"
    fake_jwt = "eyJhbGciOiJFUzI1NiJ9.eyJzdWIiOiJ1MSJ9.SUPERSECRETJWTSIG"
    try:
        try:
            raise ValueError(
                f"PUT https://proj.storage.supabase.co/b/k?X-Amz-Credential={fake_cred}&X-Amz-Signature={fake_sig}"
            )
        except ValueError as inner:
            raise RuntimeError(
                f"Upload failed Authorization: Bearer {fake_jwt} "
                "-----BEGIN PRIVATE KEY-----\nTOPSECRETKEYBYTES\n-----END PRIVATE KEY-----"
            ) from inner
    except RuntimeError:
        logger.exception("worker_upload_traceback_test")

    out = buf.getvalue()
    assert "worker_upload_traceback_test" in out
    assert "RuntimeError:" in out
    assert "ValueError:" in out
    for forbidden in (fake_sig, "REALKEYID98765", fake_jwt, "TOPSECRETKEYBYTES"):
        assert forbidden not in out
    assert "[REDACTED]" in out
    assert "[REDACTED_PRIVATE_KEY]" in out


def test_filter_redacts_exc_info_true_on_error_log() -> None:
    buf = io.StringIO()
    handler = logging.StreamHandler(buf)
    handler.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    handler.addFilter(_SensitiveLogFilter())
    logger = logging.getLogger("thermosim.worker.test_exc_info_true")
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.ERROR)

    try:
        raise ConnectionError("failed https://x.example/?X-Amz-Signature=DEADBEAF1234567890&token=SECRETTOK")
    except ConnectionError:
        logger.error("network_boom", exc_info=True)

    out = buf.getvalue()
    assert "network_boom" in out
    assert "ConnectionError" in out
    assert "DEADBEAF1234567890" not in out
    assert "SECRETTOK" not in out
    assert "[REDACTED]" in out
