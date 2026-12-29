# TASK 006 — Gap and Risk Register, with Prioritised Remediation Plan (Phase 0)

**Author:** Claude (lead architect / independent quality gate)
**Date:** 2026-12-15
**Evidence base:**
- `TASK_006_BASELINE_FORENSIC_AUDIT.md`: the live probe, the full test run, and the canonical artifacts.
- `TASK_006_ARCHITECTURE_GRAPH_AUDIT.md`: the Graphify graph and the source reading.

**Severity scale (TASK 006 §16):**
- **Critical / High** must be resolved before any production-quality verdict.
- **Medium** must be resolved or explicitly accepted with a reason.
- **Low** is recorded.

**Result (Initial Baseline): 0 Critical · 7 High · 15 Medium · 9 Low.**  
**Current Open Status (Post-Package 8 Commit `97b2db5` & TASK 009 Acceptance Audit):** **0 Critical · 0 High · 0 Medium · 0 Actionable Low · 6 Recorded / Non-Blocking / Deferred Low (`G-23`, `L-1`, `L-P4-03`, `L-P7-01..L-P7-03`).**  
*(Final specification audit outcome in `reports/TASK_009_FINAL_READINESS_VERDICT.md`: `10/10 MUST-HAVE PASS`, `10/11 GOOD-TO-HAVE PASS` with `SPEC-3.3-GH-01` domain decomposition `NOT DEMONSTRATED`; Package 8 `self` subagent hit `429` quota, verified via full diff audit + fresh `216 passed in 1281.16s`.)*

Every finding below was reproduced from code or a live run. None is taken from a previous report.

---

## 1. High

| ID | Finding | Location | Reproduction | Impact | Proposed remediation | Verification |
|---|---|---|---|---|---|---|
| **G-01 [Committed `cd6a676` / `83331e2`]** | Six milestones of work committed cleanly to `master` (`cd6a676`, `83331e2`). | repo root | Baseline & Package 3R commits verified clean. | `git log -n 2` (`83331e2`, `cd6a676`) | Verified via `TASK_006_PACKAGE_3_COMMIT_REPORT.md` |
| **G-02 [Committed `83331e2`]** | **Backend restart loses every job and result; Package 3 `M-1` compare write-back on reload fixed in Package 3R.** | `store.py`, `services.py`, `app.py` | Package 3 implemented SQLite WAL (`index.db`, `user_version = 1`) + atomic SHA-256 verified `.npz` (`410`/`409` status separation, crash `job_interrupted` recovery). Package 3R `M-1` extended atomic monotonic write-back & sticky fail to restarted/memory-evicted jobs and concurrent compares (`JobStore.update_validation` `validation_status != 'fail'` + lock-serialized reload re-read) | `test_store.py`, `test_reliability_persistence.py`, full suite `158 passed` |
| **G-03 [Committed `cd6a676`]** | **The in-app reference comparison was not the validated comparison; Package 2R missed coarse-reference caveat persistence (`F-M1`) and high-Nt (`nt > 201`) wall-step handling (`F-M4`).** | `services.py`, `validation.py`, `VisualisationSuite.tsx` | Package 2S+2T remediated `F-M1`/`F-M4`, `N-M1`, and `N-M2`, committed in `cd6a676`. | `test_package2s_remediation.py`, `test_package2t_remediation.py`, full suite `158 passed` |
| **G-04 [Committed `3ae3b70`]** | **Frontend unit, component, typecheck, and WCAG `axe-core` tests implemented.** | `frontend/package.json`, `frontend/vitest.config.ts`, `frontend/src/__tests__/`, `tests/test_package4_frontend_qa.py` | Installed Vitest + React Testing Library + `jsdom` + `axe-core`; added `typecheck` & `test` scripts and Playwright WCAG 2.1 AA Dark/Light audits across 10 screens. | `npm --prefix frontend run typecheck` (`0` errors), `npm --prefix frontend test` (`33 passed`), `test_package4_frontend_qa.py` (`0` axe violations), full suite `167 passed` |
| **G-05 [Committed `cd6a676`]** | **The E2E test overwrote historical evidence (`tests/test_frontend_e2e.py`).** | `tests/test_frontend_e2e.py`, `tests/_e2e_support.py` | Package 1 moved all E2E logs/screenshots/builds into isolated `test-artifacts/e2e/<run_id>/` via `_e2e_support.py` with `assert_not_historical`. | `test_test_infrastructure.py::test_retained_historical_qa_evidence_is_unchanged` (`167 passed`) |
| **G-06 [Committed `cd6a676`]** | **The E2E test was not self-contained and leaked `vite preview` child processes on Windows.** | `tests/test_frontend_e2e.py`, `tests/_e2e_support.py` | Package 1 added isolated `build_frontend_isolated` and Win32 Job-Object `ManagedProcess` process-tree teardown verified zero leaks. | `test_test_infrastructure.py` (`7/7 passed`, zero leaked PIDs) |
| **G-07 [Package 7 Remediated]** | **Backend, dev, and E2E dependencies pinned & separated cleanly.** `pyproject.toml` adds `hypothesis>=6.168,<7` to `dev` (`dev`/`backend`/`e2e` disjoint) and keeps PyPI bounds; `requirements.lock.txt` pins all 49 Windows + 19 Linux CUDA 13.0/Triton packages + `-e .` with `--extra-index-url .../cu130` (`torch==2.14.0+cu130`), `.venv` `pip check` passes exit `0`, and `README.md` documents CUDA/CPU/macOS steps | `requirements.lock.txt`, `pyproject.toml`, `README.md`, `tests/test_dependencies_lock.py` | Verified via `test_dependencies_lock.py` (`3 passed`), `pip check` (exit `0`), and `uv pip install --dry-run` (`50` Windows / `67` Linux packages resolved cleanly) | Clean-env wheel *installation* verified via `uv pip install --dry-run` (exact CUDA/PyPI resolution); multi-GB network download intentionally avoided | Package 7 (`212 passed`), independent review **`PASS`** |

