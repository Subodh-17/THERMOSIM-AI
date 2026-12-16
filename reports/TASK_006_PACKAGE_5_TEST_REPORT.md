# TASK 006 Package 5 Test Report — Persistent Simulation Run History (`G-11`)

**Date:** 2026-12-16  
**Verification Scope:** Post-final-edit full verification across backend unit/integration tests, frontend `tsc` / Vitest / Vite production build, real-browser Playwright E2E persistence & accessibility checks, and full sequential repository `pytest`.

---

## 1. Test Inventory Added in Package 5

| Suite | File | Scope Covered |
|---|---|---|
| Backend History API & Persistence Tests (4 tests) | [`tests/test_backend/test_history_api.py`](file:///F:/wce%202027%20thermosim%20AI/tests/test_backend/test_history_api.py) | Default/custom `limit`/`offset`, `seq DESC` deterministic ordering, `422` validation bounds (`limit=0`, `limit=101`, `offset=-1`), `store=None` fallback (`store="disabled"`), restart persistence across fresh `create_app`, crash-recovered interrupted jobs (`job_interrupted`), evicted/expired runs (`results_expired=1`), 0-byte & size-mismatch `.npz` files, path-traversal `../` rejection, non-integer `result_bytes`, corrupt `request_json`/`metadata_json`/`snapshot_json` tolerance, `JobStore.load_result` + `np.load` zero-array-load assertion, `queued`/`running`/`cancelled` fail-closed semantics, and zero internal path/hash/traceback leak checks. |
| Frontend Hydration & State Tests (5 tests) | [`frontend/src/__tests__/historyHydration.test.tsx`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/__tests__/historyHydration.test.tsx) | `mergeHistoryWithLiveRuns` deduplication & terminal non-regression, `isRunInspectable` retrievability gating, `OverviewDashboard` loading/reconnecting/unavailable/error/expired/corrupt/interrupted/timestamp/pagination UI states, `App` mount hydration with stale superseded response cancellation, `sessionStorage` reload restoration + `410` expired fallback cleanup, outage reconnect recovery, `409` sticky corrupt status across `refreshHistory()`, and `Next` -> `Previous` pagination without session-run bleed. |
| Playwright Real-Browser Persistence & Restart E2E | [`tests/test_package5_history_e2e.py`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package5_history_e2e.py) | Isolated `vite build` + FastAPI + `vite preview`: fresh empty Overview -> `Case-1A` Pretrained PINN run -> `page.reload()` directly on Results preserving active run -> Overview persisted row hydration + `page.reload()` preserving single deduplicated row -> hard stop backend + synthetic crashed `"running"` row in `index.db` + restart backend on same `THERMOSIM_RUNS_DIR` & port -> `page.reload()` displaying both recovered `Interrupted (Not Validated)` failed job (disabled button) and completed `Case-1A` run -> `Inspect` loading persisted field & energy audit -> `axe-core` WCAG 2.1 AA (`0` blocking violations) -> `1440x900` & `390x844` zero horizontal overflow, zero console/page errors, zero leaked child processes. |

---

## 2. Final Post-Edit Executed Checks (Observed Directly)

| Command | Outcome | Count / Timing | Notes |
|---|---|---|---|
| `npm --prefix frontend run typecheck` | **PASSED** | `0` TypeScript errors | Strictly typed schemas, props, and pure helpers. |
| `npm --prefix frontend test` | **PASSED** | **6 files / 30 tests passed** (`2.99 s`) | Includes all 25 Package 4 tests + 5 new Package 5 hydration/pagination/corrupt tests (`historyHydration.test.tsx`). |
| `npm --prefix frontend run build` | **PASSED** | `20.06 s` | Main entry `dist/assets/index-LnRm-JrY.js` = `325.66 kB` (`94.48 kB` gzip << `500 kB`); split `plotly` chunk = `4,843.01 kB`. |
| `.venv\Scripts\python.exe -m pytest tests/test_backend/test_history_api.py -v` | **PASSED** | **4 passed in 5.04 s** | All backend pagination, restart, corruption, traversal, and no-array-load assertions green. |
| `.venv\Scripts\python.exe -m pytest -v --durations=15` | **PASSED** | **163 passed in 488.42 s (`0:08:08`)** | Full repository regression suite including all scientific PINN, Crank-Nicolson/analytical parity, parallel CPU/GPU, backend reliability, Package 1/2R/2S/2T/3/4 tests, and `test_package5_history_e2e.py` (`34.33 s`). Zero failures, zero skipped tests. |
| Post-edit latency/size micro-probe (`GET /api/simulations?limit=25&offset=0`, 25 completed jobs) | **MEASURED** | **`15,774` bytes, `9.353 ms`** | Confirms lightweight SQLite query + summary serialization without snapshot or `.npz` reads. |

### Playwright Real-Browser Evidence Manifest (`test-artifacts/package5_history/20261216T052451Z-000003cf78e4c398/manifest.json`)
- `outcome`: `"passed"`
- `persisted_sim_id`: `"1d14f149bf1642bf"`
- `axe.overview_hydrated_history`: `violation_count: 0`, `blocking_count: 0`
- `build.leaked_pids`: `[]` (`returncode: 0`, `elapsed_s: 17.92`)
