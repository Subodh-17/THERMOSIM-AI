# Phase H5.3 — Production OAuth Verification Report

**Date:** 2026-12-21 (IST / UTC)
**Status:** **PASS** (Phase 1 Mandatory Gate Complete)
**Environment:** Production (`https://thermosim-ai.vercel.app/` → `https://thermosim-cloud-api-4dkc.onrender.com` → Supabase `lydjkfrldbqlfccjbjck`)
**Deployed Commit:** `96f4572e1ced3485b1958c9bb5d677e794b7bb75` (Vercel `dpl_8rnzK9usCSUPqnvocYpEbxLcUWoP`, Render `srv-dckaeotbedkc73a25jfg`)

---

## 1. Root Cause & Fix of Initial `localhost:3000` Redirect

- **Observed failure:** Production GitHub OAuth redirected back to `http://localhost:3000` (`ERR_CONNECTION_REFUSED`, `"the link is expired"` on retry).
- **Verified frontend bundle (`/assets/index-LDDcthD_.js`, `359,715` bytes):**
  - `HAS_PROD_REDIRECT: True` (`https://thermosim-ai.vercel.app/`)
  - `HAS_RENDER_API: True` (`https://thermosim-cloud-api-4dkc.onrender.com`)
  - `HAS_SUPABASE_URL: True` (`https://lydjkfrldbqlfccjbjck.supabase.co`)
  - `HAS_LOCALHOST_3000: False` (only local literal is unreachable SSR fallback `http://127.0.0.1:5173/` in `frontend/src/auth/pkceAuth.ts:49` when `typeof window === "undefined"`).
- **Verified Supabase `auth_logs` (before fix, `05:16:49Z`–`05:20:53Z`):** `/authorize` and `/callback` succeeded with `status: 302`, `err: ""`, and `"referer": "http://localhost:3000"` — GoTrue ignored the unlisted `redirect_to` parameter and fell back to its default Site URL (`http://localhost:3000`).
- **Fix applied (zero code changes or redeploys required):** Updated Supabase Auth → URL Configuration:
  - **Site URL:** `https://thermosim-ai.vercel.app/`
  - **Redirect URLs:** Exact `https://thermosim-ai.vercel.app/` added alongside `http://127.0.0.1:5173/` (no wildcards).

---

## 2. Live Verification Evidence (Sanitized — Zero Tokens / Codes / PII)

### A. Server-Side Supabase `auth_logs` (`2026-12-21T05:25:21Z`–`05:32:31Z`)
- `GET /authorize` → **`302`** (`referer: "https://thermosim-ai.vercel.app/"`)
- `GET /callback` → **`302`** (`referer: "https://thermosim-ai.vercel.app/"`)
- `POST /token` → **`200`** (`referer: "https://thermosim-ai.vercel.app/"`)
- `action: "login"`, `err: ""`
- `GET /.well-known/jwks.json` → **`200`** (`referer: "https://thermosim-ai.vercel.app/"`) *(proves Render backend fetched JWKS to verify the live ES256 Bearer JWT)*
- `POST /logout` → **`204`** (`referer: "https://thermosim-ai.vercel.app/"`)
- Zero `localhost:3000` entries after `05:20:53Z`.

### B. User-Verified Production Browser Flow (`https://thermosim-ai.vercel.app/`)
- GitHub OAuth PKCE `S256` token exchange: **HTTP `200`**
- OAuth `?code=` parameter removed from production URL bar: **PASS**
- Authenticated Fetch/XHR `GET /api/simulations`: **HTTP `200`**
- Logout endpoint: **HTTP `204`**
- Post-logout protected request: **HTTP `401`** (`Missing Authorization Bearer token.`)
- Signed-out UI correctly displays authentication-required state: **PASS**

### C. Direct Render API Negative Auth Checks
- `GET /api/simulations` (no `Authorization` header): **HTTP `401`** (`unauthorized`: `Missing Authorization Bearer token.`)
- `GET /api/simulations` (forged `ES256` Bearer JWT): **HTTP `401`** (`invalid_token`: `Unable to resolve JWT signing key.`)
- Note: Opening `/api/simulations` directly in a standalone browser tab returning `401` is expected behavior (the tab does not attach the app's stored Bearer header).

### D. Least-Privilege Role Grant for Phase 3 Smoke Tests
- Checked `auth.users` count = `1`, `has_role: false` (default resolved role is `"viewer"`, which blocks `POST /api/simulations/run` with `403`).
- Granted least-privilege `app_metadata.thermosim_role = "runner"` (not `"admin"`) to the sole account so Phase 3 owner smoke tests can submit/cancel/delete jobs after a fresh sign-in / token refresh.

---

## 3. Cost & Security Confirmation

- No secrets, JWTs, OAuth codes, refresh tokens, cookies, emails, usernames, IPs, or `actor_id`s recorded.
- PKCE `S256`, issuer/audience checks, ES256 JWKS verification, CSP, and strict CORS remain intact.
- All services remain `$0/month`.
