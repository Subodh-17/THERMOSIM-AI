# TASK 013 — Package D: Production Security Architecture & Threat Model (`P-OPS-01`)

**Finding Addressed:** `P-OPS-01` (High, from `reports/CLAUDE_TASK_012_INDEPENDENT_REVIEW.md`)  
**Scope:** Security posture boundary, remote-deployment architecture specification, threat model, and non-deceptive readiness status.  
**Baseline:** `master` (Packages A–C applied)

> [!IMPORTANT]
> **Deployment Boundary Truth Statement:** Today, THERMOSIM AI is engineered strictly as a **single-user local loopback workbench** (`127.0.0.1`). The backend **does NOT yet implement authentication, authorization, tenant isolation, TLS termination, or per-client rate limiting**. Setting `THERMOSIM_ALLOW_REMOTE=1` without an authenticating, TLS-terminating reverse proxy in front of FastAPI exposes an unauthenticated compute API. The controls in Section 3 are **designed architecture requirements** to be implemented before any remote or multi-user rollout.

---

## 1. Current Enforced Posture (Implemented & Verified Today)

| Security / Safety Layer | Current Implementation | Verification Source |
|---|---|---|
| **Network Bind Guard** | Defaults to `bind_host="127.0.0.1"`, `allow_remote=False`. `validate_bind_host()` + `_detect_uvicorn_server_config()` (`src/thermosim/backend/core.py`, `app.py:37-98`) fail closed if Uvicorn attempts non-loopback binding unless `THERMOSIM_ALLOW_REMOTE=1` AND an explicit remote host (`--host`, `THERMOSIM_HOST`, or `UVICORN_HOST`) are provided. | `tests/test_backend/test_bind_security.py` |
| **CORS Policy** | `CORSMiddleware` (`app.py:184-191`) restricted to explicit local origins (`THERMOSIM_CORS_ORIGINS`, defaulting to `localhost`/`127.0.0.1` ports `5173`/`3000`), `allow_credentials=False`, methods `GET/POST/OPTIONS`. | `tests/test_backend/test_api_routes_and_validation.py` |
| **Compute & Memory Admission** | Strict validation of grid dimensions (`max_total_grid_points=250_000`, `max_canonical_2d_grid_points=1_030_301`), training steps (`max_train_adam_steps=2000`), collocation points (`4096`), RAM/VRAM estimators (`512 MB`/`1024 MB`), `max_result_cache_mb=32.0`, queue cap (`16`), compare cap (`2`), `job_timeout_s=120.0`, and isolated request executors (`telemetry=4`, `control=8`, `data=4`). | `test_task013_memory_bounds.py`, `test_reliability_compare_admission.py`, `test_task013_event_loop.py` |
| **Artifact & Serialization Safety** | `.npz` archives loaded strictly with `allow_pickle=False` (`store.py:359`); atomic `.tmp` + `fsync` + `os.replace` writes (`store.py:310-316`); SHA-256 verification on `.npz` load/integrity checks and canonical `model.pt` / `eval_manifest.json` provenance verification (`services.py`). | `test_store.py`, `test_reliability_persistence.py`, `test_package2r_remediation.py` |
| **Path & Error Sanitization** | Structured JSON `ErrorResponse` (`app.py:193-225`); job/history errors suppress stack traces and host filesystem paths (`services.py`). | `test_reliability_logging.py`, `test_history_api.py` |
| **Single-Writer Store Lock** | OS-level exclusive lock on `backend.lock` (`msvcrt.locking` / `fcntl.flock`, `store.py:61-90`) prevents split-brain SQLite/artifact writers. | `test_store.py`, `test_task011_store_lifecycle.py` |

---

## 2. Threat Model (If Exposed Beyond Localhost)

Assuming an adversarial or multi-tenant network reaches the backend HTTP port:

1. **Unauthenticated Compute DoS (Critical):** Repeated `POST /api/simulations/run` (`pinn_train`) or `/compare` calls saturate `max_workers` / GPU / CPU for `max_queued_jobs=16` slots, starving legitimate users.
2. **Cross-User Data Exposure & Interference (High):** Without per-job ownership (`owner_sub`), any client can enumerate `GET /api/simulations`, inspect outputs via `/results`, or cancel running jobs via `POST /api/simulations/{id}/cancel`.
3. **Cleartext Credential / Result Interception (High):** Running Uvicorn directly on HTTP over non-loopback links exposes payloads and future auth tokens to sniffing and MitM tampering.
4. **Preflight / Browser Attack Surface (Medium):** `allow_headers=["*"]` in `app.py:189` is permissive once browser credentials or Authorization headers are introduced; `CORSMiddleware` must narrow headers and forbid wildcard origin fallback.
5. **Artifact Storage Exhaustion & Poisoning (Medium):** Unauthenticated submissions rotate `max_stored_jobs=64` / `max_job_history=1000` rapidly, evicting valid users' results.

---

## 3. Target Production Architecture (Designed Only — Pre-Remote Gate)

