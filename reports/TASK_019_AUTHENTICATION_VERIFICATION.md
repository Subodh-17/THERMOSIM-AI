# TASK 019 — Phase 2 Authentication & Authorization Verification Report

**Architecture Baseline:** `ADR-027` (Supabase Auth / OIDC PKCE + Asymmetric RS256/ES256/EdDSA JWKS) & `ADR-032` (Public Catalog / Protected Compute, Jobs, Results & Telemetry)  
**Test Results:**
- Backend (`tests/test_hybrid/test_auth_verification.py` + `test_hybrid_cloud_control_plane.py`): **`8 passed in 14.84s`**
- Frontend (`frontend/`): `npx tsc --noEmit` (`0` errors), Vitest **`12 test files passed (68 tests) in 13.66s`**, `vite build` (`46.09s`)

---

## 1. Interactive Browser Authentication Implementation (`frontend/`)

1. **[pkceAuth.ts](file:///F:/wce%202027%20thermosim%20AI/frontend/src/auth/pkceAuth.ts):** Zero-dependency WebCrypto OAuth2 PKCE (`S256`) + session manager supporting both **Supabase Auth PKCE** (`VITE_SUPABASE_URL` + `VITE_SUPABASE_ANON_KEY`, `/auth/v1/authorize`, `/auth/v1/token?grant_type=pkce|refresh_token`, `/auth/v1/logout`) and generic **OIDC/OAuth2 PKCE** endpoints (`VITE_OIDC_*`).
2. **CSRF, URL Scrubbing & Storage Lifecycle:** Generates cryptographic `state` and `code_verifier` stored ephemerally per-tab inside single-use `sessionStorage` keys (deleted immediately on callback completion), scrubs `?code=&state=` parameters via `window.history.replaceState(...)`, keeps tokens in memory + tab-scoped `sessionStorage` (no persistent `localStorage`), deduplicates concurrent pre-expiry token refreshes via a single inflight promise, and clears all private simulation state on logout.
3. **[client.ts](file:///F:/wce%202027%20thermosim%20AI/frontend/src/api/client.ts), [Navbar.tsx](file:///F:/wce%202027%20thermosim%20AI/frontend/src/components/Navbar.tsx), [OverviewDashboard.tsx](file:///F:/wce%202027%20thermosim%20AI/frontend/src/components/OverviewDashboard.tsx) & [App.tsx](file:///F:/wce%202027%20thermosim%20AI/frontend/src/App.tsx):**
   - `setAuthUnauthorizedHandler` automatically triggers one silent refresh on HTTP `401` when an active session existed; unauthenticated visitors see the read-only Canonical Catalog & `hybrid-auth-prompt` cleanly without spurious error banners.
   - `Navbar` displays signed-in subject/email + role pill + `Sign out` button, `Sign in` button when configured, or `Auth Unconfigured` badge in unconfigured `hybrid_api` deployments, while keeping local workstation mode unobtrusive.

---

## 2. Verification Matrix

| Security / Auth Requirement | Implementation / Test Coverage | Result |
| :--- | :--- | :--- |
| PKCE `S256` challenge & authorize URL | `pkceAuth.test.tsx`: verifies `code_challenge = base64url(SHA256(code_verifier))` & `code_challenge_method=S256` | `PASS` |
| Callback token exchange & URL scrubbing | `pkceAuth.test.tsx`: verifies `window.history.replaceState` + claim parsing for UI badge | `PASS` |
| CSRF `state` mismatch & OAuth denial errors | `pkceAuth.test.tsx`: rejects mismatched `state` and surfaces readable error banners | `PASS` |
| Auto-refresh, `401` single-retry & logout cleanup | `pkceAuth.test.tsx`: verifies single retry with refreshed JWT + full `sessionStorage`/UI wipe | `PASS` |
| Public catalog unauthenticated; private API blocked | `test_auth_verification.py`: `/cases`, `/health`, `/system/info` -> `200`; `/simulations*` -> `401` | `PASS` |
| Invalid/expired/wrong-`iss`/wrong-`aud`/missing-claims/`kid`/`HS256` JWTs | `test_auth_verification.py`: 8 invalid JWT classes + malformed header -> `401` | `PASS` |
| Role enforcement (`viewer`, `runner`, `admin`) | `test_auth_verification.py`: rejects `viewer` `/run`/`/cancel`/`/admin/*` (`403`), `runner` `/admin/*` (`403`) | `PASS` |
| Anti-spoofing & Cross-owner isolation | `test_auth_verification.py`: ignores spoofed `X-User-Id`; `owner_b` & `admin` blocked (`404`/empty) across status/metadata/results(JSON+binary)/compare/cancel | `PASS` |

---

## 3. Supabase / OIDC Provider Configuration Checklist & Gate Status

- **Code & Integration Tests:** **`PASS`** (local OAuth2 PKCE + server JWT + RBAC + cross-owner checks verified).
- **Live Cloud Provider Sign-In:** **`BLOCKED BY EXTERNAL PREREQUISITE`** — external Supabase project (`VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, OAuth client redirect URL allowlist matching Cloudflare Pages domain, and Cloud API `THERMOSIM_OIDC_ISSUER`/`AUDIENCE`/`JWKS_URL`) is not provisioned in this workspace.
