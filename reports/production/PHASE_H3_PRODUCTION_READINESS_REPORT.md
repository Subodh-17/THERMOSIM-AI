# THERMOSIM AI — Phase H3: Production Readiness Report

**Timestamp:** `2026-12-20T23:37+05:30`  
**Base Pushed Commit:** `1b83dfd044ec92f062beec9eddc2d8a02802132a` (`master`, GitHub Actions CI run `50634638686` `completed / success`)  
**Hard Cost Constraint:** Strict **`$0/month`**, zero credit cards, zero paid add-ons/trials, Cloudflare R2 **not activated**.

---

## 1. Established Ground Truth

| Area | Status | Evidence |
| :--- | :---: | :--- |
| **Git Branch & Working Tree** | **Completed** | `master` @ `1b83dfd`; Phase G + H1 + H2 + H3 changes ready to commit cleanly (zero `.env.*` or secrets tracked; unrelated pre-existing `reports/TASK_026/`, `TASK_027/`, `runs_live/`, `bench_tmp/` excluded from commit) |
| **Supabase Project & Plan** | **Verified against live cloud** | `lydjkfrldbqlfccjbjck` (`thermosim-ai`, `ap-south-1`, `ACTIVE_HEALTHY`, PostgreSQL `17.12.0.010`), Org `fjdpvixdvahnqbwnllcn` (`plan: "free"`, `tier: "tier_free"`, `opt_in_tags: []`) |
| **Supabase DB Schema & RLS** | **Verified against live cloud** | `public.schema_migrations = [2, 3, 4]` (migration `003` applied `2026-12-20T17:59:41Z`, SHA-256 `6EA21A53...02F3`); RLS `true` & `0` policies on all 5 tables; `anon`/`authenticated` hold `0` grants; `workers/jobs/nonces/audits = 0/0/0/0` |
| **Supabase Private Storage S3** | **Verified against live cloud** | Bucket `thermosim-artifacts-private`: `public = false`, `file_size_limit = 33554432` (`32 MiB`), `allowed_mime_types = ['application/octet-stream']`, `0` objects; rotated keys active, old key rejected `403` |
| **Vercel Access** | **Blocked** | `vercel-plugin_vercel` MCP returned `Unauthorized`; `vercel` CLI `NOT FOUND` locally |
| **Render Access** | **Blocked** | No Render MCP server configured; `render` CLI `NOT FOUND` locally |
| **Local Dev Daemons** | **Stopped** | Prior Phase E.4 background tasks (`task-10085`, `task-10086`) were canceled externally prior to H1 |
| **RTX 5070 Worker Enrollment** | **Blocked (awaits Render URL)** | Local worker CLI (`src/thermosim/worker/__main__.py`) & RTX 5070 CUDA verified locally (`1/1` network-separated PG 18.6 E2E); production Ed25519 keypair not generated/enrolled until Render deploys |

---

## 2. Production Configuration Matrix (Zero Secret Values)

### A. Vercel Frontend (`frontend/`, Root Directory = `frontend`, Output = `dist`, Hobby `$0/mo`)

| Variable | Secret? | Configured? | Purpose / Validation Method | Blocker |
| :--- | :---: | :---: | :--- | :--- |
| `VITE_API_BASE_URL` | No | Local `.env.local` only | Exact Render HTTPS URL (no trailing slash); CORS origin matches Render `THERMOSIM_CORS_ORIGINS` | Needs real Render URL |
| `VITE_SUPABASE_URL` | No | Local `.env.local` only | `https://lydjkfrldbqlfccjbjck.supabase.co` | Set in Vercel dashboard |
| `VITE_SUPABASE_ANON_KEY` | No (public) | Local `.env.local` only | Publishable `sb_publishable_...` key (PostgREST Data API locked down by migration `002`) | Set in Vercel dashboard |
| `VITE_SUPABASE_OAUTH_PROVIDER` | No | Local `.env.local` only | `github` (PKCE `S256` flow in `frontend/src/auth/pkceAuth.ts`) | Set in Vercel dashboard |
| `VITE_OAUTH_REDIRECT_URI` | No | Local `.env.local` only | Exact `https://<assigned-vercel-domain>/` | Needs real Vercel URL + Supabase allowlist |

