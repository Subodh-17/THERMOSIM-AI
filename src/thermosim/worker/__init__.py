"""Outbound-only local GPU worker package for THERMOSIM AI hybrid architecture."""

from .client import WorkerAPIClient
from .crypto import (
    WorkerKeyPair,
    generate_ed25519_keypair,
    load_private_key_pem,
    save_private_key_secure,
    sign_worker_request,
)
from .runner import WorkerConfig, WorkerRunner, compute_canonical_checkpoint_hashes, probe_local_cuda

__all__ = [
    "WorkerAPIClient",
    "WorkerConfig",
    "WorkerKeyPair",
    "WorkerRunner",
    "compute_canonical_checkpoint_hashes",
    "generate_ed25519_keypair",
    "load_private_key_pem",
    "probe_local_cuda",
    "save_private_key_secure",
    "sign_worker_request",
]
