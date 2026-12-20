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

---

## 7. Phase C Cloudflare R2 Preflight Audit (`2026-12-20T19:35+05:30`)

- **Baseline Commit:** `1b83dfd044ec92f062beec9eddc2d8a02802132a` (`master`, matches `origin/master`, CI run `50634638686` `success`).
- **Cloudflare Authentication:** Verified via `cloudflare_cloudflare` MCP (`whoami`: `subodh171011@gmail.com`; single account `Subodh171011@gmail.com's Account`, ID `59fa2a65c841281be4fa008969a914d5`, created `2026-12-20T13:42:19Z`).
- **R2 Enablement Blocker (Stopped Before Provisioning):**
  - `GET /accounts/59fa2a65c841281be4fa008969a914d5/r2/buckets` → HTTP **`403`**, code **`10042`**: `"Please enable R2 through the Cloudflare Dashboard."`
  - `GET /accounts/59fa2a65c841281be4fa008969a914d5/subscriptions` → HTTP **`403`**, code **`10000`** (missing `billing:read` / `billing:write` scope).
  - `GET /accounts/59fa2a65c841281be4fa008969a914d5/tokens/permission_groups` → HTTP **`403`**, code **`9109`** (missing `account-api-tokens.write` scope).
- **Verified Official R2 Pricing & Cost Model (Pay-As-You-Go; Card Required):**
  - **Free Monthly Allowance (Standard Storage):** `10 GB-month` storage, `1,000,000` Class A ops (writes/uploads/lists), `10,000,000` Class B ops (reads/`HeadObject`/`GetObject`), `$0.00` egress, `$0.00` deletes, first `100,000` buckets free.
  - **Overage Rates (after free allowance):** Storage `$0.015/GB-month` transitioning to **`$0.0185/GB-month` on January 1, 2027** (existing accounts transition March 15, 2027); Class A `$4.50/million`; Class B `$0.36/million`.
  - **Card / Billing Requirement:** Enabling R2 requires attaching a valid payment method (credit card or PayPal) in the Cloudflare Dashboard for verification and potential overage billing — it is **not** a hard-capped zero-dollar plan.
- **Planned Bucket Settings (NOT Created Yet):** `thermosim-artifacts-private`, `locationHint: apac`, private (zero public access / no `r2.dev` / no custom domain), lifecycle `abort incomplete multipart uploads = 1 day` (no auto-delete of completed results without retention policy), `THERMOSIM_R2_REGION=auto`, bucket-scoped `Object Read & Write` API token.
- **Live R2 Verification & Backend Regression Tests:** **NOT executed in Phase C** because R2 is not yet enabled on the Cloudflare account and no bucket/credentials exist. No values or test results were fabricated.

---

## 8. Phase C.2 Supabase Storage Provisioning (`2026-12-20T19:58+05:30`)

- **Project & Cost Verified:** `thermosim-ai` (`lydjkfrldbqlfccjbjck`, `ap-south-1`, `ACTIVE_HEALTHY`, PG `17.12.0.010`), Org `Subodh-17's Org` (`fjdpvixdvahnqbwnllcn`), **`plan: "free"`**, **`tier: "tier_free"`**, `opt_in_tags: []` (`$0/month`, no paid add-ons).
- **Bucket Created & Verified (`storage.buckets`):**
  - `id` / `name`: `thermosim-artifacts-private`
  - `public`: `false`
  - `file_size_limit`: `33554432` bytes (`32 MiB`)
  - `allowed_mime_types`: `["application/octet-stream"]`
  - `type`: `STANDARD` | `versioning_status`: `DISABLED` | `lifecycle_configuration`: `null` (no auto-deletion of completed artifacts)
  - `created_at`: `2026-12-20 14:28:19.342508+00`
- **Privacy & Anonymous Access Verification:**
  - `storage.buckets` and `storage.objects`: `relrowsecurity = true`, **`0` policies** in `pg_policies`.
  - Unauthenticated `GET .../storage/v1/object/public/thermosim-artifacts-private/deployment-smoke-tests/probe.bin` → HTTP `400` (`NoSuchBucket`).
  - Unauthenticated `GET .../storage/v1/object/authenticated/thermosim-artifacts-private/deployment-smoke-tests/probe.bin` → HTTP `400` (`NoSuchBucket`).
  - Unauthenticated `HEAD https://lydjkfrldbqlfccjbjck.storage.supabase.co/storage/v1/s3/thermosim-artifacts-private` → HTTP **`403`** (direct S3 endpoint reachable and fails closed without auth).
