# THERMOSIM AI — Phase H1: Production Migration Safety Review

**Review Timestamp:** `2026-12-20T23:28+05:30`  
**Target Supabase Project:** `lydjkfrldbqlfccjbjck` (`thermosim-ai`, `ap-south-1`, `plan: "free"`)  
**Live Database:** `PostgreSQL 17.12 on aarch64-unknown-linux-gnu` (`db: postgres`, `owner: postgres`)  
**Migration Reviewed:** [`infra/migrations/003_storage_quota_and_deletion.sql`](../../infra/migrations/003_storage_quota_and_deletion.sql) (`schema_migrations.version = 4`)  
**Mode:** **STRICTLY READ-ONLY.** Migration `003` was **NOT** applied to Supabase. Zero production data/settings modified. Zero commits, pushes, or deployments.

---

## Final Decision

# **SAFE TO APPLY**

Migration `003_storage_quota_and_deletion.sql` is atomic, additive, idempotent, RLS-preserving, compatible with PostgreSQL `17.12`, Supavisor pooling, and every Phase G Python query. Zero critical or high blockers exist. Apply during a quiet window **before** deploying the Phase G Cloud API image (and run the post-apply verification queries below).

---

## 1. Migration Summary (`003_storage_quota_and_deletion.sql`)

| Statement | Action | Nullability / Default | Constraints / Indexes | Status |
| :--- | :--- | :--- | :--- | :---: |
| `BEGIN; ... COMMIT;` | Single explicit transaction boundary | Atomic all-or-nothing | Full rollback on any statement failure | **PASS** |
| `ALTER TABLE jobs ADD COLUMN IF NOT EXISTS reserved_upload_bytes BIGINT NOT NULL DEFAULT 0 CHECK (reserved_upload_bytes >= 0);` | Adds upload reservation byte counter | `NOT NULL`, `DEFAULT 0` (metadata-only instant on PG 11+, zero table rewrite) | Unnamed system `CHECK (reserved_upload_bytes >= 0)` (`jobs_reserved_upload_bytes_check`); skipped safely on retry | **PASS** |
| `ALTER TABLE jobs ADD COLUMN IF NOT EXISTS deletion_requested_at TIMESTAMPTZ;` | Marks two-phase deletion in progress | Nullable (`NULL` for all existing rows) | None; zero rewrite | **PASS** |
| `CREATE INDEX IF NOT EXISTS idx_jobs_storage_committed ON jobs (owner_sub, result_bytes) WHERE status = 'completed' AND results_expired = FALSE AND result_object_key IS NOT NULL;` | Partial B-tree index accelerating committed quota `SUM` | N/A | Non-concurrent (takes `SHARE` lock; <5 ms on `0`-row table) | **PASS** |
| `CREATE INDEX IF NOT EXISTS idx_jobs_storage_reserved ON jobs (owner_sub, reserved_upload_bytes) WHERE status IN ('queued', 'claimed', 'running', 'uploading') AND reserved_upload_bytes > 0;` | Partial B-tree index accelerating active reservation `SUM` | N/A | Non-concurrent (takes `SHARE` lock; <5 ms on `0`-row table) | **PASS** |
| `INSERT INTO schema_migrations (version, description) VALUES (4, ...) ON CONFLICT (version) DO NOTHING;` | Records version `4` | `version = 4` (PK) | Idempotent duplicate guard | **PASS** |

- **Foreign Keys:** None added or modified (`jobs_claimed_by_worker_id_fkey` and `worker_nonces_worker_id_fkey` remain intact).
- **Existing Columns Modified/Dropped:** **None** (`0` destructive DDL statements).

---

## 2. Exact Live Supabase Database Observations (Read-Only)