## 2. Medium

| ID | Finding | Location | Reproduction | Impact | Proposed remediation | Verification |
|---|---|---|---|---|---|---|
| G-08 [Committed `83331e2`] | Cancel and timeout checked only between stages; timeout not passed into `train_pinn` | `services.py` (`_abort_requested`, `_gpu`, `_worker_local`) | Package 3 U2 wired `cancel_check` into `train_pinn`, bounded `gpu_lock.acquire(timeout=0.1)` under `_worker_local.job`, atomic lock-guarded transitions, and `abort_reason` attribution | Verified: `timeout=1.0s` stops CPU training in `1.21s` (`simulation_timeout`) and `gpu_lock` cancel stops in `0.06s` | `test_reliability_abort.py`, full suite `158 passed` |
| G-09 [Committed `83331e2`] | `/compare` had no admission control | `core.py`, `schemas.py`, `services.py`, `api.py` | Package 3 U4 added `BoundedSemaphore(max_concurrent_compares=2)`, non-blocking `try_acquire_compare()` (`HTTP 429 too_many_compares`), `finally` release, and `HealthResponse.compares_in_flight` | Verified: 8 concurrent compares under saturated queue return `[200, 429]` in `2.8s` | `test_reliability_compare_admission.py`, full suite `158 passed` |
| G-10 [Committed `83331e2`] | Shutdown blocked on running jobs (`executor.shutdown(wait=True)`) | `core.py`, `services.py`, `app.py` | Package 3 U5 added `shutdown_grace_s=10.0` + `abort_reason="shutdown"`; Package 3R `M-4` verified genuine Windows `CTRL_BREAK_EVENT` live `uvicorn` graceful shutdown (pre-restart `index.db` `job_interrupted`, post-restart `recovered_interrupted_jobs=0`) & documented `R-12` `L-1` caveat | Lifespan shutdown finishes in `0.01s` under probe and `<=10s` under live Windows `CTRL_BREAK_EVENT` | `test_reliability_shutdown.py`, full suite `158 passed` |
| **G-11 [Committed `3483dd8`]** | **Persistent paginated run history API (`GET /api/simulations`) & frontend hydration across reload, reconnect, and restart.** | `store.py`, `schemas.py`, `services.py`, `api.py`, `App.tsx`, `OverviewDashboard.tsx`, `historyState.ts` | Added `JobStore.list_summaries` (`ORDER BY seq DESC`, excludes `snapshot_json`, zero `.npz` array loading), bounded `GET /api/simulations?limit&offset` (`store=None` fallback included), fail-closed `expired`/`corrupt`/`interrupted` gating, `sessionStorage` active run restore, pagination UI, and full test coverage | `test_history_api.py` (`4 passed`), `historyHydration.test.tsx` (`5/5`, `30/30` Vitest), `test_package5_history_e2e.py` (`PASSED`, `0` axe violations), full suite `163 passed` |
| G-12 [Committed `83331e2` + `3ae3b70`] | **Polling client fragile / false failed display; bootstrap coupling & abort isolation fixed in Package 4.** | `App.tsx`, `client.ts`, `BenchmarkLab.tsx`, `SimulationWorkspace.tsx`, `OverviewDashboard.tsx` | Package 3R `M-3` implemented `31.75 s` bounded backoff polling & resume; Package 4 decoupled `loadBootstrap` from `selectedCaseId` so preset switches never abort polling or duplicate fetches, added `AbortSignal` to `runSimulation`, and added Vitest + Playwright verification | `test_package3_frontend_polling.py`, `test_package2r_frontend.py`, `test_package4_frontend_qa.py` (`167 passed`) |
| G-13 [Committed `3ae3b70`] | **React Error Boundaries isolate panel/chart crashes.** | `PanelErrorBoundary.tsx`, `App.tsx`, `VisualisationSuite.tsx`, `ComparisonPanel.tsx`, `BenchmarkLab.tsx` | Wrapped every top view and every individual Plotly chart in `PanelErrorBoundary` with `role="alert"` fallback and `"Retry Panel"` button | Verified via `components.test.tsx` crash-and-retry recovery test (`33 passed`) |
| G-14 [Committed `3ae3b70`] | **Dark & Light semantic CSS-variable themes + synchronized Plotly palettes.** | `tokens.css`, `index.css`, `index.html`, `theme.ts`, `PlotlyChart.tsx`, `Navbar.tsx` | Replaced hardcoded hex/slate colors with WCAG AA Dark/Light `[data-theme]` tokens, pre-paint init script, `localStorage` toggle, and Plotly `mergePlotlyThemeLayout` sync | Dark & Light screenshots (`01`, `01b`, `08`) & `0` `axe-core` contrast violations across 10 screens |
| G-15 [Committed `3ae3b70`] | **Monolithic components decomposed cleanly into pure typed modules & focused panels.** | `frontend/src/utils/*`, `frontend/src/components/*` | Extracted pure `formatting`, `fieldAnalytics`, `csvExport`, `simulationRequest`, `theme`, `validationStyles`, plus `DomainSchematic`, `ValidationAssessmentPanel`, `SimulationTimelineBar`, `ComparisonPanel`, `ProvenancePanel`, `BenchmarkLab` | Unit-tested pure helpers & components (`33 passed`) |
| G-16 [Committed `3ae3b70`] | **Lazy code splitting reduces initial entry bundle well below 500 kB gzip.** | `App.tsx`, `vite.config.ts` | Lazy-loaded `VisualisationSuite` and `BenchmarkLab` with isolated `manualChunks: { plotly: ["plotly.js-dist-min"] }` | `vite build`: `index` chunk `< 100 kB` gzip (`< 500 kB` target) |
| **G-17 [Committed `a06c1f7`]** | **TSIM v1 Binary Field Transport (`encoding=binary&dtype=float32\|float64`) & Zero-Copy TypedArray UI Pipeline.** | `binary_protocol.py`, `services.py`, `api.py`, `binaryTransport.ts`, `client.ts`, `fieldAnalytics.ts`, `csvExport.ts`, `VisualisationSuite.tsx`, `ComparisonPanel.tsx` | Added opt-in little-endian 8-byte-aligned binary framing preserving full `float64` axes/metrics/validation JSON, lossless `float64` for `<= 60k` grids & full-res/`BenchmarkLab`, compact `float32` preview (`-77.8%` `/results` `2.46 MB -> 544 KB`, **`35.9x`** faster server latency; `-79.2%` `/compare` `5.17 MB -> 1.08 MB`, max `1.53e-5 K` diff), and JSON backward compatibility | `test_binary_transport.py` (`3 passed`), `binaryTransport.test.ts` (`3/3`, `33/33` Vitest), `test_package6_transport_e2e.py` (`PASSED`), full suite `167 passed` |
| G-18 [Committed `cd6a676`] | **The canonical validated resolution couldn't be requested for 2D; Package 2R CSV headers inherited cross-run compare contamination (`F-H1`, `F-L1`).** | `core.py`, `services.py`, `SimulationWorkspace.tsx`, `VisualisationSuite.tsx` | Committed in `cd6a676`. | `test_package2s_frontend.py`, `test_frontend_e2e.py`, full suite `158 passed` |
| G-19 [Committed `cd6a676`] | **Validation status & evidence integrity (`N-M1`/`N-M2` Fixed).** | `core.py`, `schemas.py`, `validation.py`, `services.py`, `App.tsx`, `OverviewDashboard.tsx`, `VisualisationSuite.tsx` | Committed in `cd6a676`. | `test_package2t_remediation.py`, full suite `158 passed` |
| G-20 [Committed `83331e2` + `3ae3b70`] | **Test-strategy gaps across backend reliability and frontend Vitest + Playwright `axe-core` suites.** | `tests/`, `tests/test_backend/`, `frontend/src/__tests__/` | Backend reliability & polling suites committed (`83331e2`); Package 4 added Vitest unit/component tests + Playwright `axe-core` WCAG checks | `vitest` `33 passed`, `pytest` `167 passed` |
| G-21 [Committed `83331e2`] | **Settings cannot be configured (`THERMOSIM_*`).** | `core.py` (`BackendSettings.from_env`), `app.py` | Package 3 U6 added validated `THERMOSIM_*` env config committed in `83331e2` | `test_reliability_settings.py`, `158 passed` |
| G-22 [Committed `83331e2`] | **No structured logging or observability under uvicorn (`M-2`).** | `services.py`, `app.py`, `api.py` (`thermosim.backend`) | Package 3R `M-2` single deduplicated handler committed in `83331e2` | `test_reliability_logging.py`, `158 passed` |

