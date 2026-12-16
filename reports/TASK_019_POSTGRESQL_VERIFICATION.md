# TASK 019 — Phase 1 Live PostgreSQL Verification Report

**Database Engine Verified:** `PostgreSQL 18.6` (`x86_64-windows`, binaries in `C:\Program Files\PostgreSQL\18\bin\`, `psycopg 3.3.6` with `prepare_threshold=None`)  
**Verification Method:** Live isolated ephemeral `initdb`/`pg_ctl` PostgreSQL 18.6 cluster on `127.0.0.1:<ephemeral_port>` (`tests/test_hybrid/test_postgres_live.py`), zero mocks, zero SQLite substitution.  
**Test Result:** **`3 passed in 26.00s`** (`0` skipped, `0` failed).

---

## 1. Driver & Transaction Defect Discovered & Resolved

- Inspecting [hybrid_repo.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/hybrid_repo.py) prior to live execution revealed that `PostgresHybridRepository._get_conn()` and `_tx()` checked `conn.closed` on connection errors/server restarts without explicitly checking `getattr(conn, "broken", False)`.
- Fixed [hybrid_repo.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/hybrid_repo.py#L149-L189) so any broken or closed `psycopg3` socket is reset to `self._conn = None` cleanly and transparently reconnected on the next call while preserving `prepare_threshold=None` for Supavisor/PgBouncer pooler compatibility.

---

## 2. Phase 1 Live Verification Matrix (16 / 16 Checks Verified)

| # | Phase 1 Requirement | Live PostgreSQL 18.6 Verification Evidence | Result |
| :--- | :--- | :--- | :--- |
| **1** | Apply `001_hybrid_schema_v2.sql` to fresh DB | Executed [001_hybrid_schema_v2.sql](file:///F:/wce%202027%20thermosim%20AI/infra/migrations/001_hybrid_schema_v2.sql) cleanly on empty database `thermosim_hybrid_test`. | `PASS` |
| **2** | Migration repeatability & idempotency | Re-applied `001_hybrid_schema_v2.sql`; verified single `schema_migrations` row (`version = 2`) and all 5 tables exist. | `PASS` |
| **3** | All `PostgresHybridRepository` operations | Exercised `ping`, `register_worker`, `set_worker_status`, `get_worker`, `consume_worker_nonce`, `record_heartbeat`, `enqueue_job`, `claim_next_job`, `get_job_for_worker`, `get_job_for_owner`, `list_jobs_for_owner`, `request_cancel`, `mark_uploading`, `complete_job`, `fail_job`, `reap_expired`, `list_audit_events`. | `PASS` |
| **4** | Transactions & rollback | Triggered `BackendError(404)` and `psycopg.errors.UniqueViolation`; verified automatic rollback left connection clean without corrupting state. | `PASS` |
| **5** | `FOR UPDATE OF j SKIP LOCKED` job claiming | Verified CTE `WITH next_job AS (... FOR UPDATE OF j SKIP LOCKED LIMIT 1) UPDATE jobs` atomicity and `checkpoints_valid = FALSE` gate skipping `pinn_pretrained`. | `PASS` |
| **6** | Concurrent workers claiming same job | 8 threads using separate `PostgresHybridRepository(dsn)` connections raced against 1 job -> strictly 1 winner, 7 `None`. | `PASS` |
| **7** | Lease expiry & recovery | Verified attempt `1` expiry requeues job to `queued`, while attempt `2` (`max_attempts=2`) expiry transitions cleanly to `failed` (`stage='worker_lost'`). | `PASS` |
| **8** | Heartbeat & cancellation | Verified heartbeat updates `stage`/`lease_expires_at`, returns `cancel_requested=True` after `request_cancel`, and `fail_job(..., cancelled=True)` finalizes `cancelled`. | `PASS` |
| **9** | Owner isolation | Verified `get_job_for_owner` and `list_jobs_for_owner` isolate `owner_alpha` vs `owner_beta`. | `PASS` |
| **10** | Worker registration & revocation | Verified `pending` -> `active` -> `revoked`; revoked workers raise HTTP `403 worker_not_active` on claim. | `PASS` |
| **11** | Nonce replay protection | Verified `(worker_id, nonce)` uniqueness rejects replays while expired nonces purge cleanly and active nonces remain blocked. | `PASS` |
| **12** | Idempotency & duplicate submissions | Verified same `(owner_sub, idempotency_key)` deduplicates while different owners with identical keys stay isolated. | `PASS` |
| **13** | Failed transactions & connection recovery | Verified exception rollback + socket reset preserves healthy subsequent transactions. | `PASS` |
| **14** | Database restart / reconnection | Executed real `pg_ctl restart` on PostgreSQL 18.6 cluster mid-session; verified `ping()` automatically re-establishes connection and queries succeed. | `PASS` |
| **15** | Indexes, constraints, FKs & uniqueness | Verified `pg_indexes` (all 6 partial/composite indexes including `idx_jobs_claimable`), `PRIMARY KEY`, `FOREIGN KEY` (`ForeignKeyViolation` enforced), `CHECK`, and `UNIQUE` constraints via `information_schema`. | `PASS` |
| **16** | Reaper preserves active jobs | Advanced clock inside extended lease (`t+25s < t+40s`); verified `reap_expired()` returned `requeued = 0, failed_lost = 0`. | `PASS` |

---

## 3. Remaining External Prerequisite Disclosure

Live **local PostgreSQL 18.6** validation is **PASS**. Remote **Supabase PostgreSQL 16** execution (over Supabase Session Pooler TLS) remains **BLOCKED BY EXTERNAL PREREQUISITE** until a live Supabase project DSN (`THERMOSIM_DATABASE_URL`) is provisioned by the project owner.
