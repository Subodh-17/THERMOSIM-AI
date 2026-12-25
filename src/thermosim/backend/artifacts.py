"""Private object storage client (AWS SigV4 / R2) and anti-OOM/zip-bomb .npz verification."""

from __future__ import annotations

import base64
from dataclasses import dataclass
import datetime as dt
import hashlib
import hmac
import io
import logging
import os
from pathlib import Path
import re
import stat
import time
from typing import Any, Protocol
from urllib.parse import quote, urlparse
import zipfile

import httpx
import numpy as np

from .core import BackendError

MAX_ARTIFACT_BYTES = 33_554_432  # 32 MiB hard upload & read cap
ALLOWED_NPZ_MEMBERS = frozenset({"x.npy", "y.npy", "t.npy", "T_field.npy"})
_VALID_REGION_RE = re.compile(r"^[A-Za-z0-9-]+$")
log = logging.getLogger("thermosim.backend.artifacts")


def map_storage_http_error(op: str, status_code: int, *, object_key: str = "", body_text: str = "") -> BackendError:
    """Map S3/Supabase Storage HTTP failure responses to safe, stable API error envelopes."""
    status = int(status_code)
    body_lower = (body_text or "").lower()
    if status == 404:
        return BackendError(404, "artifact_not_found", f"Artifact '{object_key}' not found.")
    if status == 413 or "entitytoolarge" in body_lower:
        return BackendError(413, "artifact_too_large", "Artifact exceeds object storage maximum object size.")
    if status == 507 or "insufficientstorage" in body_lower:
        return BackendError(507, "storage_quota_exceeded", "Object storage capacity limit reached.")
    if status in (401, 403):
        return BackendError(502, "artifact_store_auth_error", f"{op} object unauthorized ({status}).")
    return BackendError(502, "artifact_store_error", f"{op} object failed ({status}).")


@dataclass(frozen=True)
class PresignedPutTarget:
    """Single-use presigned object storage PUT instruction."""

    url: str
    headers: dict[str, str]
    object_key: str
    expires_in_s: int


class ArtifactStore(Protocol):
    """Abstract private artifact store interface for hybrid Cloud API and tests."""

    def ping(self) -> bool:
        """Verify storage configuration/reachability cleanly."""

    def create_presigned_put(
        self,
        object_key: str,
        *,
        content_length: int,
        sha256_hex: str,
        expires_in_s: int = 120,
    ) -> PresignedPutTarget:
        """Issue single-use bounded presigned PUT URL."""

    def put_object(self, object_key: str, raw: bytes, *, sha256_hex: str) -> None:
        """Store bytes the API produced itself."""

    def head_object_length(self, object_key: str) -> int:
        """Return stored object byte size via metadata call without downloading body."""

    def read_object_bounded(self, object_key: str, *, max_bytes: int = MAX_ARTIFACT_BYTES) -> bytes:
        """Stream-read object failing closed if byte size exceeds max_bytes."""

    def delete_object(self, object_key: str) -> None:
        """Best-effort cleanup of an uncommitted/expired artifact."""


def owner_key_from_sub(owner_sub: str) -> str:
    """Hash raw OIDC sub to a safe 32-char hex bucket segment (no |, :, /, ..)."""
    return hashlib.sha256(owner_sub.encode("utf-8")).hexdigest()[:32]


def build_attempt_object_key(owner_sub: str, simulation_id: str, attempt: int) -> str:
    """Return owner-safe, attempt-scoped object storage key preventing stale-upload overwrites."""
    return f"results/{owner_key_from_sub(owner_sub)}/{simulation_id}/attempt_{int(attempt)}.npz"


def hex_sha256_to_base64(sha256_hex: str) -> str:
    """Convert 64-char hex SHA-256 digest to Base64 for S3 x-amz-checksum-sha256 headers."""
    raw = bytes.fromhex(sha256_hex)
    return base64.b64encode(raw).decode("ascii")


