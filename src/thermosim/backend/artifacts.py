"""Private object storage client (AWS SigV4 / R2) and anti-OOM/zip-bomb .npz verification."""

from __future__ import annotations

import base64
from dataclasses import dataclass
import datetime as dt
import hashlib
import hmac
import io
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import quote, urlparse
import zipfile

import httpx
import numpy as np

from .core import BackendError

MAX_ARTIFACT_BYTES = 33_554_432  # 32 MiB hard upload & read cap
ALLOWED_NPZ_MEMBERS = frozenset({"x.npy", "y.npy", "t.npy", "T_field.npy"})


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


class LocalDirectoryArtifactStore:
    """Filesystem-backed ArtifactStore supporting local/controlled HTTP test presigned upload flows."""

    def __init__(self, root_dir: Path, *, put_base_url: str = "http://local-artifacts.test/put") -> None:
        self.root_dir = Path(root_dir).resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.put_base_url = put_base_url.rstrip("/")

    def _safe_path(self, object_key: str) -> Path:
        clean = object_key.lstrip("/")
        target = (self.root_dir / clean).resolve()
        if target == self.root_dir or self.root_dir not in target.parents:
            raise BackendError(400, "invalid_object_key", "Object key escapes artifact root.")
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

    def write_direct(self, object_key: str, raw: bytes) -> None:
        target = self._safe_path(object_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(raw)
        tmp.replace(target)

    def head_object_length(self, object_key: str) -> int:
        target = self._safe_path(object_key)
        if not target.is_file():
            raise BackendError(404, "artifact_not_found", f"Artifact '{object_key}' not found in object store.")
        return int(target.stat().st_size)

    def read_object_bounded(self, object_key: str, *, max_bytes: int = MAX_ARTIFACT_BYTES) -> bytes:
        target = self._safe_path(object_key)
        if not target.is_file():
            raise BackendError(404, "artifact_not_found", f"Artifact '{object_key}' not found in object store.")
        size = target.stat().st_size
        if size > max_bytes:
            raise BackendError(422, "artifact_size_invalid", f"Object size {size} exceeds max_bytes={max_bytes}.")
        with target.open("rb") as fh:
            data = fh.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise BackendError(422, "artifact_size_invalid", f"Object read exceeded max_bytes={max_bytes}.")
        return data

    def delete_object(self, object_key: str) -> None:
        self._safe_path(object_key).unlink(missing_ok=True)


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
    ) -> None:
        self.endpoint_url = endpoint_url.rstrip("/")
        self.bucket = bucket
        self.access_key_id = access_key_id
        self.secret_access_key = secret_access_key
        self.region = region
        self.timeout_s = float(timeout_s)
        parsed = urlparse(self.endpoint_url)
        if parsed.scheme != "https" and parsed.hostname not in ("127.0.0.1", "localhost"):
            raise ValueError("Object storage endpoint must use HTTPS.")
        self._host = parsed.netloc
        self._base_path = parsed.path.rstrip("/")

    def _canonical_uri(self, object_key: str) -> str:
        clean = object_key.lstrip("/")
        prefix = f"{self._base_path}/{quote(self.bucket, safe='')}"
        return f"{prefix}/{quote(clean, safe='/')}"

    def _object_url(self, object_key: str) -> str:
        parsed = urlparse(self.endpoint_url)
        return f"{parsed.scheme}://{self._host}{self._canonical_uri(object_key)}"

    def ping(self) -> bool:
        return bool(self.endpoint_url and self.bucket and self.access_key_id and self.secret_access_key)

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

    def _signed_headers(self, method: str, object_key: str) -> dict[str, str]:
        now = dt.datetime.now(dt.timezone.utc)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")
        scope = f"{date_stamp}/{self.region}/s3/aws4_request"
        uri = self._canonical_uri(object_key)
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

    def head_object_length(self, object_key: str) -> int:
        hdrs = self._signed_headers("HEAD", object_key)
        resp = httpx.head(self._object_url(object_key), headers=hdrs, timeout=self.timeout_s)
        if resp.status_code == 404:
            raise BackendError(404, "artifact_not_found", f"Artifact '{object_key}' not found.")
        if resp.status_code >= 400:
            raise BackendError(502, "artifact_store_error", f"HEAD object failed ({resp.status_code}).")
        return int(resp.headers.get("content-length", "0"))

    def read_object_bounded(self, object_key: str, *, max_bytes: int = MAX_ARTIFACT_BYTES) -> bytes:
        hdrs = self._signed_headers("GET", object_key)
        buf = bytearray()
        with httpx.stream("GET", self._object_url(object_key), headers=hdrs, timeout=self.timeout_s) as resp:
            if resp.status_code == 404:
                raise BackendError(404, "artifact_not_found", f"Artifact '{object_key}' not found.")
            if resp.status_code >= 400:
                raise BackendError(502, "artifact_store_error", f"GET object failed ({resp.status_code}).")
            for chunk in resp.iter_bytes(chunk_size=65536):
                buf.extend(chunk)
                if len(buf) > max_bytes:
                    raise BackendError(422, "artifact_size_invalid", f"Streamed object exceeded {max_bytes} bytes.")
        return bytes(buf)

    def delete_object(self, object_key: str) -> None:
        hdrs = self._signed_headers("DELETE", object_key)
        httpx.delete(self._object_url(object_key), headers=hdrs, timeout=self.timeout_s)
