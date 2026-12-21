# THERMOSIM AI — Phase H5.1: Render Production Configuration Report

**Timestamp:** `2026-12-21T09:37+05:30`  
**Repository / Branch / Pushed HEAD:** `Subodh-17/THERMOSIM-AI` · `master` · `96f4572e1ced3485b1958c9bb5d677e794b7bb75` (CI run `50661616568` `success`)  
**Render Blueprint:** `thermosim-ai-production` (`exs-dcka9pifngtc7387jbig`, workspace `tea-dago2tajnfac73ec5ke0`)  
**Sync URL (from user brief):** `https://dashboard.render.com/blueprint/exs-dcka9pifngtc7387jbig/sync/exe-dcka9pqfngtc7387jbug`  
**Proposed Service:** `thermosim-cloud-api-4dkc` (`plan: free`, `region: singapore`, `runtime: docker`, `healthCheckPath: /api/health/ready`)

> **Important Integration Note:** No Render MCP server or `render` CLI is available in this session. Therefore, Render Blueprint state, pending sync preview, and service creation **cannot** be queried or approved directly by this agent and are classified as **Blocked (Manual Render Dashboard Review & Approval Required)**.

---

## 1. Blueprint File Verification (`infra/render.yaml` @ `96f4572`)

| Field | Value in `infra/render.yaml` | Expected | Status |
| :--- | :--- | :--- | :---: |
| Service count | `1` (`thermosim-cloud-api`) | Only 1 new service; no unrelated services | **Configured** |
| `runtime` | `docker` | `docker` | **Configured** |
| `dockerfilePath` | `./infra/Dockerfile.api` | `./infra/Dockerfile.api` (non-root `UID=10001`, torch-free, dynamic `${PORT:-8000}`) | **Configured** |
| `dockerContext` | `.` | Repository root | **Configured** |
| `plan` | `free` | `free` (`$0/month`, `512 MB` RAM, `15-min` idle sleep; zero disks/add-ons/DBs) | **Configured** |
| `region` | `singapore` | `singapore` (closest Render region to Supabase `ap-south-1`) | **Configured** |
| `healthCheckPath` | `/api/health/ready` | `/api/health/ready` (checks live DB + private S3 bucket) | **Configured** |
| Persistent disks / databases / paid add-ons | **None** | None | **Configured** |

*(Note: Render suffixes Blueprint service names uniquely when creating, e.g., `thermosim-cloud-api-4dkc`. Confirm in the Render dashboard sync preview that only that single Free Docker web service is listed and zero existing services are modified.)*

---

## 2. Environment Variable Audit (16 Total: 7 Auto-Set in Blueprint + 9 Manual `sync: false`)

### Auto-Set in `infra/render.yaml` (`7` — No Manual Entry Needed)

| Variable | Value | Secret? | Status |
| :--- | :--- | :---: | :---: |
| `THERMOSIM_DEPLOYMENT_MODE` | `hybrid_api` | No | **Configured** |
| `THERMOSIM_HOST` | `0.0.0.0` | No | **Configured** |
| `THERMOSIM_MAX_CONCURRENT_COMPARES` | `"1"` | No | **Configured** |
| `THERMOSIM_MAX_STORAGE_BYTES` | `"891289600"` (`850 MiB` soft cap) | No | **Configured** |
| `THERMOSIM_RATE_LIMIT_PER_MIN` | `"60"` | No | **Configured** |
| `THERMOSIM_OIDC_DEFAULT_ROLE` | `viewer` | No | **Configured** |
| `THERMOSIM_R2_REGION` | `ap-south-1` *(Supabase Storage S3, NOT Cloudflare `auto`)* | No | **Configured** |

### Manual `sync: false` Variables (`9` — Enter Directly in Render Dashboard, Never Commit/Chat)

| # | Variable | Source | Secret? | Local Preflight Verified? | Value to Enter |
| :---: | :--- | :--- | :---: | :---: | :--- |
| 1 | `THERMOSIM_CORS_ORIGINS` | Verified Vercel prod domain (`list_project_domains`) | No | **Ready (`verified: true`)** | `https://thermosim-ai.vercel.app` (exact origin, no trailing slash, no `*`) |
| 2 | `THERMOSIM_DATABASE_URL` | `infra/.env.cloud.local` | **Yes** | `HAS_SSLMODE_REQ=True`, non-empty | Copy verbatim (Supavisor session pooler port `5432`, `?sslmode=require`, `postgres` owner role) |
| 3 | `THERMOSIM_OIDC_ISSUER` | `infra/.env.cloud.local` | No | `ISSUER_OK=True` | `https://lydjkfrldbqlfccjbjck.supabase.co/auth/v1` |
| 4 | `THERMOSIM_OIDC_AUDIENCE` | `infra/.env.cloud.local` | No | `AUD_OK=True` | `authenticated` |
| 5 | `THERMOSIM_OIDC_JWKS_URL` | `infra/.env.cloud.local` | No | `JWKS_OK=True` | `https://lydjkfrldbqlfccjbjck.supabase.co/auth/v1/.well-known/jwks.json` |
| 6 | `THERMOSIM_R2_ENDPOINT_URL` | `infra/.env.cloud.local` | No | `ENDPOINT_SUPABASE=True` | `https://lydjkfrldbqlfccjbjck.storage.supabase.co/storage/v1/s3` |
| 7 | `THERMOSIM_R2_BUCKET` | `infra/.env.cloud.local` | No | `BUCKET_OK=True` | `thermosim-artifacts-private` |
| 8 | `THERMOSIM_R2_ACCESS_KEY_ID` | `infra/.env.cloud.local` | **Yes** | Non-empty (rotated keypair) | Copy verbatim from `infra/.env.cloud.local` (NOT the revoked old key) |
| 9 | `THERMOSIM_R2_SECRET_ACCESS_KEY` | `infra/.env.cloud.local` | **Yes** | Non-empty (rotated keypair) | Copy verbatim from `infra/.env.cloud.local` (NOT the revoked old secret) |

*(Legacy `THERMOSIM_R2_*` names point to **Supabase S3-compatible Storage**, not Cloudflare R2. Cloudflare R2 remains unactivated under the strict `$0/month` no-card rule.)*

---

## 3. Approval Gate Status
- **Render Blueprint sync:** **Blocked (awaiting user dashboard entry of the 9 `sync: false` vars + explicit approval in Render Dashboard).**
- Do **not** approve the sync with placeholder values: `BackendSettings.from_env()` fails closed if any of the required DB/OIDC/S3 variables is missing or empty.
- Once Render deploys, record the actual `https://<service>.onrender.com` URL and verify:
  - `GET /api/health/live` → `200 {"status":"ok"}`
  - `GET /api/health/ready` → `200` (`database="ok"`, `artifact_store="ok"`, `worker_status="offline"`)
  - Logs contain zero secrets/credentials.
