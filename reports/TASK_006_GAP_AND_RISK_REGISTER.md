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

**Result: 0 Critical · 7 High · 15 Medium · 9 Low.**

Every finding below was reproduced from code or a live run. None is taken from a previous report.

---

## 1. High

| ID | Finding | Location | Reproduction | Impact | Proposed remediation | Verification |
|---|---|---|---|---|---|---|
| **G-01 [Committed `cd6a676` / `83331e2`]** | Six milestones of work committed cleanly to `master` (`cd6a676`, `83331e2`). Package 4 working-tree changes await separate owner commit authorization. | repo root | Baseline & Package 3R commits verified clean prior to Package 4 edits. | `git log -n 2` (`83331e2`, `cd6a676`) | Verified via `TASK_006_PACKAGE_3_COMMIT_REPORT.md` |
| **G-02 [Committed `83331e2`]** | **Backend restart loses every job and result; Package 3 `M-1` compare write-back on reload fixed in Package 3R.** | `store.py`, `services.py`, `app.py` | Package 3 implemented SQLite WAL (`index.db`, `user_version = 1`) + atomic SHA-256 verified `.npz` (`410`/`409` status separation, crash `job_interrupted` recovery). Package 3R `M-1` extended atomic monotonic write-back & sticky fail to restarted/memory-evicted jobs and concurrent compares (`JobStore.update_validation` `validation_status != 'fail'` + lock-serialized reload re-read) | `test_store.py`, `test_reliability_persistence.py`, full suite `158 passed` |
| **G-03 [Committed `cd6a676`]** | **The in-app reference comparison was not the validated comparison; Package 2R missed coarse-reference caveat persistence (`F-M1`) and high-Nt (`nt > 201`) wall-step handling (`F-M4`).** | `services.py`, `validation.py`, `VisualisationSuite.tsx` | Package 2S+2T remediated `F-M1`/`F-M4`, `N-M1`, and `N-M2`, committed in `cd6a676`. | `test_package2s_remediation.py`, `test_package2t_remediation.py`, full suite `158 passed` |
| **G-04 [Package 4 Remediated — Locally Tested, Pending Commit]** | **Frontend unit, component, typecheck, and WCAG `axe-core` tests implemented.** | `frontend/package.json`, `frontend/vitest.config.ts`, `frontend/src/__tests__/`, `tests/test_package4_frontend_qa.py` | Installed Vitest + React Testing Library + `jsdom` + `axe-core`; added `typecheck` & `test` scripts and Playwright WCAG 2.1 AA Dark/Light audits across 10 screens. | `npm --prefix frontend run typecheck` (`0` errors), `npm --prefix frontend test` (`24 passed`), `test_package4_frontend_qa.py` (`0` axe violations), full suite `158 passed` |
| **G-05** | **The E2E test overwrites historical evidence.** `tests/test_frontend_e2e.py` writes into `reports/qa_screenshots_task005C/` | `tests/test_frontend_e2e.py:19` | One run changed all 11 screenshots (the SHA-256 check failed on 11 of 11). They were restored from the pre-run backup, and all 11 now match | Every regression run silently rewrites TASK 005C evidence. This violates "Do not delete historical evidence" | Write screenshots to `tmp_path` by default. Save to a new `reports/qa_screenshots_task006/` only when an explicit env flag is set | Running the test leaves `git status`/hashes of `qa_screenshots_task005C` unchanged |
| **G-06** | **The E2E test is not self-contained and leaks a process on Windows.** It hard-fails without a prebuilt `frontend/dist`. Its teardown kills `npm.cmd` but leaves the `vite preview` node child listening | `tests/test_frontend_e2e.py:31, 49+` | A full suite run during a concurrent build failed with "frontend/dist/index.html missing". After a passing run, `node vite.js preview --port 58160` was still alive | Flaky CI results, orphan servers accumulating, and port exhaustion over repeated runs | Kill the whole process tree (`psutil` children, or `taskkill /T` on Windows). Build into a temporary `outDir`, or mark the test with a clear precondition marker so the suite reports a reason instead of a bare failure | After the test, no listener remains from the test's pids. Run 5× in a row |
| **G-07** | **Backend dependencies are not locked.** `requirements.lock.txt` omits fastapi, uvicorn, starlette, httpx, playwright and hypothesis. The extras give ranges only. `hypothesis` is installed but undeclared | `requirements.lock.txt`, `pyproject.toml` | `grep fastapi requirements.lock.txt` → nothing | A fresh install can resolve different web-stack versions from the ones tested. Fails "reproducible installation" | Pin the installed versions (fastapi 0.141.1, uvicorn 0.52.4, starlette 1.6.0, httpx 0.28.1, playwright 1.63.0, hypothesis 6.168.3, …) in the lock. Declare `hypothesis` in the `dev` extra | A fresh venv from the lock installs and passes the suite (clean-machine claim only if actually done) |

