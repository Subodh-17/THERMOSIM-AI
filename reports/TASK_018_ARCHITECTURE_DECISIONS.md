# TASK 018 — Phase 1 Architecture Decisions & Provider Compatibility Audit (`UD-1`..`UD-6`)

**Baseline:** `master @ 753b4b273f6a87893f6e9a40e360317cea4a8747`  
**Scope:** Formal closure of TASK 017 unresolved decisions (`UD-1`..`UD-6`) into `ADR-027`..`ADR-032` ([DECISIONS.md](../DECISIONS.md)) with explicit technical compatibility and free-tier trade-off evaluation.

---

## 1. Decision Closure Summary (`ADR-027`..`ADR-032`)

| Unresolved ID | Formal ADR | Selected Default | Provider Prerequisites (Not Yet Provisioned Locally) |
| :--- | :--- | :--- | :--- |
| **UD-1** | `ADR-027` | **Supabase Auth** (`OIDC` / `OAuth2 PKCE` + `RS256`/`ES256` JWKS JWTs) | Active Supabase project URL, configured GitHub/Google OAuth app credentials, allowed CDN redirect URLs. |
| **UD-2** | `ADR-028` | **Cloudflare Pages** (UI) + **Render** (CPU FastAPI) + **Supabase Postgres 16** + **Cloudflare R2** | Cloudflare Pages site & R2 bucket/API keys, Render Web Service, Supabase Postgres 16 DSN, remote Git origin (`git remote -v` currently empty). |
| **UD-3** | `ADR-029` | **`Phase B` Torch-Free Cloud API Boundary Now** (NumPy helper extraction + lazy compute imports) | None — implemented & verified cleanly in Python 3.11 without cloud accounts. |
| **UD-4** | `ADR-030` | **Outbound RTX 5070 Worker (`max_concurrent_jobs=1`) + Fail-Fast `503 worker_unavailable`** | Developer Windows 11 host running `python -m thermosim.worker` with active `workers` DB registration. |
| **UD-5** | `ADR-031` | **All New `/run` Compute Jobs Routed to Zone 3 Worker** (Cloud API runs CPU `/compare` & `/results` reads only) | Same as `UD-4`. |
| **UD-6** | `ADR-032` | **Public Read-Only Canonical Catalog (`/api/simulations/cases/*`); Protect Compute, Jobs, Results & Account History** | Same as `UD-1`. |

---

## 2. Detailed Multi-Factor Compatibility Audit

### A. UD-1 (`ADR-027`): Supabase Auth (OIDC + PKCE + JWKS)
- **Technical Compatibility:** `PyJWT 2.15.1` + `cryptography 46.0.7` (both installed in `.venv`) natively verify `RS256`/`ES256` JWT signatures via Supabase JWKS endpoint (`<SUPABASE_URL>/auth/v1/.well-known/jwks.json`). **Critical Compatibility Check:** Older Supabase projects defaulted to symmetric `HS256` JWT signing; our verifier explicitly requires asymmetric JWKS (`RS256`/`ES256`) with strict `iss`, `aud`, `exp`, and `sub` validation (never committing symmetric `SUPABASE_JWT_SECRET` or falling back to mock auth).
- **Security:** `allow_credentials=False` CORS + `Authorization: Bearer <token>` prevents cookie CSRF; `owner_sub` isolates tenant rows.
- **Operational Complexity / Cost:** Free tier covers 50,000 MAU cleanly with zero custom password/session database maintenance.
- **Migration & Rollback:** Behind `OIDCVerifier` interface; swappable to Auth0/Clerk cleanly via `THERMOSIM_OIDC_JWKS_URL`, `THERMOSIM_OIDC_ISSUER`, and `THERMOSIM_OIDC_AUDIENCE`.

