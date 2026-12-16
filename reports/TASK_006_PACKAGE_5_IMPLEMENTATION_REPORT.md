# TASK 006 Package 5 Implementation Report — Persistent Simulation Run History (`G-11`)

**Date:** 2026-12-16  
**Branch / Baseline:** `master` (based on `3ae3b705ceea77ca347b57d1e6ac79a323c91f40`, uncommitted working tree pending final verification)  
**Scope Closed:** Medium gap **G-11** (`GET /api/simulations` persistent history API + frontend hydration & session reload recovery)  
**Out of Scope (Preserved Untouched):** `G-17` (not implemented; recommended future architecture documented in §6), `D-10`, `src/thermosim/{physics,pinn,reference,parallel}/`, `experiments/`, and `WCE_Hackathon_2027_PS3.pdf`.

---

## 1. Summary of Architecture & Data Flow

Previously (`3ae3b70`), completed jobs and metadata were persisted in SQLite (`index.db`) and `.npz` archives on disk ([`store.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/store.py)), while the frontend (`recentRuns` state in [`App.tsx`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/App.tsx)) retained only an in-memory 15-item array populated during the current React lifecycle—losing history on every browser reload, tab refresh, or backend restart.

Package 5 completes the durable end-to-end persistence loop without altering scientific solvers, checkpoints, or existing result transport protocols:

1. **Lightweight SQLite Summary Query (`JobStore.list_summaries`)**: Reads only summary/provenance columns ordered deterministically (`ORDER BY seq DESC LIMIT ? OFFSET ?`), explicitly omitting `snapshot_json` time-series payloads and never loading or decompressing `.npz` arrays.
2. **Paginated History Endpoint (`GET /api/simulations`)**: Exposes bounded pagination (`1 <= limit <= 100`, default `25`; `offset >= 0`) offloaded via `asyncio.to_thread`, returning [`SimulationListResponse`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/schemas.py) with truthful `results_available` and `results_status` (`available | expired | corrupt | pending | unavailable`), interrupted-job attribution (`is_interrupted`), and deterministic reverse-insertion in-memory fallback when `store is None` (`THERMOSIM_RUNS_DIR=""`).
3. **Resilient Frontend Hydration & Reload Continuity**: Hydrates paginated history via [`apiClient.listSimulations`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/api/client.ts) across initial page load, browser reload, backend reconnect, and job completion/failure/cancellation transitions using `AbortController` cancellation, generation guards, sticky client-discovered `409 corrupt` / `410 expired` tracking, and `sessionStorage` active-simulation restoration.

---

## 2. Modified & Added Files

### Backend (`src/thermosim/backend/`)
| File | Key Changes | Link |
|---|---|---|
| `store.py` | Added `JobStore.list_summaries(limit, offset)` excluding `snapshot_json`, stripping `result_path`/`result_sha256`/`result_bytes`, enforcing `runs_dir` containment, checking `is_file()` + `st_size > 0` + `st_size == int(result_bytes)` inside `try/except (OSError, TypeError, ValueError)`. | [`store.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/store.py) |
| `schemas.py` | Added `SimulationHistoryItem` and `SimulationListResponse` (`items`, `total`, `limit`, `offset`, `has_more`, `store`, `recovered_interrupted_jobs`). | [`schemas.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/schemas.py) |
| `services.py` | Recorded initial request summary metadata on `_SimulationJob` (`case_id`, `execution_mode`, `parallel_backend`, `compute_device`, `model_type`, `nx`, `ny`, `nt`), unified read-time validation gating via `_derive_read_time_validation`, sanitized history errors (`details=None`), degraded malformed row JSON/int fields gracefully to `corrupt` without HTTP 500, and implemented `SimulationManager.list_simulations` (SQLite + `store=None` fallback). | [`services.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py) |
| `api.py` | Added `@router.get("/simulations", response_model=SimulationListResponse)` enforcing `Query(default=25, ge=1, le=100)` and `Query(default=0, ge=0)` executed via `asyncio.to_thread`. | [`api.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/api.py) |

### Frontend (`frontend/src/`)
| File | Key Changes | Link |
|---|---|---|
| `types/api.ts` | Added `ResultsAvailabilityStatus`, `SimulationHistoryItem`, `SimulationListResponse`, `HistoryLoadState`, and optional persistence fields on `RecentRunSummary`. | [`api.ts`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/types/api.ts) |
| `api/client.ts` | Added `apiClient.listSimulations({ limit, offset, signal })`. | [`client.ts`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/api/client.ts) |
| `utils/historyState.ts` | Extracted pure helpers: `isRunInspectable`, `historyItemToRecentRun`, `mergeHistoryWithLiveRuns` (deduplication, non-regressing terminal protection, sticky `knownUnretrievable`, unconfirmed session fallback without Page-2 bleed), `formatUtcTimestamp`, and safe `sessionStorage` accessors. | [`historyState.ts`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/utils/historyState.ts) |
| `utils/validationStyles.ts` | Added explicit `"Interrupted (Not Validated)"` fail-closed badge styling in `recentRunBadgeMeta`. | [`validationStyles.ts`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/utils/validationStyles.ts) |
| `App.tsx` | Added `refreshHistory` (`AbortController` + `historyGenRef`), pagination state (`HISTORY_PAGE_SIZE = 25`), `sessionSubmittedIdsRef` pruned on server confirmation, `knownUnretrievableRef` sticky `409`/`410` state, silent active-job/tab restoration on reload with stale-request guards, and reconnect refresh in `loadBootstrap` / `probeHealth`. | [`App.tsx`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/App.tsx) |
| `components/OverviewDashboard.tsx` | Updated Session Simulation History panel with loading/reconnecting/unavailable/error/empty banners + Retry button, `"Submitted"` UTC timestamp column, `Expired`/`Corrupt`/`Interrupted`/`Unavailable` disabled button states, range counter, and `Previous`/`Next` pagination controls using Package 4 design tokens. | [`OverviewDashboard.tsx`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/components/OverviewDashboard.tsx) |

---

## 3. Security, Failure-Mode, and Performance Guarantees

- **Zero Path / Secret / Stack-Trace Leakage:** `list_summaries` pops `result_path`, `result_sha256`, and `result_bytes` before returning rows; `SimulationHistoryItem` never contains filesystem paths; `_sanitize_history_error` strips `ErrorDetail.details = None`; `test_history_api.py` asserts traversal paths (`../outside_secret.npz`), `runs_dir`, `.npz`, `result_path`, `result_sha256`, and `"Traceback"` never appear in serialized responses.
- **Zero Unnecessary Array I/O:** `JobStore.load_result` and `np.load` are never invoked on `GET /api/simulations` (enforced by monkeypatch failure guard in [`test_history_api.py`](file:///F:/wce%202027%20thermosim%20AI/tests/test_backend/test_history_api.py)). Lightweight file metadata validation verifies path containment inside `runs_dir`, `is_file()`, and exact byte length match against SQLite `result_bytes`.
- **Corrupt / Evicted / Interrupted Gracefulness:**
  - Pre-seed or post-crash running rows recovered by `JobStore.recover()` surface `status="failed"`, `stage="interrupted"`, `is_interrupted=True`, `scientifically_validated=False`, `results_available=False`, `results_status="unavailable"`, and disabled `"Interrupted"` UI actions.
  - Evicted rows (`results_expired == 1`) surface `results_available=False`, `results_status="expired"`.
  - Malformed `request_json`, `metadata_json`, `error_json`, non-integer `result_bytes`, broken `snapshot_json` (ignored), or truncated `.npz` files degrade per-row cleanly to `results_status="corrupt"` without crashing the paginated response with HTTP 500.
  - If a non-zero `.npz` has an intact byte count yet fails SHA-256 verification on inspect (`HTTP 409 simulation_results_corrupt`), `App.tsx` records it in `knownUnretrievableRef` so subsequent `refreshHistory()` calls preserve `"corrupt"` status cleanly.
- **Measured Performance (`GET /api/simulations?limit=25&offset=0`, 25 completed SQLite jobs):**
  - **Response payload size:** `15,774` bytes (`~15.4 KiB`, averaging `~631` bytes per item)
  - **End-to-end `TestClient` query + serialization latency:** `9.353 ms`

---

## 4. Protected Boundary & File Hygiene Verification

- `WCE_Hackathon_2027_PS3.pdf` SHA-256 unchanged: `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF`
- Repository-root `runs/` directory absent (`RUNS_EXISTS: False`)
- `src/thermosim/{physics,pinn,reference,parallel}/` and `experiments/` untouched (`git status --short`)

---

## 5. Recommended Future Approach for `G-17` (Deferred — Not Implemented)

**Gap G-17** covers large JSON result transport ([`services.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py) `get_results`, ~2.4 MB nested JSON lists for 2D fields and ~5.1 MB compare responses parsed synchronously on the JS main thread).