def serialize_npz_uncompressed_bytes(
    *,
    x: np.ndarray,
    y: np.ndarray | None,
    t: np.ndarray,
    T_field: np.ndarray,
) -> tuple[bytes, str, int]:
    """Serialize uncompressed ZIP_STORED .npz bytes and compute exact SHA-256 and byte length."""
    buf = io.BytesIO()
    arrays: dict[str, np.ndarray] = {
        "x": np.ascontiguousarray(x, dtype=np.float64),
        "t": np.ascontiguousarray(t, dtype=np.float64),
        "T_field": np.ascontiguousarray(T_field, dtype=np.float64),
    }
    if y is not None:
        arrays["y"] = np.ascontiguousarray(y, dtype=np.float64)
    np.savez(buf, **arrays)
    raw = buf.getvalue()
    sha = hashlib.sha256(raw).hexdigest()
    return raw, sha, len(raw)


def validate_and_load_npz_bytes(
    raw: bytes,
    *,
    expected_bytes: int | None = None,
    expected_sha256: str | None = None,
    expected_shape: tuple[int, ...] | None = None,
    require_y: bool | None = None,
    max_bytes: int = MAX_ARTIFACT_BYTES,
) -> dict[str, np.ndarray | None]:
    """Fail-closed validation guarding against oversized files, zip bombs, pickle payloads, and NaNs."""
    if len(raw) == 0 or len(raw) > max_bytes:
        raise BackendError(422, "artifact_size_invalid", f"Artifact size {len(raw)} bytes exceeds bound [1, {max_bytes}].")
    if expected_bytes is not None and len(raw) != int(expected_bytes):
        raise BackendError(409, "artifact_size_mismatch", f"Expected {expected_bytes} bytes, read {len(raw)} bytes.")
    actual_sha = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and not hmac.compare_digest(actual_sha, expected_sha256.lower()):
        raise BackendError(409, "artifact_checksum_mismatch", "Artifact SHA-256 verification failed.")

    try:
        with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
            infos = zf.infolist()
            names = {info.filename for info in infos}
            if not {"x.npy", "t.npy", "T_field.npy"}.issubset(names):
                raise BackendError(422, "artifact_schema_invalid", "Missing required .npy entries in .npz archive.")
            if not names.issubset(ALLOWED_NPZ_MEMBERS):
                raise BackendError(422, "artifact_schema_invalid", f"Unexpected entries in .npz archive: {sorted(names - ALLOWED_NPZ_MEMBERS)}.")
            if require_y is True and "y.npy" not in names:
                raise BackendError(422, "artifact_schema_invalid", "2D simulation artifact lacks y.npy.")
            if require_y is False and "y.npy" in names:
                raise BackendError(422, "artifact_schema_invalid", "1D simulation artifact unexpectedly includes y.npy.")
            total_uncompressed = 0
            for info in infos:
                # Reject compressed entries to prevent <32 MB compressed zip-bomb OOM on Cloud API pods
                if info.compress_type != zipfile.ZIP_STORED:
                    raise BackendError(422, "artifact_compression_forbidden", f"Entry '{info.filename}' uses compress_type={info.compress_type}; uncompressed ZIP_STORED required.")
                total_uncompressed += int(info.file_size)
                if info.file_size < 0 or total_uncompressed > max_bytes:
                    raise BackendError(422, "artifact_zip_bomb_rejected", "Uncompressed archive payload exceeds max artifact limit.")
    except BackendError:
        raise
    except Exception as exc:
        raise BackendError(422, "artifact_corrupt", f"Malformed .npz archive: {exc}") from exc

    try:
        with np.load(io.BytesIO(raw), allow_pickle=False) as npz:
            x = np.array(npz["x"], dtype=np.float64, copy=True)
            t = np.array(npz["t"], dtype=np.float64, copy=True)
            y = np.array(npz["y"], dtype=np.float64, copy=True) if "y" in npz.files else None
            T_field = np.array(npz["T_field"], dtype=np.float64, copy=True)
    except Exception as exc:
        raise BackendError(422, "artifact_load_failed", f"Safe NumPy load failed (allow_pickle=False): {exc}") from exc

    if x.ndim != 1 or t.ndim != 1:
        raise BackendError(422, "artifact_shape_invalid", "Coordinate arrays x and t must be 1D.")
    if y is not None:
        if y.ndim != 1 or T_field.shape != (t.shape[0], x.shape[0], y.shape[0]):
            raise BackendError(422, "artifact_shape_invalid", f"2D T_field shape {T_field.shape} disagrees with (nt, nx, ny).")
    else:
        if T_field.shape != (t.shape[0], x.shape[0]):
            raise BackendError(422, "artifact_shape_invalid", f"1D T_field shape {T_field.shape} disagrees with (nt, nx).")

    if expected_shape is not None and T_field.shape != tuple(expected_shape):
        raise BackendError(422, "artifact_shape_invalid", f"T_field shape {T_field.shape} disagrees with job metadata {expected_shape}.")

    for arr_name, arr in (("x", x), ("t", t), ("y", y), ("T_field", T_field)):
        if arr is not None and not np.all(np.isfinite(arr)):
            raise BackendError(422, "artifact_non_finite", f"Array '{arr_name}' contains NaN or Inf values.")

    return {"x": x, "y": y, "t": t, "T_field": T_field}


