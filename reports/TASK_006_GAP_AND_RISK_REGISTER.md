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
| **G-01** | Six milestones of work (Task 004F.5 → 005D) are **uncommitted**. HEAD is still `ce98ffb`. This covers 97 working-tree entries, including the whole backend, the frontend, the backend/E2E tests and 89 MB of canonical checkpoints and evidence | repo root | `git status --short \| wc -l` → 97 | A single bad checkout, clean or disk fault loses every result since Task 004F. Nothing in the current state can be traced to a commit | **Needs project-owner approval (TASK 006 §15).** Commit the current baseline as-is before any TASK 006 change, so every later change has a reviewable diff | `git status` clean. A tag or commit id is recorded in the reports |
| **G-02** | **Backend restart loses every job and result.** Jobs live only in `SimulationManager._jobs` | `services.py:176` | Live probe step 7: a completed simulation returns **HTTP 404** after a restart | Fails TASK 006 Phase 8 step 15 ("Recover from backend restart"). A user's hour of work disappears on any crash or reload | Persist each finished job (metadata JSON + field `.npz`) under a project-local runs directory, keeping the existing caps and eviction. Reload the index on start-up and mark jobs left `running`/`queued` as `interrupted`. Stay single-process, with no database (justified by the restart requirement only) | New test: start → run → restart → status 200, identical field hash; interrupted job reported as such. The live probe repeats step 7 |
| **G-03 [Package 2S+2T Remediated — Pending Commit]** | **The in-app reference comparison was not the validated comparison; Package 2R missed coarse-reference caveat persistence (`F-M1`) and high-Nt (`nt > 201`) wall-step handling (`F-M4`).** | `services.py`, `validation.py`, `VisualisationSuite.tsx` | Fresh Package 2S review (`TASK_006_PACKAGE_2S_FRESH_INDEPENDENT_REVIEW.md`) confirmed `F-M1` and `F-M4` resolved (`PASS WITH CONDITIONS`), and flagged two final Mediums (`N-M1`, `N-M2`). | Package 2S+2T remediates `F-M1`/`F-M4` (0 K temporal-interpolation smear across `t=0` jump; CN startup error ~2.6 K decaying to <= 0.07 K by 50 s) plus `N-M1`/`N-M2`. Pending final review/commit before closing. | `test_package2s_remediation.py`, `test_package2t_remediation.py` (`107 passed`) |
| **G-04** | **No frontend unit, component or accessibility tests, and no linter.** The only frontend check is one Playwright smoke test | `frontend/package.json` (no test script) | `npm run` lists only `dev`, `build`, `preview` | Fails the TASK 006 Phase 2/7 required evidence. Regressions in 3,300 lines of UI can only be found by hand | Add Vitest + React Testing Library + `jest-axe`/`axe-core`, plus ESLint (typescript-eslint, react-hooks, jsx-a11y). Add Playwright axe checks on each screen | `npm test` and `npm run lint` pass in CI-style local runs. Coverage is reported |
| **G-05** | **The E2E test overwrites historical evidence.** `tests/test_frontend_e2e.py` writes into `reports/qa_screenshots_task005C/` | `tests/test_frontend_e2e.py:19` | One run changed all 11 screenshots (the SHA-256 check failed on 11 of 11). They were restored from the pre-run backup, and all 11 now match | Every regression run silently rewrites TASK 005C evidence. This violates "Do not delete historical evidence" | Write screenshots to `tmp_path` by default. Save to a new `reports/qa_screenshots_task006/` only when an explicit env flag is set | Running the test leaves `git status`/hashes of `qa_screenshots_task005C` unchanged |
| **G-06** | **The E2E test is not self-contained and leaks a process on Windows.** It hard-fails without a prebuilt `frontend/dist`. Its teardown kills `npm.cmd` but leaves the `vite preview` node child listening | `tests/test_frontend_e2e.py:31, 49+` | A full suite run during a concurrent build failed with "frontend/dist/index.html missing". After a passing run, `node vite.js preview --port 58160` was still alive | Flaky CI results, orphan servers accumulating, and port exhaustion over repeated runs | Kill the whole process tree (`psutil` children, or `taskkill /T` on Windows). Build into a temporary `outDir`, or mark the test with a clear precondition marker so the suite reports a reason instead of a bare failure | After the test, no listener remains from the test's pids. Run 5× in a row |
| **G-07** | **Backend dependencies are not locked.** `requirements.lock.txt` omits fastapi, uvicorn, starlette, httpx, playwright and hypothesis. The extras give ranges only. `hypothesis` is installed but undeclared | `requirements.lock.txt`, `pyproject.toml` | `grep fastapi requirements.lock.txt` → nothing | A fresh install can resolve different web-stack versions from the ones tested. Fails "reproducible installation" | Pin the installed versions (fastapi 0.141.1, uvicorn 0.52.4, starlette 1.6.0, httpx 0.28.1, playwright 1.63.0, hypothesis 6.168.3, …) in the lock. Declare `hypothesis` in the `dev` extra | A fresh venv from the lock installs and passes the suite (clean-machine claim only if actually done) |

