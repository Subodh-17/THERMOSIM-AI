# THERMOSIM AI — Environment Variable Inventory Matrix

Updated for Phase B (`frontend/vercel.json`, `THERMOSIM_R2_REGION`, Render `PORT`, Supabase `lydjkfrldbqlfccjbjck`). **Zero secret values included.**

---

## 1. Render Cloud API (`hybrid_api` Mode — `infra/render.yaml`)

| Variable | Owner | Required | Secret? | Default / Production Format | Notes |
| :--- | :--- | :---: | :---: | :--- | :--- |
| `THERMOSIM_DEPLOYMENT_MODE` | Render Blueprint | Yes | No | `hybrid_api` | Activates torch-free Cloud API router |
| `THERMOSIM_HOST` | Render Blueprint | Yes | No | `0.0.0.0` | Allowed automatically in `hybrid_api` |
| `PORT` | Render Runtime | Injected | No | `10000` (fallback `8000`) | Used by `Dockerfile.api` `CMD` (`--port ${PORT:-8000}`) and `HEALTHCHECK`. `THERMOSIM_PORT` is **unused** in `hybrid_api`. |
| `THERMOSIM_CORS_ORIGINS` | Render Dashboard | Yes | No | `https://<YOUR_PROJECT>.vercel.app` | Exact HTTPS origins, comma-separated, no trailing slash |
| `THERMOSIM_DATABASE_URL` | Render Secret Env | Yes | **Yes** | `postgresql://postgres:<PASSWORD>@<POOLER_HOST>:5432/postgres?sslmode=require` | Must be table-owner role (`postgres`, `rolbypassrls=true`) on session pooler port `5432` |
| `THERMOSIM_OIDC_ISSUER` | Render Dashboard | Yes | No | `https://lydjkfrldbqlfccjbjck.supabase.co/auth/v1` | Must match JWT `iss` claim |
| `THERMOSIM_OIDC_AUDIENCE` | Render Dashboard | Yes | No | `authenticated` | Must match JWT `aud` claim |
| `THERMOSIM_OIDC_JWKS_URL` | Render Dashboard | Yes | No | `https://lydjkfrldbqlfccjbjck.supabase.co/auth/v1/.well-known/jwks.json` | Verified live: publishes `ES256` EC P-256 key (`kid: 2d97d27a-a1ad-4270-8f17-281bfb9d1b0b`) |
| `THERMOSIM_OIDC_DEFAULT_ROLE` | Render Blueprint | No | No | `viewer` | Grant `runner`/`admin` per user via Supabase `app_metadata.thermosim_role` |
| `THERMOSIM_R2_ENDPOINT_URL` | Render Dashboard | Yes | No | `https://lydjkfrldbqlfccjbjck.storage.supabase.co/storage/v1/s3` | Supabase S3-compatible endpoint (HTTPS required; legacy `R2_*` var name) |
| `THERMOSIM_R2_BUCKET` | Render Dashboard | Yes | No | `thermosim-artifacts-private` | Private bucket, zero public access (`32 MiB` file cap) |
| `THERMOSIM_R2_REGION` | Render Blueprint | No | No | `ap-south-1` | Set to `ap-south-1` for Supabase Storage S3 (Cloudflare R2 not activated) |
| `THERMOSIM_R2_ACCESS_KEY_ID` | Render Secret Env | Yes | **Yes** | Rotated `thermosim-ai-backend` access key | Enter directly in Render from `infra/.env.cloud.local` |
| `THERMOSIM_R2_SECRET_ACCESS_KEY` | Render Secret Env | Yes | **Yes** | Rotated `thermosim-ai-backend` secret key | Never expose outside Render |
| `THERMOSIM_MAX_STORAGE_BYTES` | Render Blueprint | No | No | `891289600` (`850 MiB`) | Application soft cap (HTTP `507 storage_quota_exceeded`) |
| `THERMOSIM_MAX_CONCURRENT_COMPARES` | Render Blueprint | No | No | `1` | Keeps peak RAM within Render Free `512 MB` limit |
| `THERMOSIM_RATE_LIMIT_PER_MIN` | Render Blueprint | No | No | `60` | Per-user sliding-window limit (in-memory per replica) |
| `THERMOSIM_MAX_QUEUED_JOBS` | Render Optional | No | No | `16` | Global active/queued cap |
| `THERMOSIM_MAX_USER_ACTIVE_JOBS` | Render Optional | No | No | `4` | Per-user active cap |
| `THERMOSIM_MAX_REQUEST_BODY_BYTES` | Render Optional | No | No | `262144` | Streaming body cap (HTTP `413`) |
| `THERMOSIM_LOG_LEVEL` | Render Optional | No | No | `INFO` | `DEBUG\|INFO\|WARNING\|ERROR\|CRITICAL` |
| `THERMOSIM_WORKER_STALE_AFTER_S` | Render Optional | No | No | `20.0` | Worker stale heartbeat threshold |
| `THERMOSIM_WORKER_OFFLINE_AFTER_S` | Render Optional | No | No | `60.0` | Worker offline threshold (`503 worker_unavailable`) |
| `THERMOSIM_WORKER_LEASE_S` | Render Optional | No | No | `30.0` | Claim/upload lease duration |
| `THERMOSIM_OUTPUTS_DIR` | Render Optional | No | No | `/app/experiments/pinn/outputs` | Lightweight canonical metadata JSONs only |
| `THERMOSIM_JOB_TIMEOUT_S`, `THERMOSIM_SHUTDOWN_GRACE_S`, `THERMOSIM_MAX_RESULT_CACHE_MB` | Render Optional | No | No | `120.0`, `10.0`, `32.0` | Runtime tuning defaults |