- **`.gitignore` Check:** `git check-ignore -v infra/.env.cloud.local` → `.gitignore:47:.env.*` (ignored; file not created yet).
- **Blocked Step (Manual Dashboard Required):** `supabase_mcp` does not expose an S3 protocol enablement or S3 access-key generation tool. Owner must enable S3 and generate Access Key ID / Secret Access Key in Supabase Dashboard (`Storage → S3 Configuration`), saving them into `infra/.env.cloud.local` before live signed S3 tests (`HeadBucket`, presigned `PUT` with `x-amz-checksum-sha256`, `HeadObject`, `GetObject`, `DeleteObject`, wrong-cred/wrong-bucket checks) can execute.

### Phase C.2 Live Verification Results (`2026-12-20T20:08+05:30`)
*(Zero application source-code changes required. Credentials read strictly from git-ignored `infra/.env.cloud.local`; never echoed in logs or reports.)*

- **Signed `HeadBucket`:** `(True, 'ok')` against `https://lydjkfrldbqlfccjbjck.storage.supabase.co/storage/v1/s3` (`region=ap-south-1`).
- **Presigned `PUT` with `x-amz-checksum-sha256`:** **HTTP `200`** using the exact unmodified `R2ArtifactStore.create_presigned_put()` (`headers=['Content-Length', 'x-amz-checksum-sha256']`, no `Content-Type` header).
- **`HeadObject`:** `length=41`, `expected=41`, `match=True`.
- **`GetObject` + SHA-256:** `bytes=41`, `match=True`, `sha_match=True`.
- **Anonymous Access Denial on Real Existing Object (`deployment-smoke-tests/phase-c2-9623006ea0f3.bin`):**
  - `/storage/v1/object/public/...` → HTTP `400` (`NoSuchBucket`).
  - `/storage/v1/object/authenticated/...` → HTTP `400` (`InvalidRequest`: missing `authorization` header).
  - Direct S3 URL without signature → HTTP `403` (`AccessDenied`: `Missing signature`).
- **`DeleteObject` & Cleanup:** Returned `404 artifact_not_found` on subsequent `HeadObject`; confirmed via SQL `SELECT count(*) FROM storage.objects WHERE bucket_id = 'thermosim-artifacts-private'` → **`0`**.
- **Error Classification:** Invalid credentials → `(False, 'forbidden')` (`403`); wrong bucket → `(False, 'bucket_not_found')` (`404`).
- **Health Checks Against Live Storage (`_StubRepo` for DB since migrations not yet applied):** `/api/health/live` → HTTP `200` `{'status': 'ok'}`; `/api/health/ready` → HTTP `200` `{'status': 'ready', 'deployment_mode': 'hybrid_api', 'database': 'ok', 'artifact_store': 'ok', 'worker_status': 'offline', 'active_workers': 0}`.
- **Log Security Audit:** `secrets_leaked=False`, `sig_or_auth_leaked=False`.
- **Backend Regression Suite:** `.\.venv\Scripts\python.exe -m pytest tests/test_hybrid/test_r2_storage.py tests/test_hybrid/ -v` → **`32 passed in 149.23s`** (`reports/task019_evidence/pg_rtx5070_e2e.json` restored to exact `HEAD`).
- **Cost Recheck:** `get_organization` confirmed `plan: "free"`, `tier: "tier_free"`, `opt_in_tags: []` (`$0/month`).
- **Security Action Required:** Because the initial S3 Access Key ID / Secret Access Key were pasted into chat, **rotate/regenerate the S3 keypair in Supabase Dashboard** before Render deployment and update `infra/.env.cloud.local` locally.

### Phase C.2 Key Rotation Verified (`2026-12-20T20:26+05:30`)
- Replacement keypair `thermosim-ai-backend` verified in ignored `infra/.env.cloud.local`: `ak_changed=True`, `sk_changed=True`, `HeadBucket=(True, 'ok')`, presigned `PUT`/`HEAD`/`GET`/SHA-256/`DELETE` passed (`remaining_objects=0`), `/api/health/live` `200`, `/api/health/ready` `200` (DB stubbed), old exposed key rejected `(False, 'forbidden')` (HTTP `403`), `secrets_leaked=False`, `sig_or_auth_leaked=False`.

