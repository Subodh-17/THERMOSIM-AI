# TASK 006 — Package 3 Unit U7a Implementation Report

**Unit:** U7a — Standalone `JobStore` module (stdlib SQLite WAL + SHA-256-verified `.npz`, no wiring into `SimulationManager` yet) (`ADR-004`, `R-02`, `R-03`, `R-04`, `R-14`, `R-15`)  
**Baseline commit:** `cd6a676` (`master`)  
**New module:** [`src/thermosim/backend/store.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/store.py).  
**Added test file:** [`tests/test_backend/test_store.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_backend/test_store.py).

## Summary of Changes

1. **OS Instance Lock (`backend.lock`, [`store.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/store.py#L54-L88)):**
   - Non-blocking `msvcrt.locking(..., LK_NBLCK, 1)` on Windows (`fcntl.flock` elsewhere) held for the lifetime of the `JobStore` instance; a second opener on the same `runs_dir` fails immediately with `RuntimeError`, and OS process teardown releases it cleanly even after hard termination.
2. **SQLite WAL Store (`index.db`, `PRAGMA user_version = 1`, [`store.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/store.py#L91-L331)):**
   - Single `jobs` table storing lifecycle columns, request JSON, completed metadata/snapshot JSON, `result_path`, `result_sha256`, `result_bytes`, and `results_expired`. Rejects unsupported non-zero `PRAGMA user_version` values.
   - `transition(sim_id, from_statuses, **fields)` filters `from_statuses` against non-terminal states (`"queued"`, `"running"`) and uses conditional `UPDATE ... WHERE simulation_id = ? AND status IN (...)`, refusing rewrites on terminal rows.
   - `put_result` writes plain uncompressed `np.savez` via `tmp -> flush -> os.fsync -> os.replace` and records its SHA-256 digest and byte count.
   - `load_result` raises `ResultExpiredError` if `results_expired == 1`, and `ResultCorruptError` if missing, unreadable, failing SHA-256 verification, or malformed (`allow_pickle=False`).
   - `recover()` atomically marks lingering `queued`/`running` rows as `failed/interrupted/job_interrupted` and removes orphan `.tmp`/`.npz` files on disk.
   - `evict(max_results, max_history)` deletes `.npz` files beyond `max_results` while marking `results_expired=1` and retaining metadata rows up to `max_history`.
3. **Zero scientific imports:** `store.py` imports only Python stdlib and `numpy`.