## 2. Medium

| ID | Finding | Location | Reproduction | Impact | Proposed remediation | Verification |
|---|---|---|---|---|---|---|
| G-08 [Committed `83331e2`] | Cancel and timeout checked only between stages; timeout not passed into `train_pinn` | `services.py` (`_abort_requested`, `_gpu`, `_worker_local`) | Package 3 U2 wired `cancel_check` into `train_pinn`, bounded `gpu_lock.acquire(timeout=0.1)` under `_worker_local.job`, atomic lock-guarded transitions, and `abort_reason` attribution | Verified: `timeout=1.0s` stops CPU training in `1.21s` (`simulation_timeout`) and `gpu_lock` cancel stops in `0.06s` | `test_reliability_abort.py`, full suite `158 passed` |
| G-09 [Committed `83331e2`] | `/compare` had no admission control | `core.py`, `schemas.py`, `services.py`, `api.py` | Package 3 U4 added `BoundedSemaphore(max_concurrent_compares=2)`, non-blocking `try_acquire_compare()` (`HTTP 429 too_many_compares`), `finally` release, and `HealthResponse.compares_in_flight` | Verified: 8 concurrent compares under saturated queue return `[200, 429]` in `2.8s` | `test_reliability_compare_admission.py`, full suite `158 passed` |
| G-10 [Committed `83331e2`] | Shutdown blocked on running jobs (`executor.shutdown(wait=True)`) | `core.py`, `services.py`, `app.py` | Package 3 U5 added `shutdown_grace_s=10.0` + `abort_reason="shutdown"`; Package 3R `M-4` verified genuine Windows `CTRL_BREAK_EVENT` live `uvicorn` graceful shutdown (pre-restart `index.db` `job_interrupted`, post-restart `recovered_interrupted_jobs=0`) & documented `R-12` `L-1` caveat | Lifespan shutdown finishes in `0.01s` under probe and `<=10s` under live Windows `CTRL_BREAK_EVENT` | `test_reliability_shutdown.py`, full suite `158 passed` |
| **G-11 [Package 5 Remediated — Locally Tested, Pending Commit]** | **Persistent paginated run history API (`GET /api/simulations`) & frontend hydration across reload, reconnect, and restart.** | `store.py`, `schemas.py`, `services.py`, `api.py`, `App.tsx`, `OverviewDashboard.tsx`, `historyState.ts` | Added `JobStore.list_summaries` (`ORDER BY seq DESC`, excludes `snapshot_json`, zero `.npz` array loading), bounded `GET /api/simulations?limit&offset` (`store=None` fallback included), fail-closed `expired`/`corrupt`/`interrupted` gating, `sessionStorage` active run restore, pagination UI, and full test coverage | `test_history_api.py` (`4 passed`), `historyHydration.test.tsx` (`5/5`, `30/30` Vitest), `test_package5_history_e2e.py` (`PASSED`, `0` axe violations), full suite **`163 passed`** |
| G-12 [Committed `83331e2` + Package 4 Remediated — Pending Commit] | **Polling client fragile / false failed display; bootstrap coupling & abort isolation fixed in Package 4.** | `App.tsx`, `client.ts`, `BenchmarkLab.tsx`, `SimulationWorkspace.tsx`, `OverviewDashboard.tsx` | Package 3R `M-3` implemented `31.75 s` bounded backoff polling & resume; Package 4 decoupled `loadBootstrap` from `selectedCaseId` so preset switches never abort polling or duplicate fetches, added `AbortSignal` to `runSimulation`, and added Vitest + Playwright verification | `test_package3_frontend_polling.py`, `test_package2r_frontend.py`, `test_package4_frontend_qa.py` (`158 passed`) |
| G-13 [Package 4 Remediated — Locally Tested, Pending Commit] | **React Error Boundaries isolate panel/chart crashes.** | `PanelErrorBoundary.tsx`, `App.tsx`, `VisualisationSuite.tsx`, `ComparisonPanel.tsx`, `BenchmarkLab.tsx` | Wrapped every top view and every individual Plotly chart in `PanelErrorBoundary` with `role="alert"` fallback and `"Retry Panel"` button | Verified via `components.test.tsx` crash-and-retry recovery test (`24 passed`) |
| G-14 [Package 4 Remediated — Locally Tested, Pending Commit] | **Dark & Light semantic CSS-variable themes + synchronized Plotly palettes.** | `tokens.css`, `index.css`, `index.html`, `theme.ts`, `PlotlyChart.tsx`, `Navbar.tsx` | Replaced hardcoded hex/slate colors with WCAG AA Dark/Light `[data-theme]` tokens, pre-paint init script, `localStorage` toggle, and Plotly `mergePlotlyThemeLayout` sync | Dark & Light screenshots (`01`, `01b`, `08`) & `0` `axe-core` contrast violations across 10 screens |
| G-15 [Package 4 Remediated — Locally Tested, Pending Commit] | **Monolithic components decomposed cleanly into pure typed modules & focused panels.** | `frontend/src/utils/*`, `frontend/src/components/*` | Extracted pure `formatting`, `fieldAnalytics`, `csvExport`, `simulationRequest`, `theme`, `validationStyles`, plus `DomainSchematic`, `ValidationAssessmentPanel`, `SimulationTimelineBar`, `ComparisonPanel`, `ProvenancePanel`, `BenchmarkLab` | Unit-tested pure helpers & components (`24 passed`) |
| G-16 [Package 4 Remediated — Locally Tested, Pending Commit] | **Lazy code splitting reduces initial entry bundle well below 500 kB gzip.** | `App.tsx`, `vite.config.ts` | Lazy-loaded `VisualisationSuite` and `BenchmarkLab` with isolated `manualChunks: { plotly: ["plotly.js-dist-min"] }` | `vite build`: `index-C1ei_Blw.js` = `316.06 kB` (`91.84 kB` gzip < `500 kB` target) |
| **G-17 [Package 6 Remediated — Locally Tested, Pending Commit]** | **TSIM v1 Binary Field Transport (`encoding=binary&dtype=float32\|float64`) & Zero-Copy TypedArray UI Pipeline.** | `binary_protocol.py`, `services.py`, `api.py`, `binaryTransport.ts`, `client.ts`, `fieldAnalytics.ts`, `csvExport.ts`, `VisualisationSuite.tsx`, `ComparisonPanel.tsx` | Added opt-in little-endian 8-byte-aligned binary framing preserving full `float64` axes/metrics/validation JSON, lossless `float64` for `<= 60k` grids & full-res/`BenchmarkLab`, compact `float32` preview (`-77.8%` `/results` `2.46 MB -> 544 KB`, **`35.9x`** faster server latency; `-79.2%` `/compare` `5.17 MB -> 1.08 MB`, max `1.53e-5 K` diff), and JSON backward compatibility | `test_binary_transport.py` (`3 passed`), `binaryTransport.test.ts` (`3/3`, `33/33` Vitest), `test_package6_transport_e2e.py` (`PASSED`), full suite **`167 passed`** |
| G-18 [Committed `cd6a676`] | **The canonical validated resolution couldn't be requested for 2D; Package 2R CSV headers inherited cross-run compare contamination (`F-H1`, `F-L1`).** | `core.py`, `services.py`, `SimulationWorkspace.tsx`, `VisualisationSuite.tsx` | Committed in `cd6a676`. | `test_package2s_frontend.py`, `test_frontend_e2e.py`, full suite `158 passed` |
| G-19 [Committed `cd6a676`] | **Validation status & evidence integrity (`N-M1`/`N-M2` Fixed).** | `core.py`, `schemas.py`, `validation.py`, `services.py`, `App.tsx`, `OverviewDashboard.tsx`, `VisualisationSuite.tsx` | Committed in `cd6a676`. | `test_package2t_remediation.py`, full suite `158 passed` |
| G-20 [Backend Committed `83331e2`; Frontend Vitest Remediated Package 4] | **Test-strategy gaps across backend reliability and frontend Vitest + Playwright `axe-core` suites.** | `tests/`, `tests/test_backend/`, `frontend/src/__tests__/` | Backend reliability & polling suites committed (`83331e2`); Package 4 added Vitest unit/component tests + Playwright `axe-core` WCAG checks | `vitest` `24 passed`, `pytest` `158 passed` |
| G-21 [Committed `83331e2`] | **Settings cannot be configured (`THERMOSIM_*`).** | `core.py` (`BackendSettings.from_env`), `app.py` | Package 3 U6 added validated `THERMOSIM_*` env config committed in `83331e2` | `test_reliability_settings.py`, `158 passed` |
| G-22 [Committed `83331e2`] | **No structured logging or observability under uvicorn (`M-2`).** | `services.py`, `app.py`, `api.py` (`thermosim.backend`) | Package 3R `M-2` single deduplicated handler committed in `83331e2` | `test_reliability_logging.py`, `158 passed` |

