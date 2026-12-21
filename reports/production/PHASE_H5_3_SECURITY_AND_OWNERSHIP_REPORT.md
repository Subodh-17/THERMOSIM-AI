# Phase H5.3 — Production Security & Ownership Report

**Date:** 2026-12-21 (IST / UTC)
**Status:** **PASS WITH EXPLICITLY UNVERIFIED ITEMS**
**Production Frontend:** `https://thermosim-ai.vercel.app/` (`dpl_8rnzK9usCSUPqnvocYpEbxLcUWoP`)
**Production Backend:** `https://thermosim-cloud-api-4dkc.onrender.com` (`srv-dckaeotbedkc73a25jfg`, fix commit `0bf23548590b485ccd29e9cdb797d5d741e8d70f`, HEAD `5ad66d2cfcaee7b529cf5610d15cf04db10de831`)
**Database & Storage:** Supabase `lydjkfrldbqlfccjbjck` (`ap-south-1`, `PostgreSQL 17.12`, Free tier)

---

## 1. CORS Verification (Trusted vs. Untrusted Origin)

Live `OPTIONS` preflight probes against `https://thermosim-cloud-api-4dkc.onrender.com/api/simulations/7a747a57293c470b`:

| Probe | `Origin` | Method | HTTP Status | `ACAO` | `ACAM` | `ACAC` | Result |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Trusted `POST` | `https://thermosim-ai.vercel.app` | `POST` | **`200`** (`OK`) | `https://thermosim-ai.vercel.app` | `GET, POST, DELETE, OPTIONS` | `None` | **PASS** |
| Trusted `DELETE` | `https://thermosim-ai.vercel.app` | `DELETE` | **`200`** (`OK`) | `https://thermosim-ai.vercel.app` | `GET, POST, DELETE, OPTIONS` | `None` | **PASS** *(fixed in `0bf2354`)* |
| Untrusted `DELETE` | `https://untrusted.example.com` | `DELETE` | **`400`** (`Disallowed CORS origin`) | `None` | — | — | **PASS** |

- `allow_credentials=False`, exact origin allowlist (no wildcard `*`), strict `allow_headers=["Authorization", "Content-Type", "Idempotency-Key"]`.
- Regression test added: `test_cors_preflight_allows_delete_only_for_trusted_origin` (`tests/test_hybrid/test_storage_quota_and_deletion.py`).

---

## 2. Worker Ed25519 Authentication & Log Redaction

- **Key custody:** Ed25519 private key stored locally at git-ignored `runs/worker/worker_ed25519.pem` (`.gitignore:15:runs/`), Windows NTFS ACL restricted to `HP\Subodh:(F)` only (POSIX `0o600` equivalent). Only the public key PEM was registered in `public.workers`.
- **Live cryptographic checks (`POST /api/internal/workers/heartbeat`):**
  - Missing headers → **`401 worker_unauthorized`**
  - Cross-plane user `Authorization: Bearer` header → **`403 forbidden`**
  - Invalid signature → **`401 worker_signature_invalid`**
  - Stale timestamp (`-120s`, outside ±30s window) → **`401 worker_timestamp_skew`**
  - Valid signed heartbeat → **`200`**
  - Replayed nonce + signature → **`401 worker_replay_detected`**
- **Inbound exposure:** TCP `LISTENING` ports (`netstat -ano -p TCP`): **`21` before → `21` after** (outbound-only HTTPS).
- **Presigned URL log redaction (Phase H5.3.1, commit `0bf2354`):**
  - Prior daemon log (`task-10745.log`) emitted two short-lived (`120s`-TTL) presigned PUT URLs (expired `05:40:42Z` & `05:42:39Z`; access key ID scope only, never secret key; no rotation required).
  - Fixed via `configure_worker_logging()`, `redact_sensitive_text()`, and `_SensitiveLogFilter` in `src/thermosim/worker/__main__.py` (`httpx` / `httpcore` set to `WARNING`; PEM private keys, `X-Amz-*`/token/code/sig query params, and auth headers redacted).
  - Confirmed live during the 3rd `Case-0` GPU run (`7a747a57293c470b`): patched worker log (`task-10822.log`) contains `5` clean lines and **zero** presigned URLs, signatures, credentials, or headers.

