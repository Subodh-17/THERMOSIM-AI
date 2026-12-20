# THERMOSIM AI — Phase B Production Deployment Audit

**Audit Timestamp:** `2026-12-20T19:20+05:30`  
**Repository:** `https://github.com/Subodh-17/THERMOSIM-AI`  
**Branch / Baseline HEAD:** `master` @ `923d2af95d9878a3eedb7e4706ff1e32131041e5`  
**Authoritative Spec:** [`WCE_Hackathon_2027_PS3.pdf`](file:///f:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf) (`SHA-256: 7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF`, verified unchanged)  
**Phase B Verdict:** **LOCAL PREPARATION & AUDIT COMPLETE — NO COMMIT, PUSH, MIGRATION, OR CLOUD DEPLOYMENT EXECUTED**

---

## 1. Repository, Tooling & External Account State

- **Git Baseline:** `master` @ `923d2af95d9878a3eedb7e4706ff1e32131041e5` (no commits, pushes, resets, or history rewrites performed).
- **Pre-Existing Untracked Paths Preserved:** `reports/TASK_026/`, `reports/TASK_027/`, `reports/task021_evidence/runs_live/`, `reports/task022_evidence/bench_tmp/`, `reports/task022_evidence/runs_live/`.
- **Docker Daemon:** Installed locally, **NOT running** (`failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine`, `DOCKER_EXIT=1`). Cloud image build could not be executed locally.
- **CLIs:** `vercel`, `render`, `psql`, `aws`, `wrangler` are not installed locally.
- **Dedicated Supabase Project (Verified via `supabase_mcp`, NOT recreated):**
  - Name: `thermosim-ai` | Ref: `lydjkfrldbqlfccjbjck` | Org: `Subodh-17's Org` (`fjdpvixdvahnqbwnllcn`)
  - Region: `ap-south-1` (Mumbai) | Status: `ACTIVE_HEALTHY`
  - Engine: PostgreSQL `17.12.0.010` (`db.lydjkfrldbqlfccjbjck.supabase.co`)
  - URL: `https://lydjkfrldbqlfccjbjck.supabase.co`
  - Schema: Empty (`tables: []`, `migrations: []`). **Migrations were NOT applied in Phase B.**
  - Unrelated org projects (`Blueledger` / `dqnldcxlfdungeshqmgn`, `Predictive_Logistics_SIH_26251` / `fyiyzqrjkynxxnhyccvq`): **untouched**.

---

## 2. Phase B Fixes Implemented Locally

| Task | Files Changed | Summary |
| :---: | :--- | :--- |
| **1 — Vercel Config** | [`frontend/vercel.json`](file:///f:/wce%202027%20thermosim%20AI/frontend/vercel.json), [`tests/test_frontend_csp.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_frontend_csp.py), [`frontend/.env.example`](file:///f:/wce%202027%20thermosim%20AI/frontend/.env.example), [`infra/.env.cloud.example`](file:///f:/wce%202027%20thermosim%20AI/infra/.env.cloud.example), [`infra/DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md`](file:///f:/wce%202027%20thermosim%20AI/infra/DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md), [`README.md`](file:///f:/wce%202027%20thermosim%20AI/README.md) | Added `frontend/vercel.json` mirroring HSTS, CSP (`'sha256-6t4LpaePd5fKyGuXXUSyV1w2ajIsuEVanvB2ds60iDQ='` verified against freshly built `frontend/dist/index.html`), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`, `/assets/(.*)` immutable cache, `/index.html` `no-cache`, and negative-lookahead SPA rewrite (`^/((?!api(?:/\|$)\|assets/\|favicon\.svg$\|robots\.txt$\|_headers$).+)$ -> /index.html`). Replaced obsolete Cloudflare Pages assumptions in env templates and docs. |
| **2 — R2 Artifact Store** | [`src/thermosim/backend/artifacts.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/artifacts.py), [`src/thermosim/backend/core.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/core.py), [`src/thermosim/backend/app.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/app.py), [`tests/test_hybrid/test_network_separated_pg_e2e.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_hybrid/test_network_separated_pg_e2e.py), [`tests/test_hybrid/test_r2_storage.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_hybrid/test_r2_storage.py) | Replaced `R2ArtifactStore.ping()` stub with `probe_connectivity()` performing a real AWS SigV4 signed `HEAD /{bucket}` (`HeadBucket`) request (`follow_redirects=False`, timeout `min(self.timeout_s, 10.0)`). Distinctly classifies `ok` (`200`), `auth_failed` (`401`), `forbidden` (`403`), `bucket_not_found` (`404`), `endpoint_redirect` (`301`/`302`/`307`/`308`), `http_<code>`, `timeout`, `network_error`, and `config_missing`. Logs only sanitized metadata (never access key, secret key, signature, response body, or raw exception string). Wired configurable `THERMOSIM_R2_REGION` (default `"auto"`, regex-validated `^[A-Za-z0-9-]+$`) through `BackendSettings` and `app.py`. Classified object op failures (`404` -> `artifact_not_found`, `401`/`403` -> `artifact_store_auth_error`, network -> `artifact_store_unreachable`). Updated fake S3 server in `test_network_separated_pg_e2e.py` to support signed `HeadBucket`. Zero public bucket/ACL headers set. |
| **3 — Render & Docker** | [`infra/render.yaml`](file:///f:/wce%202027%20thermosim%20AI/infra/render.yaml), [`infra/Dockerfile.api`](file:///f:/wce%202027%20thermosim%20AI/infra/Dockerfile.api), [`infra/.env.cloud.example`](file:///f:/wce%202027%20thermosim%20AI/infra/.env.cloud.example) | Kept `plan: free`, added `region: singapore` (closest Render region to Supabase `ap-south-1`), kept `dockerfilePath: ./infra/Dockerfile.api`, `dockerContext: .`, and `healthCheckPath: /api/health/ready`, added `THERMOSIM_R2_REGION=auto` and `THERMOSIM_RATE_LIMIT_PER_MIN=60`. Documented `THERMOSIM_PORT` as local-CLI only while Render injects `PORT` for `CMD` (`--port ${PORT:-8000}`). Removed duplicate `import urllib.request;` in `Dockerfile.api` `HEALTHCHECK`. Confirmed zero Torch dependency in `infra/requirements-cloud.txt`. |

*Note on remaining `pages.dev` / `Cloudflare Pages` mentions outside active config:* `DECISIONS.md` (`ADR-028` historical ADR), `deliverables/build_presentation.py` (historical slide deck text), and test fixture CORS origin strings in `tests/test_hybrid/{hybrid_helpers.py,test_hybrid_cloud_control_plane.py,test_network_separated_pg_e2e.py}` were intentionally left untouched as historical/test-only records.

---

## 3. Supabase Authentication & PostgreSQL 17 Audit (`lydjkfrldbqlfccjbjck`)

### 3.1 Asymmetric JWT / JWKS Compatibility
- **Live JWKS (`https://lydjkfrldbqlfccjbjck.supabase.co/auth/v1/.well-known/jwks.json`, HTTP 200):**
  - Published key: `alg: "ES256"`, `kty: "EC"`, `crv: "P-256"`, `use: "sig"`, `key_ops: ["verify"]`, `kid: "2d97d27a-a1ad-4270-8f17-281bfb9d1b0b"`.
- **OIDC Discovery (`issuer`: `https://lydjkfrldbqlfccjbjck.supabase.co/auth/v1`):**
  - `code_challenge_methods_supported`: `["S256", "plain"]` (supports frontend PKCE `S256`).
  - `id_token_signing_alg_values_supported`: `["RS256", "HS256", "ES256", "ES384", "ES512"]`.
- **Compatibility Result:** **COMPATIBLE.** `OIDCVerifier` in [`src/thermosim/backend/auth.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/auth.py) accepts `("RS256", "ES256", "EdDSA")` and rejects `HS256` without weakening. Live JWKS publishes `ES256`. Final confirmation requires decoding the header of a real issued user JWT once GitHub OAuth is enabled in Supabase Auth.

### 3.2 Migrations `001_hybrid_schema_v2.sql` & `002_lock_down_data_api.sql` Review
- **Ordering:** Run `001_hybrid_schema_v2.sql` (inserts `schema_migrations.version = 2`), then `002_lock_down_data_api.sql` (inserts `version = 3`). Both are transactional (`BEGIN; ... COMMIT;`) and idempotent.
- **PostgreSQL 17.12 Compatibility:** Uses standard PG 12+ DDL/DML (`BIGSERIAL`, `TIMESTAMPTZ`, `JSONB`, partial indexes, `FOR UPDATE OF j SKIP LOCKED`, `pg_advisory_xact_lock`, `ENABLE ROW LEVEL SECURITY`, `REVOKE ALL`). Confirmed passing on local PostgreSQL via `tests/test_hybrid/test_postgres_live.py` (`5 passed`).
- **Role / Ownership / RLS Verification (Read-Only `pg_roles` query on `lydjkfrldbqlfccjbjck`):**
  - `postgres`: `rolsuper=false`, `rolbypassrls=true` (recommended Render `THERMOSIM_DATABASE_URL` owner role for session pooler port `5432`, `sslmode=require`).
  - `service_role`: `rolsuper=false`, `rolbypassrls=true`.
  - `anon`: `rolsuper=false`, `rolbypassrls=false` — revoked from tables and sequences by migration `002`, zero RLS policies → PostgREST Data API denied.
  - `authenticated`: `rolsuper=false`, `rolbypassrls=false` — revoked from tables and sequences by migration `002`, zero RLS policies → PostgREST Data API denied.
- **Applied Status:** **NOT applied yet** (held per Phase B instruction pending DB role & GitHub OAuth review).

---

## 4. Verification Results (Exact Latest Runs)

| Check / Suite | Command | Result |
| :--- | :--- | :---: |
| **Docker Daemon & Build** | `docker info --format "{{.ServerVersion}}"` | **BLOCKED** (`dockerDesktopLinuxEngine` pipe not found; `DOCKER_EXIT=1`) |
| **CSP, Vercel Headers & SPA Routing + R2 + Task 022 Regressions** | `.\.venv\Scripts\python.exe -m pytest tests/test_frontend_csp.py tests/test_hybrid/test_r2_storage.py tests/test_task022_backend_regressions.py -v` | **PASS** (`18 passed in 14.71s`) |
| **Full Hybrid Suite (incl. Live Local PG + Network-Separated E2E + R2)** | `.\.venv\Scripts\python.exe -m pytest tests/test_hybrid/ -v` | **PASS** (`32 passed in 90.27s`) |
| **Torch-Free FastAPI Import** | `sys.modules['torch'] = None; from thermosim.backend.app import app` | **PASS** (`TORCH_FREE_OK type=FastAPI`) |
| **Frontend TypeScript, Vitest & Build** | `cd frontend; npx tsc --noEmit; npm test -- --run; npm run build` | **PASS** (`TSC=0`, `12/12` files / `70/70` tests, `BUILD=0` in `17.61s`) |
| **Built HTML CSP Hash Check** | Compare `frontend/dist/index.html` inline `<script>` SHA-256 vs `vercel.json` & `_headers` | **PASS** (exact match `'sha256-6t4LpaePd5fKyGuXXUSyV1w2ajIsuEVanvB2ds60iDQ='`) |
| **Spec PDF & Canonical Checkpoint Integrity** | SHA-256 check on `WCE_Hackathon_2027_PS3.pdf` & `Case-0/1A/1B/2A/2B/model.pt` vs `eval_manifest.json` | **PASS** (`ALL_INTEGRITY_CHECKS_OK`, all 5 checkpoints + PDF match) |

*(No external Cloudflare R2, Render, or Vercel live service tests were run; no results were fabricated.)*

---

## 5. Phase B.1 Final Review Addendum (`2026-12-20T19:25+05:30`)

- **Docker Status:** Still stopped (`DOCKER_EXIT=1`, no `*docker*` process running). `docker build -f infra/Dockerfile.api -t thermosim-cloud-api:phase-b .` and container smoke checks could not run until Docker Desktop is started.
- **Test Side-Effect Recovery:** Confirmed `tests/test_hybrid/test_network_separated_pg_e2e.py:601` overwrites `reports/task019_evidence/pg_rtx5070_e2e.json` during execution (only ephemeral `cloud_simulation_id` and `execution_time_s` differed). Restored exact pre-test file via `git restore -- reports/task019_evidence/pg_rtx5070_e2e.json` after the final test run.
- **Code Review Notes (No Blocking Defects Found):**
  - `frontend/vercel.json`: CSP hash matches built `dist/index.html`; strict directives (`object-src 'none'`, `frame-ancestors 'none'`, zero `'unsafe-inline'`/`'unsafe-eval'` in `script-src`); rewrite regex `/((?!api(?:/|$)|assets/|favicon\.svg$|robots\.txt$|_headers$).+)` is wrapped in a capture group for Vercel `path-to-regexp` and avoids blocking `/api-docs`. Verify against Vercel's parser on first preview deploy.
  - `src/thermosim/backend/artifacts.py`: Real signed `HEAD /{bucket}` with `follow_redirects=False` and `probe_timeout = min(timeout_s, 10.0)`. Distinct failure reasons logged without credentials/signatures/response bodies/raw exception strings. Minor non-blocking follow-ups: confirm scoped Cloudflare R2 "Object Read & Write" token allows `HeadBucket` (`200`) once bucket exists; consider rejecting URL userinfo/query/fragment in `endpoint_url` and passing `follow_redirects=False` explicitly on `_stream_get` / `_delete`.
  - Health checks: `/api/health/live` stays `200` regardless of R2 state (`hybrid_api.py:97-99`). `/api/health/ready` runs DB + R2 probes in `telemetry_executor` and returns HTTP `503` (`artifact_store: "error"`) when R2 fails (`hybrid_api.py:102-105`, `hybrid_service.py:245-258`).
  - `infra/render.yaml` & `infra/Dockerfile.api`: Every required `hybrid_api` env var in `core.py:from_env()` is mapped; `PORT` is used by `CMD` and `HEALTHCHECK`; zero Torch dependency exists.
- **Phase B.1 Re-Run Verification:**
  - `.\.venv\Scripts\python.exe -m pytest tests/test_frontend_csp.py tests/test_hybrid/ -v` → **`35 passed in 77.88s`** (includes `3/3` CSP/Vercel, `12/12` R2, `5/5` live local PG, `test_network_separated_pg_e2e.py`).
  - `cd frontend; npx tsc --noEmit; npm test -- --run; npm run build` → **`TSC=0`**, **`12/12` files / `70/70` tests in `3.75s`**, **`BUILD=0` in `17.59s`**.
  - `WCE_Hackathon_2027_PS3.pdf` + `Case-0/1A/1B/2A/2B/model.pt` SHA-256 → **`ALL_CHECKPOINT_HASHES_MATCH`**.

---

## 6. Phase B.2 Docker Image Verification (`2026-12-20T19:29+05:30`)

- **Docker Engine:** `ServerVersion=29.8.2`, `OSType=linux`, `Architecture=x86_64` (`DOCKER_EXIT=0`).
- **Build Command:** `docker build -f infra/Dockerfile.api -t thermosim-cloud-api:phase-b .` → **PASS** (build context `596.09kB`).
- **Image Metadata:** `ID=sha256:6369fca91f5a5cd5aa855b4b88fc43c52c4bfcf35387617a259b3d537b02e4b4`, `Size=608611764` bytes (~580 MiB), `User=thermosim`, `ExposedPorts=8000/tcp`.
- **Fail-Closed Import Check:** Running `python -c "from thermosim.backend.app import app"` with no env vars exited `1` with `ValueError: hybrid_api mode fails closed without required security/database/storage env vars: ...` (Torch absent).
- **Controlled Smoke Test (`thermosim-phase-b-smoke`, `PORT=10000`, mapped `127.0.0.1:18080:10000`, dummy `127.0.0.1:1` DB & R2 endpoints):**
  - `GET /api/health/live` → `200` `{"status":"ok"}`.
  - Docker built-in `HEALTHCHECK` → `Health=healthy` (`Status=running`, `User=thermosim`, `INTERNAL_HC=200`, `PORT=10000`).
  - `GET /api/health/ready` → `503` `{"status":"not_ready","deployment_mode":"hybrid_api","database":"error","artifact_store":"error","worker_status":"offline","active_workers":0}` (expected with unreachable dummy DB/R2).
  - `GET /api/simulations/cases` → `200`, `count=6` (`Case-0`, `Case-1A`, `Case-1B`, `Case-1C`, `Case-2A`, `Case-2B`).
  - Torch-free & contents check inside container: `UID=10001 GID=10001 TORCH_SPEC=None TORCH_LOADED=False PT_FILES=0 JSON_FILES=15`.
  - Container log audit: `r2_probe_failed reason=network_error exc=ConnectError bucket='smoke-bucket' region='auto'`; **`SECRETS_IN_LOGS=NONE`** (no dummy DB password, access key, or secret key in logs).
- **Cleanup:** Removed temporary container `thermosim-phase-b-smoke` (`docker rm -f` exit `0`); kept built image `thermosim-cloud-api:phase-b`; no unrelated resources touched.
- **Integrity Recheck:** `git diff --exit-code -- reports/task019_evidence/pg_rtx5070_e2e.json` → exit `0`; `WCE_Hackathon_2027_PS3.pdf` + all 5 `model.pt` checkpoint SHA-256 hashes → **`ALL_CHECKPOINT_HASHES_MATCH`**.
