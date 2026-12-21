# Phase H5.3.2 — Production Simulation Deletion Failure Diagnosis

**Date:** 2026-12-21 (IST / UTC)
**Target Simulation:** `7a747a57293c470b` (`Case-0`, created `05:53:04.294Z`)
**Preserved Simulations (Untouched):** `d1db3b0146454726` (`Case-0`), `a969fae22fda4e6a` (`Case-2B`)
**Status:** **ROOT CAUSE IDENTIFIED & FIXED LOCALLY** (awaiting user approval to commit/push/deploy to Render before retrying deletion)

---

## 1. Exact Root Cause

In `src/thermosim/backend/app.py:344`, FastAPI's `CORSMiddleware` only permitted `GET`, `POST`, and `OPTIONS`:

```python
allow_methods=["GET", "POST", "OPTIONS"],
```

When Phase G added `DELETE /api/simulations/{simulation_id}`, `"DELETE"` was omitted from `allow_methods`. FastAPI `TestClient` and same-origin local development do not run browser CORS preflight, so unit/integration tests did not catch it.

In production (`https://thermosim-ai.vercel.app` → `https://thermosim-cloud-api-4dkc.onrender.com`), the browser sends a cross-origin `OPTIONS` preflight with `Access-Control-Request-Method: DELETE`. Starlette's `CORSMiddleware` **immediately rejects it with `HTTP 400 Disallowed CORS method`** before the actual `DELETE` request is ever transmitted to `delete_simulation()`.

---

## 2. Live Evidence

### A. Read-Only CORS Preflight Probe Against Render Production
Target: `OPTIONS https://thermosim-cloud-api-4dkc.onrender.com/api/simulations/7a747a57293c470b` (`Origin: https://thermosim-ai.vercel.app`)

| `Access-Control-Request-Method` | HTTP Status | Body | `Access-Control-Allow-Origin` | `Access-Control-Allow-Methods` |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | **`200`** | `OK` | `https://thermosim-ai.vercel.app` | `GET, POST, OPTIONS` |
| **`DELETE`** | **`400`** | **`Disallowed CORS method`** | `https://thermosim-ai.vercel.app` | **`GET, POST, OPTIONS`** |

### B. Render Backend Logs
- **`NOT VERIFIED` directly** (no Render MCP/CLI available in this session). Not needed to confirm root cause — the live `OPTIONS DELETE` response reproduces the exact block deterministically.

### C. Live Supabase Database & Private Storage State (Read-Only Check)
- **All 3 `public.jobs` rows intact (`deletion_requested_at = null` for all 3):**
  - `d1db3b0146454726`: `completed`, `18,680` B, `reserved_upload_bytes = 0`, `results_expired = false`, `deletion_requested_at = null`
  - `a969fae22fda4e6a`: `completed`, `438,922` B, `reserved_upload_bytes = 0`, `results_expired = false`, `deletion_requested_at = null`
  - `7a747a57293c470b`: `completed`, `18,680` B, `reserved_upload_bytes = 0`, `results_expired = false`, `deletion_requested_at = null`
- **`public.audit_log`:** Exact `9` lifecycle rows (`id=9..17`). **Zero** `deletion_requested` or `simulation_deleted` rows — proves no deletion request ever reached `begin_delete_job()`.
- **`storage.objects` (`thermosim-artifacts-private`):** All `3` objects intact (`476,282` bytes total).
- **No partial deletion occurred.**

### D. Code-Path Audit (Ruled Out Secondary Defects)
- `src/thermosim/backend/hybrid_api.py:171`: `@hybrid_router.delete("/simulations/{simulation_id}")` is registered (only non-GET/POST route in the backend).
- `src/thermosim/backend/hybrid_service.py:443-469`: owner check, `runner`/`admin` role check, rate limit, `begin_delete_job()` → `delete_object()` → `finalize_delete_job()` all intact.
- `src/thermosim/backend/hybrid_repo.py:615-689`: advisory-locked transaction, idempotency via `audit_log`, `simulation_deleted` preserved on delete.
- `src/thermosim/backend/artifacts.py:486-502`: SigV4 `DELETE` treats `404` as idempotent success and fails closed on other 4xx/5xx.
- `frontend/src/api/client.ts:189-193`: sends `DELETE` with `Authorization` and `Content-Type` (both already allowed in `allow_headers`).
- `frontend/src/components/OverviewDashboard.tsx:567-576` & `frontend/src/App.tsx:827-855, 1179-1181`: delete + inline confirmation dialog wired correctly for `deployment_mode === "hybrid_api"`.

---

## 3. Local Fix & Regression Test (Not Yet Committed / Pushed / Deployed)

1. **`src/thermosim/backend/app.py:344`:**
   ```python
   allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
   ```
   Strict `allow_origins`, `allow_credentials=False`, `allow_headers`, and `expose_headers` are completely unchanged.
2. **`tests/test_hybrid/test_storage_quota_and_deletion.py`:**
   Added `test_cors_preflight_allows_delete_only_for_trusted_origin` verifying:
   - Trusted origin `OPTIONS DELETE` returns `200`, echoes exact origin, includes `DELETE` in `Access-Control-Allow-Methods`, and omits `Access-Control-Allow-Credentials`.
   - Untrusted origin `OPTIONS DELETE` returns `400`.

**Test results:**
- Initial run (`task-10884`): `21 passed, 1 failed` (the new test forgot required `max_storage_bytes` kwarg on `_Harness`; all `21/21` existing hybrid/auth/quota/deletion/log-redaction tests passed).
- Re-run `tests/test_hybrid/test_storage_quota_and_deletion.py` (`task-10890`): **`8 passed in 10.53s`** (including `test_cors_preflight_allows_delete_only_for_trusted_origin`).
- `py_compile` on `src/thermosim/backend/app.py` and `tests/test_hybrid/test_storage_quota_and_deletion.py`: **PASS**.

---

## 4. Retry Safety & Required Next Step

- **Is retrying right now safe?** **No — it will fail identically with `HTTP 400 Disallowed CORS method`** until the updated `app.py` is committed, pushed to `master`, CI passes, and Render redeploys.
- **Once Render deploys the fix, is retrying `DELETE /api/simulations/7a747a57293c470b` safe?** **Yes.** `deletion_requested_at` is `null`, zero partial deletion occurred, and both preserved jobs (`d1db3b0146454726` and `a969fae22fda4e6a`) remain untouched.
- **No direct SQL or S3 deletion was performed.** Zero paid resources or billing changes introduced.