---

## 3. User Authentication, RBAC & PostgREST Lockout

- **GitHub OAuth PKCE `S256`:** Supabase Auth URL Configuration uses exact `Site URL` and `Redirect URL` `https://thermosim-ai.vercel.app/` (no wildcards; `http://127.0.0.1:5173/` preserved). Verified `/authorize` `302` → `/callback` `302` → `/token` `200` → `/.well-known/jwks.json` `200` → `?code=` removed → `GET /api/simulations` `200` → `/logout` `204` → post-logout `401`.
- **Negative JWT checks on Render API:**
  - Missing Bearer token → **`401 unauthorized`** (`Missing Authorization Bearer token.`)
  - Forged `ES256` Bearer token → **`401 invalid_token`** (`Unable to resolve JWT signing key.`)
- **Least-privilege RBAC:** Default role without `thermosim_role` claim is `"viewer"`. Sole `auth.users` account (`count = 1`) granted `"runner"` (not `"admin"`).
- **PostgREST anon lockout (live HTTP check):** `jobs`, `workers`, `audit_log`, `worker_nonces` all returned **`HTTP 401` (`42501 permission denied`)**.

---

## 4. Private Storage, Deletion Authorization & Audit Trail

- **Bucket privacy:** `thermosim-artifacts-private` confirmed **`public: false`**.
- **Anonymous access denial (all 3 smoke-test objects tested):** public Storage URL **`400`**, authenticated Storage URL **`400`**, raw S3 URL **`403`**.
- **Deletion authorization & integrity (`7a747a57293c470b`):** Deleted once through the live owner-authorized production API at `06:18:32Z` (zero direct SQL/S3 deletion). DB row removed, S3 `HEAD` confirmed **`404 artifact_not_found`**, quota released **`476,282 → 457,602`** bytes (`-18,680` exact), `reserved_bytes = 0`, `deleting_bytes = 0`.
- **Audit trail preserved (`public.audit_log`):** All `11` rows intact (`id=9..19`), including `deletion_requested` (`id=18`, `pending`) and `simulation_deleted` (`id=19`, `deleted`, `artifact_deleted=true`, `freed_bytes=18680`). Both protected simulations (`d1db3b0146454726` & `a969fae22fda4e6a`) verified intact with matching SHA-256 checksums.

---

## 5. Remaining Unverified Security Checks

| Check | Status | Notes |
| :--- | :--- | :--- |
| Live cross-owner `HTTP 404` isolation | **`NOT VERIFIED`** | Only `1` real GitHub identity exists; covered locally by `test_storage_quota_and_deletion.py` & `test_hybrid_cloud_control_plane.py` |
| Live duplicate `DELETE` idempotency | **`NOT VERIFIED`** | Single-DELETE safety rule applied; covered locally by `test_owner_scoped_deletion_idempotency_and_partial_retry` |
| Direct browser DevTools `DELETE` response body | **`NOT VERIFIED`** | No browser extension attached; server-side completion confirmed by `audit_log`, DB removal, and S3 `404` |
| Render HTTP access logs | **`NOT VERIFIED`** | No Render MCP/CLI available in this session |
| Worker `runner` revocation live test (`status='revoked'`) | **`NOT VERIFIED`** | Documented in runbook; covered locally by `test_worker_auth_replay_plane_isolation_and_revocation` |

---

## 6. Secret-Hygiene Confirmation

Zero JWTs, access/refresh tokens, OAuth codes, passwords, private keys, S3 secret keys, DB URLs, presigned URLs, or PII are recorded in this report.
