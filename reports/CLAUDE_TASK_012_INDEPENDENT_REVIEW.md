# TASK 012 — Independent Principal Architect Review (`Fresh-Context Challenge`)

**Reviewer:** Independent Principal Architect (Fresh Context, non-implementing role)  
**Target Baseline:** Branch `master` @ `f57faf2a0fc759a61f817c9d0eae782d56507735` (`f57faf2`, clean tracked tree; untracked `deliverables/`)  
**Hardware / Runtime Observed:** Windows 11, `.venv` Python 3.11.0 (`torch 2.14.0+cu130`, `numpy 2.4.6`, RTX 5070 Laptop GPU, TF32 disabled), Node `v22.18.0`, `npm 10.9.3`  
**Audit Scope:** Full 6-pillar review across Architecture, UI/UX (live screenshot & code audit), Frontend Engineering, Backend Engineering, Scientific Integrity, and Production Readiness. Zero existing files were modified during this review.

---

## Executive Summary & Overall Verdict

**Verdict: CONDITIONAL PASS — Strong Local Scientific Workbench; Not Yet Production-Ready for Multi-User / Remote Deployment**

THERMOSIM AI at `f57faf2` is a disciplined, scientifically honest 1D/2D transient heat-conduction workbench. Independent re-execution on `f57faf2` confirms all 5 trained canonical checkpoints (`Case-0`, `Case-1A`, `Case-1B`, `Case-2A`, `Case-2B`) match recorded SHA-256 hashes and pass every relative L2 and First-Law energy conservation gate (`rel L2` within `7.16e-9` of recorded `metrics.json`), `tsc --noEmit` exits cleanly, `53/53` Vitest tests pass, `63/63` targeted backend/store/security/transport/remediation tests pass, and `npm audit` reports `0 vulnerabilities`.

However, fresh-context challenge exposed **new unlogged defects and architectural gaps** alongside **8 carried technical-debt/process items** that prevent an unconditional pass:
1. **Unconditional UI/Chart Bug (`F-UI-01`, Medium):** All-Dirichlet runs (`Case-0`, `Case-2A`, custom all-Dirichlet) render a **blank** *"Boundary Flux Residual RMSE by Face"* chart (`x: -1..6`, `y: -1..4`) because Python returns `{}` (`dict`), which is truthy in JavaScript (`VisualisationSuite.tsx:632`), skipping the intended `ε_E(t)` fallback. Visually confirmed in `dark_results_charts_1440.png`.
2. **Async Event-Loop Blocking (`B-ARCH-01`, Medium):** Five endpoints (`health`, `run`, `status`, `cancel`, `metadata`) acquire `_jobs_lock` / `store._lock` and perform synchronous SQLite I/O directly on FastAPI's `asyncio` event loop, inconsistent with `list`, `results`, and `compare` (`asyncio.to_thread`).
3. **Unbounded Heap Cache Within `max_stored_jobs` (`B-MEM-01`, Medium):** Completed jobs retain full `float64` `T_field` arrays in `self._jobs` up to `64` jobs (~`527 MB` for 2D canonical grids, exceeding `max_estimated_ram_mb=512`), even after `.npz` is persisted and `fsync`ed to `JobStore`.
4. **TASK 011 Governance Gap Closed Here (`G-REV-01`):** `TASK_011_INDEPENDENT_REVIEW.md` stopped at Round 2 (`PASS WITH CONDITIONS`), after which 4 implementer edits were committed into `f57faf2` without Round-3 independent sign-off.
5. **Production Boundary:** Explicitly unsuitable as an internet/multi-tenant service without external reverse-proxy TLS + AuthN, containerization, operational telemetry (`/metrics`), and clean-machine lockfile verification.

### Pillar Scorecard (Observed Evidence Baseline `f57faf2`)

