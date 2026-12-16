# TASK 013 — Package B: Fix `B-MEM-01` (Byte-Bounded Completed Result Memory)

**Finding Addressed:** `B-MEM-01` (Medium, from `reports/CLAUDE_TASK_012_INDEPENDENT_REVIEW.md`)  
**Scope:** `src/thermosim/backend/core.py`, `src/thermosim/backend/store.py`, `src/thermosim/backend/services.py`, `tests/test_backend/test_task013_memory_bounds.py`  
**Baseline:** `master` @ `f57faf2`

---

## Root Cause & Lifecycle Trace

Previously, `_SimulationJob` (`services.py`) kept strong references to full `float64` coordinate and temperature tensors (`x`, `y`, `t`, `T_field`) inside `SimulationManager._jobs` for up to `max_stored_jobs = 64` jobs regardless of whether `JobStore` had already `fsync`ed `<sim_id>.npz` to disk. At canonical 2D resolution (`101×101×101 = 1,030,301` float64 scalars ≈ `7.86 MiB` per field), 64 jobs retained up to `~503 MiB` of NumPy buffers in process memory (`~527 MB` decimal), exceeding `max_estimated_ram_mb = 512.0`.

### Lifecycle Field Needs
- **Status / History / Metadata:** require only lightweight scalar metadata (`_SimulationJob` scalars + Pydantic `metadata` / `JobStore` SQLite summary rows).
- **Results (`JSON`, `TSIM v1` Binary) & Comparison (`PINN vs Reference`) & Export:** require `(x, y, t, T_field)` only during active request processing, after which persisted `.npz` on disk (`JobStore`) serves as the authoritative durable source (`load_result` with SHA-256 verification).

---

## Architecture & Implementation

1. **`BackendSettings.max_result_cache_mb` (`core.py`):**
   - Added configurable `max_result_cache_mb: float = 32.0` (`THERMOSIM_MAX_RESULT_CACHE_MB`, validated finite `>= 0.0`, default `32 MiB`). Setting `0.0` eliminates idle array retention completely in persistent mode.
2. **`BoundedFieldCache` (`core.py`):**
   - Thread-safe `OrderedDict` LRU cache strictly bounded by exact `nbytes = x.nbytes + (y.nbytes if y else 0) + t.nbytes + T_field.nbytes`.
   - **Pin protection (`borrow`, `pin_loaded` context managers):** In-flight requests (`/results`, `/compare`) increment `slot.pins`. Eviction skips pinned slots (`pins > 0`) and never evicts the newly inserted MRU entry while an older pinned entry finishes; upon `__exit__`, `_release_slot` decrements `pins` and triggers immediate deferred eviction back down to `<= max_bytes`.
   - Oversized results (`nbytes > max_bytes`) are never retained after an active request exits.
3. **`JobStore` Authoritative Integrity & Eviction Hook (`store.py`):**
   - Extracted `_read_and_verify_result_bytes(sim_id)` shared by `load_result` and new `verify_result_integrity(sim_id)` so hot cache hits in persistent mode (`store is not None`) still verify `.npz` presence, expiration, and SHA-256 (`~5.35 ms` on 8 MB tensor) before serving cached RAM, failing closed with HTTP `409` (`simulation_results_corrupt`) or `410` (`simulation_results_expired`) even inside the same live process.
   - `JobStore.evict(..., out_evicted_ids=...)` notifies `field_cache.remove_many(evicted_ids)` cleanly while preserving its return dict contract (`{"results_evicted", "rows_deleted"}`).
4. **`SimulationManager` Integration (`services.py`):**
   - Removed `x`, `y`, `t`, `T_field` array storage from `_SimulationJob` (keeping a property delegate for `T_field` backed by `_field_cache` for existing internal tests).
   - `_open_completed_snapshot` pins borrowed/loaded arrays safely across `_prepare_results_payload` and `_prepare_comparison_payload`.
   - In ephemeral mode (`runs_dir=None`), memory eviction past `max_result_cache_bytes` sets `results_memory_expired = True`, returning `410 simulation_results_expired` on `/results` & `/compare` and `results_status = "expired"` in history while keeping `/status` & `/metadata` `200 OK`.

---

## Measured Memory Behavior & Methodology

**Methodology:** Executed fresh subprocesses (warmed with one `11×11×11` run to exclude one-time PyTorch/model import overhead, followed by `gc.collect()`), then submitted `8` sequential canonical `Case-2A` (`101×101×101` float64 ≈ `7.86 MiB` each, `62.88 MiB` cumulative raw fields) jobs with `runs_dir` enabled, measuring `runtime.field_cache.stats()`, `tracemalloc.get_traced_memory()`, and OS `psutil.Process().memory_info().rss` delta after `gc.collect()`:

| Cache Limit (`max_result_cache_mb`) | Retained Entries | `field_cache` (`MiB`) | `tracemalloc` Current (`MiB`) | `tracemalloc` Peak (`MiB`) | OS RSS Delta (`MiB`) |
|---:|---:|---:|---:|---:|---:|
| `128.0` (uncapped baseline for 8 runs) | `9` | `62.91` | `63.25` | `126.17` | `+381.05` |
| **`32.0` (new default)** | `4` | **`31.45`** | **`31.79`** | `102.57` | `+349.53` (`-31.52`) |
| `10.0` | `1` | `7.86` | `8.20` | `78.98` | `+326.62` (`-54.43`) |
| `0.0` (zero idle array cache) | `0` | `0.00` | `0.33` | `71.12` | `+318.17` (`-62.88`) |

*(Note: Fixed `~318 MiB` RSS base delta reflects PyTorch/MKL CPU inference arena retention outside NumPy result buffers; `tracemalloc` live Python/NumPy heap scales identically to `cached_bytes`, bounding steady-state 2D result retention from `~503 MiB` at 64 jobs down to `<= 32.0 MiB`.)*

---

## Verification

- **New Package B Regression Suite (`tests/test_backend/test_task013_memory_bounds.py`):** **7 passed** covering canonical 2D byte caps + post-eviction results/binary/compare retrieval, `0.0 MB` zero-cache restart recovery, concurrent read pin protection + unpin deferred eviction, in-process 1-byte disk corruption `409`, failed `put_result` isolation, ephemeral `410` expiry (including unpin-deferred eviction `[M-1]`, `replace_T_field` view isolation & budget enforcement `[L-1]`), `THERMOSIM_MAX_RESULT_CACHE_MB` env-var validation `[L-3]`, and byte-vs-count enforcement across mixed 1D/2D grids.
- **Existing Backend Regression Suites (`tests/test_backend/test_store.py`, `tests/test_backend/test_reliability_persistence.py`, `tests/test_backend/test_task011_store_lifecycle.py`, `tests/test_backend/test_api_routes_and_validation.py`, `tests/test_package2r_remediation.py`, `tests/test_backend/test_binary_transport.py`, `tests/test_backend/test_reliability_settings.py`):** **48 passed** (post-review re-run).