---

## 9. Phase D Supabase Database Security & Migration (`2026-12-20T20:31+05:30`)

- **Project & Cost Verified:** `lydjkfrldbqlfccjbjck` (`thermosim-ai`, `ap-south-1`, `ACTIVE_HEALTHY`, PG `17.12.0.010`), Org `fjdpvixdvahnqbwnllcn` (`plan: "free"`, `tier: "tier_free"`, `opt_in_tags: []`).
- **Migrations Applied (in order, transactional, idempotent):**
  1. `001_hybrid_schema_v2` (`supabase_migrations` version `20261220145845`, `public.schema_migrations` version `2`) — `success: true`.
  2. `002_lock_down_data_api` (`supabase_migrations` version `20261220145909`, `public.schema_migrations` version `3`) — `success: true`.
- **Schema & Constraints Verified:**
  - `5` tables (`audit_log`, `jobs`, `schema_migrations`, `worker_nonces`, `workers`), all owned by `postgres`, `rowsecurity = true`.
  - `12` indexes (incl. `idx_jobs_claimable`, `idx_jobs_owner_seq`, `idx_jobs_owner_active`, `idx_jobs_lease_expiry`, unique `idx_jobs_owner_idempotency`, `idx_worker_nonces_expiry`).
  - `11` constraints (PKs, UNIQUE `jobs_simulation_id_key`, FKs `jobs_claimed_by_worker_id_fkey` & `worker_nonces_worker_id_fkey`, CHECKs on `workers.status`, `jobs.status`, `audit_log.actor_type`).
  - Row counts: `audit_log=0`, `jobs=0`, `worker_nonces=0`, `workers=0`, `schema_migrations=2`.
  - Live rolled-back constraint smoke check on PG `17.12`: **`LIVE_CONSTRAINTS_AND_ROLLBACK_OK`** (verified duplicate nonce `unique_violation`, duplicate `(owner_sub, idempotency_key)` `unique_violation`, and invalid `jobs.status` `check_violation`, rolled back via subtransaction).
  - `storage.buckets` (`thermosim-artifacts-private`) confirmed untouched.
- **Role Privileges, RLS & Security Advisors:**
  - `pg_policies` in `public`: **`[]`** (zero unintended public policies).
  - `anon` & `authenticated`: `SELECT/INSERT/UPDATE/DELETE = false` on all 5 tables; `USAGE = false` on `jobs_seq_seq` and `audit_log_id_seq`.
  - `postgres`: `SELECT/INSERT = true` on all 5 tables; `USAGE = true` on both sequences.
  - Inside PostgreSQL `17.12` (`SET LOCAL ROLE anon` / `authenticated`): **`ROLE_DENIAL_10_OF_10_OK`** (`insufficient_privilege` on all 5 tables for both roles).
  - `get_advisors(security)`: **only** intentional `INFO: rls_enabled_no_policy` on the 5 tables (zero `WARN`/`ERROR`).
- **Live HTTP PostgREST Lockout (`https://lydjkfrldbqlfccjbjck.supabase.co/rest/v1/*`):**
  - `12/12` requests (`GET` on all 5 tables + `POST /workers`, tested with **both** legacy `anon` JWT and `sb_publishable_...` key) returned HTTP **`401`**, PG error **`42501`** (`permission denied for table ...`).
- **Application-Level Database Verification Distinction:**
  - Local PostgreSQL suite `tests/test_hybrid/test_postgres_live.py` → **`5 passed in 12.55s`**.
  - **Live Python `PostgresHybridRepository` connection to Supabase `lydjkfrldbqlfccjbjck`:** **NOT YET EXECUTED** because `THERMOSIM_DATABASE_URL` is not yet present in ignored `infra/.env.cloud.local` (DB password is never exposed via MCP and must not be pasted into chat).

### Phase D Live Application-Level Verification (`2026-12-20T21:18+05:30`)
*(Zero stubs — real Supabase PostgreSQL + real Supabase Storage S3 + real `OIDCVerifier` config. Credentials read from ignored `infra/.env.cloud.local`, never printed.)*

