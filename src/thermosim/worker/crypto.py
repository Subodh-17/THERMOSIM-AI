"""Ed25519 key generation, secure storage, and canonical request signing for zone 3 worker."""

from __future__ import annotations

from dataclasses import dataclass
import logging
import os
from pathlib import Path
import time
from typing import Callable
import uuid

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
    load_pem_private_key,
)

from thermosim.backend.auth import build_worker_signing_payload

log = logging.getLogger("thermosim.worker.crypto")


@dataclass(frozen=True)
class WorkerKeyPair:
    """Ed25519 key material wrapper (private key bytes never exposed in repr/logs)."""

    private_key_pem: str
    public_key_pem: str

    def __repr__(self) -> str:
        return "WorkerKeyPair(<redacted>)"


def generate_ed25519_keypair() -> WorkerKeyPair:
    """Generate a fresh Ed25519 keypair for worker outbound authentication."""
    priv = Ed25519PrivateKey.generate()
    priv_pem = priv.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()).decode("utf-8")
    pub_pem = priv.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo).decode("utf-8")
    return WorkerKeyPair(private_key_pem=priv_pem, public_key_pem=pub_pem)


def save_private_key_secure(key_path: Path, private_key_pem: str) -> Path:
    """Persist Ed25519 private key with restrictive file permissions."""
    path = Path(key_path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    # Create with 0600 from the start: no window in which the key is world-readable (POSIX; Windows ignores mode).
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(private_key_pem.encode("utf-8"))
    try:
        os.chmod(path, 0o600)  # also tightens a pre-existing file, whose mode O_CREAT does not change
    except OSError as exc:
        log.warning("the private key file could not be made readable for this user only (%s)", type(exc).__name__)
    return path


def load_private_key_pem(pem_text: str) -> Ed25519PrivateKey:
    """Parse PEM-encoded Ed25519 private key cleanly."""
    key = load_pem_private_key(pem_text.encode("utf-8"), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("Worker private key must be Ed25519.")
    return key


def sign_worker_request(
    *,
    worker_id: str,
    private_key: Ed25519PrivateKey,
    method: str,
    path: str,
    body: bytes,
    now_fn: Callable[[], float] | None = None,
    nonce: str | None = None,
) -> dict[str, str]:
    """Build replay-resistant Ed25519 authentication headers for an outbound worker request."""
    ts_str = str(int((now_fn or time.time)()))
    req_nonce = nonce or uuid.uuid4().hex
    payload = build_worker_signing_payload(
        method=method,
        path=path,
        timestamp=ts_str,
        nonce=req_nonce,
        body=body,
    )
    sig_hex = private_key.sign(payload).hex()
    return {
        "X-Worker-Id": worker_id,
        "X-Worker-Timestamp": ts_str,
        "X-Worker-Nonce": req_nonce,
        "X-Worker-Signature": sig_hex,
    }
