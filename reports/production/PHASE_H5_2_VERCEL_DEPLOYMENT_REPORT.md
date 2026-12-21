# THERMOSIM AI — Phase H5.2: Vercel Production Deployment Report

**Timestamp:** `2026-12-21T10:29+05:30` (`2026-12-21T04:59Z`)  
**Result:** **`DEPLOYED & READY`** (`https://thermosim-ai.vercel.app`)  
**Budget:** Strict **`$0/month`** (`plan: "hobby"`, `excessBillingEnabled: false`)

---

## 1. Deployment Identity

| Field | Value |
| :--- | :--- |
| **Vercel Project** | `thermosim-ai` (`prj_1AGPUToHXCYREei2Lasr97vDz5hI`) |
| **Vercel Team / Plan** | `team_s6JEwpiEa1RYHY0qXARnOQHP` (`hobby`, `$0/mo`) |
| **Deployment ID** | `dpl_8rnzK9usCSUPqnvocYpEbxLcUWoP` |
| **Deployment State** | **`READY`** (`aliasError: null`) |
| **Target / Region** | `production` / `iad1` |
| **Deployed Git Source** | `Subodh-17/THERMOSIM-AI` · `master` · `96f4572e1ced3485b1958c9bb5d677e794b7bb75` |
| **CI Run on Commit** | [`50661616568`](https://github.com/Subodh-17/THERMOSIM-AI/actions/runs/50661616568) (`completed / success`) |
| **Build Timing (UTC)** | Created `04:57:36Z` → Building `04:57:38Z` → Ready `04:58:12Z` (`34.5s`) |
| **Production URL (Public)** | **`https://thermosim-ai.vercel.app`** |
| **Raw Deployment URL (SSO-Protected)** | `https://thermosim-emxluccds-subodhs-projects-c39a0359.vercel.app` (`302 -> vercel.com`) |
| **Backend Render Service** | `srv-dckaeotbedkc73a25jfg` · **`https://thermosim-cloud-api-4dkc.onrender.com`** *(Render deploy ID not queried directly; no Render MCP/CLI)* |

---

## 2. Project & Environment Configuration (Zero Secret Values)

- **Settings:** `rootDirectory = "frontend"`, `framework = "vite"`, `buildCommand = "npm run build"`, `outputDirectory = "dist"`, `nodeVersion = "22.x"`, `ssoProtection = { enabled: true, deploymentType: "prod_deployment_urls_and_all_previews" }`.
- **Production Environment Variables (`5/5` present, zero `service_role`):**
  1. `VITE_API_BASE_URL` — `production` *(configured in H5.2, exact Render HTTPS URL)*
  2. `VITE_SUPABASE_URL` — `production`, `preview`
  3. `VITE_SUPABASE_ANON_KEY` — `production`, `preview` *(public `sb_publishable_...` key only)*
  4. `VITE_SUPABASE_OAUTH_PROVIDER` — `production`, `preview` (`github`)
  5. `VITE_OAUTH_REDIRECT_URI` — `production` (`https://thermosim-ai.vercel.app/`)

---

## 3. Pre-Deploy Local Test Results
- `npx tsc --noEmit`: **`0` errors**
- `npm test -- --run`: `71/72` passed in parallel run (1 timeout on `mobileUxAndBenchmarkSync.test.tsx:305` at `5092ms` due to concurrent Vite build CPU load) → solo rerun **`4/4 passed in 1752ms`** (`1248ms` on line `305`).
- Clean prod-env Vite build (`verify_h52_build.py`): `HAS_PROD_API=True`, `HAS_PROD_REDIRECT=True`, zero `127.0.0.1:8000` / `localhost:8000` / secrets. *(Only the unreachable `typeof window === "undefined"` SSR fallback string `"http://127.0.0.1:5173/"` in `frontend/src/auth/pkceAuth.ts:49` appears in source.)*
- No paid resources, payment methods, or billing changes introduced.