To resolve **G-17** cleanly in a dedicated future package without breaking API compatibility:

1. **Negotiated Typed-Array / Binary Payload Encoding (Opt-in or Versioned Content-Type / Field):**
   - Preserve the existing JSON `data: list[...]` schema as fallback (`encoding="json"`), or add a clean query parameter/header (`format=f32_b64` or `/results/binary` returning compact `application/octet-stream` framed header + contiguous little-endian `float32` buffers, noting precision impact vs `float64` coordinate axes!).
   - Keep scalar axes (`x`, `y`, `t`), `temperature_min`/`temperature_max`, and energy conservation metrics in `float64` JSON (`< 5 KB`), transferring only the dense spatiotemporal tensor (`T_field`, plus `T_ref` / `diff` on `/compare`) in contiguous typed binary (`4 bytes/point` instead of `~15–22 ASCII JSON bytes/point`, eliminating ~75% wire size and recursive JS array GC allocation).
2. **Client-Side Decode & Strided Progressive Preview:**
   - Decode base64/binary directly into a `Float32Array` wrapped with explicit stride indexing in `fieldAnalytics.ts` (avoiding allocating nested `number[][][]` JS objects for off-screen frames; slice only the active 2D frame `frameIndex` into Plotly `z`!).
   - Optionally combine with automatic initial preview stride (`max_response_points = 60,000` preview -> on-demand background full-resolution upgrade or binary frame range requests for large 2D cubes up to `max_canonical_2d_grid_points = 1,030,301`).
3. **Verification Gate for G-17:**
   - Measure before/after HTTP payload bytes, server serialization duration, client parse duration, and JS heap delta on `Case-2A` / `Case-2B` `101x101x201` (`~2.05M` points) with strict element-wise parity tests against reference JSON responses (`float32` `rtol <= 1e-6`).