```
Internet / Campus LAN
        │ HTTPS (TLS 1.3 + HSTS + CSP + rate limit)
        ▼
┌─────────────────────────────────────────────┐
│ Reverse Proxy (Nginx / Envoy / Caddy)       │
│ - TLS termination + mTLS/OIDC JWT edge auth │
│ - Token bucket: 30 req/min/IP run, 120 status│
│ - Max body 1 MB, timeouts, security headers │
└───────────────────┬─────────────────────────┘
                    │ mTLS or loopback UDS (forwarded identity headers stripped of client spoofs)
                    ▼
┌─────────────────────────────────────────────┐
│ THERMOSIM AI FastAPI Backend                │
│ - AuthN middleware (JWT JWKS verification)  │
│ - AuthZ RBAC + owner_sub SQLite scoping     │
│ - Tightened CORS allowlist + explicit hdrs  │
│ - Audit log + Prometheus /metrics (internal)│
└─────────────────────────────────────────────┘
```

### Mandatory Controls Before Removing Localhost Restriction

1. **Authentication (AuthN):**
   - Bearer JWT (`Authorization: Bearer <token>`) verified offline via OIDC IdP JWKS (`RS256`/`ES256`, `iss`, `aud`, `exp`, clock skew `<= 30s`), OR HMAC-SHA256 / Argon2id-hashed service API keys for headless CI/automation.
   - Fail closed: reject requests lacking valid credentials with HTTP `401 Unauthorized` (`WWW-Authenticate: Bearer`) before entering `SimulationManager`. Keep `/api/health` unauthenticated ONLY on an internal admin/liveness port or stripped to `{"status": "ok"}` externally.
2. **Authorization & Tenant Isolation (AuthZ):**
   - **Roles:**
     - `viewer`: `GET /cases`, `GET /simulations*` (own runs only).
     - `operator`: `viewer` + `POST /simulations/run`, `/cancel`, `/compare` (own runs only).
     - `admin`: cluster telemetry, global run listing, quota inspection.
   - **SQLite Schema Extension (`SCHEMA_VERSION = 2`):** Add `owner_sub TEXT NOT NULL` and `INDEX idx_jobs_owner_seq ON jobs(owner_sub, seq DESC)` so `get`, `list_summaries`, `results`, `compare`, and `cancel` enforce `owner_sub = caller.sub OR caller.role == 'admin'` (returning HTTP `404` or `403` without revealing existence across tenants).
3. **TLS Termination & Reverse Proxy:**
   - Terminate TLS 1.3 at reverse proxy (Nginx/Caddy/Envoy); redirect HTTP -> HTTPS (`308`); emit `Strict-Transport-Security: max-age=31536000; includeSubDomains`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and strict `Content-Security-Policy` matching static Vite bundle hashes/scripts.
   - Bind Uvicorn exclusively to `127.0.0.1` or Unix domain socket behind the proxy; never expose Uvicorn directly with `--host 0.0.0.0` outside a private ingress namespace.
4. **Hardened CORS & CSRF Posture:**
   - Explicit production origin list only (zero wildcard `*`); keep `allow_credentials=False` with Bearer tokens (immune to cookie CSRF); narrow `allow_headers` from `["*"]` (`app.py:189`) to `["Authorization", "Content-Type", "Accept"]`.
5. **Per-Identity Rate Limiting & Quotas:**
   - Edge + application-layer sliding window per `(owner_sub, remote_ip)`: e.g. `10` `/run` submissions/min, `4` concurrent non-terminal jobs per user (within global `max_queued_jobs`), preventing one tenant from exhausting all `16` queue slots or `2` compare slots.
6. **Secret Management & Checkpoint Integrity:**
   - Never hardcode signing keys/secrets in git or Vite `VITE_*` env vars. Provide JWT public JWKS URL / HMAC secret keys via secret manager or `0600` root-owned env files.
   - Pin canonical `experiments/pinn/outputs/` directory read-only (`0555`/`0444`) in container/systemd images so checkpoints and `eval_manifest.json` hashes cannot be modified at runtime.
7. **Audit Logging:**
   - Log structured JSON security events (`auth_failed`, `authz_denied`, `job_submitted`, `job_cancelled`, `remote_bind_enabled`) with `request_id`, `actor_sub`, `source_ip`, `route`, and HTTP status — never logging raw bearer tokens, passwords, or full server filesystem paths.

---

## 4. Production Readiness Status Summary

- **Implemented Now:** Loopback-only guard, local CORS allowlist, grid/compute admission limits, byte-bounded RAM cache (`<= 32 MB`), non-blocking event loop, pickle-free `.npz` SHA-256 verification, sanitized errors, WAL lock safety.
- **Not Yet Implemented (Designed Above):** OIDC/JWT AuthN, RBAC & `owner_sub` tenant isolation, TLS/reverse proxy headers, per-user rate limiting, tightened CORS headers. **Remote multi-user production exposure remains explicitly gated until these controls are implemented and tested.**