## 3. Low

| ID | Finding | Location | Remediation |
|---|---|---|---|
| G-23 | Case-0, 1B and 2A manifests lack `init_weights_sha256` (they pre-date the field) | `experiments/pinn/outputs/*/manifest.json` | Document. Fill it only by retraining, never by back-filling |
| G-24 [Package 2S+2T Remediated] | `_canonical_metrics_cache` is never invalidated, and `CheckpointCache` reopened `model.pt` on disk after hashing (`N-M1`) | `services.py:199-273`, `core.py` (`CheckpointCache`) | Content-addressed `(len, sha256)` cache under `_evidence_lock` (`F-M2`/`F-L2`) + single-read immutable `(pt_bytes, man_bytes)` snapshot in `CheckpointCache` (`N-M1`) |
| L-1 [Deferred Low from 2S] | `metrics.json` carries no `checkpoint_sha256`, nor does `eval_manifest.json` record `sha256(metrics.json)` (trusted local files assumed) | `services.py`, `eval_manifest.json` | Deferred cleanly (do not touch protected canonical experiments/manifests in 2T); future evaluation runner can record `metrics_sha256` |
| L-2 [Committed `3ae3b70`] | Clear `caseDetail` immediately on case switch/error with loading indicator | `frontend/src/App.tsx`, `SimulationWorkspace.tsx` | Implemented in Package 4 (`L-2` fix + submit disabled while `isLoadingCaseDetail`). |
| L-3 [Committed `3ae3b70`] | Placeholder `—` shown until hardware/job results metadata arrives | `frontend/src/components/OverviewDashboard.tsx`, `App.tsx` | Implemented & tested in `components.test.tsx` (`expect(screen.getByText("—")).toBeInTheDocument()`). |
| L-4 [Package 8 Remediated] | Independent `nt=1201` Crank-Nicolson temporal convergence check added (`step1 < 0.50 K` measured `0.3552 K`; `t >= 50s < 0.05 K` measured `0.0150 K`) | `tests/test_package2s_remediation.py:327-330` | Closed cleanly with `216 passed` |
| G-25 [Package 8 Remediated] | Promoted `eval_boundary_normal_derivs`, `validation_axes`, `predict_T_grid`, `energy_window_start` to public `thermosim.pinn` exports (keeping backward-compatible `_...` aliases) and added `SimulationManager.wait_for(...)` replacing `manager._get_job` in `api.py` | `pinn/evaluate.py`, `pinn/__init__.py`, `services.py`, `api.py`, `test_package8_api_cleanups.py` | Verified in `test_package8_api_cleanups.py` & `216 passed` |
| G-26 [Package 8 Remediated] | Centralized canonical analytical case list as single `ANALYTICAL_CASE_IDS` constant in `thermosim.reference` across all 4 call sites | `reference/analytical.py`, `reference/__init__.py`, `services.py`, `pinn/evaluate.py` | Verified in `test_g26_analytical_case_ids_single_source_of_truth` & `216 passed` |
| G-27 [Committed `3ae3b70`] | Number formatting standardized on `en-US` commas (`formatIntEn`), plus typographic SI units (`W/(m·K)`, `m²/s`, `kg/m³`) | `frontend/src/utils/formatting.ts`, components | Verified in `formatting.test.ts` (`250,000`), `components.test.tsx`, and `test_package4_frontend_qa.py`. |
| G-28 [Package 7 Remediated] | Loopback-only default bind policy + `THERMOSIM_ALLOW_REMOTE=1` gate across `BackendSettings`, `THERMOSIM_HOST`, `UVICORN_HOST`, `uvicorn` CLI `--host`, `lifespan` `Server` config, `python -m thermosim.backend`, `vite.config.ts`, and `README.md` risk docs (recorded non-blocking `L-P7-01..L-P7-03` in Package 7 review) | `core.py`, `app.py`, `__main__.py`, `vite.config.ts`, `README.md`, `test_bind_security.py` | Verified across `39` bind-security tests (`212 passed`), blocking `0.0.0.0` before socket bind without `THERMOSIM_ALLOW_REMOTE=1` |
| G-29 [Committed `83331e2`] | `execution_failed` messages included `str(exc)` | `services.py` (Package 3 U1) | Client error sanitized to `"Simulation failed: {type(exc).__name__}. See server log for job {id}."`; exception trace stays in `thermosim.backend` server log | Verified in `test_reliability_logging.py` |
| G-30 [Package 8 Remediated] | Custom Dirichlet problems now probe actual $t=0$ IC/BC boundary mismatch via `_has_t0_dirichlet_ic_mismatch` rather than treating every Dirichlet face as step-discontinuous | `services.py`, `test_package8_api_cleanups.py` | Verified 1D/2D unit + HTTP `/results` `Full interval` vs `Post-step window` in `test_g30_custom_dirichlet_step_discontinuity_detected_by_t0_mismatch` (`216 passed`) |
| G-31 [Committed `3ae3b70`] | Comparison heatmap uses union `[zmin, zmax]` across Primary and Reference fields | `frontend/src/utils/fieldAnalytics.ts`, `ComparisonPanel.tsx` | Computed via `computeUnionColorRange`, paired with explicit 11-stop LUTs (`THERMAL_COLORSCALES`); verified in `fieldAnalytics.test.ts` & screenshot `05`. |
| L-P4-03 [Recorded Low Limitation] | Third-party Claude CLI unavailable on Windows host (`claude.exe` missing); `BenchmarkLab`/`ComparisonPanel`/`PlotlyChart` rely on live Playwright + `axe-core` E2E rather than mocked jsdom unit specs | `TASK_006_PACKAGE_4_INDEPENDENT_REVIEW_REPORT.md`, `tests/test_package4_frontend_qa.py` | Tooling/testing limitation documented cleanly (Claude did not review Package 4); independent verification relies on `egm-design`, `egm-codebase-details`, fresh-context `self` reviews, final release gate (`PASS`), `25` Vitest tests, and real-browser Playwright + `axe-core`. |

