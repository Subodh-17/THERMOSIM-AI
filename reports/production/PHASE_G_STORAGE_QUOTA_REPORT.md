# THERMOSIM AI — Phase G Storage Quota & Owner Deletion Report

**Timestamp:** `2026-12-20T23:19+05:30`  
**Policy:** `850 MiB` (`891,289,600` bytes) application soft cap protecting Supabase Free `1 GB` (`1,000,000,000` / `1 GiB`) storage ceiling with zero paid overages.

---

## 1. Design & Concurrency Guarantees

- **Authoritative DB-Backed Accounting:** Never uses in-memory counters.
  - `committed_bytes` = `SUM(COALESCE(result_bytes, 0))` where `status = 'completed' AND results_expired = FALSE AND result_object_key IS NOT NULL`. Rows marked `deletion_requested_at IS NOT NULL` remain counted until external S3 deletion succeeds.
  - `reserved_bytes` = `SUM(COALESCE(reserved_upload_bytes, 0))` where `status IN ('queued', 'claimed', 'running', 'uploading')`.
  - `total_bytes = committed_bytes + reserved_bytes`.
- **Race-Free Locking Order:** Fixed order prevents deadlocks across concurrent workers/users:
  1. `pg_advisory_xact_lock(hashtext('thermosim_enqueue'))` *(only in `enqueue_job`)*
  2. `pg_advisory_xact_lock(hashtext('thermosim_storage_quota'))` *(all quota/upload/complete/delete paths)*
  3. `jobs` row lock (`SELECT ... FOR UPDATE`)
  *(SQLite uses `self._lock` with immediate transaction semantics for local CI tests.)*
- **Admission & Reservation Semantics:**
  - `POST /api/simulations/run` returns HTTP `507` with `error.code = "storage_quota_exceeded"` when `total_bytes >= max_storage_bytes` (or per-user cap). Idempotency lookup runs first so duplicate retries return the existing job cleanly.
  - `POST /api/internal/workers/jobs/{id}/upload-url` atomically reserves `result_bytes` in `reserved_upload_bytes`. `other_used + result_bytes == max_storage_bytes` is allowed; `>` is rejected with HTTP `507 storage_quota_exceeded` (and any prior reservation on that row is cleared and committed). If `create_presigned_put()` fails, `release_upload_reservation()` releases immediately.
  - `complete_job()` re-verifies quota, clears `reserved_upload_bytes = 0`, and returns early on duplicate identical callbacks (**zero double-counting**).
  - `fail_job()`, cancel-on-complete, and `reap_expired()` all clear `reserved_upload_bytes = 0`.
- **Provider Error Mapping (`src/thermosim/backend/artifacts.py`):**
  - HTTP `413` or S3 `<Code>EntityTooLarge</Code>` → `BackendError(413, "artifact_too_large", ...)`
  - HTTP `507` or S3 `<Code>InsufficientStorage</Code>` → `BackendError(507, "storage_quota_exceeded", ...)`
  - `delete_object()` treats only `404` as idempotent success; `401`/`403`/`5xx`/network errors raise `502` so callers preserve DB rows and quota accounting for safe retries.
- **No Silent Auto-Deletion:** Zero TTL or automatic eviction of completed artifacts exists. Completed results persist until an authorized owner explicitly deletes them.

---

## 2. Owner-Scoped Deletion (`DELETE /api/simulations/{id}`)