- **URI & TLS:** `scheme=postgresql`, `port=5432`, `pooler.supabase.com=True`, `has_password=True`, **`SAVED_URI_HAS_SSLMODE=False`** (hardening note: append `?sslmode=require` so `libpq` enforces TLS instead of defaulting to `prefer`). Client-side TLS confirmed active (`pgconn.ssl_in_use=True`) on both the saved URI and `?sslmode=require`; `pg_stat_ssl.ssl=False` reflects Supavisor's internal TLS termination before forwarding locally to PostgreSQL.
- **Connection & Timeouts:** `repo.ping() == True`, `user=postgres`, `pg=PostgreSQL_17.12`, `statement_timeout=15s`, `lock_timeout=10s`.
- **Repository & Constraint Checks:** Nonce replay blocked (`True` then `False`), job idempotency dedup verified, cross-owner `get`/`list`/`cancel` isolation verified (`404`), pending/revoked worker claim denied (`403`), active worker with `checkpoints_valid=False` denied claiming `pinn_pretrained` job (`None`), active worker with `checkpoints_valid=True` claimed successfully with wrong-worker isolation (`None`), `count_jobs()` returned `(0, 1)`.
- **Zero-Stub Health Endpoints:**
  - `GET /api/health/live` → HTTP **`200`** `{'status': 'ok'}`
  - `GET /api/health/ready` → HTTP **`200`** `{'status': 'ready', 'deployment_mode': 'hybrid_api', 'database': 'ok', 'artifact_store': 'ok', 'worker_status': 'online', 'active_workers': 1}` (captured while the isolated smoke worker row existed before cleanup).
- **Cleanup:** Restored exact pre-test counts (`{'audit_log': 0, 'jobs': 0, 'schema_migrations': 2, 'worker_nonces': 0, 'workers': 0}`).
- **Log Security Audit:** `secrets_leaked=False` (`1` line: `hybrid_api_startup`).

---

## Phase G Reconciliation & Remediation Addendum (`2026-12-20T23:19+05:30`)

- **Authentication Status Reconciled:** Local browser GitHub OAuth login **succeeded** (`?code=` scrubbed from URL, real Supabase JWT header `alg: ES256`, `kid: 2d97d27a-a1ad-4270-8f17-281bfb9d1b0b`, `typ: JWT`, protected `GET /api/simulations` returned HTTP `200 []` against live Supabase DB & private Storage S3). Live JWKS verified (`ES256`). Production HTTPS domain authentication remains **not yet tested** (pending Render/Vercel provisioning).
- **Storage Quota & Owner Deletion Implemented (Local):** DB-backed `850 MiB` (`891,289,600` B) soft cap, advisory-locked `reserved_upload_bytes`, HTTP `507 storage_quota_exceeded`, S3 `413`/`507` mapping, owner-scoped `DELETE /api/simulations/{id}` preserving `audit_log`, zero silent auto-deletion, forward-only migration `infra/migrations/003_storage_quota_and_deletion.sql` verified on disposable local PostgreSQL 18.6 (**NOT** applied to live Supabase — live DB confirmed at `schema_migrations = [2, 3]`, `bucket_objects = 0`).
- **Frontend Test Environment Isolation Fixed:** `frontend/vitest.config.ts` (`envDir: "./src/__tests__"`) and `tests/_e2e_support.py` (`build_frontend_isolated()` explicit empty `VITE_*`) resolved all `9` local Phase F test-isolation failures (`1` Vitest + `8` Playwright E2E) without modifying `frontend/.env.local`.
- **Docker Rebuilt:** `thermosim-cloud-api:phase-g` (`sha256:39acd64d...`) verified `UID=10001`, `TORCH_SPEC=None`, `PT_FILES=0`, `JSON_FILES=15`, `MAX_STORAGE_BYTES=891289600`, `HAS_DELETE_ROUTE=True`, and fail-closed startup without required env vars.
- **Full Regressions:** See [`PHASE_G_FULL_REGRESSION_REPORT.md`](PHASE_G_FULL_REGRESSION_REPORT.md) and [`PHASE_G_FINAL_READINESS_REPORT.md`](PHASE_G_FINAL_READINESS_REPORT.md). Verdict: **`CONDITIONALLY READY — EXTERNAL BLOCKERS REMAIN`**.