| Review Dimension | Assessment | Summary Rationale |
|---|---|---|
| **1. Architecture** | **Strong local / Monolithic** | Clean module boundaries (`0` import cycles reported), sound ADR-004/026 SQLite+`.npz` + TSIM v1 design; weighed down by `services.py` (`2,827` lines god module) and synchronous lock/DB calls on the event loop. |
| **2. UI / UX** | **Polished v2 / 1 Chart Bug** | High-contrast graphite/steel-blue Design System v2, crisp typography & Inferno thermal focus, `0` axe-core violations, `0` overflow; marred by blank all-Dirichlet flux bar chart (`F-UI-01`) and 390px clipped tab edge. |
| **3. Frontend Engineering** | **Sound / Well-Guarded** | `App.tsx` generation counters + `AbortController` prevent race bugs, Plotly is cleanly lazy-loaded (`1.47 MB` gzip), `PanelErrorBoundary` isolates charts; weak point is 998-line `App.tsx` orchestration & `BenchmarkLab` bypassing session strip. |
| **4. Backend Engineering** | **Reliable / Single-Process** | Solid atomic commit order (`.npz` fsync -> `os.replace` -> SQLite commit -> post-commit best-effort unlink), `BoundedSemaphore(2)` compare caps, cooperative abort, loopback guard; marred by event-loop sync SQLite & 527 MB `T_field` RAM retention. |
| **5. Scientific Integrity** | **Exemplary & Honest** | Re-verified 5/5 canonical cases pass (`rel L2 <= 0.3052%`), `Case-1C` strictly Reference-Only, step-discontinuous windowing disclosed, `Case-2A`/`1C` exact math, historical vs fresh benchmarks clearly separated. |
| **6. Production Readiness** | **Workstation-Only (Blocked for Remote)** | `0` npm vulns, `pip check` clean, strict `bind_host` loopback guard; lacks auth/TLS, `/metrics` + OTel, CI workflows, Docker/IaC, backup/restore drills, `pip-audit`, and `--system-site-packages` isolation (`355` visible packages). |

---

## Independent Fresh Verification Results (`f57faf2`)

All checks below were executed directly on `master @ f57faf2` without modifying any tracked repository file:

| Check | Exact Command / Method | Result Observed |
|---|---|---|
| **Canonical Scientific Re-verification** | `.venv\Scripts\python.exe reports\task011_evidence\scientific_and_performance\reverify.py ...\scratch\reverify_check.json` | **ALL PASS** (`5/5` SHA-256 match; `Case-0` `1.15s`, `Case-1A` `0.49s`, `Case-1B` `0.13s`, `Case-2A` `4.17s`, `Case-2B` `5.77s`; `rel L2` within `7.16e-9` of recorded). |
| **TypeScript Typecheck** | `cd frontend && npx tsc --noEmit` | **Exit 0** (`0` type errors). |
| **Frontend Unit Tests** | `cd frontend && npx vitest run` | **9 test files, 53 tests passed** in `11.87s` (`contextStrip`, `plotlyTitles`, `formatting`, `binaryTransport`, `historyHydration`, `components`, `csvExport`, `simulationRequest`, `fieldAnalytics`). |
| **Targeted Backend Regression Suite** | `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_backend/test_task011_store_lifecycle.py tests/test_backend/test_bind_security.py tests/test_dependencies_lock.py tests/test_backend/test_binary_transport.py tests/test_backend/test_store.py tests/test_package8_api_cleanups.py tests/test_package2t_remediation.py` | **63 passed in 44.52s** (`0` failed, `0` skipped). |
| **Frontend Dependency Security** | `npm --prefix frontend audit` (dev + prod) | **0 vulnerabilities found**. |
| **Python Dependency Consistency** | `.venv\Scripts\python.exe -m pip check` | **No broken requirements found** (`pip_audit` package not installed offline). |
| **Python Boundary Flux Probe (`Case-2A`)** | `compute_boundary_flux_mismatch(get_canonical_case('Case-2A'), ...)` | Confirmed returns `{}` (empty `dict`, not `None`). |
| **Carried Baseline Full-Suite Note** | Recorded in `reports/TASK_011_FINAL_ACCEPTANCE_REPORT.md` on `f57faf2`/pre-docs tree | `219 passed in 503.80s` (incl. 7 Playwright E2E suites) — *not* re-run end-to-end in TASK 012 beyond the 63+53 targeted tests + `reverify.py` above. |

---

## Consolidated Findings Ledger (Critical / High / Medium / Low)

*(Severity definitions: **Critical** = security breach, silent data/science corruption, or crash; **High** = major functional failure or architectural/operational blocker; **Medium** = degraded reliability, UI/chart defect, or significant maintainability/resource flaw; **Low** = polish, ergonomics, or deferred boundary item.)*

### High Findings (Architectural / Operational Blockers for Production)

