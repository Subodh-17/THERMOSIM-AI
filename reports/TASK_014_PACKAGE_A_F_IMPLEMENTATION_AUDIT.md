# TASK 014 — Packages A–F Implementation Audit (Phase 2)

**Audited Baseline:** `master @ 3b5bd13` (source/tests identical to release-gate `9f9123b`)  
**Method:** Direct inspection of `git show` diffs (`e4e94ed`, `a85ab48`, `f32fd62`, `2006f1d`, `9f9123b`), live source files (`core.py`, `store.py`, `services.py`, `api.py`, `app.py`, `catalog.py`, `fieldAnalytics.ts`, `VisualisationSuite.tsx`, `Navbar.tsx`, `BenchmarkLab.tsx`, `App.tsx`), and recorded test suites. Zero existing files were modified during inspection.

---

## Summary Matrix

| Package | Finding | Status | Residual Risk Severity | Further Independent Review Needed? |
|---|---|---|---|---|
| **A** | `F-UI-01` (Empty scientific chart) | Remediated & Verified | **Low** (synthetic-only coverage for negative/NaN branch) | **No** (covered by TASK 014 independent audit review) |
| **B** | `B-MEM-01` (Bounded result memory) | Remediated & Verified | **Low** (every cache-hit re-hashes `.npz`; `P3-L-2` deferred) | **No** (covered by TASK 014 independent audit review) |
| **C** | `B-ARCH-01` (Event-loop reliability) | Remediated & Verified | **Low** (`R-12` wait=False on request pools during shutdown; native C/CUDA caveat) | **No** (covered by TASK 014 independent audit review) |
| **D** | `P-OPS-01` (Security & backup ops) | Documented boundary + local WAL test | **High** (for remote/multi-user hosting; **Low** for loopback workstation) | **Yes — mandatory before any remote/multi-user rollout** |
| **E** | `F-UX-01` (Mobile UX & BenchmarkLab sync) | Remediated & Verified | **Low** (timing section header copy; state resets on tab unmount) | **No** (covered by TASK 014 independent audit review) |
| **F** | `A-M-MOD` (Phase 1 `CanonicalCaseCatalog`) | Partial Remediation (`services.py` still `2,816` lines) | **Medium** (God class remains across lifecycle/executor/presenter/compare) | **Yes — required per Phase 2–5 extraction milestone** |

---

## Package A — Scientific Chart Fallback (`F-UI-01`, Commit `e4e94ed`)

### Verified Behavior
- `classifyBoundaryFluxMismatch(raw)` (`frontend/src/utils/fieldAnalytics.ts`) implements a strict three-state discriminator:
  - `null` / `undefined` / `{}` -> `{ status: "empty" }` (fixes JS `Boolean({}) === true`).
  - Non-object, `Array`, non-number, `NaN`, `±Infinity`, or `< 0` -> `{ status: "invalid" }`.
  - Non-empty finite map with all entries `>= 0` -> `{ status: "available", faces, values, hasZeroOnly }`.
- `VisualisationSuite.tsx` renders `boundary-flux-chart` only for `status === "available"`, pins `yaxis.rangemode: "nonnegative"` and `range: [0, 1]` when `hasZeroOnly === true` (so genuine-zero flux residuals plot along the zero baseline without negative auto-scaling or suppressed bars), and otherwise falls back to `energy-imbalance-chart` (`ε_E(t) [%]`) with accurate provenance-aware titles:
  - Prediction + empty -> `"Energy Imbalance ε_E(t) [%] (No Neumann/Robin Flux Faces)"`
  - Reference + empty -> `"Energy Imbalance ε_E(t) [%] (Autograd Flux N/A for Reference)"`
  - Invalid -> `"Energy Imbalance ε_E(t) [%] (Boundary Flux Residual Non-Finite/Invalid)"`

### Tests & Evidence
- `frontend/src/__tests__/fieldAnalytics.test.ts` (8 tests), `frontend/src/__tests__/visualisationCharts.test.tsx` (6 tests covering `Case-0`, `Case-2A`, `Case-1C` null, `Case-1B`, genuine-zero `{ left: 0, right: 0 }`, and `NaN` fallback).
- Live Edge headless captures in `reports/task013_evidence/pkg_a_charts/` (`case0_charts_dark.png`, `case2a_charts_dark.png`, `case2a_charts_light.png`, `case1a_charts_dark.png`) and `pkg_a_browser_probe.json`.

