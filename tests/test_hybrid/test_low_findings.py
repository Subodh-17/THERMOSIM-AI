"""Regression tests for the H5.4 low-severity findings L1, L2 and L4, and Round-2 finding R2-10."""

from __future__ import annotations

from pathlib import Path

import pytest

from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from tests.test_hybrid.hybrid_helpers import generate_ed25519_test_keys
from tests.test_hybrid.test_storage_quota_and_deletion import _Harness, _sample_npz


def _admin(h: _Harness) -> dict[str, str]:
    return h.user_headers("admin-sub-1", role="admin")


def test_l1_presigned_put_does_not_outlive_worker_lease(tmp_path: Path) -> None:
    h = _Harness(tmp_path, max_storage_bytes=10_000_000)
    try:
        _, sha, nbytes, _, _ = _sample_npz()
        sim_id = h.submit("u1").json()["simulation_id"]
        c = h.worker_post("/api/internal/workers/jobs/claim", {})
        assert c.json()["job"]["simulation_id"] == sim_id
        up = h.worker_post(
            f"/api/internal/workers/jobs/{sim_id}/upload-url",
            {"attempt": c.json()["job"]["attempt"], "result_bytes": nbytes, "result_sha256": sha},
        )
        assert up.status_code == 200
        assert 0 < up.json()["expires_in_s"] <= h.settings.worker_lease_s
    finally:
        h.close()


def test_l2_r210_worker_registration_requires_ed25519_and_key_rotation_needs_reactivation(tmp_path: Path) -> None:
    h = _Harness(tmp_path, max_storage_bytes=10_000_000)
    try:
        rsa_pub = (
            rsa.generate_private_key(public_exponent=65537, key_size=2048)
            .public_key()
            .public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
            .decode()
        )
        body = {"worker_id": "w-rot-01", "display_name": "Rot", "public_key_pem": rsa_pub}
        assert h.client.post("/api/admin/workers/register", json=body, headers=_admin(h)).status_code == 422
        body["public_key_pem"] = "-----BEGIN PUBLIC KEY-----\nnot-a-key\n-----END PUBLIC KEY-----\n"
        assert h.client.post("/api/admin/workers/register", json=body, headers=_admin(h)).status_code == 422

        _, pub_a = generate_ed25519_test_keys()
        body["public_key_pem"] = pub_a
        r = h.client.post("/api/admin/workers/register", json=body, headers=_admin(h))
        assert r.status_code == 200 and r.json()["status"] == "pending"
        assert h.client.post("/api/admin/workers/w-rot-01/active", headers=_admin(h)).json()["status"] == "active"

        # Re-registering the same key keeps the worker active.
        assert h.client.post("/api/admin/workers/register", json=body, headers=_admin(h)).json()["status"] == "active"
        # A new key drops it back to pending until an admin re-activates it.
        _, pub_b = generate_ed25519_test_keys()
        body["public_key_pem"] = pub_b
        assert h.client.post("/api/admin/workers/register", json=body, headers=_admin(h)).json()["status"] == "pending"

        row = h.repo._conn.execute(
            "SELECT actor_type, actor_id FROM audit_log WHERE action = 'worker_status_changed' AND target_id = 'w-rot-01'"
        ).fetchone()
        assert (row["actor_type"], row["actor_id"]) == ("user", "admin-sub-1")

        # Revocation sticks: re-registering a revoked worker with yet another key must not clear it.
        assert h.client.post("/api/admin/workers/w-rot-01/revoked", headers=_admin(h)).json()["status"] == "revoked"
        _, pub_c = generate_ed25519_test_keys()
        body["public_key_pem"] = pub_c
        assert h.client.post("/api/admin/workers/register", json=body, headers=_admin(h)).json()["status"] == "revoked"

        # Non-admins cannot register workers.
        assert h.client.post("/api/admin/workers/register", json=body, headers=h.user_headers("u1")).status_code == 403
    finally:
        h.close()


def test_l4_non_hex_sha256_is_422_and_token_errors_are_generic(tmp_path: Path) -> None:
    h = _Harness(tmp_path, max_storage_bytes=10_000_000)
    try:
        _, _, nbytes, _, _ = _sample_npz()
        sim_id = h.submit("u1").json()["simulation_id"]
        c = h.worker_post("/api/internal/workers/jobs/claim", {})
        up = h.worker_post(
            f"/api/internal/workers/jobs/{sim_id}/upload-url",
            {"attempt": c.json()["job"]["attempt"], "result_bytes": nbytes, "result_sha256": "z" * 64},
        )
        assert up.status_code == 422

        expired = h.oidc.mint("u1", ttl_s=-3600)
        r = h.client.get("/api/simulations", headers={"Authorization": f"Bearer {expired}"})
        assert r.status_code == 401
        msg = r.json()["detail"]["message"] if isinstance(r.json().get("detail"), dict) else str(r.json())
        assert "expired" not in msg.lower() and "signature" not in msg.lower()
    finally:
        h.close()


def test_local_store_accepts_windows_extended_length_resolve_but_still_blocks_escape(tmp_path: Path, monkeypatch) -> None:
    """Windows 3.11 resolve() returns \\\\?\\C:\\... for a file mid-unlink; that made a valid key a spurious 400."""
    from thermosim.backend.artifacts import LocalDirectoryArtifactStore
    from thermosim.backend.core import BackendError

    store = LocalDirectoryArtifactStore(tmp_path / "art")
    real_resolve = Path.resolve
    monkeypatch.setattr(Path, "resolve", lambda self, strict=False: Path("\\\\?\\" + str(real_resolve(self, strict))))
    key = "results/abc/sim/attempt_1.npz"
    assert store._safe_path(key) == store.root_dir / "results" / "abc" / "sim" / "attempt_1.npz"
    with pytest.raises(BackendError):
        store._safe_path("../outside.npz")


def test_local_store_never_resolves_the_file_itself(tmp_path: Path, monkeypatch) -> None:
    """A file mid-delete can resolve to NTFS's C:\\$Extend\\$Deleted\\...; only the directory may be resolved."""
    from thermosim.backend.artifacts import LocalDirectoryArtifactStore
    from thermosim.backend.core import BackendError

    store = LocalDirectoryArtifactStore(tmp_path / "art")
    real_resolve = Path.resolve

    def _resolve(self: Path, strict: bool = False) -> Path:
        if self.suffix == ".npz":
            return Path("C:\\$Extend\\$Deleted\\0132000000043018")
        return real_resolve(self, strict)

    monkeypatch.setattr(Path, "resolve", _resolve)
    key = "results/abc/sim/attempt_1.npz"
    assert store._safe_path(key) == store.root_dir / "results" / "abc" / "sim" / "attempt_1.npz"
    for bad in ("../x.npz", "results/../../x.npz", "results/..", ""):
        with pytest.raises(BackendError):
            store._safe_path(bad)
    store.delete_object(key)  # missing object: idempotent success