#### `[P-OPS-01]` High (Production Readiness) — Unauthenticated Compute API With No TLS, Rate Limiting, Operational Telemetry, or Container/CI Envelope
- **Locations:** `src/thermosim/backend/app.py:99-104`, `app.py:184-191`, `app.py:249-254`; repository root (`Dockerfile`, `.github/`, `/metrics` absent).
- **Evidence:** When `THERMOSIM_ALLOW_REMOTE=1` is enabled, `app.py:100-104` logs a warning admitting `"THERMOSIM AI exposes an unauthenticated compute API"`, binds raw HTTP (`uvicorn.run` without SSL args), sets `allow_headers=["*"]` in `CORSMiddleware` (`app.py:189`), exposes only `/api/health` (no Prometheus `/metrics` or OpenTelemetry spans), and lacks automated backup/restore tests for `runs/backend/index.db` + `results/*.npz`.
- **User Impact:** Safe on loopback (`127.0.0.1`), where `validate_bind_host` blocks remote interfaces cleanly; however, any user or script setting `THERMOSIM_ALLOW_REMOTE=1` without an external authenticating TLS reverse proxy exposes unauthenticated GPU/CPU job execution and filesystem eviction.
- **Recommended Fix:** Keep loopback-only default for workstation use; for any shared deployment, require a reverse proxy (Caddy/Nginx/OIDC) terminating TLS + auth, restrict `CORSMiddleware` `allow_headers` explicitly, add `/metrics` + SQLite `.backup` verification script, and add a multi-stage `Dockerfile` + GitHub Actions CI workflow.
- **Required Regression Test:** Deployment smoke test verifying TLS + `401/403` unauthenticated rejection at the proxy boundary and SQLite `.backup` + `.npz` restore + SHA-256 verification roundtrip.

---

### Medium Findings

#### `[F-UI-01]` Medium (UI/UX & Frontend) — Blank `"Boundary Flux Residual RMSE by Face"` Chart on All-Dirichlet Runs (`Case-0`, `Case-2A`)
- **Locations:** `frontend/src/components/VisualisationSuite.tsx:632-650`; `src/thermosim/physics/energy.py` (`compute_boundary_flux_mismatch`); `src/thermosim/backend/services.py:1151-1155`.
- **Evidence:**
  1. Direct execution of `compute_boundary_flux_mismatch(get_canonical_case('Case-2A'), ...)` returns `{}` (empty Python `dict`), because all four boundaries are `"dirichlet"` (`if bc.kind == "dirichlet": continue`).
  2. `VisualisationSuite.tsx:632` checks `energy_metrics.boundary_flux_mismatch ? (...) : (...)`. In JavaScript, `{}` is truthy (`Boolean({}) === true`).
  3. Consequently, `reports/task011_evidence/ui_screenshots/20261216_after_final/dark_results_charts_1440.png` (bottom-right card) visibly renders an empty Plotly axes box (`x: -1..6`, `y: -1..4`, zero bars) titled `"Boundary Flux Residual RMSE by Face"`, hiding the fallback `energy-imbalance-chart` (`Imbalance Ratio ε_E(t) [%]`).
- **Reproduction Steps:** Run `Case-0` or `Case-2A` in `Pretrained PINN` mode -> open `Results & Visualisation` -> click `Scientific Charts` -> inspect bottom-right chart.
- **User Impact:** Scientific reviewers see an apparently broken empty chart box on canonical benchmark `Case-0` and `Case-2A` and miss the time-resolved energy imbalance curve `ε_E(t)`.
- **Recommended Fix:** Guard with `energy_metrics.boundary_flux_mismatch && Object.keys(energy_metrics.boundary_flux_mismatch).length > 0` at `VisualisationSuite.tsx:632` (and/or return `None` in `services.py:1151` when `flux_mismatch` dict is empty).
- **Required Regression Test:** Add a Vitest test in `frontend/src/__tests__/components.test.tsx` rendering `VisualisationSuite` with `boundary_flux_mismatch: {}` on `Scientific Charts` and asserting `energy-imbalance-chart` renders while `boundary-flux-chart` is omitted.