*CSP & Headers:* Verified in `frontend/vercel.json` (`Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, strict `Content-Security-Policy` with `'sha256-6t4LpaePd5fKyGuXXUSyV1w2ajIsuEVanvB2ds60iDQ='`, zero `'unsafe-inline'`/`'unsafe-eval'` in `script-src`, SPA rewrite excluding `/api`, `/assets/`, `favicon.svg`, `robots.txt`, `_headers`).

### B. Render Backend (`infra/render.yaml` + `infra/Dockerfile.api`, `singapore`, Free `$0/mo`)

| Variable | Secret? | Configured? | Value / Source & Validation | Blocker |
| :--- | :---: | :---: | :--- | :--- |
| `THERMOSIM_DEPLOYMENT_MODE` | No | `infra/render.yaml` | `hybrid_api` | None |
| `THERMOSIM_HOST` | No | `infra/render.yaml` | `0.0.0.0` (dynamic `${PORT:-8000}` in `Dockerfile.api`) | None |
| `THERMOSIM_MAX_CONCURRENT_COMPARES` | No | `infra/render.yaml` | `1` (fits `512 MB` Render Free RAM) | None |
| `THERMOSIM_MAX_STORAGE_BYTES` | No | `infra/render.yaml` *(fixed H3)* | `891289600` (`850 MiB` soft cap; HTTP `507 storage_quota_exceeded`) | None |
| `THERMOSIM_RATE_LIMIT_PER_MIN` | No | `infra/render.yaml` | `60` | None |
| `THERMOSIM_OIDC_DEFAULT_ROLE` | No | `infra/render.yaml` | `viewer` (least privilege) | None |
| `THERMOSIM_CORS_ORIGINS` | No | `sync: false` | Exact `https://<assigned-vercel-domain>` (no trailing slash, no `*`) | Needs real Vercel URL |
| `THERMOSIM_DATABASE_URL` | **Yes** | `infra/.env.cloud.local` (`sslmode=require` verified) | Supavisor session pooler port `5432` URI with `?sslmode=require` (`postgres` owner role) | Set in Render secret env |
| `THERMOSIM_OIDC_ISSUER` | No | `infra/.env.cloud.local` | `https://lydjkfrldbqlfccjbjck.supabase.co/auth/v1` | Set in Render env |
| `THERMOSIM_OIDC_AUDIENCE` | No | `infra/.env.cloud.local` | `authenticated` | Set in Render env |
| `THERMOSIM_OIDC_JWKS_URL` | No | `infra/.env.cloud.local` | `https://lydjkfrldbqlfccjbjck.supabase.co/auth/v1/.well-known/jwks.json` (`ES256` live) | Set in Render env |
| `THERMOSIM_R2_ENDPOINT_URL` | No | `infra/.env.cloud.local` | `https://lydjkfrldbqlfccjbjck.storage.supabase.co/storage/v1/s3` | Set in Render env |
| `THERMOSIM_R2_BUCKET` | No | `infra/.env.cloud.local` | `thermosim-artifacts-private` | Set in Render env |
| `THERMOSIM_R2_REGION` | No | `infra/render.yaml` *(fixed H3)* | `ap-south-1` (changed from stale `auto`) | None |
| `THERMOSIM_R2_ACCESS_KEY_ID` | **Yes** | `infra/.env.cloud.local` | Rotated `thermosim-ai-backend` access key | Set in Render secret env |
| `THERMOSIM_R2_SECRET_ACCESS_KEY` | **Yes** | `infra/.env.cloud.local` | Rotated `thermosim-ai-backend` secret key | Set in Render secret env |

*Readiness:* `healthCheckPath: /api/health/ready` checks real DB `ping()` + real S3 `HeadBucket` (`database="ok"`, `artifact_store="ok"`).

### C. Local RTX 5070 Outbound-Only Worker (`python -m thermosim.worker`)

| Parameter / Env | Secret? | Configured? | Requirement | Blocker |
| :--- | :---: | :---: | :--- | :--- |
| `--worker-id` / `THERMOSIM_WORKER_ID` | No | Not enrolled yet | e.g., `rtx5070-laptop-01` registered as `active` in `workers` | Needs live Render URL |
| `--cloud-url` / `THERMOSIM_CLOUD_API_URL` | No | Not set yet | Exact `https://<assigned-render-domain>` | Needs live Render URL |
| `--key-file` / `THERMOSIM_WORKER_PRIVATE_KEY_FILE` | **Yes** | Generate in Phase H4 | `runs/worker/worker_ed25519.pem` (`0o600`, git-ignored by `runs/`); **never transmit** | Needs enrollment |
| `--heartbeat-s` / `--poll-s` | No | Defaults `10.0` / `2.0` | Outbound-only HTTPS; **0 inbound listening ports** | None |

---

## 3. Phase H3 Code/Config Fixes Applied

1. **[`infra/render.yaml`](../../infra/render.yaml):** Updated `THERMOSIM_R2_REGION` from stale `auto` (Cloudflare R2) to `ap-south-1` (Supabase Storage S3); added explicit `THERMOSIM_MAX_STORAGE_BYTES: "891289600"`; updated `plan: free` comment to match strict `$0/month` rule.
2. **[`.github/workflows/ci.yml`](../../.github/workflows/ci.yml):** Added `tests/test_hybrid/test_storage_quota_and_deletion.py` to the `cloud-api-torch-free` CI job (disposable PG test auto-skips if `pg_bin` absent; all SQLite quota/delete/S3-mapping tests execute in CI).
3. **[`infra/DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md`](../../infra/DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md):** Updated migration order to `001 → 002 → 003` (`schema_migrations = [2, 3, 4]`), Supabase Storage S3 (`ap-south-1`), and Phase G `850 MiB` quota + owner `DELETE`.

---

## 4. Validation & Security Results

| Check | Result | Notes |
| :--- | :---: | :--- |
| `verify_h3_configs.py` (`render.yaml`, `ci.yml`, `infra/.env.cloud.local` booleans) | **PASS** | `plan=free`, `region=singapore`, `MAX_STORAGE=891289600`, `R2_REGION=ap-south-1`, `sslmode=require=True`, all 9 cloud env vars non-empty |
| CI torch-free cloud API suite (`test_hybrid_cloud_control_plane`, `test_auth_verification`, `test_storage_quota_and_deletion`, `test_frontend_csp`) | **PASS (`22/22`, `37.88s`)** | `CI_TORCH_FREE_IMPORT_OK` (`sys.modules['torch'] = None`) |
| Clean Vercel-equivalent Vite prod build (`verify_clean_prod_build.py`) | **PASS** | `CLEAN_PROD_BUILD_HITS=[]` (zero `127.0.0.1:8000` / secrets), CSP SHA-256 hash matches `vercel.json` |
| `frontend/` `npm audit --omit=dev --audit-level=high` | **PASS** | `found 0 vulnerabilities` |
| `pip-audit` | **NOT TESTED** | Module `pip_audit` not installed in local `.venv` |
| Full Phase G regression baseline (same app source) | **PASS** | `286/286` pytest + `1/1` network-separated PG 18.6/RTX 5070 E2E, `72/72` Vitest, `tsc` `0`, Docker `phase-g` (`UID=10001`, torch-free), `5/5` checkpoint + PDF SHA-256 match |

---

## 5. Free-Tier & Cost Verification (`$0/month`)
- **Supabase:** Confirmed live `plan: "free"`, `tier: "tier_free"`, `opt_in_tags: []`. Limits: `500 MB` DB, `1 GB` Storage (soft-capped at `850 MiB` in app), `50 MB`/file (bucket capped `32 MiB`), `5 GB` uncached + `5 GB` cached egress/mo org-wide, `7-day` inactivity pause, no automated backups.
- **Render:** Configured `plan: free`, `region: singapore` (`$0/mo`, `512 MB` RAM, `15-min` idle sleep). *No card added.*
- **Vercel:** Target Hobby (`$0/mo`, non-commercial/academic eligible; `100 GB` transfer, `1M` requests). *Verify no paid team/Pro plan during manual project import.*
- **Cloudflare R2:** **Not activated** (requires payment method).

---

## 6. Manual GitHub OAuth & Dashboard Steps Required (Cannot Be Automated Here)
1. **Deploy Render Free** from Git repo `Subodh-17/THERMOSIM-AI` (`infra/render.yaml` Blueprint) → copy actual `https://<render-service>.onrender.com` URL.
2. **Deploy Vercel Hobby** from `Subodh-17/THERMOSIM-AI` with **Root Directory = `frontend`**, Framework = `Vite`, Build = `npm run build`, Output = `dist`, and set the 5 public `VITE_*` variables → copy actual `https://<vercel-project>.vercel.app` URL.
3. **Update Render `THERMOSIM_CORS_ORIGINS`** to exact `https://<vercel-project>.vercel.app` (no trailing slash).
4. **Update Supabase Auth → URL Configuration** (keep `http://127.0.0.1:5173/` intact for local dev, add exact production URL — zero wildcards):
   - Site URL: `https://<vercel-project>.vercel.app`
   - Redirect URLs: `https://<vercel-project>.vercel.app/` (plus existing `http://127.0.0.1:5173/`)
5. **Update GitHub OAuth App** Homepage URL to `https://<vercel-project>.vercel.app` (keep callback URL **`https://lydjkfrldbqlfccjbjck.supabase.co/auth/v1/callback`** unchanged).
6. **Enroll RTX 5070 Worker:** run `python -m thermosim.worker keygen --worker-id rtx5070-laptop-01 --key-out runs/worker/worker_ed25519.pem`, register public key as `active` in `workers`, grant Demo user `app_metadata.thermosim_role = "runner"`, and start `python -m thermosim.worker run --worker-id rtx5070-laptop-01 --cloud-url https://<render-service>.onrender.com --key-file runs/worker/worker_ed25519.pem`.