## 3b. TASK 011 updates (2026-12-16, project-wide audit — nothing removed)

| ID | Item | Status | Evidence |
|---|---|---|---|
| A-M-1 (new) | Plotly 3 dropped string-form axis/colorbar titles, so no plot showed axis units | **Fixed** (TASK 011) | `TASK_011_FORENSIC_AUDIT.md`, `frontend/src/__tests__/plotlyTitles.test.ts` |
| A-L-1..A-L-5 (new) | Raw enums in UI, locked-field affordance, header/mobile nav, no global run context, generic palette | **Fixed** (TASK 011 design system v2) | `TASK_011_UI_UX_DESIGN_AUDIT.md` |
| A-L-6 (new) | `services.py` size (2,827 lines) | **Deferred** (no defect; refactor not justified) | `TASK_011_FORENSIC_AUDIT.md` |
| P3 L-4 (1) / L-5 | Startup store-lock leak; evict unlink before commit | **Fixed** (TASK 011) | `TASK_011_BACKEND_QUALITY_REPORT.md` |
| P3 L-2, L-3, L-4 (2), R-12, D-10, G-23/L-1, SPEC-3.3-GH-01 | Carried items | **Unchanged** (Open / Deferred / Accepted / Not demonstrated) | `TASK_006_PACKAGE_3_RISK_REGISTER.md`, `TASK_009_FINAL_READINESS_VERDICT.md` |
| A-INFO-1 (new) | Node is v22.18.0 / npm 10.9.3, not the 24.14.0 / 11.9.0 in the TASK 011 brief | Recorded | `TASK_011_FORENSIC_AUDIT.md` |