## 2. Medium

| ID | Finding | Location | Reproduction | Impact | Proposed remediation | Verification |
|---|---|---|---|---|---|---|
| G-08 | Cancel and timeout are checked **only between stages**. Inference, reference solve, energy audit and checkpoint load are not interruptible, and the timeout is not passed into `train_pinn` | `services.py:562–566, 634` | Code read. Live: a 2,000-step CPU training ran 106.7 s with no in-loop timeout check | On slower hardware a maxed job holds one of the two workers past the timeout, and then wastes its result | Pass a combined `cancel_or_timeout` predicate into `train_pinn`. Chunk `_predict_T_grid` and the energy audit with abort checks between chunks | Unit test: a training job with a 2 s timeout ends `failed/timeout` in < 5 s |
| G-09 | `/compare` is an **unbounded second execution path**. It runs in the default `asyncio.to_thread` pool, not the 2-worker executor. It has no queue accounting, no cancel and no caching, and it always ships the full fields | `api.py:101–108` | Live: 6 concurrent compares all ran while `/health` reported 0 active jobs. Each response is 5.1 MB (2D) | CPU oversubscription and memory spikes under repeated use. Identical compares are recomputed | Run compare through the bounded executor. Cache `(sim_id, solver)` reference results on the job. Make `include_fields` opt-in from the UI, with strides | Test: compare #N+1 gets 429 when the executor is saturated. A second identical compare is served from cache |
| G-10 | Shutdown doesn't signal running jobs. `executor.shutdown(wait=True)` blocks until they finish | `core.py:342–344` | Code read | Slow or hung shutdown, and a stuck service restart | Set every job's `cancel_event` before `shutdown`, and bound the wait | Test: shutdown with a running training finishes within N s |
| G-11 | **No run history.** There is no list-jobs endpoint, and the UI history (`recentRuns`, 15 items) lives in React state only | `App.tsx:29`, `api.py` | Reload the page → history empty | Fails TASK 006 product target 16 (simulation history and result inspection) | `GET /api/simulations` (paged, from the G-02 store). The UI history view reads it | API + component test. History survives a reload and a backend restart |
| G-12 | **Polling client is fragile.** It polls every 180 ms with no backoff. One failed poll stops polling for good, so the job shows "running" forever. There is no `AbortController`, so a stale `loadSimulationOutput` can overwrite newer results | `App.tsx:113–145, 89–111` | Code read | A job looks stuck after a transient network error. Race on fast case switches | Retry with backoff and a visible "reconnecting" state. Abort or ignore stale responses by request id | Component tests with a mocked fetch: transient failure, recovery, stale response ignored |
| G-13 | **No React error boundary.** A Plotly or render exception blanks the whole app | `main.tsx`, `App.tsx` | Code read | Total loss of the UI from one bad plot | Error boundary per workspace panel, with retry | Component test throws inside a chart → panel fallback shown, rest of app alive |
| G-14 | **Dark theme only, and no design tokens.** Colours (`#080d17`, `#0f1726`, `#0b1220`, slate classes) are hard-coded across 5 components and inside the Plotly layout | `frontend/src/**` | grep for hex literals | Fails the TASK 006 requirement for light and dark themes. Visual changes need edits everywhere | Phase 2: CSS-variable token layer (colour, type, spacing), theme switch (respecting `prefers-color-scheme`), and a Plotly theme derived from the tokens | Screenshots in both themes. axe colour-contrast passes |
| G-15 | **Monolithic components.** `SimulationWorkspace.tsx` (1,028 lines) and `VisualisationSuite.tsx` (1,027 lines) mix state, validation, request building and rendering | `frontend/src/components` | Line count | Hard to test and change safely | Split into feature folders with pure helpers (request builder, field slicing), and unit-test the helpers | Helpers are covered by unit tests. No component over ~300 lines |
| G-16 | **Bundle is one 5.17 MB chunk (1.56 MB gzip).** Plotly loads on first paint, even on the Overview | `vite build` output | `npm run build` | Slow first load, especially on slower links | Lazy-load the visualisation route and Plotly with dynamic `import()`. Consider a partial Plotly bundle (heatmap, surface, scatter) | Build report: initial chunk < 500 kB gzip. Measured time to interactive |
| G-17 | **Large JSON result transport.** A 2D result is ~2.4 MB of nested JSON lists, and compare with fields is ~5.1 MB. Parsing happens on the main thread | `services.py:937`, `client.ts` | Live probe sizes | UI jank on 2D runs, and memory growth when several results are open | Send float32 typed-array payloads (base64 or a binary endpoint), or default strides for the preview with full resolution on demand | Payload size and parse time measured before and after |
| G-18 [Package 2S+2T Remediated — Pending Commit] | **The canonical validated resolution couldn't be requested for 2D; Package 2R CSV headers inherited cross-run compare contamination (`F-H1`, `F-L1`).** | `core.py`, `services.py`, `SimulationWorkspace.tsx`, `VisualisationSuite.tsx` | Pre-fix HTTP 422; Package 2R review showed cross-run comparison state bleeding into CSV/JSON headers (`F-H1`). | Remediated in Package 2S (strict `simulation_id` match + generation-guarded comparison isolation, stored-job verdict consistency in header/CSV/JSON), verified `PASS` in Package 2S independent review (`TASK_006_PACKAGE_2S_FRESH_INDEPENDENT_REVIEW.md`). | `test_package2s_frontend.py`, `test_frontend_e2e.py` (`107 passed`) |
| G-19 [Package 2S+2T Remediated (`N-M1`/`N-M2` Fixed)] | **Validation status & evidence integrity (`H-1`/`H-2` -> Package 2R -> Package 2S -> `N-M1`/`N-M2` -> Package 2T).** | `core.py`, `schemas.py`, `validation.py`, `services.py`, `App.tsx`, `OverviewDashboard.tsx`, `VisualisationSuite.tsx` | Package 2S independent review returned `PASS WITH CONDITIONS` flagging `CheckpointCache` disk-reopen TOCTOU (`N-M1`) and non-recomputed 201-vs-401 refinement tolerances (`N-M2`). | Package 2T eliminates `CheckpointCache` disk reopen via single-read immutable in-memory snapshot (`_load_snapshot` + `io.BytesIO`, `N-M1`) and enforces `[..., 201, 401]` + `max_imbalance` parity + ADR-020 `\|v401 - v201\| <= max(0.10 * v401, 1e-3)` recomputation in `_verify_energy_refinement` (`N-M2`). | `test_package2t_remediation.py` (`test_nm1_...`, `test_nm2_...`), full suite `107 passed` |
| G-20 | **Test-strategy gaps.** No corrupted or truncated `model.pt` test, no manifest/hash-mismatch test, no restart test, no running-job cancel test (the existing cancel test mocks execution), and no property-based tests | `tests/` | grep (see the graph audit §6) | Failure paths are unverified | Add these under TDD, one per remediation | New tests listed in the final test report |
| G-21 | **Settings cannot be configured.** Caps, worker count, timeout and `outputs_dir` are hard-coded. `outputs_dir` comes from `__file__` (`parents[3]`) and only works for an editable install | `core.py:208–241` | Code read | Operators cannot tune resources. A non-editable install points at the wrong outputs directory | `THERMOSIM_*` env overrides validated at start-up, and an explicit error if `outputs_dir` has no checkpoints | Test with env overrides. Start-up log prints the effective settings |
| G-22 | **No structured logging or observability.** No request or job logs, so failures surface only as an `execution_failed` message in the status | backend | Code read (no `logging` use in the backend) | Diagnosing a field failure after an hour of use is not possible | Standard `logging`, with job id, stage, duration and outcome. Include the exception type, and the trace only in logs | Log lines asserted in a test with `caplog` |