### Remaining Defects / Edge Cases
- **Low / Benign:** A non-numeric string value (`"0"`), boolean, or `-1e-9` triggers `"invalid"` fallback appropriately; `"invalid"` branch is synthetic-tested because physics code emits finite non-negative RMSE values or `{}`.
- **Note (Not a Package A defect):** `deliverables/THERMOSIM_AI_PPT_PREPARATION_KIT/G_screenshots/task011_20261216_after_redesign/dark_results_charts_1440.png` still depicts the pre-fix TASK 011 screenshot (`Case-2A` blank chart) because `deliverables/` is frozen.

---

## Package B — Bounded Result Memory (`B-MEM-01`, Commit `e4e94ed`)

### Verified Behavior
- **Cache Accounting & LRU (`src/thermosim/backend/core.py:256-398, 647-878`):** `BackendSettings.max_result_cache_mb` (`L277, 305-308, 393`) defaults to `32.0` (`>= 0`, `THERMOSIM_MAX_RESULT_CACHE_MB` validated via `from_env`). `compute_field_nbytes` (`L647-655`) sums `x.nbytes + (y.nbytes if y else 0) + t.nbytes + T_field.nbytes`. `BoundedFieldCache` (`L658-878`) uses `OrderedDict` LRU eviction skipping `pins > 0` slots (`_evict_unpinned_locked`), tracks retired-but-pinned slots in `_retired_pinned` until `_release_slot` decrements `pins == 0`, copies inputs in `replace_T_field(..., copy=True)` so view slices never retain backing arrays silently, and records up to `4,096` evicted IDs in `_evicted_ids` (`_record_evicted_locked`, `L669-673`).
- **Job Persistence & Cleanup (`src/thermosim/backend/services.py:122-185, 1139-1202`):** `_SimulationJob` holds `_field_cache` and `@property T_field` rather than unconditional strong tensor references. On completion, `store.put_result` writes and fsyncs `.npz` *before* atomic `_transition_locked` + `field_cache.put`. If late abort/DB error occurs mid-commit, `.npz` is unlinked (`services.py:1199-1200`) cleanly. If `put_result` fails earlier, exception handling marks the job `failed` with zero leaked cache entry or partial file.
- **Lazy Reload, Integrity, Expiry, Recovery (`services.py:1824-2043`, `store.py:289-547`):** `_open_completed_snapshot` context manager pins either in-memory cache (`borrow`) or disk-loaded arrays (`pin_loaded` — or caller-lifetime yield when `nbytes > max_bytes` e.g. `0 MB` cache), serves exports (`/results` JSON & binary) and comparisons (`/compare`), rejects `.npz` tampering with `409 simulation_results_corrupt` (`ResultCorruptError`), returns `410 simulation_results_expired` on store eviction (`max_stored_jobs`) or ephemeral cache eviction, and synchronizes `evict(out_evicted_ids=...)` (`L480-547`) + `forget` on `_jobs` eviction.

### Tests & Evidence
- `tests/test_backend/test_task013_memory_bounds.py` (`7` tests: budget bounds, unpin-deferred eviction, persistent reload + SHA tamper `409`, ephemeral `410`, zero-byte cache transient borrow, `replace_T_field` copy/budget, env-var parsing), `test_store.py` (`6`), `test_reliability_persistence.py` (`7`), `test_task011_store_lifecycle.py` (`3`), `test_reliability_settings.py` (`17`).

