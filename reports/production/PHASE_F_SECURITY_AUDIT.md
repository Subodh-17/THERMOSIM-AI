# THERMOSIM AI — Phase F Security Audit

**Audit Timestamp:** `2026-12-20T22:33+05:30`  
**Scope:** End-to-end read-only security audit across Git, frontend, Docker, Render config, Supabase PostgreSQL `17.12`, Supabase Auth, Supabase Storage S3, and RTX 5070 worker. **Zero secrets included.**

---

## Security Control Matrix

| Control | Status | Severity | Evidence | State |
| :--- | :---: | :---: | :--- | :--- |
| **Git & Bundle Secret Hygiene** | **PASS** | — | `frontend/.env.local` & `infra/.env.cloud.local` ignored (`.gitignore:47:.env.*`). Tracked files scan clean. `frontend/dist` scan: `0` hits for DB URIs, `service_role`, `sb_secret_`, private keys, R2/GitHub secrets, or `localhost:8000` | **Verified locally** |
| **Previously Exposed S3 Key Rotation** | **PASS** | — | Replacement keypair `thermosim-ai-backend` active; old exposed key rejected `(False, 'forbidden')` (`403`) | **Verified live** |
| **Supabase DB RLS & Data API Lockout** | **PASS** | — | `002_lock_down_data_api.sql` applied; RLS `true` + `0` policies on all 5 tables; `anon`/`authenticated` revoked on all 5 tables + 2 sequences (`ROLE_DENIAL_10_OF_10_OK`); `12/12` live PostgREST `GET`/`POST` denied HTTP `401 (42501)`; `get_advisors(security)` shows only intentional `INFO rls_enabled_no_policy` | **Verified live** |
| **Database TLS Enforcement** | **PASS** | — | `pgconn_ssl_in_use=True` verified on Supavisor port `5432`; `sslmode=require` set in `infra/.env.cloud.local` (must also be set in Render) | **Verified live** |
| **Private Storage Bucket & Anon Denial** | **PASS** | — | `public=false`, `file_size_limit=33554432`, `allowed_mime_types=['application/octet-stream']`, `0` RLS policies; anon GET on real object denied (`400`/`400`/`403`) | **Verified live** |
| **Supabase S3 Key Scope Tradeoff** | **PASS (Accepted Risk)** | Low | Supabase S3 keys are **project-wide** (not bucket-scoped like R2). Acceptable because `lydjkfrldbqlfccjbjck` is a dedicated single-app project holding only `thermosim-artifacts-private`, and keys remain strictly server-side | **Verified live** |
| **Fail-Closed Asymmetric JWT Verifier** | **PASS** | — | `OIDCVerifier` (`auth.py:60-141`) allows only `RS256`/`ES256`/`EdDSA`, requires `exp`/`iss`/`aud`/`sub`; live JWKS publishes `ES256` (`kid: 2d97d27a-...`); `HS256`, malformed, missing, and forged `ES256` tokens rejected `401` | **Verified live** |
| **Real User JWT Issued via GitHub OAuth (Local Browser)** | **PASS (Local Verified) / Production Pending** | Medium | Local browser GitHub OAuth login succeeded: `?code=` scrubbed from URL, real Supabase JWT header `alg: ES256`, `kid: 2d97d27a-a1ad-4270-8f17-281bfb9d1b0b`, `typ: JWT`, protected `GET /api/simulations` returned HTTP `200 []` against live Supabase DB & private Storage S3. Production domain auth remains untested until Vercel/Render deploy. | Re-verify on exact Vercel HTTPS domain after deploy |
| **OAuth Redirect Allowlist (No Wildcards)** | **PASS (Manual Visual Check)** | Medium | GoTrue silently falls back to Site URL on unlisted `redirect_to` instead of rejecting the first `302`; confirm Dashboard shows exact URLs only (zero `*` / `/**`) | **Manual check pending** |
| **Frontend CSP & Security Headers** | **PASS** | — | `frontend/vercel.json` mirrors HSTS, `nosniff`, `DENY`, `Referrer-Policy`, `Permissions-Policy`, strict CSP (`'sha256-6t4LpaePd5fKyGuXXUSyV1w2ajIsuEVanvB2ds60iDQ='`, zero `'unsafe-inline'`/`'unsafe-eval'` in `script-src`, `object-src 'none'`, `frame-ancestors 'none'`) | **Tested locally** |
| **Docker Non-Root & Torch-Free** | **PASS** | — | `UID=10001`, `TORCH_SPEC=None`, `PT_FILES=0`, fail-closed without env vars, `SECRETS_IN_LOGS=NONE` | **Tested locally** |
| **Worker Identity & Plane Isolation** | **PASS (Local)** | — | Ed25519 request proof, ±30 s skew window, atomic nonce replay cache, user/worker plane cross-use rejected `403`, pending/revoked/invalid-ckpt workers blocked from claiming | **Tested locally & live PG** |
| **Sanitized Error & Storage Logs** | **PASS** | — | `R2ArtifactStore` logs only `reason`, `status`/exception class, `bucket`, `region`; `secrets_leaked=False`, `sig_or_auth_leaked=False` | **Verified live** |
| **Storage Quota & Abuse Protection (`850 MiB` Cap)** | **FAIL (Not Implemented in Phase F → Remediated in Phase G)** | **High** | As of Phase F snapshot, no `850 MiB` soft cap or `507` refusal existed in `src/`. *(Phase G update: implemented DB-backed `850 MiB` soft cap, `507 storage_quota_exceeded`, S3 `413`/`507` mapping, and owner-scoped `DELETE /api/simulations/{id}` — see `PHASE_G_STORAGE_QUOTA_REPORT.md`.)* | Apply migration `003` to live Supabase during production rollout |
| **In-Memory Rate Limiter on Free Tier** | **PASS (Accepted Limit)** | Low | `THERMOSIM_RATE_LIMIT_PER_MIN=60` resets on Render sleep/restart; single-replica Free tier keeps it consistent while awake | **Already implemented** |
| **No Silent Artifact Deletion** | **PASS** | — | Completed artifacts never silently pruned; only failed/expired/orphaned uncommitted uploads are cleaned up | **Already implemented** |