### B. UD-2 (`ADR-028`): Cloudflare Pages + Render CPU API + Supabase Postgres 16 + Cloudflare R2
- **Technical Compatibility Checks & Provider Constraints Found:**
  1. **Render Ephemeral Filesystem & Free-Tier `512 MB` RAM / Sleep:** Render containers discard local disk on restart/deploy (`store.py` SQLite `.npz` cannot survive on Render, proving Supabase Postgres + Cloudflare R2 mandatory). Render Free tier (`512 MB` RAM, spins down after 15 min idle) **cannot** comfortably fit CPU `libtorch` (`Phase A`) or dual concurrent `Case-2B` `splu` LU factorizations (`~100-150 MB` each + caches). Therefore **`Phase B` (`torch`-free Cloud API) + `max_concurrent_compares=1` override for `512 MB` instances** (and `>= 1 GB` / Starter tier `$7/mo` recommended for zero cold-start demos) resolves the incompatibility cleanly.
  2. **Supabase PostgreSQL Connection Pooling (`psycopg 3.3.6`):** Supabase exposes Direct / IPv6 (`5432`) and Supavisor Transaction/Session pooler (`5432`/`6543`). **Compatibility Risk:** `psycopg 3` prepared statements fail on PgBouncer/Supavisor transaction-mode port `6543` unless `prepare_threshold=None` is set, and Render IPv4 egress requires Supabase IPv4-compatible session pooler (`5432` or Supavisor session mode) for `FOR UPDATE SKIP LOCKED` + session-safe multi-statement transactions. Our `PostgresHybridRepository` explicitly sets `prepare_threshold=None` + `sslmode=require` and documents session-mode DSN selection (`port 5432`).
  3. **Cloudflare R2 + S3 Presigned PUT (`SigV4`):** `boto3` is not installed in `.venv`, and R2 supports standard AWS Signature Version 4 (`SigV4`) presigned `PUT` with `Content-Length` + `x-amz-checksum-sha256` (Base64). Implemented directly via stdlib `hmac`/`hashlib` + `httpx` in `src/thermosim/backend/artifacts.py` (`R2ArtifactStore`) with zero extra `boto3` bloat in the Cloud container.
  4. **Storage & Bandwidth:** Canonical `.pt` models total `1,077,536 B` (`< 1.1 MB`, stay local on RTX 5070 worker); `.npz` result payloads are capped at `<= 32 MB` uncompressed `ZIP_STORED`; R2 free tier (`10 GB`, zero egress fee) cleanly fits hundreds of demo runs.
  5. **Demo Reliability & Rollback:** Keep local single-process `THERMOSIM_DEPLOYMENT_MODE=local` (`start_app.ps1`) intact on the workstation as instant zero-dependency fallback during live judging if internet/Render/Supabase experiences an outage.

### C. UD-3 (`ADR-029`): Torch-Free `Phase B` Cloud API Boundary Now
- **Technical Compatibility:** `git grep "import torch" -- src/thermosim/` showed `app.py:20`, `core.py:24`, `problem_resolver.py:10`, and `services.py:21` forced `torch` import at startup, alongside eager imports of pure-NumPy `resolve_step_lift_params` & `energy_window_start` from `thermosim.pinn`.
- **Decision:** Relocate pure-NumPy `StepLiftParams`/`resolve_step_lift_params` & `energy_window_start` to `src/thermosim/physics/step_specs.py` (with re-exports preserved in `thermosim.physics` and `thermosim.pinn` so zero scientific callers/tests break) and defer `torch`/`thermosim.pinn`/`thermosim.parallel` imports inside `backend/{app,core,services}.py` so `THERMOSIM_DEPLOYMENT_MODE=hybrid_api` runs cleanly with zero PyTorch installed (`Dockerfile.api`).

### D. UD-4 & UD-5 (`ADR-030`, `ADR-031`): Outbound Worker (`capacity=1`), `503 worker_unavailable`, Unified `/run` Execution
- **GPU Worker Networking:** Zero inbound ports or tunnels on Windows 11; worker makes strictly outbound HTTPS calls (`heartbeat` every `10s`, `claim` long/short poll, `upload-url`, `complete`/`fail`, presigned R2 `PUT`).
- **VRAM & Concurrency:** Initial `max_concurrent_jobs=1` protects the `7.96 GB` RTX 5070 (`enforce_tf32_off()`), while failing fast with `503 worker_unavailable` if no active worker heartbeats within `60s` (`workers.checkpoints_valid=true` required for `pinn_pretrained`).
- **Unified `/run` Routing (`ADR-031`):** Routing all new `/run` jobs (`pinn_pretrained`, `pinn_train`, `reference`) uniformly to the local worker protects the `512 MB` Render Cloud API from heavy user-triggered `Case-2B` Crank-Nicolson `splu` CPU spikes while allowing Cloud API to serve read-only `/results` and explicit `/compare` baselines when the laptop sleeps.

### E. UD-6 (`ADR-032`): Public Read-Only Canonical Case Catalog; Authenticated Compute/Jobs/Results
- **Security:** `GET /api/simulations/cases`, `GET /api/simulations/cases/{case_id}`, `GET /api/health{,/live,/ready}`, and `GET /api/system/info` remain publicly readable without compute cost; `/api/simulations/run`, `/api/simulations`, `/status`, `/cancel`, `/metadata`, `/results`, and `/compare` strictly enforce verified OIDC JWT + `owner_sub` tenant isolation (`401`/`403`/`404`).

---

## 3. Provider & Credential Prerequisites Blocking Live Cloud Cutover

The codebase foundations and tests are complete locally, while live cloud cutover remains cleanly gated on external operator provisioning:
1. Remote GitHub repository (`git remote -v` is empty) + repository secrets configuration.
2. Active **Supabase** project (Auth OAuth providers + `SUPABASE_URL` / JWKS + Postgres 16 `DATABASE_URL` + applying `infra/migrations/001_hybrid_schema_v2.sql`).
3. Active **Cloudflare R2** bucket + private S3 SigV4 access keys + lifecycle rules + **Cloudflare Pages** deployment (`VITE_API_BASE_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`).
4. Active **Render** CPU web service deploying `infra/Dockerfile.api`.
5. Local worker enrollment (`python -m thermosim.worker keygen` + registering `worker_id` & public key PEM as `status='active'` in Postgres `workers`).
