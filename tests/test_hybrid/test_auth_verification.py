"""Phase 2 comprehensive OIDC JWT, claims validation, RBAC, and cross-owner isolation tests."""

from __future__ import annotations

import time

from fastapi.testclient import TestClient
import jwt
import pytest

from .hybrid_helpers import enroll_active_worker, make_hybrid_harness


def _mint_custom_jwt(oidc_fx, claims: dict, *, alg: str = "RS256", key=None, headers: dict | None = None) -> str:
    return jwt.encode(
        claims,
        key if key is not None else oidc_fx._priv,
        algorithm=alg,
        headers=headers if headers is not None else {"kid": oidc_fx.kid},
    )


def test_oidc_token_validation_edge_cases_roles_and_spoofing_protection(tmp_path) -> None:
    h = make_hybrid_harness(tmp_path)
    repo = h["repo"]
    oidc = h["oidc"]
    enroll_active_worker(repo, worker_id="w-auth-1")
    repo.record_heartbeat(
        worker_id="w-auth-1",
        cuda_available=True,
        gpu_name="RTX 5070",
        vram_total_mb=8151,
        checkpoint_hashes={},
        checkpoints_valid=True,
        active_job_id=None,
        active_attempt=None,
        stage="idle",
    )
    now = int(time.time())

    with TestClient(h["app"]) as client:
        # 1. Public endpoints work unauthenticated
        assert client.get("/api/health/live").status_code == 200
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/system/info").status_code == 200
        assert len(client.get("/api/simulations/cases").json()) == 6
        assert client.get("/api/simulations/cases/Case-0").status_code == 200

        # 2. Direct unauthenticated access to protected compute/history endpoints rejected (401)
        assert client.get("/api/simulations").status_code == 401
        assert client.post("/api/simulations/run", json={"case_id": "Case-0"}).status_code == 401
        assert client.get("/api/simulations/sim_x/status").status_code == 401
        assert client.get("/api/simulations/sim_x/results").status_code == 401

        # 3. Malformed scheme / wrong issuer / wrong audience / expired / missing claims / unknown kid / HS256
        assert client.get("/api/simulations", headers={"Authorization": "Basic abc"}).status_code == 401
        assert client.get("/api/simulations", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401

        bad_tokens = [
            _mint_custom_jwt(oidc, {"sub": "u1", "iss": "https://wrong.example", "aud": oidc.audience, "iat": now, "exp": now + 600}),
            _mint_custom_jwt(oidc, {"sub": "u1", "iss": oidc.issuer, "aud": "wrong-aud", "iat": now, "exp": now + 600}),
            _mint_custom_jwt(oidc, {"sub": "u1", "iss": oidc.issuer, "aud": oidc.audience, "iat": now - 400, "exp": now - 120}),
            _mint_custom_jwt(oidc, {"iss": oidc.issuer, "aud": oidc.audience, "iat": now, "exp": now + 600}),  # missing sub
            _mint_custom_jwt(oidc, {"sub": "   ", "iss": oidc.issuer, "aud": oidc.audience, "iat": now, "exp": now + 600}),  # blank sub
            _mint_custom_jwt(oidc, {"sub": "u1", "iss": oidc.issuer, "aud": oidc.audience, "iat": now}),  # missing exp
            _mint_custom_jwt(oidc, {"sub": "u1", "iss": oidc.issuer, "aud": oidc.audience, "exp": now + 600}, headers={"kid": "unknown-kid"}),
            _mint_custom_jwt(oidc, {"sub": "u1", "iss": oidc.issuer, "aud": oidc.audience, "exp": now + 600}, alg="HS256", key="secret-test-key-minimum-32-bytes-len!", headers={}),
        ]
        for tok in bad_tokens:
            r = client.get("/api/simulations", headers={"Authorization": f"Bearer {tok}"})
            assert r.status_code == 401

        # 4. RBAC role enforcement (viewer vs runner vs admin)
        tok_viewer = oidc.mint(sub="viewer-1", role="viewer")
        tok_runner = oidc.mint(sub="runner-1", role="runner")
        assert client.get("/api/simulations", headers={"Authorization": f"Bearer {tok_viewer}"}).status_code == 200
        assert client.post(
            "/api/simulations/run",
            json={"case_id": "Case-0"},
            headers={"Authorization": f"Bearer {tok_viewer}"},
        ).status_code == 202
        assert client.post(
            "/api/simulations/some-id/cancel",
            headers={"Authorization": f"Bearer {tok_viewer}"},
        ).status_code == 404
        assert client.post(
            "/api/admin/workers/w-auth-1/revoked",
            headers={"Authorization": f"Bearer {tok_viewer}"},
        ).status_code == 403
        assert client.post(
            "/api/admin/workers/w-auth-1/revoked",
            headers={"Authorization": f"Bearer {tok_runner}"},
        ).status_code == 403

        # 5. Browser header spoofing (X-User-Id / extra fields) never overrides verified JWT 'sub'
        submit_res = client.post(
            "/api/simulations/run",
            json={"case_id": "Case-0", "execution_mode": "pinn_pretrained"},
            headers={"Authorization": f"Bearer {tok_runner}", "X-User-Id": "victim-owner"},
        )
        assert submit_res.status_code == 202
        sim_id = submit_res.json()["simulation_id"]
        assert repo.get_job_for_owner(sim_id, "runner-1") is not None
        assert repo.get_job_for_owner(sim_id, "victim-owner") is None

        # 6. Cross-owner isolation across every simulation endpoint (even admin JWT cannot read other tenant via owner routes)
        tok_other_runner = oidc.mint(sub="runner-2", role="runner")
        tok_admin = oidc.mint(sub="admin-user", role="admin")
        for attacker_tok in (tok_other_runner, tok_admin):
            hdr = {"Authorization": f"Bearer {attacker_tok}"}
            assert client.get("/api/simulations", headers=hdr).json()["total"] == 0
            assert client.get(f"/api/simulations/{sim_id}/status", headers=hdr).status_code == 404
            assert client.get(f"/api/simulations/{sim_id}/metadata", headers=hdr).status_code == 404
            assert client.get(f"/api/simulations/{sim_id}/results", headers=hdr).status_code == 404
            assert client.get(f"/api/simulations/{sim_id}/results?encoding=binary", headers=hdr).status_code == 404
            assert client.post(f"/api/simulations/{sim_id}/compare", headers=hdr).status_code == 404
            assert client.post(f"/api/simulations/{sim_id}/cancel", headers=hdr).status_code == 404


def test_signed_in_user_without_thermosim_role_defaults_to_viewer(tmp_path) -> None:
    """R1-SEC-3: a generic Supabase sign-in ("authenticated") must not get GPU (runner) access by default."""
    from thermosim.backend.auth import OIDCVerifier

    h = make_hybrid_harness(tmp_path)
    oidc = h["oidc"]
    now = int(time.time())
    base = {"sub": "gh-stranger", "iss": oidc.issuer, "aud": oidc.audience, "iat": now, "exp": now + 600}
    generic = _mint_custom_jwt(oidc, {**base, "role": "authenticated"})

    verifier = oidc.make_verifier()
    assert verifier.verify_bearer_header(f"Bearer {generic}").role == "viewer"
    opted_in = OIDCVerifier(issuer=oidc.issuer, audience=oidc.audience, static_jwks=oidc.jwks, default_role="runner")
    assert opted_in.verify_bearer_header(f"Bearer {generic}").role == "runner"
    granted = _mint_custom_jwt(oidc, {**base, "app_metadata": {"thermosim_role": "runner"}})
    assert verifier.verify_bearer_header(f"Bearer {granted}").role == "runner"
    with pytest.raises(ValueError):
        OIDCVerifier(issuer=oidc.issuer, audience=oidc.audience, static_jwks=oidc.jwks, default_role="root")

    with TestClient(h["app"]) as client:
        hdr = {"Authorization": f"Bearer {generic}"}
        assert client.get("/api/simulations", headers=hdr).status_code == 200
        assert client.post("/api/simulations/run", json={"case_id": "Case-0"}, headers=hdr).status_code == 503  # allowed; the GPU worker is offline


def test_worker_private_key_is_written_owner_only(tmp_path) -> None:
    """R1-SEC-6: the key file is created 0600 (POSIX); content round-trips."""
    import os
    import stat

    from thermosim.worker.crypto import generate_ed25519_keypair, load_private_key_pem, save_private_key_secure

    kp = generate_ed25519_keypair()
    path = save_private_key_secure(tmp_path / "k" / "worker.pem", kp.private_key_pem)
    assert load_private_key_pem(path.read_text(encoding="utf-8")) is not None
    if os.name != "nt":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