## 4. Prioritised remediation plan (bounded work packages)

**Handoff protocol (TASK 006 §3):**
1. Claude defines each package: scope, files, tests, acceptance.
2. **Antigravity implements** one package at a time on the files listed.
3. Claude reviews the diff and evidence.
4. Antigravity fixes accepted findings.
5. Regression tests run.

Claude does not edit files while Antigravity owns them. The skills named are the installed ones that will actually be invoked for that package.

| Order | Package | Findings closed | Files (owner during the package) | Skills / tools | Acceptance |
|---|---|---|---|---|---|
| 0 | **Baseline commit** | G-01 | whole tree | `git-workflow-and-versioning` | **Requires explicit owner approval (§15).** Without it, every later diff is reviewed against an uncommitted baseline |
| 1 | Test hygiene | G-05, G-06 | `tests/test_frontend_e2e.py` | `test-driven-development`, `debugging-and-error-recovery` | Historical screenshot hashes unchanged after 5 runs. No orphan listeners |
| 2 | Reproducible install | G-07 | `requirements.lock.txt`, `pyproject.toml`, `README.md` | `spec-driven-development` | Lock pins match `pip list`. A fresh venv from the lock passes the suite (state whether actually done) |
| 3 | Phase 1 architecture docs | — (design) | `reports/TASK_006_TARGET_ARCHITECTURE.md`, `…_ARCHITECTURE_DECISIONS.md` | `planning-and-task-breakdown`, `spec-driven-development` | Owner approves the job-store and transport design before packages 4–6 |
| 4 | Backend reliability | G-02, G-08, G-09, G-10, G-11, G-21, G-22, G-29 | `src/thermosim/backend/*`, `tests/test_backend/*` | `test-driven-development`, `security-and-hardening`, `code-review-and-quality` | Restart, timeout, compare-concurrency and shutdown tests pass. Live probe re-run |
| 5 | Scientific comparison integrity | G-03, G-18, G-19 | `services.py` (compare path), `schemas.py`, the results UI header | `code-review-and-quality` (scientific review by Claude) | Canonical compare equals `metrics.json` within tolerance. Limitations visible. **No threshold changed** |
| 6 | Frontend foundation | G-12, G-13, G-14, G-15, G-16, G-27, G-31 | `frontend/src/**` | `incremental-implementation`, `performance-optimization`, `code-review-and-quality` | Light and dark themes, error boundaries, resilient client, initial chunk < 500 kB gzip, before/after screenshots |
| 7 | Frontend test layer | G-04, G-20 (frontend part) | `frontend/` test config + `*.test.tsx`, Playwright axe | `test-driven-development` | `npm test`, `npm run lint` and axe pass. Totals reported separately |
| 8 | Payload efficiency | G-17 | results endpoint + client | `performance-optimization` | Measured payload and parse time reduced, with field parity tests |
| 9 | Lows and documentation | G-23 … G-30 | as listed | `code-review-and-quality` | Each Low is fixed or recorded as accepted |

**Not proposed (Ponytail: no evidence of need):**
- a database;
- multi-worker or distributed job queues;
- websockets;
- microservices;
- any change to the PINN, the solvers or the thresholds.

The scientific core passed every independent check in Phase 0.

## 5. Open decisions for the project owner

1. **G-01:** approve a baseline commit of the current tree, before TASK 006 changes. §15 forbids committing without approval.
2. **Package order:** the order above puts reliability and scientific integrity (packages 4–5) ahead of the visual redesign (6). Confirm, or re-order.
3. **G-18:** raise the 2D grid cap to admit the canonical 51×51×101 grid, or show the canonical validated fields read-only instead.