1. Requires valid JWT (`require_user`) and role in `("runner", "admin")`; unauthenticated calls return `401`.
2. Checks `owner_sub`: cross-owner or nonexistent IDs return `404 simulation_not_found` without revealing another owner's records.
3. Active jobs (`queued`/`claimed`/`running`/`uploading`) return `409 simulation_active`.
4. Phase 1 (`begin_delete_job`): sets `deletion_requested_at` and writes `audit_log` action `deletion_requested`. Read endpoints return `409 deletion_in_progress` while pending.
5. External artifact delete (`artifact_store.delete_object()`): runs **outside** the DB lock. If the storage provider fails, `deletion_requested_at` remains set and quota still counts the artifact — retry is completely safe.
6. Phase 2 (`finalize_delete_job`): deletes the `jobs` row transactionally under the quota lock, **preserving `audit_log`**, and inserts `simulation_deleted` with `freed_bytes`.
7. Repeated `DELETE` by the original owner matches `audit_log` (`action='simulation_deleted' AND actor_id=owner_sub`) and returns idempotent `200` (`already_deleted: true, freed_bytes: 0`). Non-owners still receive `404`.

---

## 3. Forward-Only Migration (Local Test Only)

- File: `infra/migrations/003_storage_quota_and_deletion.sql` (`schema_migrations.version = 4`).
- Adds `reserved_upload_bytes BIGINT NOT NULL DEFAULT 0 CHECK (reserved_upload_bytes >= 0)`, `deletion_requested_at TIMESTAMPTZ`, and partial indexes `idx_jobs_storage_committed` and `idx_jobs_storage_reserved`.
- Preserves existing RLS lockdown (`jobs` has RLS enabled, zero policies, `anon`/`authenticated` revoked).
- **Live Supabase status:** **NOT applied** during Phase G (read-only query confirmed `schema_migrations = [2, 3]`, `bucket_objects = 0`).

---

## 4. Test Matrix Verification (All 14 Required Cases)

Command: `.\.venv\Scripts\python.exe -m pytest tests/test_hybrid/test_storage_quota_and_deletion.py -v`  
Result: **`7 passed in 26.19s`** (also included in full `286 passed` regression).

| # | Required Case | Verified Test | Result |
| :---: | :--- | :--- | :---: |
| 1 | Default `850 MiB` (`891,289,600` B) cap | `test_default_quota_is_850_mib` | **PASS** |
| 2 | Below-quota upload | `test_quota_below_exact_above_and_no_silent_deletion` | **PASS** |
| 3 | Exactly-at-quota upload allowed | `test_quota_below_exact_above_and_no_silent_deletion` | **PASS** |
| 4 | Above-quota rejection (`507 storage_quota_exceeded`) | `test_quota_below_exact_above_and_no_silent_deletion`, `test_quota_upload_above_cap_rejected_and_reservation_released_on_failure` | **PASS** |
| 5 | Concurrent upload reservations (only 1 of 4 wins) | `test_concurrent_upload_reservations_allow_exactly_one` | **PASS** |
| 6 | Reservation release after upload/signer failure | `test_quota_upload_above_cap_rejected_and_reservation_released_on_failure` | **PASS** |
| 7 | Duplicate completion callback (no double-count) | `test_quota_below_exact_above_and_no_silent_deletion` | **PASS** |
| 8 | S3 HTTP `413`/`507` mapping + fail-closed `DELETE` | `test_s3_http_413_and_507_mapping` | **PASS** |
| 9 | Unauthorized deletion (`401`) | `test_owner_scoped_deletion_idempotency_and_partial_retry` | **PASS** |
| 10 | Cross-owner deletion attempt (`404`, no leak) | `test_owner_scoped_deletion_idempotency_and_partial_retry` | **PASS** |
| 11 | Successful owner deletion | `test_owner_scoped_deletion_idempotency_and_partial_retry` | **PASS** |
| 12 | Repeated/idempotent deletion (`already_deleted=true`) | `test_owner_scoped_deletion_idempotency_and_partial_retry` | **PASS** |
| 13 | Partial artifact deletion failure & safe retry | `test_owner_scoped_deletion_idempotency_and_partial_retry` | **PASS** |
| 14 | Quota accounting before/after delete + no silent deletion + PG 18.6 | `test_owner_scoped_deletion_idempotency_and_partial_retry`, `test_quota_and_deletion_on_disposable_local_postgres` | **PASS** |
