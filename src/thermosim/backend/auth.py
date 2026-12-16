"""Authentication, RBAC, and worker request-signature verification for hybrid Cloud API mode."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import time
from typing import Any, Callable, Iterable

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key
import jwt
from jwt import InvalidTokenError, PyJWKClient

from .core import BackendError

ALLOWED_USER_ROLES = frozenset({"viewer", "runner", "admin"})


@dataclass(frozen=True)
class AuthenticatedUser:
    """Verified OIDC user identity extracted from a Bearer JWT."""

    sub: str
    role: str = "viewer"
    email: str | None = None
    scopes: tuple[str, ...] = ()

    @property
    def owner_key(self) -> str:
        """Return URL/S3-safe pseudonymous owner key derived deterministically from OIDC sub."""
        return hashlib.sha256(self.sub.encode("utf-8")).hexdigest()[:32]


@dataclass(frozen=True)
class AuthenticatedWorker:
    """Verified local GPU worker identity from Ed25519 request proof."""

    worker_id: str
    status: str


def _extract_role(claims: dict[str, Any], default_role: str) -> str:
    app_meta = claims.get("app_metadata")
    candidates: list[Any] = [claims.get("thermosim_role"), claims.get("role")]
    if isinstance(app_meta, dict):
        candidates.insert(0, app_meta.get("thermosim_role") or app_meta.get("role"))
    for cand in candidates:
        if isinstance(cand, str):
            norm = cand.strip().lower()
            if norm in ALLOWED_USER_ROLES:
                return norm
    # Any signed-in identity without an explicit THERMOSIM role (e.g. Supabase's generic "authenticated")
    # gets the configured default, "viewer" unless the deployer opts in: GPU access is granted, not assumed.
    return default_role


class OIDCVerifier:
    """Fail-closed asymmetric OIDC/JWT Bearer verifier (RS256/ES256/EdDSA only)."""

    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        jwks_url: str | None = None,
        static_jwks: dict[str, Any] | None = None,
        algorithms: tuple[str, ...] = ("RS256", "ES256", "EdDSA"),
        default_role: str = "viewer",
        leeway_s: int = 30,
    ) -> None:
        if not issuer or not audience:
            raise ValueError("OIDCVerifier requires non-empty issuer and audience.")
        if not jwks_url and static_jwks is None:
            raise ValueError("OIDCVerifier requires either jwks_url or static_jwks.")
        self.issuer = issuer.rstrip("/")
        self.audience = audience
        self.algorithms = algorithms
        if default_role not in ALLOWED_USER_ROLES:
            raise ValueError(f"default_role must be one of {sorted(ALLOWED_USER_ROLES)}, got {default_role!r}.")
        self.default_role = default_role
        self.leeway_s = max(0, int(leeway_s))
        self._jwks_client = PyJWKClient(jwks_url, cache_keys=True) if jwks_url else None
        self._static_jwks = static_jwks

    def _resolve_key(self, token: str) -> Any:
        try:
            header = jwt.get_unverified_header(token)
        except InvalidTokenError as exc:
            raise BackendError(401, "invalid_token", "Malformed JWT header.") from exc

        alg = str(header.get("alg") or "")
        if alg not in self.algorithms:
            raise BackendError(401, "invalid_token", f"Unsupported JWT algorithm '{alg}'.")

        if self._static_jwks is not None:
            keys = self._static_jwks.get("keys", [])
            kid = header.get("kid")
            for k in keys:
                if kid is None or k.get("kid") == kid:
                    return jwt.PyJWK.from_dict(k).key
            raise BackendError(401, "invalid_token", "Signing key id not found in JWKS.")

        assert self._jwks_client is not None
        try:
            return self._jwks_client.get_signing_key_from_jwt(token).key
        except Exception as exc:
            raise BackendError(401, "invalid_token", "Unable to resolve JWT signing key.") from exc

    def verify_bearer_header(self, auth_header: str | None) -> AuthenticatedUser:
        """Verify Authorization: Bearer <jwt> header and return AuthenticatedUser or raise 401."""
        if not auth_header:
            raise BackendError(401, "unauthorized", "Missing Authorization Bearer token.")
        parts = auth_header.strip().split(None, 1)
        if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
            raise BackendError(401, "unauthorized", "Authorization header must use Bearer scheme.")
        token = parts[1].strip()
        key = self._resolve_key(token)
        try:
            claims = jwt.decode(
                token,
                key=key,
                algorithms=list(self.algorithms),
                audience=self.audience,
                issuer=self.issuer,
                leeway=self.leeway_s,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except InvalidTokenError as exc:
            raise BackendError(401, "unauthorized", f"Token verification failed: {exc}") from exc

        sub = str(claims.get("sub") or "").strip()
        if not sub:
            raise BackendError(401, "unauthorized", "JWT lacks a non-empty 'sub' claim.")
        role = _extract_role(claims, self.default_role)
        raw_scope = str(claims.get("scope") or "").strip()
        scopes = tuple(s for s in raw_scope.split() if s)
        email = str(claims["email"]) if claims.get("email") is not None else None
        return AuthenticatedUser(sub=sub, role=role, email=email, scopes=scopes)


def require_role(user: AuthenticatedUser, allowed_roles: Iterable[str]) -> None:
    """Enforce coarse RBAC role check, raising HTTP 403 on insufficient permissions."""
    if user.role not in set(allowed_roles):
        raise BackendError(403, "forbidden", f"Role '{user.role}' lacks permission for this action.")


def build_worker_signing_payload(
    *,
    method: str,
    path: str,
    timestamp: str,
    nonce: str,
    body: bytes,
) -> bytes:
    """Canonical worker request signing string matching worker Ed25519 client."""
    body_sha = hashlib.sha256(body).hexdigest()
    msg = f"{method.upper()}\n{path}\n{timestamp}\n{nonce}\n{body_sha}"
    return msg.encode("utf-8")


class WorkerSignatureVerifier:
    """Verify Ed25519 worker request proof, ±30s timestamp window, and multi-replica nonce replay cache."""

    def __init__(
        self,
        *,
        get_worker: Callable[[str], dict[str, Any] | None],
        consume_nonce: Callable[[str, str, int], bool],
        max_skew_s: int = 30,
        nonce_ttl_s: int = 90,
        now_fn: Callable[[], float] | None = None,
    ) -> None:
        self._get_worker = get_worker
        self._consume_nonce = consume_nonce
        self.max_skew_s = max(1, int(max_skew_s))
        self.nonce_ttl_s = max(self.max_skew_s, int(nonce_ttl_s))
        self._now = now_fn or time.time

    def verify_request(
        self,
        *,
        headers: dict[str, str],
        method: str,
        path: str,
        body: bytes,
    ) -> AuthenticatedWorker:
        """Authenticate an inbound worker HTTP request fail-closed."""
        # Reject user JWT plane cross-use explicitly
        lower_h = {k.lower(): v for k, v in headers.items()}
        if "authorization" in lower_h:
            raise BackendError(403, "forbidden", "User Bearer authentication is forbidden on worker endpoints.")

        worker_id = (lower_h.get("x-worker-id") or "").strip()
        ts_raw = (lower_h.get("x-worker-timestamp") or "").strip()
        nonce = (lower_h.get("x-worker-nonce") or "").strip()
        sig_hex = (lower_h.get("x-worker-signature") or "").strip()

        if not worker_id or not ts_raw or not nonce or not sig_hex:
            raise BackendError(
                401,
                "worker_unauthorized",
                "Missing required worker authentication headers (X-Worker-Id, X-Worker-Timestamp, X-Worker-Nonce, X-Worker-Signature).",
            )

        if len(nonce) < 8 or len(nonce) > 128:
            raise BackendError(401, "worker_unauthorized", "Invalid X-Worker-Nonce length.")

        try:
            ts_val = int(ts_raw)
        except ValueError as exc:
            raise BackendError(401, "worker_unauthorized", "X-Worker-Timestamp must be integer UTC epoch seconds.") from exc

        now_s = float(self._now())
        if abs(now_s - ts_val) > self.max_skew_s:
            raise BackendError(401, "worker_timestamp_skew", "Worker request timestamp outside ±30s replay window.")

        worker = self._get_worker(worker_id)
        if worker is None:
            raise BackendError(403, "worker_unknown", f"Unknown worker '{worker_id}'.")
        status = str(worker.get("status") or "")
        if status != "active":
            raise BackendError(403, "worker_not_active", f"Worker '{worker_id}' status is '{status}' (active required).")

        pub_pem = str(worker.get("public_key_pem") or "")
        try:
            pub_obj = load_pem_public_key(pub_pem.encode("utf-8"))
        except Exception as exc:
            raise BackendError(403, "worker_key_invalid", "Stored worker public key is invalid.") from exc
        if not isinstance(pub_obj, Ed25519PublicKey):
            raise BackendError(403, "worker_key_invalid", "Stored worker key must be Ed25519.")

        try:
            sig_bytes = bytes.fromhex(sig_hex)
        except ValueError as exc:
            raise BackendError(401, "worker_signature_invalid", "X-Worker-Signature must be hex-encoded.") from exc

        payload = build_worker_signing_payload(
            method=method,
            path=path,
            timestamp=ts_raw,
            nonce=nonce,
            body=body,
        )
        try:
            pub_obj.verify(sig_bytes, payload)
        except InvalidSignature as exc:
            raise BackendError(401, "worker_signature_invalid", "Worker Ed25519 signature verification failed.") from exc

        if not self._consume_nonce(worker_id, nonce, self.nonce_ttl_s):
            raise BackendError(401, "worker_replay_detected", "Worker request nonce already consumed.")

        return AuthenticatedWorker(worker_id=worker_id, status=status)


def constant_time_equal_sha256(a: str, b: str) -> bool:
    """Compare lowercase SHA-256 hex digests in constant time."""
    return hmac.compare_digest(a.lower(), b.lower())