| Check | Live Observation | Status |
| :--- | :--- | :---: |
| **PostgreSQL Version & User** | `PostgreSQL 17.12 on aarch64-unknown-linux-gnu`, `db = postgres`, `cur_user = postgres`, `sess_user = postgres` | **PASS** |
| **Application Migration History (`public.schema_migrations`)** | `version = 2` (`2026-12-20 14:58:45+00`, `001_hybrid_schema_v2`), `version = 3` (`2026-12-20 14:59:09+00`, `002_lock_down_data_api`) — version `4` absent | **PASS** |
| **Supabase Internal History (`supabase_migrations.schema_migrations`)** | `20261220145845` (`001_hybrid_schema_v2`), `20261220145909` (`002_lock_down_data_api`) | **PASS** |
| **`public.jobs` Schema (28 columns)** | Exact match with `001_hybrid_schema_v2.sql`: `seq` (`bigint`), `simulation_id` (`text`), `owner_sub` (`text`), `idempotency_key` (`text`), `status` (`text`), `stage` (`text`), `attempt`/`max_attempts` (`int4`), `claimed_by_worker_id` (`text`), `lease_expires_at`/`heartbeat_at`/`cancel_requested_at`/`created_at_utc`/`started_at_utc`/`completed_at_utc` (`timestamptz`), `execution_time_s` (`float8`), `error_json`/`request_json`/`metadata_json`/`snapshot_json` (`jsonb`), `validation_status`/`validation_label` (`text`), `scientifically_validated`/`is_canonical`/`results_expired` (`bool`), `result_object_key`/`result_sha256` (`text`), `result_bytes` (`bigint`). Neither `reserved_upload_bytes` nor `deletion_requested_at` exists yet. | **PASS** |
| **Existing Indexes (12 total)** | `audit_log_pkey`, `idx_jobs_claimable`, `idx_jobs_lease_expiry`, `idx_jobs_owner_active`, `idx_jobs_owner_idempotency`, `idx_jobs_owner_seq`, `jobs_pkey`, `jobs_simulation_id_key`, `schema_migrations_pkey`, `idx_worker_nonces_expiry`, `worker_nonces_pkey`, `workers_pkey` (no collision with `idx_jobs_storage_*`) | **PASS** |
| **Existing Constraints (11 total)** | PKs on all 5 tables, `UNIQUE(simulation_id)`, `CHECK` on `workers.status`, `jobs.status`, `audit_log.actor_type`, FKs `jobs_claimed_by_worker_id_fkey` and `worker_nonces_worker_id_fkey` | **PASS** |
| **RLS & Policies** | All 5 tables owned by `postgres`, `relrowsecurity = true`, `relforcerowsecurity = false`, **`policy_count = 0`** | **PASS** |
| **Role Grants (`information_schema.role_table_grants`)** | `postgres` and `service_role` hold table privileges (Supabase default); **`anon` and `authenticated` hold ZERO grants on all 5 tables** | **PASS** |
| **Row Counts, Table Size & Storage** | `schema_migrations = 2`, `workers = 0`, `jobs = 0` (`128 kB`), `worker_nonces = 0` (`48 kB`), `audit_log = 0` (`32 kB`), `bucket_objects = 0`, `jobs_result_bytes_sum = 0` | **PASS** |
| **Security Advisors (`get_advisors`)** | Only expected `INFO rls_enabled_no_policy` (5 tables, intentional lockdown) + `WARN auth_leaked_password_protection` (Supabase Auth password setting, unrelated to DB schema/GitHub OAuth) | **PASS** |

---

## 3. SQL-to-Python Compatibility Matrix (Phase G Implementation)

Audited across [`hybrid_repo.py`](../../src/thermosim/backend/hybrid_repo.py), [`hybrid_service.py`](../../src/thermosim/backend/hybrid_service.py), [`hybrid_api.py`](../../src/thermosim/backend/hybrid_api.py), [`core.py`](../../src/thermosim/backend/core.py), [`schemas.py`](../../src/thermosim/backend/schemas.py), and [`artifacts.py`](../../src/thermosim/backend/artifacts.py):