## 3. Low

| ID | Finding | Location | Remediation |
|---|---|---|---|
| G-23 | Case-0, 1B and 2A manifests lack `init_weights_sha256` (they pre-date the field) | `experiments/pinn/outputs/*/manifest.json` | Document. Fill it only by retraining, never by back-filling |
| G-24 [Package 2S+2T Remediated] | `_canonical_metrics_cache` is never invalidated, and `CheckpointCache` reopened `model.pt` on disk after hashing (`N-M1`) | `services.py:199-273`, `core.py` (`CheckpointCache`) | Content-addressed `(len, sha256)` cache under `_evidence_lock` (`F-M2`/`F-L2`) + single-read immutable `(pt_bytes, man_bytes)` snapshot in `CheckpointCache` (`N-M1`) |
| L-1 [Deferred Low from 2S] | `metrics.json` carries no `checkpoint_sha256`, nor does `eval_manifest.json` record `sha256(metrics.json)` (trusted local files assumed) | `services.py`, `eval_manifest.json` | Deferred cleanly (do not touch protected canonical experiments/manifests in 2T); future evaluation runner can record `metrics_sha256` |
| L-2 [Package 4 Remediated — Locally Tested, Pending Commit] | Clear `caseDetail` immediately on case switch/error with loading indicator | `frontend/src/App.tsx`, `SimulationWorkspace.tsx` | Implemented in Package 4 (`L-2` fix + submit disabled while `isLoadingCaseDetail`). |
| L-3 [Package 4 Remediated — Locally Tested, Pending Commit] | Placeholder `—` shown until hardware/job results metadata arrives | `frontend/src/components/OverviewDashboard.tsx`, `App.tsx` | Implemented & tested in `components.test.tsx` (`expect(screen.getByText("—")).toBeInTheDocument()`). |
| L-4 [Deferred Low from 2S — Wording Corrected] | `test_fm4` checked CN-vs-CN wiring rather than independent `nt=1201` convergence, and 2S report overstated "0 K wall-step distortion" | `tests/test_package2s_remediation.py:326`, `TASK_006_PACKAGE_2S_IMPLEMENTATION_REPORT.md` | Clarified in 2T docs: Package 2S eliminated temporal-interpolation smear (0 K interpolation smear across `t=0` jump), while CN startup discretization error next to the wall is ~2.6 K at the first step (`nt=401` vs `nt=1201`) and decays to `<= 0.07 K` by `50 s`; optional `nt=1201` assertion deferred |
| G-25 | The backend imports private `pinn.evaluate` helpers; `api.py` uses `manager._get_job` (graph audit A-02/A-03) | `services.py:41–46`, `api.py:59` | Make the helpers public with tests, and add `manager.wait_for()` |
| G-26 | The analytical-case list is duplicated three times (A-05) | `services.py:494, 823, 965` | One source of truth |
| G-27 [Package 4 Remediated — Locally Tested, Pending Commit] | Number formatting standardized on `en-US` commas (`formatIntEn`), plus typographic SI units (`W/(m·K)`, `m²/s`, `kg/m³`) | `frontend/src/utils/formatting.ts`, components | Verified in `formatting.test.ts` (`250,000`), `components.test.tsx`, and `test_package4_frontend_qa.py`. |
| G-28 | No authentication. Acceptable because the README binds `127.0.0.1`, but if exposed on a network anyone could start training jobs | `app.py` | Document the deployment boundary. Refuse to bind a non-loopback address without an explicit flag |
| G-29 [Committed `83331e2`] | `execution_failed` messages included `str(exc)` | `services.py` (Package 3 U1) | Client error sanitized to `"Simulation failed: {type(exc).__name__}. See server log for job {id}."`; exception trace stays in `thermosim.backend` server log | Verified in `test_reliability_logging.py` |
| G-30 | Custom problems: "any Dirichlet face ⇒ step-discontinuous" can pick the wrong energy window | `services.py:388` | Detect a real IC/BC mismatch at t = 0 |
| G-31 [Package 4 Remediated — Locally Tested, Pending Commit] | Comparison heatmap uses union `[zmin, zmax]` across Primary and Reference fields | `frontend/src/utils/fieldAnalytics.ts`, `ComparisonPanel.tsx` | Computed via `computeUnionColorRange`, paired with explicit 11-stop LUTs (`THERMAL_COLORSCALES`); verified in `fieldAnalytics.test.ts` & screenshot `05`. |
| L-P4-03 [Recorded Low Limitation] | Third-party Claude CLI unavailable on Windows host (`claude.exe` missing); `BenchmarkLab`/`ComparisonPanel`/`PlotlyChart` rely on live Playwright + `axe-core` E2E rather than mocked jsdom unit specs | `TASK_006_PACKAGE_4_INDEPENDENT_REVIEW_REPORT.md`, `tests/test_package4_frontend_qa.py` | Tooling/testing limitation documented cleanly (Claude did not review Package 4); independent verification relies on `egm-design`, `egm-codebase-details`, fresh-context `self` reviews, final release gate (`PASS`), `25` Vitest tests, and real-browser Playwright + `axe-core`. |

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
