# Phase H5.5 — M1: Artifact Accounting After Failed Completion

**Date:** 2026-12-21 (IST / UTC)
**Status:** **CLOSED & VERIFIED** (Claude Code Round-2: **CLOSED**, zero new issues)
**Files Modified:**
- `src/thermosim/backend/hybrid_repo.py`
- `src/thermosim/backend/hybrid_service.py`
- `src/thermosim/backend/artifacts.py`
- `src/thermosim/worker/runner.py`
**Test File:** `tests/test_hybrid/test_h55_hardening.py`

---

## 1. Root Cause & Round-1 Audit Catches

1. **Original H5.4 M1:** `fail_job` did not clear `result_object_key`, while `_storage_usage_cur` / `_storage_usage_unlocked` counted only `status = 'completed'` objects — leaving failed-attempt blobs uncounted past the `850 MiB` cap.
2. **Additional bug caught by H5.5 concurrent test:** `LocalFilesystemArtifactStore.head_object_length()` and `read_object_bounded()` had a TOCTOU `is_file()` → `stat()` race that raised uncaught `FileNotFoundError` instead of `404 artifact_not_found`.
3. **Additional bug caught by Claude Code H5.5 Round-1 (`HIGH-1`):** Initial `worker_fail_job` draft deleted S3 objects *before* `fail_job` acquired the DB row lock, creating a race where a losing `/fail` could delete a just-committed completed artifact.
4. **Additional gaps caught by Claude Code H5.5 Round-1 (`M2`, `L5`):** Cancel-before-commit and quota-exceeded (`507`) exits inside `complete_job` zeroed `reserved_upload_bytes` before confirming S3 deletion; worker retried `507` (should retry only transient `500/502/503/504`).

---

## 2. Final Implemented Fixes

- **`hybrid_repo.py` (Protocol + Postgres + SQLite):**
  - `_storage_usage_cur` / `_storage_usage_unlocked` now count uncleaned terminal blobs (`status IN ('failed', 'cancelled') AND results_expired = FALSE AND result_object_key IS NOT NULL`) under `reserved_bytes` using `GREATEST`/`MAX(COALESCE(result_bytes, 0), reserved_upload_bytes)`. **No DB migration required.**
  - `finalize_delete_job` counts `freed_bytes` when deleting a `failed`/`cancelled` job holding an uncleaned `result_object_key`.
  - `fail_job(..., clear_object_key=True)` clears `result_object_key = NULL, reserved_upload_bytes = 0` only when requested; with `clear_object_key=False` it preserves both so quota keeps tracking the blob.
  - Added `clear_failed_object_key(simulation_id, object_key)` scoped strictly to `WHERE status IN ('failed', 'cancelled') AND result_object_key = ?`.
  - Cancel-before-commit and `507` paths in `complete_job` keep `reserved_upload_bytes >= result_bytes` until `delete_object` succeeds.
- **`hybrid_service.py`:**
  - `worker_fail_job` calls `fail_job(..., clear_object_key=False)` **first** (DB row lock decides the winner), deletes the object outside the lock only on success, and calls `clear_failed_object_key` only after deletion succeeds.
  - `worker_complete_job` preserves valid uploaded blobs on transient `502`/`500` errors; on permanent `simulation_cancelled` / `storage_quota_exceeded`, releases key/reservation only after `delete_object` succeeds.
- **`artifacts.py`:** Caught `FileNotFoundError` in `LocalFilesystemArtifactStore.head_object_length()` and `read_object_bounded()`, raising `BackendError(404, "artifact_not_found", ...)`.
- **`worker/runner.py`:** Retries `complete_job` up to 3 attempts with backoff (`0.25s`, `0.5s`) strictly on transient `500, 502, 503, 504` (never `507`).

---

## 3. Verification Tests (All Passed in `49/49` Hybrid Suite)

- `test_m1_transient_head_502_preserves_artifact_and_allows_retry` — **PASS**
- `test_m1_fail_job_deletes_object_or_keeps_quota_counted_when_delete_fails` — **PASS**
- `test_m1_db_failure_during_complete_and_concurrent_complete_vs_fail` (verifies committed artifact survives losing `/fail`, and Windows lock keeps quota counted until owner `DELETE`) — **PASS**
- `test_m1_postgres_counts_uncleaned_failed_artifact_bytes` (disposable real PostgreSQL) — **PASS**