## 3. Low

| ID | Finding | Location | Remediation |
|---|---|---|---|
| G-23 | Case-0, 1B and 2A manifests lack `init_weights_sha256` (they pre-date the field) | `experiments/pinn/outputs/*/manifest.json` | Document. Fill it only by retraining, never by back-filling |
| G-24 [Package 2S+2T Remediated] | `_canonical_metrics_cache` is never invalidated, and `CheckpointCache` reopened `model.pt` on disk after hashing (`N-M1`) | `services.py:199-273`, `core.py` (`CheckpointCache`) | Content-addressed `(len, sha256)` cache under `_evidence_lock` (`F-M2`/`F-L2`) + single-read immutable `(pt_bytes, man_bytes)` snapshot in `CheckpointCache` (`N-M1`) |
| L-1 [Deferred Low from 2S] | `metrics.json` carries no `checkpoint_sha256`, nor does `eval_manifest.json` record `sha256(metrics.json)` (trusted local files assumed) | `services.py`, `eval_manifest.json` | Deferred cleanly (do not touch protected canonical experiments/manifests in 2T); future evaluation runner can record `metrics_sha256` |
| L-2 [Deferred Low from 2S] | Failed `/cases/{case_id}` detail fetch leaves prior `caseDetail` fields displayed while `selectedCaseId` names the new case | `frontend/src/App.tsx`, `SimulationWorkspace.tsx` | Deferred to Package 6 (Frontend foundation): clear `setCaseDetail(null)` on case change or fetch error |
| L-3 [Deferred Low from 2S] | Superseded `/results` fetch leaves `Recent runs` row showing placeholder `reference` / `auto` before metadata arrives | `frontend/src/App.tsx` | Deferred to Package 6 (Frontend foundation): show `—` until results metadata arrives |
| L-4 [Deferred Low from 2S — Wording Corrected] | `test_fm4` checked CN-vs-CN wiring rather than independent `nt=1201` convergence, and 2S report overstated "0 K wall-step distortion" | `tests/test_package2s_remediation.py:326`, `TASK_006_PACKAGE_2S_IMPLEMENTATION_REPORT.md` | Clarified in 2T docs: Package 2S eliminated temporal-interpolation smear (0 K interpolation smear across `t=0` jump), while CN startup discretization error next to the wall is ~2.6 K at the first step (`nt=401` vs `nt=1201`) and decays to `<= 0.07 K` by `50 s`; optional `nt=1201` assertion deferred |
| G-25 | The backend imports private `pinn.evaluate` helpers; `api.py` uses `manager._get_job` (graph audit A-02/A-03) | `services.py:41–46`, `api.py:59` | Make the helpers public with tests, and add `manager.wait_for()` |
| G-26 | The analytical-case list is duplicated three times (A-05) | `services.py:494, 823, 965` | One source of truth |
| G-27 | Number formatting is inconsistent ("2,50,000" next to "54,621"), and units use ASCII (`W/(m*K)`, `m^2/s`) | `SimulationWorkspace.tsx` | Fixed `en-US`/SI formatting and typographic units in the design system |
| G-28 | No authentication. Acceptable because the README binds `127.0.0.1`, but if exposed on a network anyone could start training jobs | `app.py` | Document the deployment boundary. Refuse to bind a non-loopback address without an explicit flag |
| G-29 | `execution_failed` messages include `str(exc)`, which may contain local file paths | `services.py:769` | Generic message to the client, with detail in the server log (G-22) |
| G-30 | Custom problems: "any Dirichlet face ⇒ step-discontinuous" can pick the wrong energy window | `services.py:388` | Detect a real IC/BC mismatch at t = 0 |
| G-31 | The comparison heatmap uses the primary field's colour range for the reference panel, so the reference saturates if its range is wider | `VisualisationSuite.tsx:320–321` | Shared range = union of both fields |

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