| Area | Verification Finding | Status |
| :--- | :--- | :---: |
| **Advisory Locking & Pooler Safety** | Uses **transaction-scoped** `pg_advisory_xact_lock(hashtext('thermosim_enqueue'))` and `pg_advisory_xact_lock(hashtext('thermosim_storage_quota'))` (safe on both Supavisor session mode `5432` and transaction mode `6543`). `prepare_threshold=None` disables server prepared statements. Strict lock ordering (`thermosim_enqueue` → `thermosim_storage_quota` → `jobs` row lock) prevents deadlocks; `fail_job`/`reap_expired`/`request_cancel` never acquire `thermosim_storage_quota` after row locks. | **PASS** |
| **Concurrent Upload Reservations** | `mark_uploading()` acquires `thermosim_storage_quota` before `SELECT ... FOR UPDATE`, excludes self `simulation_id`, allows `== max_storage_bytes`, rejects `>` with `507 storage_quota_exceeded`, clears `reserved_upload_bytes = 0`, and commits cleanly before raising. | **PASS** |
| **Quota Accounting** | `_storage_usage_cur()` uses `COALESCE(SUM(result_bytes) FILTER (...), 0)` + `COALESCE(SUM(reserved_upload_bytes) FILTER (...), 0)`. Existing rows with `results_expired = FALSE` and `deletion_requested_at IS NOT NULL` remain counted until external S3 deletion succeeds. | **PASS** |
| **Reservation Release** | `release_upload_reservation()` clears `reserved_upload_bytes = 0` on presigned-PUT failure; `complete_job()`, `fail_job()`, cancel-on-complete, and all 3 `reap_expired()` branches clear `reserved_upload_bytes = 0`. *(Note: `request_cancel()` on a `queued` job omits `reserved_upload_bytes = 0`, harmless because queued jobs always have `0`.)* | **PASS** |
| **Duplicate Completion Callbacks** | `complete_job()` returns early when `status='completed'` matches worker, attempt, key, SHA-256, and bytes — zero double-counting and zero duplicate audit row. | **PASS** |
| **Two-Phase Deletion & Partial Storage Retry** | `begin_delete_job()` sets `deletion_requested_at` + writes `deletion_requested` audit event; `artifact_store.delete_object()` runs **outside** DB lock; storage failure leaves `deletion_requested_at` set and quota counted for safe retry; `finalize_delete_job()` deletes the `jobs` row and logs `simulation_deleted` with `freed_bytes`. | **PASS** |
| **Audit-Log Preservation** | `audit_log` has no FK cascade to `jobs`; `DELETE FROM jobs` preserves all audit entries permanently. Repeated owner `DELETE` checks `audit_log` (`action='simulation_deleted' AND actor_id=owner_sub`) for idempotent `200 already_deleted=true`. | **PASS** |
| **Owner Isolation** | `begin_delete_job()` / `finalize_delete_job()` return `404 simulation_not_found` for non-owners and nonexistent IDs alike; `audit_log` retry lookup matches `actor_id = owner_sub`. | **PASS** |
| **SQL/Parameter Hygiene** | All user/worker values passed as `%s` bind parameters (`extra` WHERE clause in `_storage_usage_cur()` appends only hard-coded string literals). Zero SQL injection paths. | **PASS** |
| **Internal Commit Inside `_tx()`** | `mark_uploading()` and `complete_job()` call `cur.connection.commit()` before raising `507`/`409` so reservation cleanup persists. `_tx()`'s subsequent `conn.rollback()` on an already-committed empty transaction is a safe no-op in `psycopg3`. | **PASS** |

---

## 4. Disposable Local PostgreSQL Testing (Never Production)

Executed fresh against a disposable local PostgreSQL `18.6` cluster (`verify_h1_migration.py`, simulating Supabase `anon`/`authenticated` default grants):

