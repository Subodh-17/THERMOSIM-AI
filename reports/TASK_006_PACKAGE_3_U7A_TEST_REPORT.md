# TASK 006 — Package 3 Unit U7a Test Report

**Unit:** U7a (`JobStore` standalone module)

## 1. TDD Red Phase (Before Creating `store.py`)

Command: `.venv\Scripts\python.exe -m pytest tests/test_backend/test_store.py -v`  
- All **6** tests failed (`ModuleNotFoundError: No module named 'thermosim.backend.store'`, `FileNotFoundError`).

## 2. Green Phase & Regression Verification

Commands:
- `.venv\Scripts\python.exe -m pytest tests/test_backend/test_store.py -v` -> **`6 passed in 8.44s`** (`0 failed`).
- `.venv\Scripts\python.exe -m pytest tests/test_backend/ -v` -> **`51 passed in 27.96s`** (`0 failed`, `0 skipped`).
- **Targeted U7a Tests (`tests/test_backend/test_store.py`, 6/6 PASSED):**
  1. `test_u7a_terminal_transition_refused_and_roundtrip_bit_identical` — `PASSED` (conditional transition rejects rewrites of terminal rows; 2D `float64` round-trip bit-identical via `np.array_equal`; 1-byte corruption and file deletion fail closed with `ResultCorruptError`)
  2. `test_u7a_recovery_marks_interrupted_and_cleans_orphans` — `PASSED` (`queued` and `running` become `failed/interrupted/job_interrupted`; `completed` rows & 1D results remain intact; `.tmp` and orphan `.npz` cleaned)
  3. `test_u7a_instance_lock_blocks_second_open_and_recovers_after_hard_kill` — `PASSED` (blocks concurrent `JobStore.open()` on the same `runs_dir` and re-acquires cleanly after hard-killing the holding interpreter tree)
  4. `test_u7a_concurrent_threads_eight_by_two_hundred_no_db_locked_errors` — `PASSED` (`8 × 200 = 1600` transitions cleanly persisted under WAL concurrency with zero `database is locked` errors)
  5. `test_u7a_eviction_keeps_newest_results_and_history_and_checks_schema_version` — `PASSED` (`evict(max_results=2, max_history=4)` raises `ResultExpiredError` on evicted result loads while keeping metadata rows, deletes oldest 2 rows, and refuses corrupted `PRAGMA user_version`)
  6. `test_u7a_store_has_no_scientific_core_imports` — `PASSED`