### Remaining Defects / Edge Cases (Severity: **Low**)
1. **Per-hit disk read & SHA-256 verification overhead (`services.py:1867-1878, 2000-2010`):** When `self.store is not None`, `_open_completed_snapshot` invokes `self.store.verify_result_integrity(sim_id)` **even on `BoundedFieldCache` RAM hits**, reading the entire `.npz` file from disk and recomputing SHA-256 on every `/results` or `/compare` call. This enforces strict anti-tamper guarantees at the cost of extra disk read/hash latency on repeated hot reads of large grids (e.g. `Case-2A` 8.24 MB).
2. **Deferred `P3-L-2` (`services.py:1964-1966`):** On reloaded `/compare` (`need_problem=True`), `_open_completed_snapshot` still re-runs `_resolve_problem_and_validate(req_orig)` from `request_json` rather than reconstructing `ProblemSpec` without re-checking hardware/checkpoint admission.
3. **Ephemeral `_evicted_ids` bound (`core.py:669-673`):** Capped at `4,096` IDs; theoretical `>4,096` unpin evictions without `_jobs_lock` expiry stamping is bounded in practice by `max_stored_jobs = 64` + `services.py:1194-1197`.

---

## Package C — Event-Loop Reliability (`B-ARCH-01`, Commit `a85ab48`)

### Verified Behavior
- **Executor Isolation (`core.py:897-915`, `api.py:17-190`):** Separate `telemetry_executor(4)`, `control_executor(8)`, and `data_executor(4)` offload all 11 FastAPI HTTP routes (invoking 13 `SimulationManager` methods across JSON/binary response paths) via `_run_in_pool` (`get_health`, `get_system_info` -> telemetry; `list_simulation_cases`, `list_simulations`, `get_simulation_case`, `submit_simulation`, `get_simulation_status`, `cancel_simulation`, `get_simulation_metadata` -> control; `get_simulation_results*`, `compare_simulation*` -> data). Compare routes remain concurrency-capped via `compare_slots = BoundedSemaphore(max_concurrent_compares)` defined at `core.py:889` (`try_acquire_compare` at `core.py:910-915`), enforced at the `api.py:161-190` call site.
- **Non-Contending Health & Wait (`services.py:342-366, 1428-1447`, `store.py:179-198`):** `health()` uses `self._jobs_lock.acquire(timeout=0.01)` with cached `_last_queue_counts` fallback, plus `store.ping_status()` which attempts `self._lock.acquire(blocking=False)` and returns last-known health immediately if a SQLite write holds `_lock` (otherwise runs `SELECT 1` and re-checks `self._closed`). `SimulationManager.wait_for()` offloads `_get_job_or_none` and `get_status` to `control_executor`.
- **`cancel_simulation` Deadlock Fix (`services.py:1771-1798`):** Pre-existing self-deadlock (calling `self.get_status(sim_id)` inside `with self._jobs_lock:` on evicted/SQLite-backed IDs) is removed; the lock is released cleanly before delegating to `self.get_status(sim_id)`.

### Tests & Evidence
- `tests/test_backend/test_task013_event_loop.py` (`5` tests covering all 13 offloaded `SimulationManager` route handlers across the 11 endpoints executing off the ASGI event loop thread, non-stalling `/api/health` under `_lock`/`_jobs_lock` contention, `wait_for` off-loop SQLite lookup, `BoundedSemaphore` compare admission + event loop responsiveness, and evicted/SQLite `/cancel` `200`/`404` non-deadlock within 3 s).

### Remaining Defects / Edge Cases (Severity: **Low**)
1. **Executor Shutdown Teardown (`core.py:927-939`):** `BackendRuntime.shutdown` waits up to `shutdown_grace_s` only on `running_futures` from `self.executor`, calling `shutdown(wait=False, cancel_futures=True)` on `telemetry_executor`, `control_executor`, and `data_executor` (acceptable bounded non-hanging behavior aligned with `R-12` / `L-1`, leaving any already-running SQLite/file worker to finish synchronously).
2. **`_jobs_lock` Scope on Submit/Transition:** SQLite `insert_job` (`services.py:730`) and `transition` (`services.py:789`) still execute under `self._jobs_lock`; because control handlers run on `control_executor`, the asyncio event loop stays responsive, though concurrent `_jobs_lock` writers queue behind each other (mitigated for `/health` via 10 ms lock acquisition timeout).

---

## Package D — Production Security & Operations (`P-OPS-01`, Commit `a85ab48`)

