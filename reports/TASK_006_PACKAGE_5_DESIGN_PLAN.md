# TASK 006 Package 5 Design Plan — Persistent Simulation Run History (`G-11`)

## 1. Objective
Close Medium gap **G-11** (`Session Simulation History` non-persistence across browser reload / reconnect / backend restart) by exposing a lightweight, bounded, paginated history endpoint `GET /api/simulations` backed by SQLite `JobStore` (with deterministic in-memory fallback when `store is None`) and hydrating the React workspace across initial load, browser reload, backend reconnection, and job completion/failure/cancellation transitions.

## 2. Backend Design (`Phase 1`)

### 2.1 `JobStore.list_summaries(limit, offset)` (`src/thermosim/backend/store.py`)
- Selects only summary and provenance columns (`seq`, `simulation_id`, `status`, `stage`, `created_at_utc`, `started_at_utc`, `completed_at_utc`, `execution_time_s`, `error_json`, `validation_status`, `validation_label`, `scientifically_validated`, `is_canonical`, `request_json`, `metadata_json`, `result_path`, `result_sha256`, `result_bytes`, `results_expired`), explicitly omitting heavy `snapshot_json` time-series payloads.
- Deterministic ordering: `ORDER BY seq DESC LIMIT ? OFFSET ?` (`seq` is `INTEGER PRIMARY KEY AUTOINCREMENT`, indexed natively by SQLite rowid B-tree).
- Never loads `.npz` arrays or decompresses array files during list retrieval.
- Validates result retrievability lightly by checking non-empty `result_sha256`, `result_bytes > 0`, path containment inside `runs_dir`, and `is_file()` + `st_size > 0` on disk (`result_file_valid`), without ever returning `result_path` or `result_sha256` to callers.

### 2.2 API Contract (`src/thermosim/backend/schemas.py`, `api.py`)
- Route: `GET /api/simulations?limit=25&offset=0`
  - Query bounds: `1 <= limit <= 100` (default `25`), `offset >= 0` (default `0`). FastAPI/Pydantic returns `422` on invalid bounds.
- `SimulationHistoryItem`:
  - `simulation_id`, `case_id`, `execution_mode`, `parallel_backend`
  - `status` (`queued | running | completed | failed | cancelled`), `stage`, `is_interrupted`
  - `is_canonical`, `scientifically_validated`, `validation_status`, `validation_label`
  - `model_type`, `compute_device`, `nx`, `ny`, `nt`, `execution_time_s`
  - `created_at_utc`, `started_at_utc`, `completed_at_utc`
  - `error` (sanitized `ErrorDetail` with `details=None` so zero stack traces or paths leak)
  - `results_available: bool`, `results_status: "available" | "expired" | "corrupt" | "pending" | "unavailable"`
- `SimulationListResponse`:
  - `items: list[SimulationHistoryItem]`, `total: int`, `limit: int`, `offset: int`, `has_more: bool`, `store: "ok" | "disabled"`, `recovered_interrupted_jobs: int`.

### 2.3 Manager Logic & Edge-Case Semantics (`src/thermosim/backend/services.py`)
- Populates request/display metadata directly on `_SimulationJob` (`case_id`, `execution_mode`, `parallel_backend`, `compute_device`, `nx`, `ny`, `nt`, `model_type`) at submission/execution so `self.store is None` fallback (`THERMOSIM_RUNS_DIR=""`) returns identical deterministic reverse-insertion-ordered history.
- Enforces read-time lifecycle fail-closed semantics (queued/running -> never validated; failed/cancelled -> never validated).
- Malformed `request_json` / `metadata_json` / `error_json` on an individual DB row fails gracefully per-row (`results_available=False`, `results_status="corrupt"`, safe fallback labels) instead of crashing the endpoint with HTTP 500.
- Interrupted jobs (`stage == "interrupted"` or `error.code == "job_interrupted"`) surface `is_interrupted=True`, `results_available=False`, `results_status="unavailable"`.
- Evicted/expired jobs (`results_expired == 1`) surface `results_available=False`, `results_status="expired"`.

## 3. Frontend Hydration & UI Design (`Phase 2`)
- **API Client & Types (`frontend/src/types/api.ts`, `frontend/src/api/client.ts`):**
  - Add `SimulationHistoryItem`, `SimulationListResponse`, `HistoryLoadState` (`loading | ready | error | reconnecting | unavailable`), and `apiClient.listSimulations({ limit, offset, signal })`.
- **State Machine & Hydration (`frontend/src/App.tsx`):**
  - Dedicated generation-guarded + `AbortController`-managed `refreshHistory(offsetOverride?)` hydrated on initial mount, reload, backend reconnect, manual refresh, pagination, and job completion/failure/cancel events.
  - Deduplication & freshness rule: merges paginated backend items with any fresher in-flight client job without overwriting newer terminal status or creating duplicate rows; when `offset === 0`, prepends live newly-submitted job if backend commit is momentarily in-flight.
  - Reload continuity: stores `thermosim.activeSimulationId` and `thermosim.activeTab` safely in `sessionStorage` so browser reload re-hydrates history, restores active job status (or resumes polling if `queued`/`running`), and reloads completed results if still retrievable (`410`/`409` gracefully marks row `expired`/`corrupt` and falls back cleanly without breaking the page).
- **Dashboard Presentation (`frontend/src/components/OverviewDashboard.tsx`, `frontend/src/utils/validationStyles.ts`):**
  - Displays loading, error, reconnecting, unavailable, empty, and paginated states cleanly within Package 4 dark/light design tokens.
  - Clear status & validation chips for `Interrupted`, `Expired`, `Corrupt`, `Queued`, `Running`, `Failed`, `Cancelled`, plus timestamps (`created_at_utc`).
  - `Inspect` button is enabled ONLY when `results_available` is true (`status === "completed"` and `results_status === "available"`), and shows clear accessible labels (`Expired`, `Corrupt`, `Interrupted`, `Pending`, `Unavailable`) otherwise.
  - Simple Previous/Next pagination controls when `total > items.length` or `offset > 0`.

## 4. Planned Test Coverage (`Phase 3`)
1. **Backend (`tests/test_backend/test_history_api.py`):** pagination bounds & `422` validation, `seq DESC` ordering, `store=None` fallback, SQLite restart recovery (`completed`, `failed`, `cancelled`, `job_interrupted`), evicted/expired (`results_expired=1`), corrupt `.npz`/missing file/malformed JSON row tolerance, zero path/stack-trace leakage, no `.npz` array loading + payload latency measurement.
2. **Frontend Vitest (`frontend/src/__tests__/historyHydration.test.tsx`):** `OverviewDashboard` loading/error/reconnecting/unavailable/empty/expired/corrupt/interrupted/pagination rendering, plus `App` hydration across simulated reload, reconnect recovery, deduplication with active polling, and stale-response cancellation.
3. **Playwright Real-Browser E2E (`tests/test_package5_history_e2e.py`):** run real simulation(s), reload page (`page.reload()`), assert persisted history rows survive reload and `Inspect` loads stored field & energy audit; restart backend with an interrupted job and verify reloaded UI displays persisted + interrupted history accurately; verify zero console/page/horizontal-overflow errors and WCAG `axe-core` compliance.

## 5. Future Recommendation Scope (`G-17`)
`G-17` (PINN inference memory ceiling on large `2D` grids) will be analyzed and documented with a concrete engineering recommendation in the implementation report without modifying `src/thermosim/physics/`, `src/thermosim/pinn/`, `src/thermosim/reference/`, or `src/thermosim/parallel/`.