*(Local-mode only vars not used in Render `hybrid_api`: `THERMOSIM_PORT`, `THERMOSIM_ALLOW_REMOTE`, `THERMOSIM_RUNS_DIR`, `THERMOSIM_MAX_WORKERS`, `THERMOSIM_MAX_STORED_JOBS`, `THERMOSIM_MAX_JOB_HISTORY`, `THERMOSIM_TORCH_THREADS`, `UVICORN_HOST`.)*

---

## 2. Vercel Frontend Build (`frontend/` Root — Public Values Only)

| Variable | Owner | Required | Secret? | Example Production Value | Notes |
| :--- | :--- | :---: | :---: | :--- | :--- |
| `VITE_API_BASE_URL` | Vercel Project Env | Yes | No | `https://thermosim-cloud-api.onrender.com` | Exact Render HTTPS origin (no trailing slash) |
| `VITE_SUPABASE_URL` | Vercel Project Env | Yes | No | `https://lydjkfrldbqlfccjbjck.supabase.co` | Public project URL |
| `VITE_SUPABASE_ANON_KEY` | Vercel Project Env | Yes | No | `<SUPABASE_PUBLIC_ANON_KEY>` | Public anon/publishable key only; **never** `service_role` |
| `VITE_SUPABASE_OAUTH_PROVIDER` | Vercel Project Env | Yes | No | `github` | PKCE `S256` OAuth provider |
| `VITE_OAUTH_REDIRECT_URI` | Vercel Project Env | Recommended | No | `https://<YOUR_PROJECT>.vercel.app/` | Must match Supabase Auth Redirect URL allowlist exactly |
| `VITE_OAUTH_SCOPES` | Vercel Optional | No | No | `openid email profile` | Optional override |
| `VITE_OIDC_*` | Vercel Optional | No | No | Leave unset for Supabase Auth | Only for generic non-Supabase OIDC |

---

## 3. Local Windows RTX 5070 Worker (Workstation Only — Never Commit/Upload Key)

| Variable | Owner | Required | Secret? | Example Value | Notes |
| :--- | :--- | :---: | :---: | :--- | :--- |
| `THERMOSIM_WORKER_ID` | Local Workstation | Yes | No | `rtx5070-laptop-01` | Must match `workers` table row |
| `THERMOSIM_CLOUD_API_URL` | Local Workstation | Yes | No | `https://thermosim-cloud-api.onrender.com` | Non-loopback strictly enforces HTTPS |
| `THERMOSIM_WORKER_PRIVATE_KEY_FILE` | Local Workstation | Yes (or `_PEM`) | **Yes (Local Only)** | `runs/worker/worker_ed25519.pem` | Ed25519 PKCS#8 PEM; git-ignored; never transmit |
| `THERMOSIM_WORKER_PRIVATE_KEY_PEM` | Local Workstation | Alternative | **Yes (Local Only)** | — | Alternative to file path |
| `THERMOSIM_OUTPUTS_DIR` | Local Workstation | No | No | `experiments/pinn/outputs` | Local canonical `.pt` checkpoints |