### Verified Behavior (Strictly Separating Enforced vs. Documented)
- **Actually Enforced Today (`app.py`, `core.py`, `store.py`):**
  - Loopback bind enforcement: `validate_bind_host` + `parse_allow_remote_env` (`THERMOSIM_ALLOW_REMOTE` accepts strictly `"0"`/`"1"`, checked across `bind_host`, `--host`, `THERMOSIM_HOST`, `UVICORN_HOST`, plus `_detect_uvicorn_server_config()` stack frame inspection in `app.py`).
  - Note confirmed directly in `core.py:128-134`: `THERMOSIM_ALLOW_REMOTE=1` **only disables non-loopback refusal**; it provides zero authentication, TLS, authorization, or rate limiting.
  - Browser CORS (`app.py:184-191`): restricted default origins (`localhost`/`127.0.0.1` ports `5173`/`3000`, override `THERMOSIM_CORS_ORIGINS`), `allow_credentials=False`, `allow_methods=["GET", "POST", "OPTIONS"]`, `expose_headers=["X-ThermoSim-Encoding"]`, **`allow_headers=["*"]`**.
  - Request/resource caps: Pydantic bounds + grid caps (`250,000` custom, `1,030,301` canonical 2D), RAM/VRAM admission checks, `max_queued_jobs = 16`, `max_concurrent_compares = 2`, `job_timeout_s = 120.0`, `max_result_cache_mb = 32.0`, `allow_pickle=False` + `.npz` SHA-256 verification (`409` tamper guard), structured error envelopes (`details=type(exc).__name__` on HTTP `500`), OS single-instance `backend.lock`, SQLite WAL mode.
  - Operational test: `tests/test_backend/test_task013_backup_restore.py` verifies live SQLite `sqlite3.Connection.backup()` alongside `.npz` copy during WAL traffic, clean restart restore with `200` status & identical `/results`, and `409` SHA-256 tamper rejection on corrupted `.npz`.
- **Documented Future Controls Only (`reports/TASK_013_PRODUCTION_SECURITY_DESIGN.md`):** OIDC/JWT AuthN, RBAC & `SCHEMA_VERSION = 2` `owner_sub` tenant isolation, TLS 1.3 reverse proxy termination, per-identity rate limiting, narrowed CORS headers, `/metrics` + OTel, Dockerfile/CI pipeline, clean `.venv` without `--system-site-packages` (`P-ENV-01`).

### Remaining Gaps & Risks
- **High (for any non-loopback or multi-user deployment):** Exposing this API beyond localhost remains **blocked** until mandatory security controls in Track B are implemented and tested.
- **Low (doc nit):** `TASK_013_PRODUCTION_OPERATIONS.md:59` says `app2` for the `409` tamper verification whereas `test_task013_backup_restore.py:138` creates a separate `app3`.

---

## Package E — Mobile UX & Synchronization (`F-UX-01`, Commits `f32fd62`, `9f9123b`)

### Verified Behavior
- **Mobile Nav Accessibility & Touch Targets (`Navbar.tsx`):** Wrapped `<nav>` in a relative container with mobile-only (`lg:hidden`) scroll buttons (`nav-scroll-left`, `nav-scroll-right`) sized `h-11 w-11` (`44×44px`), driven by `ResizeObserver` + `window.resize` + `onScroll` + `scrollTimerRef` cleanup (`updateScrollAffordance`). Mobile `theme-toggle-button` (`h-11 min-w-[44px]`) and backend status pill (`h-11`) meet 44 px tap target minimums below `sm:`. Roving keyboard handler supports `ArrowRight`, `ArrowLeft`, `Home`, `End`, skipping disabled buttons (`results` before a run exists) and centering focus via `scrollIntoView({ inline: "center" })`.
- **BenchmarkLab <-> App.tsx Sync (`BenchmarkLab.tsx`, `App.tsx`):** `BenchmarkLab` propagates lifecycle events (`onBenchmarkStart`, `onBenchmarkJobUpdate`, `onBenchmarkJobResult`, `onBenchmarkSuiteDone`) to `App.tsx`, sharing pure helpers `upsertRecentRunFromStatus` and `applyResultTimingsToRecentRuns` cleanly with Workspace submissions. Unmount cleanup (`BenchmarkLab.tsx:96-119`) bumps `genRef`, aborts `AbortController`, clears `activeSimRef`/`activeContextRef`, cancels active backend jobs, updates run state via `onJobUpdateRef`, and triggers `onSuiteDoneRef` in `.finally(...)`. `finally` in `runLiveSuite` guards state resets with `if (genRef.current === myGen)` (`BenchmarkLab.tsx:310-315`); `pollUntilComplete` sleep (`lines 176-190`) is `AbortSignal`-aware.

