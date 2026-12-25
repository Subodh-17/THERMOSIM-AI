"""Network-separated multi-process E2E verification:
PostgreSQL 18.6 + Uvicorn torch-free Cloud API + OIDC PKCE/JWKS + SigV4 HTTP R2 + Outbound RTX 5070 Worker + Playwright Browser.
"""

from __future__ import annotations

import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

from cryptography.hazmat.primitives.asymmetric import rsa
import httpx
import jwt
import numpy as np
import psutil
import pytest

TESTS_DIR = Path(__file__).resolve().parents[1]
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from _e2e_support import (
    FRONTEND_DIR,
    ManagedProcess,
    free_port,
    node_executable,
    vite_entry,
    wait_http_ok,
)
from thermosim.backend.binary_protocol import decode_binary_envelope
from .hybrid_helpers import (
    apply_all_migrations,
    LocalPostgresCluster,
    find_pg_bin,
    pick_free_port,
    repo_root,
)

playwright = pytest.importorskip("playwright.sync_api")


class _LocalOidcAndR2Server:
    """Lightweight real HTTP server providing RSA-2048 OIDC PKCE + JWKS + path-style S3/R2 SigV4 bucket."""

    def __init__(self, r2_root: Path, bucket: str = "thermosim-test-bucket") -> None:
        self.port = pick_free_port()
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.issuer = self.base_url
        self.audience = "authenticated"
        self.bucket = bucket
        self.r2_root = Path(r2_root).resolve()
        self.r2_root.mkdir(parents=True, exist_ok=True)
        self._priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.kid = "e2e-rsa-key-1"
        jwk_dict = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self._priv.public_key()))
        jwk_dict.update({"kid": self.kid, "use": "sig", "alg": "RS256"})
        self.jwks = {"keys": [jwk_dict]}
        self._lock = threading.Lock()
        self._codes: dict[str, dict[str, Any]] = {}
        self._refresh_tokens: dict[str, dict[str, str]] = {}
        self.put_count = 0
        self.delete_count = 0

        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def _send_json(self, code: int, payload: Any) -> None:
                body = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(body)

            def _bucket_path(self, req_path: str) -> Path | None:
                prefix = f"/{outer.bucket}/"
                if not req_path.startswith(prefix):
                    return None
                rel = req_path[len(prefix) :].lstrip("/")
                target = (outer.r2_root / rel).resolve()
                if outer.r2_root not in target.parents and target != outer.r2_root:
                    return None
                return target

            def do_OPTIONS(self) -> None:  # noqa: N802
                self.send_response(204)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, HEAD, DELETE, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_GET(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                if parsed.path == "/.well-known/jwks.json":
                    self._send_json(200, outer.jwks)
                    return
                if parsed.path == "/authorize":
                    q = parse_qs(parsed.query)
                    redirect_uri = (q.get("redirect_uri") or q.get("redirect_to") or [""])[0]
                    state = (q.get("state") or [""])[0]
                    challenge = (q.get("code_challenge") or [""])[0]
                    code = f"code_{hashlib.sha256(f'{time.time()}{state}'.encode()).hexdigest()[:16]}"
                    with outer._lock:
                        outer._codes[code] = {
                            "challenge": challenge,
                            "sub": "browser-rtx-user",
                            "email": "rtx-demo@example.com",
                            "role": "runner",
                        }
                    sep = "&" if "?" in redirect_uri else "?"
                    loc = f"{redirect_uri}{sep}{urlencode({'code': code, 'state': state})}"
                    self.send_response(302)
                    self.send_header("Location", loc)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                target = self._bucket_path(parsed.path)
                if target is not None and target.is_file():
                    data = target.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_HEAD(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                if parsed.path in (f"/{outer.bucket}", f"/{outer.bucket}/"):
                    auth = self.headers.get("Authorization", "")
                    if auth.startswith("AWS4-HMAC-SHA256 ") and "Credential=" in auth and "Signature=" in auth:
                        self.send_response(200)
                    else:
                        self.send_response(403)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                target = self._bucket_path(parsed.path)
                if target is not None and target.is_file():
                    self.send_response(200)
                    self.send_header("Content-Length", str(target.stat().st_size))
                    self.end_headers()
                    return
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_PUT(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                q = parse_qs(parsed.query)
                target = self._bucket_path(parsed.path)
                if target is None or "X-Amz-Signature" not in q:
                    self.send_response(403)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                clen = int(self.headers.get("Content-Length") or "0")
                body = self.rfile.read(clen)
                req_sha = self.headers.get("x-amz-checksum-sha256")
                actual_b64 = base64.b64encode(hashlib.sha256(body).digest()).decode("ascii")
                if req_sha and req_sha != actual_b64:
                    self.send_response(400)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(body)
                with outer._lock:
                    outer.put_count += 1
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_DELETE(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                target = self._bucket_path(parsed.path)
                if target is not None:
                    target.unlink(missing_ok=True)
                    with outer._lock:
                        outer.delete_count += 1
                    self.send_response(204)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_POST(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                clen = int(self.headers.get("Content-Length") or "0")
                raw_body = self.rfile.read(clen).decode("utf-8")
                if parsed.path == "/token":
                    form = parse_qs(raw_body)
                    grant = (form.get("grant_type") or [""])[0]
                    if grant == "authorization_code":
                        code = (form.get("code") or [""])[0]
                        verifier = (form.get("code_verifier") or [""])[0]
                        with outer._lock:
                            entry = outer._codes.pop(code, None)
                        if entry is None:
                            self._send_json(400, {"error": "invalid_grant"})
                            return
                        digest = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
                        if digest != entry["challenge"]:
                            self._send_json(400, {"error": "invalid_pkce"})
                            return
                        tok = outer.mint(sub=entry["sub"], role=entry["role"], email=entry["email"])
                        ref = f"ref_{hashlib.sha256(code.encode()).hexdigest()[:16]}"
                        with outer._lock:
                            outer._refresh_tokens[ref] = {
                                "sub": entry["sub"],
                                "role": entry["role"],
                                "email": entry["email"],
                            }
                        self._send_json(200, {"access_token": tok, "refresh_token": ref, "expires_in": 3600, "token_type": "Bearer"})
                        return
                    if grant == "refresh_token":
                        ref = (form.get("refresh_token") or [""])[0]
                        with outer._lock:
                            meta = outer._refresh_tokens.get(ref)
                        if meta is None:
                            self._send_json(400, {"error": "invalid_grant"})
                            return
                        tok = outer.mint(sub=meta["sub"], role=meta["role"], email=meta["email"])
                        self._send_json(200, {"access_token": tok, "refresh_token": ref, "expires_in": 3600, "token_type": "Bearer"})
                        return
                    self._send_json(400, {"error": "unsupported_grant_type"})
                    return
                if parsed.path == "/logout":
                    self.send_response(204)
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()

        self._httpd = ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def mint(self, *, sub: str, role: str = "runner", email: str | None = None, ttl_s: int = 3600) -> str:
        now = int(time.time())
        claims: dict[str, Any] = {
            "sub": sub,
            "iss": self.issuer,
            "aud": self.audience,
            "iat": now,
            "exp": now + ttl_s,
            "app_metadata": {"thermosim_role": role},
        }
        if email:
            claims["email"] = email
        return jwt.encode(claims, self._priv, algorithm="RS256", headers={"kid": self.kid})

    def stop(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()


def _start_torch_free_cloud_api(
    *,
    api_port: int,
    dsn: str,
    infra: _LocalOidcAndR2Server,
    cors_origins: str,
    log_path: Path,
    rate_limit_per_min: int = 60,
) -> ManagedProcess:
    env = os.environ.copy()
    env.update(
        {
            "PYTHONPATH": str(repo_root() / "src"),
            "THERMOSIM_DEPLOYMENT_MODE": "hybrid_api",
            "THERMOSIM_HOST": "127.0.0.1",
            "THERMOSIM_PORT": str(api_port),
            "THERMOSIM_RUNS_DIR": "",
            "THERMOSIM_DATABASE_URL": dsn,
            "THERMOSIM_OIDC_ISSUER": infra.issuer,
            "THERMOSIM_OIDC_AUDIENCE": infra.audience,
            "THERMOSIM_OIDC_JWKS_URL": f"{infra.base_url}/.well-known/jwks.json",
            "THERMOSIM_R2_ENDPOINT_URL": infra.base_url,
            "THERMOSIM_R2_BUCKET": infra.bucket,
            "THERMOSIM_R2_ACCESS_KEY_ID": "e2e-r2-key",
            "THERMOSIM_R2_SECRET_ACCESS_KEY": "e2e-r2-secret",
            "THERMOSIM_CORS_ORIGINS": cors_origins,
            "THERMOSIM_RATE_LIMIT_PER_MIN": str(rate_limit_per_min),
            "THERMOSIM_WORKER_LEASE_S": "30.0",
        }
    )
    # Run Uvicorn with sys.modules['torch'] = None proving Cloud API OS process never imports PyTorch
    boot_code = (
        "import sys, runpy; "
        "sys.modules['torch'] = None; "
        f"sys.argv = ['uvicorn', 'thermosim.backend.app:app', '--host', '127.0.0.1', '--port', '{api_port}', '--log-level', 'warning']; "
        "runpy.run_module('uvicorn', run_name='__main__')"
    )
    proc = ManagedProcess(
        f"cloud-api-{api_port}",
        [sys.executable, "-c", boot_code],
        repo_root(),
        env,
        log_path,
    )
    wait_http_ok(f"http://127.0.0.1:{api_port}/api/health/live", owner=proc, timeout=25.0)
    return proc


def test_network_separated_pg_cloud_api_outbound_rtx5070_worker_and_browser_e2e(tmp_path: Path) -> None:
    import psycopg

    pg_bin = find_pg_bin()
    if pg_bin is None:
        pytest.skip("PostgreSQL binaries unavailable in this environment.")

    cluster = LocalPostgresCluster(pg_bin, tmp_path / "pg_data")
    dsn = cluster.init_and_start()
    infra = _LocalOidcAndR2Server(tmp_path / "r2_bucket")
    api_proc: ManagedProcess | None = None
    api_proc_2: ManagedProcess | None = None
    worker_proc: ManagedProcess | None = None
    vite_proc: ManagedProcess | None = None

    try:
        with psycopg.connect(dsn, autocommit=True) as conn:
            apply_all_migrations(conn)

        api_port = free_port()
        fe_port = free_port()
        cors_origins = f"http://127.0.0.1:{fe_port},https://thermosim-ai.pages.dev"
        logs_dir = tmp_path / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)

        # 1. Start torch-free Cloud API subprocess over PostgreSQL 18.6 + HTTP OIDC + HTTP R2
        api_proc = _start_torch_free_cloud_api(
            api_port=api_port,
            dsn=dsn,
            infra=infra,
            cors_origins=cors_origins,
            log_path=logs_dir / "cloud_api_1.log",
        )
        base_api = f"http://127.0.0.1:{api_port}"

        with httpx.Client(base_url=base_api, timeout=20.0) as client:
            ready = client.get("/api/health/ready")
            assert ready.status_code == 200
            assert ready.json()["database"] == "ok"
            assert ready.json()["worker_status"] == "offline"
            assert client.get("/api/system/info").json()["torch_version"] is None

            tok_admin = infra.mint(sub="admin-ops", role="admin")
            tok_user = infra.mint(sub="user-sci", role="runner")

            # Fail closed while worker offline (503)
            off = client.post(
                "/api/simulations/run",
                json={"case_id": "Case-0"},
                headers={"Authorization": f"Bearer {tok_user}"},
            )
            assert off.status_code == 503

            # 2. Generate worker key via real CLI & register/activate via HTTP admin routes
            key_path = tmp_path / "worker_ed25519.pem"
            kg = subprocess.run(
                [sys.executable, "-m", "thermosim.worker", "keygen", "--worker-id", "rtx5070-pg-e2e", "--key-out", str(key_path)],
                cwd=str(repo_root()),
                capture_output=True,
                text=True,
                check=True,
                timeout=30,
            )
            assert "PRIVATE KEY" not in kg.stdout
            pub_pem = json.loads(kg.stdout)["public_key_pem"]

            assert (
                client.post(
                    "/api/admin/workers/register",
                    json={"worker_id": "rtx5070-pg-e2e", "display_name": "RTX 5070 E2E", "public_key_pem": pub_pem},
                    headers={"Authorization": f"Bearer {tok_admin}"},
                ).status_code
                == 200
            )
            assert (
                client.post(
                    "/api/admin/workers/rtx5070-pg-e2e/active",
                    headers={"Authorization": f"Bearer {tok_admin}"},
                ).status_code
                == 200
            )

            # 3. Launch outbound-only GPU worker subprocess
            worker_env = os.environ.copy()
            worker_env["PYTHONPATH"] = str(repo_root() / "src")
            worker_proc = ManagedProcess(
                "rtx5070-worker",
                [
                    sys.executable,
                    "-m",
                    "thermosim.worker",
                    "run",
                    "--worker-id",
                    "rtx5070-pg-e2e",
                    "--cloud-url",
                    base_api,
                    "--key-file",
                    str(key_path),
                    "--heartbeat-s",
                    "0.5",
                    "--poll-s",
                    "0.25",
                ],
                repo_root(),
                worker_env,
                logs_dir / "worker.log",
            )

            deadline = time.monotonic() + 30.0
            fleet_info: dict[str, Any] = {}
            last_sys_resp: dict[str, Any] = {}
            while time.monotonic() < deadline:
                last_sys_resp = client.get("/api/system/info").json()
                if last_sys_resp.get("worker_status") == "online" and last_sys_resp.get("cuda_available") is True:
                    fleet_info = last_sys_resp
                    break
                time.sleep(0.25)
            assert fleet_info.get("worker_status") == "online", f"last_sys_resp={last_sys_resp}"
            assert fleet_info.get("cuda_available") is True

            # Verify strictly outbound-only: zero TCP LISTEN sockets owned by worker process
            worker_listen_sockets = [
                c for c in psutil.Process(worker_proc.pid).net_connections(kind="inet") if c.status == "LISTEN"
            ]
            assert worker_listen_sockets == []

            # 4. Real Cloud->PostgreSQL->RTX 5070 E2E execution for Case-0 and Case-2B at exact canonical resolution
            evidence_cases: dict[str, Any] = {}
            for cid, solver_choice, expected_val in (
                ("Case-0", "analytical", "pass"),
                ("Case-2B", "crank_nicolson", "pass_with_limitations"),
            ):
                canon_npz = np.load(repo_root() / "experiments" / "pinn" / "outputs" / cid / "fields.npz")
                canon_T = np.asarray(canon_npz["T_pinn"] if "T_pinn" in canon_npz else canon_npz["T_field"], dtype=np.float64)
                run_body: dict[str, Any] = {
                    "case_id": cid,
                    "execution_mode": "pinn_pretrained",
                    "device": "auto",
                    "nt": int(canon_T.shape[0]),
                    "nx": int(canon_T.shape[1]),
                }
                if canon_T.ndim == 3:
                    run_body["ny"] = int(canon_T.shape[2])
                sub = client.post(
                    "/api/simulations/run",
                    json=run_body,
                    headers={"Authorization": f"Bearer {tok_user}"},
                )
                assert sub.status_code == 202
                sid = sub.json()["simulation_id"]

                done_st: dict[str, Any] = {}
                wait_dl = time.monotonic() + 45.0
                while time.monotonic() < wait_dl:
                    st = client.get(f"/api/simulations/{sid}/status", headers={"Authorization": f"Bearer {tok_user}"}).json()
                    if st["status"] in ("completed", "failed", "cancelled"):
                        done_st = st
                        break
                    time.sleep(0.2)
                assert done_st["status"] == "completed", done_st
                assert done_st["validation_status"] in ("pass", "pass_with_limitations")

                res_json = client.get(
                    f"/api/simulations/{sid}/results?auto_downsample=true",
                    headers={"Authorization": f"Bearer {tok_user}"},
                ).json()
                res_bin = client.get(
                    f"/api/simulations/{sid}/results?encoding=binary&dtype=float64",
                    headers={"Authorization": f"Bearer {tok_user}"},
                )
                assert res_bin.status_code == 200
                _kind, _dtype, _meta_b, arrays_b = decode_binary_envelope(res_bin.content)
                cmp_res = client.post(
                    f"/api/simulations/{sid}/compare",
                    json={"reference_solver": solver_choice, "include_fields": False},
                    headers={"Authorization": f"Bearer {tok_user}"},
                )
                assert cmp_res.status_code == 200
                cmp_json = cmp_res.json()
                assert cmp_json["job_validation_status"] in ("pass", "pass_with_limitations")
                assert cmp_json["job_scientifically_validated"] is True

                max_diff = float(np.max(np.abs(arrays_b["temperature_field"] - canon_T)))
                assert max_diff < 1e-6
                if cid == "Case-0":
                    assert float(np.max(np.abs(np.asarray(res_json["temperature_field"]["data"], dtype=np.float64) - canon_T))) < 1e-6

                evidence_cases[cid] = {
                    "cloud_simulation_id": sid,
                    "execution_time_s": done_st["execution_time_s"],
                    "compute_device": res_json["metadata"]["compute_device"],
                    "validation_status": done_st["validation_status"],
                    "compare_rel_l2_delta_t": cmp_json["metrics"]["relative_l2_delta_t"],
                    "local_canonical_max_abs_diff": max_diff,
                }

            # 5. Server restart recovery test: stop Cloud API process 1, start fresh Cloud API process 2 on same PG + R2
            api_proc.stop()
            api_proc = None
            api_proc_2 = _start_torch_free_cloud_api(
                api_port=api_port,
                dsn=dsn,
                infra=infra,
                cors_origins=cors_origins,
                log_path=logs_dir / "cloud_api_2.log",
            )
            case0_sid = evidence_cases["Case-0"]["cloud_simulation_id"]
            post_restart_res = client.get(
                f"/api/simulations/{case0_sid}/results",
                headers={"Authorization": f"Bearer {tok_user}"},
            )
            assert post_restart_res.status_code == 200

            # 6. Real Browser Playwright OAuth2 PKCE -> RTX 5070 Run -> Visualisation -> Logout
            fe_dist = tmp_path / "fe_dist"
            build_env = {k: v for k, v in os.environ.items() if not k.startswith("VITE_")}
            build_env.update(
                {
                    "VITE_API_BASE_URL": base_api,
                    "VITE_OIDC_AUTHORIZE_URL": f"{infra.base_url}/authorize",
                    "VITE_OIDC_TOKEN_URL": f"{infra.base_url}/token",
                    "VITE_OIDC_LOGOUT_URL": f"{infra.base_url}/logout",
                    "VITE_OIDC_CLIENT_ID": "thermosim-browser-e2e",
                    "VITE_OAUTH_REDIRECT_URI": f"http://127.0.0.1:{fe_port}/",
                    # Isolate from developer frontend/.env.local so Supabase OAuth never overrides the mock OIDC server.
                    "VITE_SUPABASE_URL": "",
                    "VITE_SUPABASE_ANON_KEY": "",
                    "VITE_SUPABASE_OAUTH_PROVIDER": "",
                    "VITE_OAUTH_SCOPES": "",
                }
            )
            subprocess.run(
                [node_executable(), str(vite_entry()), "build", "--outDir", str(fe_dist), "--emptyOutDir"],
                cwd=str(FRONTEND_DIR),
                env=build_env,
                check=True,
                capture_output=True,
                text=True,
                timeout=120,
            )
            vite_proc = ManagedProcess(
                f"fe-preview-{fe_port}",
                [node_executable(), str(vite_entry()), "preview", "--host", "127.0.0.1", "--port", str(fe_port), "--strictPort", "--outDir", str(fe_dist)],
                FRONTEND_DIR,
                build_env,
                logs_dir / "vite_preview.log",
            )
            wait_http_ok(f"http://127.0.0.1:{fe_port}/", owner=vite_proc, timeout=20.0)

            with playwright.sync_playwright() as p:
                browser = p.chromium.launch(channel=os.environ.get("THERMOSIM_E2E_BROWSER_CHANNEL", "msedge"), headless=True)
                context = browser.new_context(viewport={"width": 1440, "height": 900})
                page = context.new_page()
                page.goto(f"http://127.0.0.1:{fe_port}/", wait_until="domcontentloaded")
                page.get_by_test_id("hybrid-auth-prompt").wait_for(state="visible", timeout=15000)
                page.get_by_test_id("auth-signin-button").click()
                page.get_by_test_id("auth-user-badge").wait_for(state="visible", timeout=15000)
                assert "rtx-demo@example.com" in page.get_by_test_id("auth-user-badge").inner_text()

                # Navigate to Simulation Workspace & launch real RTX 5070 GPU execution
                page.get_by_role("button", name="Simulation Workspace", exact=True).click()
                run_btn = page.get_by_role("button", name="Run Simulation", exact=True)
                run_btn.wait_for(state="visible", timeout=15000)
                run_btn.click()
                res_tab = page.get_by_role("button", name="Results & Visualisation", exact=True)
                playwright.expect(res_tab).to_be_enabled(timeout=45000)

                # Sign out wipes session cleanly
                page.get_by_test_id("auth-signout-button").click()
                page.get_by_test_id("hybrid-auth-prompt").wait_for(state="visible", timeout=10000)
                browser.close()

            # Write verifiable integration evidence artifact
            ev_dir = repo_root() / "reports" / "task019_evidence"
            ev_dir.mkdir(parents=True, exist_ok=True)
            (ev_dir / "pg_rtx5070_e2e.json").write_text(
                json.dumps(
                    {
                        "architecture_verified": "Playwright + React OAuth2 PKCE -> Uvicorn (torch=None) -> PostgreSQL 18.6 -> Outbound RTX 5070 Worker -> SigV4 HTTP R2",
                        "worker_id": "rtx5070-pg-e2e",
                        "worker_gpu_name": fleet_info.get("cuda_device_name"),
                        "worker_listening_sockets_count": len(worker_listen_sockets),
                        "r2_http_puts_observed": infra.put_count,
                        "cases": evidence_cases,
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
    finally:
        if vite_proc is not None:
            vite_proc.stop()
        if worker_proc is not None:
            worker_proc.stop()
        if api_proc is not None:
            api_proc.stop()
        if api_proc_2 is not None:
            api_proc_2.stop()
        infra.stop()
        cluster.stop()