def _is_link_or_reparse_point(path: Path) -> bool:
    """True for a symlink, or on Windows any reparse point (junction, mount point); False if nothing is there."""
    try:
        st = os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except PermissionError:
        return False  # Windows: a regular file that is delete-pending (concurrent delete), not a link
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


class LocalDirectoryArtifactStore:
    """Filesystem-backed ArtifactStore supporting local/controlled HTTP test presigned upload flows."""

    def __init__(self, root_dir: Path, *, put_base_url: str = "http://local-artifacts.test/put") -> None:
        self.root_dir = Path(root_dir).resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.put_base_url = put_base_url.rstrip("/")

    def _safe_path(self, object_key: str) -> Path:
        clean = object_key.lstrip("/")
        lexical = self.root_dir / clean
        if lexical.name in ("", ".", ".."):
            raise BackendError(400, "invalid_object_key", "Object key escapes artifact root.")
        # Resolve only the directory: on Windows, resolve() of a file another thread is replacing or deleting can
        # return \\?\C:\... or NTFS's C:\$Extend\$Deleted\... path, which would wrongly fail the containment check.
        parent = lexical.parent.resolve()
        if str(parent).startswith("\\\\?\\") and not str(parent).startswith("\\\\?\\UNC\\"):
            parent = Path(str(parent)[4:])
        if parent != self.root_dir and self.root_dir not in parent.parents:
            raise BackendError(400, "invalid_object_key", "Object key escapes artifact root.")
        target = parent / lexical.name
        # The parent is resolved above, so only the last component can still point elsewhere (IR-LOW-01).
        # shortcut: a link created between this check and the open is not caught (no O_NOFOLLOW on Windows);
        # fine for this dev/test-only store whose keys are server-generated. Production uses R2ArtifactStore.
        if _is_link_or_reparse_point(target):
            raise BackendError(400, "invalid_object_key", "Object key points at a link.")
        return target

    def ping(self) -> bool:
        return self.root_dir.is_dir()

    def create_presigned_put(
        self,
        object_key: str,
        *,
        content_length: int,
        sha256_hex: str,
        expires_in_s: int = 120,
    ) -> PresignedPutTarget:
        if not (1 <= int(content_length) <= MAX_ARTIFACT_BYTES):
            raise BackendError(422, "artifact_size_invalid", "Requested artifact size out of bounds.")
        return PresignedPutTarget(
            url=f"{self.put_base_url}/{quote(object_key, safe='/')}",
            headers={
                "Content-Length": str(int(content_length)),
                "x-amz-checksum-sha256": hex_sha256_to_base64(sha256_hex),
            },
            object_key=object_key,
            expires_in_s=int(expires_in_s),
        )

    def put_object(self, object_key: str, raw: bytes, *, sha256_hex: str) -> None:
        self.write_direct(object_key, raw)

    def write_direct(self, object_key: str, raw: bytes) -> None:
        target = self._safe_path(object_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(raw)
        tmp.replace(target)

    def head_object_length(self, object_key: str) -> int:
        target = self._safe_path(object_key)
        try:
            st = target.stat()
        except FileNotFoundError as exc:
            raise BackendError(404, "artifact_not_found", f"Artifact '{object_key}' not found in object store.") from exc
        if not target.is_file():
            raise BackendError(404, "artifact_not_found", f"Artifact '{object_key}' not found in object store.")
        return int(st.st_size)

    def read_object_bounded(self, object_key: str, *, max_bytes: int = MAX_ARTIFACT_BYTES) -> bytes:
        target = self._safe_path(object_key)
        try:
            size = target.stat().st_size
            if size > max_bytes:
                raise BackendError(422, "artifact_size_invalid", f"Object size {size} exceeds max_bytes={max_bytes}.")
            with target.open("rb") as fh:
                data = fh.read(max_bytes + 1)
        except FileNotFoundError as exc:
            raise BackendError(404, "artifact_not_found", f"Artifact '{object_key}' not found in object store.") from exc
        if len(data) > max_bytes:
            raise BackendError(422, "artifact_size_invalid", f"Object read exceeded max_bytes={max_bytes}.")
        return data

    def delete_object(self, object_key: str) -> None:
        target = self._safe_path(object_key)
        try:
            target.unlink(missing_ok=True)
        except PermissionError:
            # Windows: a concurrent delete left the file delete-pending; it is gone once that handle closes.
            if target.exists():
                time.sleep(0.05)
                if target.exists():
                    raise BackendError(502, "artifact_store_error", "Local artifact delete failed (file in use).") from None


def _hmac_sha256(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _sigv4_signing_key(secret_key: str, date_stamp: str, region: str, service: str) -> bytes:
    k_date = _hmac_sha256(("AWS4" + secret_key).encode("utf-8"), date_stamp)
    k_region = _hmac_sha256(k_date, region)
    k_service = _hmac_sha256(k_region, service)
    return _hmac_sha256(k_service, "aws4_request")


class R2ArtifactStore:
    """Zero-boto3 AWS SigV4 S3/Cloudflare R2 client supporting presigned PUT and bounded reads."""

    def __init__(
        self,
        *,
        endpoint_url: str,
        bucket: str,
        access_key_id: str,
        secret_access_key: str,
        region: str = "auto",
        timeout_s: float = 30.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.endpoint_url = endpoint_url.strip().rstrip("/")
        self.bucket = bucket.strip()
        self.access_key_id = access_key_id.strip()
        self.secret_access_key = secret_access_key.strip()
        clean_region = (region or "").strip()
        if not clean_region or not _VALID_REGION_RE.fullmatch(clean_region):
            raise ValueError("Object storage region must contain only ASCII letters, digits, or hyphens.")
        self.region = clean_region
        self.timeout_s = float(timeout_s)
        self._http_client = http_client
        parsed = urlparse(self.endpoint_url)
        if not parsed.scheme or not parsed.netloc:
            raise ValueError("Object storage endpoint URL is invalid.")
        if parsed.scheme != "https" and parsed.hostname not in ("127.0.0.1", "localhost"):
            raise ValueError("Object storage endpoint must use HTTPS.")
        self._scheme = parsed.scheme
        self._host = parsed.netloc
        self._base_path = parsed.path.rstrip("/")

    def _bucket_canonical_uri(self) -> str:
        return f"{self._base_path}/{quote(self.bucket, safe='')}"

    def _canonical_uri(self, object_key: str) -> str:
        clean = object_key.lstrip("/")
        prefix = self._bucket_canonical_uri()
        return f"{prefix}/{quote(clean, safe='/')}"

    def _bucket_url(self) -> str:
        return f"{self._scheme}://{self._host}{self._bucket_canonical_uri()}"

    def _object_url(self, object_key: str) -> str:
        return f"{self._scheme}://{self._host}{self._canonical_uri(object_key)}"

    def _head(self, url: str, *, headers: dict[str, str], timeout: float, follow_redirects: bool = False) -> httpx.Response:
        if self._http_client is not None:
            return self._http_client.head(url, headers=headers, timeout=timeout, follow_redirects=follow_redirects)
        return httpx.head(url, headers=headers, timeout=timeout, follow_redirects=follow_redirects)

    def _delete(self, url: str, *, headers: dict[str, str], timeout: float) -> httpx.Response:
        if self._http_client is not None:
            return self._http_client.delete(url, headers=headers, timeout=timeout)
        return httpx.delete(url, headers=headers, timeout=timeout)

    def _stream_get(self, url: str, *, headers: dict[str, str], timeout: float):
        if self._http_client is not None:
            return self._http_client.stream("GET", url, headers=headers, timeout=timeout)
        return httpx.stream("GET", url, headers=headers, timeout=timeout)

    def probe_connectivity(self) -> tuple[bool, str]:
        """Execute a signed S3 HeadBucket check and return (ok, sanitized_reason) without leaking secrets."""
        if not (self.endpoint_url and self.bucket and self.access_key_id and self.secret_access_key):
            log.warning("r2_probe_failed reason=config_missing bucket=%r region=%r", self.bucket, self.region)
            return False, "config_missing"
        uri = self._bucket_canonical_uri()
        hdrs = self._sign_request_headers("HEAD", uri)
        probe_timeout = min(self.timeout_s, 10.0)
        try:
            resp = self._head(self._bucket_url(), headers=hdrs, timeout=probe_timeout, follow_redirects=False)
        except httpx.TimeoutException as exc:
            log.warning(
                "r2_probe_failed reason=timeout exc=%s bucket=%r region=%r",
                type(exc).__name__,
                self.bucket,
                self.region,
            )
            return False, "timeout"
        except httpx.RequestError as exc:
            log.warning(
                "r2_probe_failed reason=network_error exc=%s bucket=%r region=%r",
                type(exc).__name__,
                self.bucket,
                self.region,
            )
            return False, "network_error"

        status = int(resp.status_code)
        if status == 200:
            return True, "ok"
        if status == 401:
            reason = "auth_failed"
        elif status == 403:
            reason = "forbidden"
        elif status == 404:
            reason = "bucket_not_found"
        elif status in (301, 302, 307, 308):
            reason = "endpoint_redirect"
        else:
            reason = f"http_{status}"
        log.warning(
            "r2_probe_failed reason=%s status=%d bucket=%r region=%r",
            reason,
            status,
            self.bucket,
            self.region,
        )
        return False, reason

    def ping(self) -> bool:
        ok, _reason = self.probe_connectivity()
        return ok

    def create_presigned_put(
        self,
        object_key: str,
        *,
        content_length: int,
        sha256_hex: str,
        expires_in_s: int = 120,
    ) -> PresignedPutTarget:
        if not (1 <= int(content_length) <= MAX_ARTIFACT_BYTES):
            raise BackendError(422, "artifact_size_invalid", "Artifact size out of bounds.")
        now = dt.datetime.now(dt.timezone.utc)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")
        scope = f"{date_stamp}/{self.region}/s3/aws4_request"
        uri = self._canonical_uri(object_key)
        b64_sha = hex_sha256_to_base64(sha256_hex)
        signed_headers = "content-length;host;x-amz-checksum-sha256"
        canonical_headers = (
            f"content-length:{int(content_length)}\n"
            f"host:{self._host}\n"
            f"x-amz-checksum-sha256:{b64_sha}\n"
        )
        query_items = [
            ("X-Amz-Algorithm", "AWS4-HMAC-SHA256"),
            ("X-Amz-Credential", f"{self.access_key_id}/{scope}"),
            ("X-Amz-Date", amz_date),
            ("X-Amz-Expires", str(int(expires_in_s))),
            ("X-Amz-SignedHeaders", signed_headers),
        ]
        canonical_query = "&".join(f"{quote(k, safe='~')}={quote(v, safe='~')}" for k, v in sorted(query_items))
        canonical_req = f"PUT\n{uri}\n{canonical_query}\n{canonical_headers}\n{signed_headers}\nUNSIGNED-PAYLOAD"
        string_to_sign = f"AWS4-HMAC-SHA256\n{amz_date}\n{scope}\n{hashlib.sha256(canonical_req.encode('utf-8')).hexdigest()}"
        signing_key = _sigv4_signing_key(self.secret_access_key, date_stamp, self.region, "s3")
        sig = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
        parsed = urlparse(self.endpoint_url)
        url = f"{parsed.scheme}://{self._host}{uri}?{canonical_query}&X-Amz-Signature={sig}"
        return PresignedPutTarget(
            url=url,
            headers={
                "Content-Length": str(int(content_length)),
                "x-amz-checksum-sha256": b64_sha,
            },
            object_key=object_key,
            expires_in_s=int(expires_in_s),
        )

    def put_object(self, object_key: str, raw: bytes, *, sha256_hex: str) -> None:
        put = self.create_presigned_put(object_key, content_length=len(raw), sha256_hex=sha256_hex)
        try:
            resp = (self._http_client or httpx).put(put.url, content=raw, headers=put.headers, timeout=self.timeout_s)
        except httpx.RequestError as exc:
            raise BackendError(502, "artifact_upload_failed", f"Object storage did not accept the result ({type(exc).__name__}).") from None
        if resp.status_code >= 300:
            raise map_storage_http_error("PUT", int(resp.status_code), object_key=object_key, body_text=resp.text)

    def _sign_request_headers(self, method: str, uri: str) -> dict[str, str]:
        now = dt.datetime.now(dt.timezone.utc)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")
        scope = f"{date_stamp}/{self.region}/s3/aws4_request"
        payload_hash = hashlib.sha256(b"").hexdigest()
        canonical_headers = (
            f"host:{self._host}\n"
            f"x-amz-content-sha256:{payload_hash}\n"
            f"x-amz-date:{amz_date}\n"
        )
        signed_headers = "host;x-amz-content-sha256;x-amz-date"
        canonical_req = f"{method.upper()}\n{uri}\n\n{canonical_headers}\n{signed_headers}\n{payload_hash}"
        string_to_sign = f"AWS4-HMAC-SHA256\n{amz_date}\n{scope}\n{hashlib.sha256(canonical_req.encode('utf-8')).hexdigest()}"
        signing_key = _sigv4_signing_key(self.secret_access_key, date_stamp, self.region, "s3")
        sig = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
        return {
            "x-amz-date": amz_date,
            "x-amz-content-sha256": payload_hash,
            "Authorization": f"AWS4-HMAC-SHA256 Credential={self.access_key_id}/{scope}, SignedHeaders={signed_headers}, Signature={sig}",
        }

    def _signed_headers(self, method: str, object_key: str) -> dict[str, str]:
        return self._sign_request_headers(method, self._canonical_uri(object_key))

    def head_object_length(self, object_key: str) -> int:
        hdrs = self._signed_headers("HEAD", object_key)
        try:
            resp = self._head(self._object_url(object_key), headers=hdrs, timeout=self.timeout_s, follow_redirects=False)
        except httpx.RequestError as exc:
            log.warning("r2_head_failed exc=%s bucket=%r", type(exc).__name__, self.bucket)
            raise BackendError(502, "artifact_store_unreachable", "Object storage HEAD request failed.") from None
        if resp.status_code >= 400:
            raise map_storage_http_error("HEAD", resp.status_code, object_key=object_key)
        return int(resp.headers.get("content-length", "0"))

    def read_object_bounded(self, object_key: str, *, max_bytes: int = MAX_ARTIFACT_BYTES) -> bytes:
        hdrs = self._signed_headers("GET", object_key)
        buf = bytearray()
        try:
            with self._stream_get(self._object_url(object_key), headers=hdrs, timeout=self.timeout_s) as resp:
                if resp.status_code >= 400:
                    body_preview = ""
                    try:
                        body_preview = resp.read().decode("utf-8", errors="ignore")[:512]
                    except Exception:
                        body_preview = ""
                    raise map_storage_http_error("GET", resp.status_code, object_key=object_key, body_text=body_preview)
                for chunk in resp.iter_bytes(chunk_size=65536):
                    buf.extend(chunk)
                    if len(buf) > max_bytes:
                        raise BackendError(422, "artifact_size_invalid", f"Streamed object exceeded {max_bytes} bytes.")
        except httpx.RequestError as exc:
            log.warning("r2_get_failed exc=%s bucket=%r", type(exc).__name__, self.bucket)
            raise BackendError(502, "artifact_store_unreachable", "Object storage GET request failed.") from None
        return bytes(buf)

    def delete_object(self, object_key: str) -> None:
        hdrs = self._signed_headers("DELETE", object_key)
        try:
            resp = self._delete(self._object_url(object_key), headers=hdrs, timeout=self.timeout_s)
        except httpx.RequestError as exc:
            log.warning("r2_delete_failed exc=%s bucket=%r", type(exc).__name__, self.bucket)
            raise BackendError(502, "artifact_store_unreachable", "Object storage DELETE request failed.") from None
        status = int(resp.status_code)
        # 404 is treated as idempotent success (object already absent); other 4xx/5xx must fail so callers preserve DB state.
        if status >= 400 and status != 404:
            body_preview = ""
            try:
                body_preview = resp.text[:512]
            except Exception:
                body_preview = ""
            log.warning("r2_delete_error status=%d bucket=%r", status, self.bucket)
            raise map_storage_http_error("DELETE", status, object_key=object_key, body_text=body_preview)