#### `[B-ARCH-01]` Medium (Architecture & Backend) — Event-Loop Blocking on Synchronous `_jobs_lock` and SQLite `JobStore` Operations
- **Locations:** `src/thermosim/backend/api.py:36-47, 65-99`; `src/thermosim/backend/services.py:432-453, 862-928, 1680-1716, 1923-1953, 1955-1976`; `src/thermosim/backend/store.py:174-232, 338-350, 447-503`.
- **Evidence:** `list_simulations` (`api.py:56`), `get_simulation_results` (`api.py:113`), and `compare_simulation` (`api.py:157`) properly dispatch blocking SQLite/file work via `await asyncio.to_thread(...)`. By contrast, `get_health` (`L37`), `start_simulation` -> `submit_simulation` (`L72`), `get_simulation_status` (`L83`), `cancel_simulation` (`L91`), and `get_simulation_metadata` (`L99`) are `async def` handlers that invoke synchronous `SimulationManager` methods directly on the Uvicorn event-loop thread, acquiring `self._jobs_lock` and `store._lock` for SQLite `INSERT`/`SELECT`/`UPDATE`/`evict` + filesystem `.unlink()` calls.
- **Reproduction Steps:** Trigger `JobStore.evict()` or `list_summaries()` (`stat()` over up to 100 `.npz` files under slow disk/AV scan) while polling `/api/simulations/{id}/status` or `/api/health`.
- **User Impact:** Under slow Windows disk I/O or concurrent background store eviction, polling/health/cancel requests stall the entire event loop, causing frontend polling backoff warnings (`reconnecting`).
- **Recommended Fix:** Convert non-awaiting `api.py` handlers (`health`, `system_info`, `cases`, `submit_simulation` portion before `wait_for`, `get_status`, `cancel`, `metadata`) to synchronous `def` routes (so FastAPI executes them in AnyIO's worker threadpool) or use `await asyncio.to_thread(...)` uniformly.
- **Required Regression Test:** Concurrency test holding `store._lock` briefly in a test hook while verifying `/api/health` on the event loop does not starve unrelated async responses once offloaded.

#### `[B-MEM-01]` Medium (Architecture & Backend) — Full `float64` `T_field` Arrays Retained in `self._jobs` RAM Up to `64` Jobs Despite Durable `.npz` Persistence
- **Locations:** `src/thermosim/backend/services.py:851-860` (`_evict_finished_if_needed_locked`), `services.py:1325-1361` (`_transition_locked`), `services.py:1978-2092` (`_load_completed_snapshot`).
- **Evidence:** On completion, `_execute_job` writes and `fsync`s `x, y, t, T_field` to `runs/backend/results/<id>.npz` (`L1308`), yet immediately stores strong references to `x, y, t, T_field` inside `self._jobs[sim_id]` (`L1336-1339`). `_evict_finished_if_needed_locked` (`L851-860`) only evicts entries from `self._jobs` once `len(self._jobs) >= max_stored_jobs` (`64`).
- **Impact:** At canonical 2D resolution (`101×101×101 = 1,030,301` float64 scalars ≈ `8.24 MB` per `T_field`), 64 cached jobs retain `~527 MB` of dense array heap RAM above `max_estimated_ram_mb=512.0` (`core.py:272`), duplicating `.npz` files that `_load_completed_snapshot` already lazy-loads cleanly with SHA-256 verification.
- **Recommended Fix:** When `self.store is not None` and `put_result` succeeds, release `job.T_field`/`x`/`y`/`t` (or bound in-memory hot array cache to e.g. `4–8` entries LRU) while preserving lightweight status/metadata in memory.
- **Required Regression Test:** Submit `10` sequential jobs with `runs_dir` enabled and assert at most the configured hot-cache bound retains non-`None` `T_field` in `manager._jobs`, while `GET /results` still lazy-loads with SHA-256 check.

#### `[A-M-MOD]` Medium (Architecture Maintainability) — `services.py` God Module (`2,827` Lines)
- **Location:** `src/thermosim/backend/services.py` (`2,827` lines; `SimulationManager` span `L254-2827`).
- **Evidence:** Symbol scan shows `SimulationManager` alone mixes problem resolution, IC/BC parsing, PyTorch inference/training lifecycle, energy audit orchestration, SQLite+in-memory dual-write transitions, pagination/history mapping, snapshot loading, result downsampling/binary encoding, and reference comparison monotonic write-back in one class.
- **Impact:** High cognitive load and elevated regression risk on changes (compare `P3-L-2` and `B-MEM-01` coupling). Not an immediate functional blocker, so refactoring should wait for a post-hackathon cleanup milestone with full regression gates.
- **Recommended Fix:** Split cleanly into cohesive collaborators: `JobExecutor`, `ProblemResolver`, `ResultsPresenter`, and `ReferenceComparator`, retaining `SimulationManager` as a thin facade.

---

### Low Findings (UX Polish, Dependency Hygiene, & Registered Deferred Items)

#### `[F-UX-01]` Low (UI/UX) — Mobile Header Clips Tab Label Without Scroll Affordance (`390px`), and `BenchmarkLab` Bypasses `ContextStrip`
- **Locations:** `frontend/src/components/Navbar.tsx:69-93` (`scrollbar-none ... overflow-x-auto`); `frontend/src/components/BenchmarkLab.tsx:161-218`.
- **Evidence:** Visual inspection of `reports/task011_evidence/ui_screenshots/20261216_after_final/dark_overview_390x844.png` shows `"Results & V..."` clipped abruptly at the right viewport edge with hidden scrollbar (`scrollbar-none`) and no right-edge fade or chevron indicating `"Benchmarks"` exists off-screen. Separately, running `BenchmarkLab` calls `apiClient.runSimulation` locally without propagating `activeJob` / refreshing `recentRuns` in `App.tsx`, so `ContextStrip` shows `"No active run"` or an older job during live benchmarks.
- **Recommended Fix:** Add a subtle CSS right-edge fade mask on `.scrollbar-none` overflow containers under `< lg`, and pass an `onBenchmarkComplete` / `onBenchmarkJobChange` callback from `App.tsx` to `BenchmarkLab`.

#### `[P-ENV-01]` Low (Production / Dependency Hygiene) — `.venv` Inherits Global Site Packages (`--system-site-packages`, `355` Packages) & Clean-Machine Lockfile Install Unverified
- **Locations:** `.venv/pyvenv.cfg:1-5`, `requirements.lock.txt:1-89`.
- **Evidence:** `.venv/pyvenv.cfg:2` sets `include-system-site-packages = true`, causing `pip list` inside `.venv` to expose `355` packages (vs ~`80` pinned entries in `requirements.lock.txt`), and `pip-audit` is not installed offline. `requirements.lock.txt` is dry-run verified (`tests/test_dependencies_lock.py`), not cold-installed on a clean VM/container. Also note historical docs prior to TASK 011 stated Node `24.14.0`, whereas the actual machine runs `Node v22.18.0` / `npm 10.9.3` (accurately corrected in `TASK_011_FINAL_ACCEPTANCE_REPORT.md`).
- **Recommended Fix:** Recreate deployment `.venv` cleanly without `--system-site-packages` from `requirements.lock.txt`, add `pip-audit` in CI, and test a clean-host bootstrap before external demo/handoff.

#### `[G-REV-01]` Low (Process Governance) — TASK 011 Lacked Round-3 Independent Review After R2 Fixes
- **Location:** `reports/TASK_011_INDEPENDENT_REVIEW.md:44` vs commits `2f3159a`, `38f3345`, `f57faf2`.
- **Evidence:** Round 2 returned `PASS WITH CONDITIONS`, followed by 4 implementer edits (store `L-4`/`L-5` hardening, `ContextStrip` `"status unavailable"` text, TF32 tooltip) committed straight to `f57faf2` without Round-3 reviewer verification. Resolved by this TASK 012 independent review.

#### Carried Registered Low / Accepted Items (Verified Still Open at `f57faf2`)
*(All accurately tracked in `reports/TASK_006_PACKAGE_3_RISK_REGISTER.md` and `reports/TASK_011_BACKEND_QUALITY_REPORT.md` — verified still present in `f57faf2` source):*
1. **`P3-L-2` (`services.py:2054-2056`):** Reloading a persisted job for `compare` with `need_problem=True` re-runs `_resolve_problem_and_validate(req_orig)` instead of reconstructing `ProblemSpec` directly — can fail `422` if checkpoints/hardware caps changed post-run.
2. **`P3-L-3` (`__init__.py:3` / `app.py` module-level `app`):** `import thermosim.backend` triggers `create_app(BackendSettings.from_env())` at import time (`L76`/`from_env`), coupling utility imports to environment variable validation.
3. **`L-4` Part (2) (`app.py:106-107`):** `torch.set_num_threads(cfg.torch_threads)` mutates process-global PyTorch thread settings and does not restore the prior value on lifespan shutdown.
4. **`R-12` / `L-1` (`core.py:647-656` / `services.py:396-430`):** Shutdown bounds lifespan wait to `shutdown_grace_s=10.0s`, but a thread stuck in native C/CUDA code keeps Python process exit blocked until hard kill (requires process isolation to fix cleanly).
5. **`D-10` (`api.py:64`):** No `Idempotency-Key` support on `POST /api/simulations/run` (bounded by `max_queued_jobs=16`).
6. **`G-23` / `L-1` (Scientific Provenance):** Legacy `Case-0`, `Case-1B`, `Case-2A` manifests predate `init_weights_sha256`; `metrics.json` lacks independent SHA sealing.
7. **`PS3-3.3-GH-01` (Organizer Good-to-Have):** Domain-decomposition Distributed PINN (XPINN/cPINN) is unimplemented per ADR-007 (project uses data-parallel DDP; honestly disclosed).

---

## Detailed Review Across All 6 Dimensions

### Review 1 — System Architecture
- **Strengths:** Strict layered package separation (`physics`, `solvers`, `pinn`, `parallel`, `validation`, `backend`), `0` circular imports, deterministic ADR-004 persistence without heavyweight external brokers (Redis/Celery/Postgres), and clean `TSIM v1` little-endian aligned binary wire protocol reducing Case-2A payload by `77.8%` (`2.46 MB` JSON -> `544 kB` binary `float32`).
- **Weaknesses:** Beyond `services.py` (`2,827` lines) and `App.tsx` (`998` lines) centralization, `[B-ARCH-01]` mixes async event-loop handlers and blocking SQLite lock calls, `[B-MEM-01]` wastes up to `~527 MB` keeping persisted numpy tensors alive in `self._jobs`, and `_detect_uvicorn_server_config()` (`app.py:37-58`) inspects Python call stack frames up 32 levels — clever as a local safeguard against `uvicorn --host 0.0.0.0`, though fragile across ASGI server implementations and irrelevant behind a reverse proxy.

### Review 2 — UI / UX (Verified via Actual PNG Screenshot Audit)
*Inspected PNGs in `reports/task011_evidence/ui_screenshots/20261216_after_final/`: `dark_overview_1440.png`, `light_overview_1440.png`, `dark_workspace_case2a_1440.png`, `dark_results_1440.png`, `dark_results_charts_1440.png`, `light_results_compare_1440.png`, `dark_benchmarks_1440.png`, `dark_overview_390x844.png`, `light_overview_768x1024.png`.*
- **What Works Exceptionally Well:**
  - **Restraint & Domain Authenticity:** Graphite/steel-blue Design System v2 (`tokens.css`) successfully reserves saturated thermal colors (`Inferno` / `Viridis`) strictly for temperature/error fields (`dark_results_1440.png`, `light_results_compare_1440.png`). Dual Dark/Light themes maintain readable contrast without neon bloom.
  - **Scientific Information Hierarchy:** Overview hero -> 4 live hardware/guardrail cards -> 6 canonical benchmark cards (`HeatPINN`, `HeatPINN (Caveats)`, `Reference Only`, `StepLiftedHeatPINN (Caveats)`) -> persistent history table is logical and scannable.
  - **8-Axis Validation Transparency:** Separating historical canonical record (`Canonical record`) from current-run evidence (`This run` / `Run + record`) and showing caveats inline in amber (`Canonical Gates Passed (Caveats)`) prevents overclaiming (`dark_results_1440.png`, `light_results_compare_1440.png`).
  - **Locked Inputs & Plot Units:** Dashed disabled fields clearly indicate canonical read-only parameters (`dark_workspace_case2a_1440.png`); Plotly `{ text }` axis/colorbar titles cleanly render units (`x [m]`, `y [m]`, `T [K]`, `|ΔT| [K]`).
- **UI/UX Defects & Polish Opportunities:**
  1. **Fix `[F-UI-01]` immediately:** In `dark_results_charts_1440.png`, bottom-right `"Boundary Flux Residual RMSE by Face"` displays a completely blank box (`-1..6` x `-1..4`) for `Case-2A`.
  2. **Mobile Navigation Affordance (`[F-UX-01]`):** At `390x844` (`dark_overview_390x844.png`), `"Results & V..."` is sliced off cleanly at the right boundary with no horizontal scroll gradient/arrow clue showing `"Benchmarks"` is reachable.
  3. **Overview History Table Mobile Discoverability:** At `390px` (`dark_overview_390x844.png`), only `ID`, `CASE`, `MODE`, `ARCHITEC...` fit in the viewport while `Inspect` button sits far to the right inside the horizontal scroll region — consider pinning or compacting `CASE + STATUS + Inspect` on narrow viewports so mobile users don't have to scroll sideways on every row just to open a run.
  4. **Timeline Sync Across Subtabs:** Notice in `light_results_compare_1440.png` the timeline slider sits at `t = 0.00 / 1000 s` while showing `|ΔT|` error up to `~0.18 K` on `Case-2A` — keeping the shared `SimulationTimelineBar` above `Heatmap & Animation`, `Scientific Charts`, and `PINN vs Reference` is great, though defaulting `PINN vs Reference` to the frame of peak error or surfacing a `"Jump to max error frame"` button would boost diagnostic workflow speed.

### Review 3 — Frontend Engineering
- **TypeScript & Async Correctness:** Strong generation counters (`bootstrapGenRef`, `pollGenRef`, `historyGenRef`, `loadGenRef`, `compareGenRef`), explicit `AbortController` teardown on unmount (`App.tsx:423-428`), strict `TSIM` binary validation matching backend endianness/alignment/shape checks (`binaryTransport.ts:34-200`), and resilient `reconnecting` / `unavailable` polling state machine (`App.tsx:463-617`).
- **Performance & Bundle:** `tsc --noEmit` passes (`0` errors). Production Vite code-splitting (`React.lazy` on `VisualisationSuite` and `BenchmarkLab`) keeps initial JS at `334.64 kB` (`97.71 kB` gzip) per `TASK_011_FRONTEND_QUALITY_REPORT.md` while deferring `plotly.js-dist-min` (`1.47 MB` gzip). In `ComparisonPanel.tsx:58-66`, union colorbar min/max is memoized per result/comparison rather than recomputed per animation frame.
- **Defects / Debt:** `[F-UI-01]` truthiness bug (`VisualisationSuite.tsx:632`), `BenchmarkLab` unmounted/decoupled from `ContextStrip` & `recentRuns` (`[F-UX-01]`), and `App.tsx` at `998` lines holding 25+ state/ref hooks cleanly candidate for custom hooks (`useSimulationPolling`, `useSimulationHistory`). Also note `historyHydration.test.tsx` logs harmless `jsdom` `HTMLCanvasElement.getContext()` warnings during test execution (`vitest` `53/53` still passes).

### Review 4 — Backend Engineering
- **Concurrency, Persistence, & Lifecycle:**
  - `2f3159a` cleanly closed `P3-L-4` (`JobStore.close()` on any `BaseException` during post-open startup in `app.py:112-133`) and `P3-L-5` (`evict()` collects `doomed` `.npz` paths in SQLite tx and unlinks best-effort post-COMMIT under `store._lock` at `store.py:452-502`).
  - `JobStore` (`store.py`) correctly uses OS single-instance lock (`msvcrt.locking` / `fcntl.flock`), SQLite WAL mode, `busy_timeout = 10000`, `PRAGMA user_version = 1`, `allow_pickle=False`, SHA-256 verification on every `.npz` load (`ResultCorruptError` -> `409`), `410` on evicted results, and startup `recover()` marking stale `queued`/`running` rows as `job_interrupted` while sweeping orphaned `.npz`/`.tmp` files.
  - Admission control enforces grid caps (`250,000` custom / `1,030,301` canonical 2D), RAM/VRAM budgets, `max_queued_jobs = 16` (`429`), `max_concurrent_compares = 2` (`BoundedSemaphore` -> `429`), and cooperative cancel/deadline checks inside PINN training (`_abort_requested`).
- **Remaining Flaws:** `[B-ARCH-01]` (synchronous lock/SQLite ops inside `async def` FastAPI routes), `[B-MEM-01]` (holding 64 × `8.24 MB` `T_field` arrays in RAM alongside disk `.npz`), and registered Lows `P3-L-2`, `P3-L-3`, `L-4(2)`, `R-12`, `D-10`.

### Review 5 — Scientific Integrity
- **Strengths:**
  - Governing non-dimensional PDE residual ($\theta_t - \text{Fo}_{\max}\nabla^2\theta - \tilde{q}'''$), composite Simpson First-Law energy balance, and `enable_tf32=False` (`allow_tf32=False` verified in `reverify.py`) hold strictly.
  - Fresh execution of `reverify.py` on `f57faf2` re-confirmed all 5 checkpoints match SHA-256 and pass every threshold (`Case-0` `0.0468%`, `Case-1A` `0.1998%`, `Case-1B` `0.0294%`, `Case-2A` `0.0852%`, `Case-2B` `0.3052%`; `heldout_pde <= 2.29e-4`; gated `ε_E <= 0.419%`).
  - `Case-1C` (`make_case_1c`, `L = 0.5m` Copper rod, `T_L=400 K, T_R=300 K, T_0=300 K`) is strictly `Reference Only` without a PINN checkpoint; `Case-2B` discloses its `t -> 0` post-step window (`t >= 20s` gated `0.419%` vs full-interval `44.82%` near `ΔU -> 0` per ADR-020).
  - Provenance separation in `deliverables/THERMOSIM_AI_PPT_PREPARATION_KIT/RESULTS_AND_BENCHMARKS.md` accurately splits fresh `2026-12-16` checks (`api_latency_and_payload_probe`: `0.822s` CPU / `0.487s` CUDA on Case-2A; `-77.8%` binary payload) from historical `2026-12-15` (`a181693`) multi-round parallel scaling (`84.06x` prediction / `19.61x` training) and explicitly refuses to misrepresent DDP as domain decomposition (`PS3-3.3-GH-01`).
- **Caveats:** One UI display bug (`[F-UI-01]`) renders an empty Flux RMSE plot on `Case-0`/`Case-2A` scientific charts tab; legacy manifests (`Case-0`, `1B`, `2A`) still omit `init_weights_sha256` (`G-23/L-1`).

### Review 6 — Production Readiness
- **Verdict:** **Ready for Local Workstation Demo / Hackathon Judging; Blocked for Unattended or Shared Network Production.**
- **Verified Positives:** `npm audit` = `0 vulnerabilities`; `pip check` = clean; loopback binding enforced by `validate_bind_host` unless `THERMOSIM_ALLOW_REMOTE=1`; structured JSON error envelopes leak zero Python stack traces (`details=type(exc).__name__` on HTTP `500`); key=value lifecycle logging active.
- **Verified Gaps:** No authentication/RBAC, no TLS termination, `allow_headers=["*"]`, no `/metrics` or OpenTelemetry, no automated `index.db` + `results/` backup/restore verification, no Dockerfile or CI/CD pipeline, `.venv` uses `--system-site-packages` (`355` packages visible, offline without `pip-audit`), single-process Uvicorn only (ADR-026), and no clean-machine installation proof beyond `uv pip install --dry-run`.

---

## Prioritized Remediation Roadmap

1. **Immediate (Quick Wins — Recommended Before Live Demo):**
   - Fix `[F-UI-01]` (`VisualisationSuite.tsx:632`): check `Object.keys(energy_metrics.boundary_flux_mismatch).length > 0` + Vitest regression so `Case-0` & `Case-2A` stop showing a blank box in `Scientific Charts`.
   - Fix `[B-ARCH-01]` (`api.py`): convert blocking SQLite/lock routes (`health`, `submit`, `status`, `cancel`, `metadata`) to sync `def` or `await asyncio.to_thread(...)`.
   - Fix `[B-MEM-01]` (`services.py`): release/LRU-bound in-memory `T_field` arrays when persisted cleanly to `JobStore`.
2. **Short-Term (Polish):**
   - `[F-UX-01]`: add horizontal overflow scroll indicator on mobile nav `< lg` and sync `BenchmarkLab` completions with `App.tsx` history/`ContextStrip`.
   - Close `P3-L-2` (rebuild `ProblemSpec` for reloaded compare without re-running hardware/checkpoint admission) and `P3-L-3` (lazy/factory uvicorn entry).
3. **Production Hardening (Required Only for Remote/Multi-User Hosting):**
   - Reverse proxy with TLS + OIDC/AuthN (`[P-OPS-01]`), clean container image without `--system-site-packages` (`[P-ENV-01]`), `pip-audit` in CI, Prometheus `/metrics`, and SQLite WAL `.backup` + `.npz` restore verification test.
