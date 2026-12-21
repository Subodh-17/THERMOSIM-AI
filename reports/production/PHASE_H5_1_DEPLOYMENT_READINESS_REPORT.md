# THERMOSIM AI — Phase H5.1: Deployment Readiness Report

**Timestamp:** `2026-12-21T09:37+05:30`  
**Repository / Branch / Remote HEAD:** `Subodh-17/THERMOSIM-AI` · `master` · `96f4572e1ced3485b1958c9bb5d677e794b7bb75` (CI run `50661616568` `success`)  
**Budget Status:** Strict **`$0/month`** intact (`plan: "free"`, `tier: "tier_free"`, zero credit cards, zero paid add-ons/trials, Cloudflare R2 not activated)

---

## 1. Component Readiness Matrix (Truthful State)

| Component | State | Live Evidence / Blocker |
| :--- | :---: | :--- |
| **GitHub Repo & CI (`96f4572`)** | **Verified** | Pushed fast-forward (`1b83dfd..96f4572`); CI `50661616568` green (`frontend-build-and-test` `50s`, `cloud-api-torch-free` `36s`) |
| **Supabase Project (`lydjkfrldbqlfccjbjck`)** | **Live & Verified** | `ACTIVE_HEALTHY`, `PostgreSQL 17.12`, `ap-south-1`, `plan: "free"`, `tier: "tier_free"` |
| **Supabase DB Migrations (`001`–`003`)** | **Live & Verified** | `public.schema_migrations = [2, 3, 4]` confirmed live `2026-12-21`; RLS enabled + `0` policies + `0` grants to `anon`/`authenticated`; `0` rows |
| **Supabase Storage S3 (`thermosim-artifacts-private`)** | **Live & Verified** | `public = false`, `32 MiB`/file, `0` objects, SigV4 + checksum verified, rotated keypair active |
| **Local `infra/.env.cloud.local` Preflight** | **Verified** | All 9 keys present & non-empty; `sslmode=require=True`, `region=ap-south-1`, `bucket=thermosim-artifacts-private`, Supabase S3 & OIDC URLs exact match *(zero values printed)* |
| **Render Blueprint (`exs-dcka9pifngtc7387jbig`)** | **Blocked (Manual Approval + Secrets)** | Proposed `thermosim-cloud-api-4dkc` (`free`, `singapore`, `docker`, `./infra/Dockerfile.api`, `/api/health/ready`). No Render MCP/CLI in session — enter 9 `sync: false` vars directly in Render Dashboard and approve sync |
| **Vercel Project (`prj_1AGPUToHXCYREei2Lasr97vDz5hI`)** | **Configured (Awaits Render URL)** | Account `subodh171011@gmail.com` (**`plan: "hobby"`**, `$0/mo`, `excessBillingEnabled: false`, MFA enabled). Linked to `Subodh-17/THERMOSIM-AI`. Verified domain **`https://thermosim-ai.vercel.app`** (`verified: true`). Updated: `rootDirectory="frontend"`, `framework="vite"`, `buildCommand="npm run build"`, `outputDirectory="dist"`, `nodeVersion="22.x"`, `ssoProtection="prod_deployment_urls_and_all_previews"`. **`4/5` public env vars created** (`VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, `VITE_SUPABASE_OAUTH_PROVIDER`, `VITE_OAUTH_REDIRECT_URI`). Only `VITE_API_BASE_URL` remains (awaits live Render URL) |
| **Production Domain & OAuth Redirects** | **Domain Established / Redirects Pending** | Production domain **`https://thermosim-ai.vercel.app`** is verified. Add `https://thermosim-ai.vercel.app/` to Supabase Auth Redirect URLs (keep `http://127.0.0.1:5173/`!), set Site URL to `https://thermosim-ai.vercel.app`, and update GitHub OAuth App Homepage URL |
| **RTX 5070 Production Worker** | **Blocked (Awaits Render URL)** | Enroll Ed25519 keypair against live Render HTTPS URL after backend `/api/health/ready` returns `200` |

---

## 2. Vercel Deployment Protection (SSO) — **FIXED**
- **Before:** `ssoProtection = { enabled: true, deploymentType: "all_except_custom_domains" }` — **would have blocked** `https://thermosim-ai.vercel.app` behind a Vercel login wall.
- **After (Applied live via `update_project`):** `ssoProtection = { enabled: true, deploymentType: "prod_deployment_urls_and_all_previews" }` — **`https://thermosim-ai.vercel.app` is publicly accessible**, while Preview deployments and raw hashed deployment URLs stay protected behind Vercel SSO. Application auth/data remain protected independently by Supabase PKCE `S256`, `ES256` JWT verification, and PostgreSQL RLS lockout.

---

## 3. Exact Remaining User Actions (Zero Secrets in Chat)
1. **In Render Dashboard** (`https://dashboard.render.com/blueprint/exs-dcka9pifngtc7387jbig/sync/exe-dcka9pqfngtc7387jbug`):
   - Confirm **only 1 service** (`thermosim-cloud-api-4dkc`), `free`, `singapore`, `docker`, `./infra/Dockerfile.api`, context `.`, `/api/health/ready`, zero disks/add-ons/DBs.
   - Enter the 9 `sync: false` variables (with **`THERMOSIM_CORS_ORIGINS=https://thermosim-ai.vercel.app`** — exact domain verified live!; copy secrets from `infra/.env.cloud.local`).
   - Approve sync and wait for live deploy.
2. **Update OAuth Redirects (keep local dev URL intact):**
   - Supabase Auth → URL Configuration: Site URL = `https://thermosim-ai.vercel.app`, Redirect URLs = `https://thermosim-ai.vercel.app/` **plus** existing `http://127.0.0.1:5173/` (zero wildcards).
   - GitHub OAuth App: Homepage URL = `https://thermosim-ai.vercel.app` (keep callback `https://lydjkfrldbqlfccjbjck.supabase.co/auth/v1/callback`).
3. **Share back the live Render HTTPS URL** (`https://<service>.onrender.com`) so I can immediately set `VITE_API_BASE_URL` on Vercel, deploy `master` (`96f4572`), verify both live services, and prepare RTX 5070 worker enrollment.

---

## 4. Cost & Billing Confirmation
- No paid services, payment methods, add-ons, persistent disks, or trials were created or changed.
- Supabase confirmed live `plan: "free"`, `tier: "tier_free"`.
- Render blueprint verified `plan: free`.
- Cloudflare R2 remains **not activated**.