### Tests & Evidence
- `frontend/src/__tests__/mobileUxAndBenchmarkSync.test.tsx` (`4` tests covering scroll affordances, `ArrowRight`/`ArrowLeft`/`Home`/`End` skipping disabled tabs, `BenchmarkLab` -> `ContextStrip` / `recentRuns` sync, Stop -> rapid Re-run isolation, and unmount cancellation).
- `tests/test_task013_mobile_ux_e2e.py` (`1` Playwright test across `390×844`, `768×1024`, `1280×800` in Dark/Light themes -> `0` horizontal overflow, `0` axe-core violations, `pkg_e_browser_manifest.json` + 5 PNGs in `reports/task013_evidence/pkg_e_mobile/`).
- `tests/test_package4_frontend_qa.py` (`9f9123b` scoped parity table lookup to `has=columnheader("Speedup")`, verified passing inside full 235-test pytest).

### Remaining Defects / Edge Cases (Severity: **Low**)
1. **Stale Section Title (`BenchmarkLab.tsx:605-609`):** `sessionParallelRuns` (`recentRuns.filter(completed)`) now includes synced Benchmark Lab runs, so `BenchmarkLab` renders benchmark runs twice on the page — in `"Measured Execution & Parity Table"` and in `"Completed Workspace Runs Timing Log"`. This triggered the strict-mode failure in `test_package4_frontend_qa.py:220` fixed in `9f9123b`; the label `"Completed Workspace Runs Timing Log"` should be renamed (e.g., `"Completed Session Runs Timing Log"`) or filtered cleanly in a future polish pass.
2. **State Loss on Tab Switch:** Navigating away from `Benchmarks` unmounts `BenchmarkLab`, cancelling in-progress suites and clearing `benchRun` parity charts unless exported beforehand.

---

## Package F — `SimulationManager` Extraction (`A-M-MOD` Phase 1, Commit `2006f1d`)

### Verified Behavior
- Extracted `CanonicalCaseCatalog` + `@dataclass(frozen=True) class _InspectedCase` into `src/thermosim/backend/catalog.py` (`236` lines), migrating `list_cases`, `get_case`, `read_canonical_evidence`, `read_canonical_metrics`, `case_checkpoint_info`, and content-addressed `_canonical_metrics_cache` / `_evidence_lock` cleanly with zero circular imports.
- Preserved `SimulationManager` interface & internal helpers (`_read_canonical_evidence`, `_read_canonical_metrics`, `_case_checkpoint_info`, `list_cases`, `get_case`), shrinking `services.py` from `3,012` to `2,816` lines (`-196` net).

### Tests & Evidence
- `tests/test_backend/test_task013_catalog_refactor.py` (`2` tests verifying isolation, delegation, and `200`/`404` contracts), alongside full `26`-test route/remediation regression and full `235`-test release gate.

### Coupling Assessment & Remaining Debt (Severity: **Medium**)
- **Does Phase 1 genuinely reduce coupling or merely move code?** **It genuinely reduces coupling for canonical catalog inspection & evidence verification**, isolating `list_canonical_cases`, `hashlib`, `_evidence_lock`, and `_canonical_metrics_cache` behind `CanonicalCaseCatalog`. **However**, `_resolve_problem_and_validate` (`services.py:413-674`) still imports `get_canonical_case` directly, and `_execute_job` (`services.py:1034`) reaches through `self._read_canonical_evidence`. `SimulationManager` (`L270-2816`) remains a 2,547-line multi-responsibility orchestrator requiring Phases 2–5 (`TASK_014_SIMULATION_MANAGER_EXTRACTION_ROADMAP.md`).