| # | Check | Output / Evidence | Status |
| :---: | :--- | :--- | :---: |
| 1 | Fresh `001` → `002` → `003` with pre-existing rows | `STEP1_PRE_003_VERSIONS=[2, 3]` → `STEP3_POST_003_VERSIONS=[2, 3, 4]`, `PRE_ROWS_PRESERVED=[('pre_done', 0, None, 500), ('pre_q', 0, None, None)]` | **PASS** |
| 2 | Transactional rollback (`BEGIN; ... ROLLBACK;`) | `STEP2_TRANSACTIONAL_ROLLBACK_OK` (versions `[2, 3]`, added columns absent) | **PASS** |
| 3 | Schema version transition | `[2, 3]` → `[2, 3, 4]` | **PASS** |
| 4 | Migration retry (idempotency) | `STEP4_IDEMPOTENT_RETRY_OK` (`[2, 3, 4]`, zero errors) | **PASS** |
| 5 | Constraints & indexes | Negative `reserved_upload_bytes = -1` raised `CheckViolation`; both `idx_jobs_storage_*` indexes present | **PASS** |
| 6 | RLS & `anon`/`authenticated` lockout post-`003` | `relrowsecurity=True`, `policy_count=0`, `InsufficientPrivilege` on `SELECT`/`UPDATE`/`DELETE` for both roles | **PASS** |
| 7 | Concurrent PG reservations (6 distinct connections) | `STEP7_CONCURRENT_PG_RESERVATIONS_OK codes=[200, 507, 507, 507, 507, 507]`, `reserved_bytes=1000` | **PASS** |
| 8 | Release, duplicate complete, cross-owner `404`, owner delete & audit | `STEP8_RELEASE_DUPCOMPLETE_DELETE_AUDIT_OK actions=['simulation_deleted', 'deletion_requested', 'job_completed', 'job_claimed', 'job_enqueued']` | **PASS** |
| 9 | Parameterized SQL injection probe | `get_job_for_owner("' OR '1'='1", "' OR '1'='1")` returned `None` | **PASS** |
| 10 | Manual down DDL (reversibility before Phase G writes) | `STEP10_MANUAL_DOWN_SCRIPT_VERIFIED_ON_DISPOSABLE_DB` (`[2, 3]`) | **PASS** |

- **Complete Test Suite Note:** No application, test, or migration files changed during Phase H1. The full suite executed on these exact unchanged files in Phase G passed **`286/286`** pytest + **`1/1`** network-separated PG/RTX 5070 E2E (**`287/287`** Python) + **`72/72`** Vitest + `tsc` + Vite build.

---

## 5. Security Review Summary

| Control | Status | Evidence |
| :--- | :---: | :--- |
| RLS remains enabled on all 5 tables | **PASS** | Verified on live PG `17.12` and post-`003` disposable PG `18.6` |
| No unintended public policies | **PASS** | `policy_count = 0` on all 5 tables |
| `anon`/`authenticated` blocked from bypassing app auth | **PASS** | Zero grants; `InsufficientPrivilege` verified on `SELECT`/`UPDATE`/`DELETE` |
| `service_role` not exposed | **PASS** | Zero occurrences in frontend code, `frontend/dist`, Git, or reports |
| Cross-owner deletion impossible | **PASS** | `404 simulation_not_found` for non-owners; `audit_log` retry checks `actor_id = owner_sub` |
| Quota accounting server-only | **PASS** | Clients cannot supply `reserved_upload_bytes` or `result_bytes` on public user routes (`ConfigDict(extra="forbid")`) |
| Completed artifacts never auto-deleted | **PASS** | Zero TTL/eviction DDL or background pruning jobs |
| SQL injection prevented | **PASS** | Strict `%s` parameterization across all Phase G queries |

---

## 6. Locking, Downtime, Rollback & Recovery Assessment

- **Transactionality:** Runs completely inside `BEGIN; ... COMMIT;` — atomic on PostgreSQL `17.12`.
- **Locking & Downtime:**
  - `ALTER TABLE ... ADD COLUMN ...` takes a brief `ACCESS EXCLUSIVE` lock (metadata-only on PG 11+ with constant `DEFAULT 0`, **no table rewrite**).
  - `CREATE INDEX` (non-concurrent) takes a `SHARE` lock blocking writes during index build. On the live database (`jobs = 0` rows, `128 kB`), execution completes in **< 5 ms** with **zero practical downtime**.
