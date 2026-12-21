# THERMOSIM AI — Phase H5.2: Production Verification Report

**Timestamp:** `2026-12-21T10:29+05:30` (`2026-12-21T04:59Z`)  
**Production Frontend:** `https://thermosim-ai.vercel.app` (`dpl_8rnzK9usCSUPqnvocYpEbxLcUWoP`)  
**Production Backend:** `https://thermosim-cloud-api-4dkc.onrender.com` (`srv-dckaeotbedkc73a25jfg`)  
**Commit:** `96f4572e1ced3485b1958c9bb5d677e794b7bb75`

---

## 1. Live Backend Verification (Render Free + Supabase PG `17.12` + Storage S3)

| Endpoint | HTTP | Live Evidence | Status |
| :--- | :---: | :--- | :---: |
| `GET /api/health/live` | **`200`** | `{"status":"ok"}` | **VERIFIED** |
| `GET /api/health/ready` | **`200`** | `{"status":"ready","deployment_mode":"hybrid_api","database":"ok","artifact_store":"ok","worker_status":"offline","active_workers":0}` | **VERIFIED** |
| `GET /api/system/info` | **`200`** | `app_version="0.2.0"`, `python_version="3.11.18"`, **`torch_version=null`**, `cuda_available=false`, `allow_tf32=false` | **VERIFIED** |
| `GET /api/simulations/cases` | **`200`** | Returned canonical case catalog (`Case-0`..`Case-2B`) | **VERIFIED** |
| `GET /api/simulations` *(no token)* | **`401`** | Fail-closed auth rejection | **VERIFIED** |
| `GET /api/simulations` *(forged token)* | **`401`** | Fail-closed JWT validation | **VERIFIED** |

## 2. Live Frontend & Bundle Verification (`https://thermosim-ai.vercel.app`)

| Check | Result | Status |
| :--- | :--- | :---: |
| Root `GET /` | HTTP **`200`**, public (no Vercel SSO login wall) | **VERIFIED** |
| SPA Fallback `GET /simulate` | HTTP **`200`**, `text/html` | **VERIFIED** |
| Immutable Asset Caching | `GET /assets/index-LDDcthD_.js` → HTTP `200`, `Cache-Control: public, max-age=31536000, immutable` | **VERIFIED** |
| Root HTML Cache Policy | `Cache-Control: public, max-age=0, must-revalidate` | **VERIFIED** |
| Raw Deployment URL SSO Gate | `GET https://thermosim-emxluccds-subodhs-projects-c39a0359.vercel.app/` → HTTP **`302`** → `vercel.com` | **VERIFIED** |
| Live JS Bundle Inspection | `BUNDLE_HAS_RENDER_API=True`, `BUNDLE_HAS_PROD_REDIRECT=True`, `BUNDLE_SECRET_OR_LOCAL_API_HITS=[]` | **VERIFIED** |
| Playwright Desktop (`1440x900`) | `HAS_APP=True`, `HAS_VERSION=True` (`0.2.0`), `HAS_CASE=True`, `OVERFLOW_X=False`, `AUTH_SIGNIN_BTN_VISIBLE=True`, `PAGE_ERRORS=[]` | **VERIFIED** |
| Playwright Mobile (`390x844`) | `HAS_APP=True`, `HAS_VERSION=True` (`0.2.0`), `HAS_CASE=True`, `OVERFLOW_X=False` | **VERIFIED** |
| Live Frontend → Render API Traffic | `/api/health` (`200`), `/api/system/info` (`200`), `/api/simulations/cases` (`200`), `/api/simulations/cases/Case-2B` (`200`), `/api/simulations?limit=25&offset=0` (`401` expected pre-login) | **VERIFIED** |
| Browser Console Errors | Only expected pre-login `401` resource message (`Failed to load resource: the server responded with a status of 401 ()`); **zero** JS exceptions / CSP violations | **VERIFIED** |

## 3. Not Yet Verified (Pending Human / Worker Step)
- **Interactive GitHub OAuth sign-in / callback / `?code=` scrub / sign-out on `https://thermosim-ai.vercel.app/`:** **NOT VERIFIED** (requires real GitHub browser login; authorize redirect URL + PKCE `S256` verified via Playwright interceptor — see [`PHASE_H5_2_SECURITY_AND_OAUTH_REPORT.md`](PHASE_H5_2_SECURITY_AND_OAUTH_REPORT.md)).
- **Authenticated production workflow & owner-isolation test on prod domain:** **NOT VERIFIED** (awaits interactive login above).
- **Production RTX 5070 worker enrollment & GPU execution:** **BLOCKED / NOT VERIFIED** (`worker_status="offline"`, `active_workers=0` — next task **H5.3**).

## 4. Cost & Cleanup Confirmation
- Zero test rows or artifacts created in live Supabase during H5.2.
- Supabase confirmed `plan: "free"`, `tier: "tier_free"`; Vercel confirmed `hobby`; Render `free`; Cloudflare R2 not activated.
