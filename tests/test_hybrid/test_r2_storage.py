"""Production Phase B: controlled test-double coverage for R2ArtifactStore and THERMOSIM_R2_REGION."""

from __future__ import annotations

import hashlib
import logging

import httpx
import numpy as np
import pytest

from thermosim.backend.artifacts import (
    R2ArtifactStore,
    build_attempt_object_key,
    hex_sha256_to_base64,
    owner_key_from_sub,
    serialize_npz_uncompressed_bytes,
    validate_and_load_npz_bytes,
)
from thermosim.backend.core import BackendError, BackendSettings

_FAKE_AK = "FAKE_ACCESS_KEY_ID_999"
_FAKE_SK = "FAKE_SECRET_KEY_VALUE_888"


def _make_store(handler, *, region: str = "auto", endpoint: str = "https://acct.r2.cloudflarestorage.com") -> R2ArtifactStore:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return R2ArtifactStore(
        endpoint_url=endpoint,
        bucket="thermosim-artifacts-private",
        region=region,
        access_key_id=_FAKE_AK,
        secret_access_key=_FAKE_SK,
        http_client=client,
    )


def _assert_no_secrets(text: str) -> None:
    assert _FAKE_AK not in text
    assert _FAKE_SK not in text
    assert "Signature=" not in text


def test_r2_ping_performs_real_signed_head_bucket() -> None:
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        assert req.method == "HEAD"
        assert req.url.path == "/thermosim-artifacts-private"
        assert req.url.query == b""
        auth = req.headers.get("Authorization", "")
        assert auth.startswith("AWS4-HMAC-SHA256 ")
        assert "/auto/s3/aws4_request" in auth
        assert req.headers.get("x-amz-content-sha256") == hashlib.sha256(b"").hexdigest()
        return httpx.Response(200)

    store = _make_store(handler)
    assert store.ping() is True
    assert store.probe_connectivity() == (True, "ok")
    assert len(seen) == 2


@pytest.mark.parametrize(
    ("status_code", "expected_reason"),
    [
        (401, "auth_failed"),
        (403, "forbidden"),
        (404, "bucket_not_found"),
        (301, "endpoint_redirect"),
        (500, "http_500"),
    ],
)
def test_r2_ping_distinguishes_http_failures_without_leaking_secrets(
    status_code: int,
    expected_reason: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, text=f"upstream body echo {_FAKE_SK}")

    store = _make_store(handler)
    with caplog.at_level(logging.WARNING, logger="thermosim.backend.artifacts"):
        ok, reason = store.probe_connectivity()
        ping_ok = store.ping()

    assert ok is False
    assert ping_ok is False
    assert reason == expected_reason
    _assert_no_secrets(caplog.text)


