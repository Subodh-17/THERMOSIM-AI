# TASK 013 — Package D: Production Operations, Observability & Backup/Restore Runbook (`P-OPS-01`)

**Finding Addressed:** `P-OPS-01` (High, from `reports/CLAUDE_TASK_012_INDEPENDENT_REVIEW.md`)  
**Scope:** Current telemetry & logging, future observability design, SQLite WAL + SHA-256 `.npz` backup/restore procedures, and verified backup/restore test evidence.  
**Baseline:** `master` (Packages A–C applied)

---

## 1. Current Observability Posture (Implemented Today)

- **Structured Lifecycle Logging (`app.py:61-71, 136-172`, `services.py`, `api.py:162-177`):** Single `StreamHandler` on logger `thermosim.backend` controlled by `THERMOSIM_LOG_LEVEL` (`DEBUG|INFO|WARNING|ERROR|CRITICAL`, default `INFO`), emitting key-value lifecycle events (`backend_startup`, `job_submitted`, `job_started`, `job_completed`, `job_timeout`, `job_cancelled`, `job_failed`, `job_interrupted`, `compare_rejected`, `compare_admitted`, `backend_shutdown_started`, `backend_shutdown_completed`).
- **Health & Capability Probes (`api.py`, `store.py`):**
  - `GET /api/health` -> `active_jobs`, `queued_jobs`, `cuda_available`, `compares_in_flight`, non-blocking `store` status (`ok|disabled|error`), `recovered_interrupted_jobs`.
  - `GET /api/system/info` -> Python/PyTorch versions, CUDA device, CPU topology, TF32 state (`allow_tf32=False`), enforced `resource_limits`.

---

## 2. Target Production Observability Design (Designed Only — Pre-Scale Gate)

1. **JSON Log Formatter & Correlation IDs:** Add `X-Request-ID` propagation middleware + JSON log formatter emitting `{ts, level, event, request_id, simulation_id, actor_sub, route, status_code, duration_ms}` for ingestion into Loki / CloudWatch / ELK.
2. **Prometheus Metrics Endpoint (Internal Bind Only `/metrics`):**
   - `thermosim_jobs_total{mode,status}` (counter)
   - `thermosim_queue_depth` / `thermosim_jobs_running` (gauges)
   - `thermosim_job_duration_seconds` (histogram, buckets `0.05..120s`)
   - `thermosim_field_cache_bytes` & `thermosim_field_cache_evictions_total` (from `BoundedFieldCache.stats()`)
   - `thermosim_http_request_duration_seconds{route,status}` (histogram)
   - `thermosim_store_integrity_errors_total` (counter for SHA-256 / `.npz` failures)
3. **Alerting Thresholds:**
   - Page immediately: `store == "error"` on `/api/health`, any `thermosim_store_integrity_errors_total > 0`, or process crash-loop.
   - Warn: `/api/health` p99 > `100 ms`, `queued_jobs >= 0.8 * max_queued_jobs` sustained `> 2m`, or CUDA OOM / timeout rate `> 10%`.
4. **Graceful Drain:** Send `SIGTERM` -> reverse proxy removes upstream target -> FastAPI lifespan waits `shutdown_grace_s` (`10.0s` default) so in-flight jobs commit or mark cleanly as `job_interrupted` (`services.py:413-448`), releasing `backend.lock`.

---

## 3. SQLite WAL + `.npz` Backup & Restore Procedure (Implemented & Verified)

### Why Naive File Copies Fail in WAL Mode
`JobStore` (`src/thermosim/backend/store.py:116-120`) opens `runs/backend/index.db` with `PRAGMA journal_mode = WAL` and `PRAGMA synchronous = NORMAL`. Committed writes live in `index.db-wal` until checkpointed. Copying `index.db` alone while the backend is running can miss committed transactions in `-wal` or capture torn pages mid-checkpoint.

### Safe Online Backup Procedure
1. **Artifact Pre-Sync (or Eviction-Tolerant Copy):** Copy `results/*.npz` prior to (or tolerating concurrent `JobStore.evict()` pruning of expired rows between SQLite snapshot and copy), and verify `sha256(copied_bytes) == row["result_sha256"]` + byte length `== row["result_bytes"]` against the backed-up database.
2. **Online SQLite Backup:** Open a read-only connection (`sqlite3.connect(f"file:{index_db}?mode=ro", uri=True, timeout=30.0)`) and call Python's SQLite Online Backup API (`src_conn.backup(dst_conn)`) into `<backup_dir>/index.db` without acquiring `backend.lock` or stopping the API, producing a self-contained single-file SQLite snapshot containing all committed WAL frames.
3. **Verify Checksums (Operational Convention):** Verify every non-expired `.npz` digest against `index.db`; for external archive shipping, record checksums alongside the snapshot (a standalone CLI manifest generator is out of scope of the current local workbench; `test_task013_backup_restore.py` verifies every digest directly against `index.db`).

### Restore Procedure (Disaster Recovery)
1. Stop any running backend (`SIGTERM`), verify `backend.lock` is released.
2. Restore `<backup_dir>/index.db` and `<backup_dir>/results/*.npz` into a clean target `THERMOSIM_RUNS_DIR` (do NOT copy stale `-wal` / `-shm` or `backend.lock` files from backup).
3. Verify every `.npz` file against `index.db` `result_sha256` digests before starting Uvicorn.
4. Start backend (`python -m thermosim.backend`); check `GET /api/health` -> `store == "ok"` and spot-check `GET /api/simulations` & `/results`.
5. **Failure Mode Behavior:** If a `.npz` artifact was corrupted or omitted after backup, `JobStore._read_and_verify_result_bytes` (`store.py:322-350`) detects the digest/missing mismatch and fails closed with HTTP `409 simulation_results_corrupt`.

---

## 4. Reproducible Verification (`tests/test_backend/test_task013_backup_restore.py`)

Automated test `test_pops01_hot_wal_backup_restore_bit_identical_and_tamper_409` in `tests/test_backend/test_task013_backup_restore.py` (**1 passed in 4.49s**) executes against a live running `TestClient(app1)` with active SQLite WAL frames (`index.db-wal` populated and non-empty before `close()`):
1. Runs canonical (`Case-1A`, `Case-0`) jobs, then executes a hot online `sqlite3.Connection.backup()` + `.npz` SHA-256 verified backup while `app1` is still open.
2. Restores into an isolated directory, verifies every backed-up `.npz` matches `result_sha256`, boots `app2`, and verifies `store == "ok"`, history completeness, bit-identical `T_field` arrays (`np.array_equal`), and `compare` parity.
3. Corrupts 1 byte in a restored `.npz` file and verifies `app3` fails closed with HTTP `409 simulation_results_corrupt` while leaving other restored jobs intact.
