# THERMOSIM AI — Phase H5.2: Security Headers, CORS & OAuth Report

**Timestamp:** `2026-12-21T10:29+05:30`  
**Frontend:** `https://thermosim-ai.vercel.app`  
**Backend:** `https://thermosim-cloud-api-4dkc.onrender.com`  
**Auth Provider:** Supabase Auth (`https://lydjkfrldbqlfccjbjck.supabase.co`, GitHub OAuth)

---

## 1. Live Production HTTP Security Headers (`https://thermosim-ai.vercel.app/`)

| Header | Observed Live Value | Status |
| :--- | :--- | :---: |
| `Content-Security-Policy` | `default-src 'self'; script-src 'self' 'sha256-6t4LpaePd5fKyGuXXUSyV1w2ajIsuEVanvB2ds60iDQ='; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self' https:; worker-src 'self' blob:; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'` | **VERIFIED** |
| `Strict-Transport-Security` | `max-age=31536000; includeSubDomains` | **VERIFIED** |
| `X-Content-Type-Options` | `nosniff` | **VERIFIED** |
| `X-Frame-Options` | `DENY` | **VERIFIED** |
| `Referrer-Policy` | `strict-origin-when-cross-origin` | **VERIFIED** |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=()` | **VERIFIED** |
| Inline Script SHA-256 Match | `'sha256-6t4LpaePd5fKyGuXXUSyV1w2ajIsuEVanvB2ds60iDQ='` matches live served `index.html` (`LIVE_INLINE_SCRIPT_0_IN_CSP=True`) | **VERIFIED** |
| Runtime CSP Violations | `0` in Playwright desktop & mobile loads | **VERIFIED** |

## 2. Live CORS Verification (`https://thermosim-cloud-api-4dkc.onrender.com`)

| Origin | Preflight Result | `Access-Control-Allow-Origin` | `Allow-Credentials` | Status |
| :--- | :---: | :---: | :---: | :---: |
| `https://thermosim-ai.vercel.app` *(trusted)* | HTTP **`200`** | `'https://thermosim-ai.vercel.app'` | `None` *(no wildcard + credentials)* | **VERIFIED** |
| `https://untrusted.example.com` *(untrusted)* | HTTP **`400`** | `None` | `None` | **VERIFIED** |

## 3. OAuth & PKCE `S256` Verification

| Check | Live Observation | Status |
| :--- | :--- | :---: |
| Supabase Auth GitHub provider | `SUPABASE_EXTERNAL_GITHUB=True` (`/auth/v1/settings`) | **VERIFIED** |
| Supabase `/auth/v1/authorize` redirect | HTTP **`302`** → `https://github.com/login/oauth/authorize` | **VERIFIED** |
| Live frontend Sign-In URL (Playwright intercepted) | Host `lydjkfrldbqlfccjbjck.supabase.co`, path `/auth/v1/authorize`, `provider=github`, **`redirect_to=https://thermosim-ai.vercel.app/`**, **`code_challenge_method=S256`**, `has_code_challenge=True` *(GoTrue reserves `state` for its own provider leg — see `pkceAuth.ts:265`)* | **VERIFIED** |
| Backend fail-closed JWT checks | No token → HTTP `401`; malformed/forged token → HTTP `401` | **VERIFIED** |
| Real interactive GitHub login → callback → `?code=` scrub → `GET /api/simulations` `200` → sign-out | **NOT VERIFIED** *(requires real human GitHub browser login on `https://thermosim-ai.vercel.app/`)* | **PENDING** |
| Supabase Dashboard Redirect Allowlist visual check | Confirm Site URL = `https://thermosim-ai.vercel.app` and Redirect URLs contain exact `https://thermosim-ai.vercel.app/` + `http://127.0.0.1:5173/` (zero wildcards) | **USER CONFIRM** |

## 4. Secrets Hygiene
- Zero credentials, JWTs, DB URIs, S3 keys, or OAuth tokens printed or stored in Vercel env, JS bundles, logs, or reports.
- `VITE_SUPABASE_ANON_KEY` is the public `sb_publishable_...` key only (PostgREST Data API locked down by migration `002` + RLS).