@pytest.mark.parametrize(
    ("exc", "expected_reason"),
    [
        (httpx.ConnectTimeout(f"timeout {_FAKE_AK}"), "timeout"),
        (httpx.ConnectError(f"dns fail {_FAKE_SK}"), "network_error"),
    ],
)
def test_r2_ping_distinguishes_network_failures_without_leaking_secrets(
    exc: Exception,
    expected_reason: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def handler(_req: httpx.Request) -> httpx.Response:
        raise exc

    store = _make_store(handler)
    with caplog.at_level(logging.WARNING, logger="thermosim.backend.artifacts"):
        ok, reason = store.probe_connectivity()

    assert ok is False
    assert reason == expected_reason
    _assert_no_secrets(caplog.text)


def test_r2_region_configuration_and_regional_sigv4_signing(monkeypatch: pytest.MonkeyPatch) -> None:
    for k, v in {
        "THERMOSIM_DEPLOYMENT_MODE": "hybrid_api",
        "THERMOSIM_DATABASE_URL": "postgresql://user:pass@localhost:5432/db?sslmode=require",
        "THERMOSIM_OIDC_ISSUER": "https://proj.supabase.co/auth/v1",
        "THERMOSIM_OIDC_AUDIENCE": "authenticated",
        "THERMOSIM_OIDC_JWKS_URL": "https://proj.supabase.co/auth/v1/.well-known/jwks.json",
        "THERMOSIM_R2_ENDPOINT_URL": "https://s3.ap-south-1.amazonaws.com",
        "THERMOSIM_R2_BUCKET": "thermosim-private",
        "THERMOSIM_R2_ACCESS_KEY_ID": _FAKE_AK,
        "THERMOSIM_R2_SECRET_ACCESS_KEY": _FAKE_SK,
    }.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("THERMOSIM_R2_REGION", raising=False)
    assert BackendSettings.from_env().r2_region == "auto"

    monkeypatch.setenv("THERMOSIM_R2_REGION", "ap-south-1")
    cfg = BackendSettings.from_env()
    assert cfg.r2_region == "ap-south-1"

    monkeypatch.setenv("THERMOSIM_R2_REGION", "bad region/..")
    with pytest.raises(ValueError, match="THERMOSIM_R2_REGION"):
        BackendSettings.from_env()

    def handler(req: httpx.Request) -> httpx.Response:
        assert "/ap-south-1/s3/aws4_request" in req.headers.get("Authorization", "")
        return httpx.Response(200)

    store = _make_store(handler, region="ap-south-1", endpoint="https://s3.ap-south-1.amazonaws.com")
    assert store.ping() is True
    presigned = store.create_presigned_put(
        build_attempt_object_key("sub-a", "sim_1", 1),
        content_length=128,
        sha256_hex=hashlib.sha256(b"x").hexdigest(),
    )
    assert "ap-south-1%2Fs3%2Faws4_request" in presigned.url
    assert "x-amz-acl" not in {k.lower() for k in presigned.headers}
    assert "public-read" not in presigned.url.lower()


def test_r2_rejects_invalid_region_and_insecure_endpoint() -> None:
    with pytest.raises(ValueError, match="region"):
        _make_store(lambda _r: httpx.Response(200), region="us east 1")
    with pytest.raises(ValueError, match="HTTPS"):
        _make_store(lambda _r: httpx.Response(200), endpoint="http://public.example.com")


def test_r2_upload_download_checksum_private_key_and_errors() -> None:
    x = np.linspace(0.0, 1.0, 5)
    t = np.linspace(0.0, 0.5, 3)
    T = np.ones((3, 5), dtype=np.float64) * 300.0
    raw, sha_hex, nbytes = serialize_npz_uncompressed_bytes(x=x, y=None, t=t, T_field=T)

    key_a = build_attempt_object_key("alice-sub", "sim_42", 1)
    key_b = build_attempt_object_key("bob-sub", "sim_42", 1)
    assert key_a != key_b
    assert "alice-sub" not in key_a
    assert owner_key_from_sub("alice-sub") in key_a

    objects: dict[str, bytes] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        path = req.url.path
        if req.method == "PUT":
            assert "X-Amz-Signature=" in str(req.url)
            assert req.headers.get("x-amz-checksum-sha256") == hex_sha256_to_base64(sha_hex)
            assert "x-amz-acl" not in {k.lower() for k in req.headers}
            objects[path] = req.content
            return httpx.Response(200)
        if req.method == "HEAD":
            if path in objects:
                return httpx.Response(200, headers={"Content-Length": str(len(objects[path]))})
            return httpx.Response(404)
        if req.method == "GET":
            if path in objects:
                return httpx.Response(200, content=objects[path])
            return httpx.Response(404)
        if req.method == "DELETE":
            objects.pop(path, None)
            return httpx.Response(204)
        return httpx.Response(405)

    store = _make_store(handler)
    target = store.create_presigned_put(key_a, content_length=nbytes, sha256_hex=sha_hex)
    with httpx.Client(transport=httpx.MockTransport(handler)) as uploader:
        put_resp = uploader.put(target.url, headers=target.headers, content=raw)
        assert put_resp.status_code == 200

    assert store.head_object_length(key_a) == nbytes
    downloaded = store.read_object_bounded(key_a, max_bytes=nbytes)
    loaded = validate_and_load_npz_bytes(downloaded, expected_bytes=nbytes, expected_sha256=sha_hex, require_y=False)
    assert loaded["T_field"] is not None
    assert np.allclose(loaded["T_field"], T)

    with pytest.raises(BackendError) as exc_info:
        validate_and_load_npz_bytes(downloaded, expected_bytes=nbytes, expected_sha256="0" * 64, require_y=False)
    assert exc_info.value.code == "artifact_checksum_mismatch"

    with pytest.raises(BackendError) as exc_missing:
        store.read_object_bounded(key_b)
    assert exc_missing.value.status_code == 404

    with pytest.raises(BackendError) as exc_big:
        store.read_object_bounded(key_a, max_bytes=nbytes - 1)
    assert exc_big.value.code == "artifact_size_invalid"

    store.delete_object(key_a)
    with pytest.raises(BackendError) as exc_del:
        store.head_object_length(key_a)
    assert exc_del.value.status_code == 404


def test_r2_put_object_sends_the_signed_checksum_and_maps_errors() -> None:
    raw = b"result bytes"
    sha = hashlib.sha256(raw).hexdigest()
    seen: list[httpx.Request] = []
    replies = iter([httpx.Response(200), httpx.Response(403, text="denied")])

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return next(replies)

    store = _make_store(handler)
    key = build_attempt_object_key("user-1", "sim-1", 1)
    store.put_object(key, raw, sha256_hex=sha)
    assert (seen[0].method, seen[0].content) == ("PUT", raw)
    assert seen[0].headers["x-amz-checksum-sha256"] == hex_sha256_to_base64(sha)
    assert seen[0].headers.get_list("content-length") == [str(len(raw))]
    with pytest.raises(BackendError) as denied:
        store.put_object(key, raw, sha256_hex=sha)
    assert denied.value.code == "artifact_store_auth_error"

    def offline(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=req)

    with pytest.raises(BackendError) as down:
        _make_store(offline).put_object(key, raw, sha256_hex=sha)
    assert down.value.code == "artifact_upload_failed"
    _assert_no_secrets(str(denied.value) + str(down.value))


def test_r2_object_ops_classify_auth_and_network_errors() -> None:
    def auth_err(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(403, text=_FAKE_SK)

    store_auth = _make_store(auth_err)
    with pytest.raises(BackendError) as exc_h:
        store_auth.head_object_length("results/a/b/attempt_1.npz")
    assert exc_h.value.code == "artifact_store_auth_error"
    _assert_no_secrets(exc_h.value.message)

    with pytest.raises(BackendError) as exc_g:
        store_auth.read_object_bounded("results/a/b/attempt_1.npz")
    assert exc_g.value.code == "artifact_store_auth_error"
    _assert_no_secrets(exc_g.value.message)

    def net_err(_req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"down {_FAKE_SK}")

    store_net = _make_store(net_err)
    with pytest.raises(BackendError) as exc_n:
        store_net.head_object_length("results/a/b/attempt_1.npz")
    assert exc_n.value.code == "artifact_store_unreachable"
    _assert_no_secrets(exc_n.value.message)