- **Retry Safety:** Every statement uses `IF NOT EXISTS` or `ON CONFLICT (version) DO NOTHING`. Safe to re-run.
- **Rollback Reality (No Invented Guarantees):**
  - `003` is **forward-only** (no automatic rollback script in `infra/migrations/`).
  - If rollback is ever required **before** Phase G writes non-zero reservations or `deletion_requested_at` values, manual DDL (`DROP INDEX IF EXISTS idx_jobs_storage_committed, idx_jobs_storage_reserved; ALTER TABLE jobs DROP COLUMN IF EXISTS reserved_upload_bytes, DROP COLUMN IF EXISTS deletion_requested_at; DELETE FROM schema_migrations WHERE version = 4;`) restores schema `[2, 3]` cleanly (verified in disposable PG step 10).
  - **After** Phase G serves production traffic, dropping those columns destroys in-flight reservation/deletion-pending markers; drain active uploads and confirm `COUNT(*) WHERE deletion_requested_at IS NOT NULL = 0` first, and keep a pre-migration `pg_dump` or Supabase dashboard snapshot (note: automated backups are **disabled** on Supabase Free `$0/mo`).
- **Impact on Existing Production Jobs/Artifacts:** Live DB currently has `0` jobs and `0` storage objects. Even with pre-existing rows (tested in disposable PG step 1), existing `result_bytes` and `status` values remain untouched, `reserved_upload_bytes` defaults to `0`, and `deletion_requested_at` defaults to `NULL`.

---

## 7. Risks, Minor Notes & Exact Recommended Execution Procedure

### Non-Blocking Notes (No Code Change Required Before Applying `003`)
1. **Minor note (PG version delta):** Disposable local test ran PostgreSQL `18.6`; live Supabase runs PostgreSQL `17.12`. All DDL/SQL used (`ADD COLUMN IF NOT EXISTS`, `DEFAULT 0`, `CHECK`, partial btree index, `pg_advisory_xact_lock`, `FILTER`) is standard across PG `14`–`18`.
2. **Minor note (Free-tier backups):** No automated backups on Supabase Free. Because `jobs = 0`, risk is negligible today, though keeping a copy of migration history & `schema.sql` locally is good practice before future migrations when user data exists.
3. **Minor note (Supabase Auth Lint):** `WARN auth_leaked_password_protection` is unrelated to migration `003` (GitHub OAuth is used, not email/password).
4. **Environment note:** Local dev daemons (`127.0.0.1:8000` and `127.0.0.1:5173`) were canceled by the environment prior to this review; unrelated to Supabase or migration `003`.

### Exact Recommended Production Execution Procedure (When Approved — Phase H2)
1. Apply [`infra/migrations/003_storage_quota_and_deletion.sql`](../../infra/migrations/003_storage_quota_and_deletion.sql) **once** via Supabase MCP `apply_migration` (`name: "003_storage_quota_and_deletion"`) or Supabase SQL Editor as `postgres`.
2. Verify read-only immediately afterward:
   ```sql
   SELECT version, description FROM public.schema_migrations ORDER BY version;
   -- Expect: [2, 3, 4]
   SELECT version, name FROM supabase_migrations.schema_migrations ORDER BY version;
   -- Expect 001, 002, 003
   SELECT column_name, data_type, is_nullable, column_default
   FROM information_schema.columns
   WHERE table_schema = 'public' AND table_name = 'jobs'
     AND column_name IN ('reserved_upload_bytes', 'deletion_requested_at');
   SELECT indexname FROM pg_indexes
   WHERE schemaname = 'public' AND tablename = 'jobs'
     AND indexname LIKE 'idx_jobs_storage_%';
   SELECT relrowsecurity FROM pg_class WHERE relname = 'jobs';
   -- Expect: true (and 0 policies, 0 grants to anon/authenticated)
   ```
3. Run `get_advisors(security)` and confirm no new warnings/errors.
4. Only **after** those checks pass, commit/push approved Phase G code and deploy Render Free (`thermosim-cloud-api`).
