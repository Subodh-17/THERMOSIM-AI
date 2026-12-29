# TASK 006 — Package 1: Test Infrastructure Hygiene

**Date:** 2026-12-15 · **Baseline:** `a181693` · **Closes:** G-05, G-06 (gap register) · **Status:** implemented and self-verified; awaiting independent review. **Not committed.**

Scope stayed inside the test infrastructure. No physics, PINN, solver, checkpoint, threshold, backend or frontend source file was changed.

## 1. Changed files

| File | Change |
|---|---|
| `tests/test_frontend_e2e.py` | Modified. Harness only: run directory, isolated build, owned servers, manifest, cleanup. Browser steps and assertions unchanged; screenshot paths now point at the run directory |
| `tests/_e2e_support.py` | **New.** `ManagedProcess` (owned process tree + Windows Job Object), readiness/port helpers, run directories, isolated frontend build |
| `tests/test_test_infrastructure.py` | **New.** 7 tests of the infrastructure itself (cleanup on exception, orphaned grandchild, hard kill of owner, bystander safety, run-dir isolation/pruning, historical hashes, prerequisite message) |
| `tests/fixtures/historical_evidence_sha256.json` | **New.** SHA-256 of all 17 TASK 005B/005C screenshots, taken from the committed blobs at `a181693` |
| `.gitignore` | `test-artifacts/` added |
| `reports/task006_package1_evidence/` | **New.** Verification logs, the verification script and a sample run manifest |

**Scope deviation.** The Package 1 plan listed only `tests/test_frontend_e2e.py`. Four new test-side files were needed to make the cleanup reusable and testable. None touch application code.

## 2. Before and after

| Concern | Before | After |
|---|---|---|
| Screenshot output | Written into `reports/qa_screenshots_task005C/`, rewriting all 11 historical files on every run | Written to `test-artifacts/e2e/<run_id>/screenshots/` (git-ignored, unique per run). Writing into the 005B/005C folders raises an error. A test checks all 17 historical hashes |
| Frontend under test | Whatever was in the shared `frontend/dist`; failed if a concurrent `npm run build` had emptied it | Built from current sources into `<run_dir>/dist` with Vite `--outDir`, served from there, deleted afterwards. The shared `frontend/dist` is never read or written |
| Preview server launch | `npm.cmd run preview`: the `cmd.exe` → `node` chain, where killing `npm.cmd` left `node vite.js preview` listening | `node vite.js preview` started directly |
| Teardown | `terminate()` on the top pid only | Whole owned tree terminated (tracked descendants, checked by create-time so a reused pid is never killed), then the Windows Job Object closed with kill-on-close. Leftover pids are reported, and fail the test if it had otherwise passed |
| Interrupted run (pytest killed) | Servers orphaned | Job Object handles close with the dying process, and Windows kills the server trees |
| Server output | `stdout=PIPE` never read, so a chatty server could fill the pipe and stall | Written to `<run_dir>/logs/*.log`. Startup failures report the exit code and log tail |
| Readiness wait | Fixed 10 s, generic message | Up to 30 s, fails at once if the server exits, with the log tail |
| Backend restart (offline test) | Port reuse not checked | Waits for the port to be released before restarting |
| Missing prerequisites | "run npm run build first" | Names the missing item and the command: Node not on PATH, or `node_modules/vite` missing (`npm ci`) |
| Run record | None | `<run_dir>/run_manifest.json`: environment, build time, every spawned pid with command line, create time, descendants, return code, leaked pids, outcome |
| Retention | n/a | Newest 10 runs kept (`THERMOSIM_E2E_KEEP_RUNS`); pruning only removes directories whose name matches the run-id pattern |
| Browser | Edge hard-coded | Still Edge by default; `THERMOSIM_E2E_BROWSER_CHANNEL` overrides it |

To promote a run's screenshots to retained evidence, copy them into a new `reports/qa_screenshots_task0XX/` folder by hand. Tests never do this.

## 3. Test runs and exact outcomes

All runs were on Windows 11, Python 3.11.0, Node 22.18.0, Playwright 1.63.0, Edge channel.

| # | Run | Outcome | Time |
|---|---|---|---|
| 1 | `tests/test_test_infrastructure.py` | 7 passed | 1.6 s |
| 2 | E2E standalone, normal1 | 1 passed | 45.6 s |
| 3 | E2E, failure injected (invalid browser channel, after both servers were up) | 1 failed, as intended; cleanup verified | 30.8 s |
| 4 | E2E, pytest hard-killed (TerminateProcess) with backend + preview live | Killed as intended; cleanup verified | — |
| 5 | E2E normal2 **while 3 × `npm run build` ran at the same time** (each empties `frontend/dist`) | 1 passed; the 3 builds each finished in about 23 s | 46.4 s |
| 6 | E2E normal3 (back to back) | 1 passed | 46.4 s |
| 7 | E2E normal4 (back to back) | 1 passed | 45.2 s |
| 8 | Full suite `pytest` | **86 passed** (79 existing + 7 new), 0 failed | 177.3 s |
| 9 | E2E normal5 (final code, after the log-tail fix) | 1 passed | 45.4 s |
| — | `npm run build` (production) | built in 23.4 s, `frontend/dist/index.html` present | — |

E2E browser timings were stable across runs: overview about 1.3 s, Case-2B render about 0.9 s.

**Do the new tests catch what they claim?** Each was run against broken copies of the code (in scratch copies, not the workspace):

| Broken copy | Caught by |
|---|---|
| No Job Object | orphaned-grandchild test, hard-kill test |
| No Job Object **and** root-only kill | exception, orphan and hard-kill tests (3 failed) |
| Log flushed after close | exception test (`ValueError: flush of closed file`) |

With only the root-only kill applied, all tests still pass, because the Job Object kills the tree anyway. On Windows the two mechanisms back each other up.

Logs are in `reports/task006_package1_evidence/`: `pytest_full.log`, `failure.log`, `interrupt.log`, `normal2–5.json`, `run_manifest_normal5.json`.

## 4. Historical screenshot hash verification

- The 17 files under `reports/qa_screenshots_task005B/` (6) and `reports/qa_screenshots_task005C/` (11) were hashed after **every** scenario above, against `tests/fixtures/historical_evidence_sha256.json` (hashes of the committed blobs at `a181693`).
- The result was **0 changed in every scenario**, including the failure and hard-kill runs.
- `git status` shows no change under either folder.
- The test `test_retained_historical_qa_evidence_is_unchanged` enforces this on every suite run. It also fails if a file is added to or removed from those folders.
- Specification PDF SHA-256 is unchanged (`7011a8e7fc28b11e…`).

## 5. Process-tree cleanup evidence

How it was checked:
- Before each scenario, the existing `node.exe`, `python.exe` and `msedge.exe` processes were recorded as bystanders.
- After each scenario, every process whose command line contained `test-artifacts` or `thermosim.backend.app` counted as a leak.
- Each bystander was re-checked by pid and create time to confirm it survived.

| Scenario | Owned processes (pid → descendants) | Leaked | Bystanders killed |
|---|---|---|---|
| Normal (normal1) | backend-initial 38252→[8612], backend-restarted 15252→[35496], vite-preview 4920→[13336 esbuild] | none | none (3 tracked) |
| Failure | vite-preview 8232, backend-initial 38768 — both stopped in `finally` | none | none |
| Hard kill of pytest | Live at the kill: node vite preview 22216, uvicorn 40444 → 29952. pytest tree [35688, 11960, 40444, 22216, 38636, 29952] | none: all exited through the Job Object | none |
| Normal 2–5 | 3 owned servers each, all `leaked_pids: []` | none | none |

After the hard kill, a separate scan found no Playwright driver or headless Edge process left over. After the full suite, the listening sockets on 127.0.0.1 matched the pre-run set exactly: 18545, 27017, 50258, 50259, 50261, 50262 and 55432, all pre-existing and not ours.

## 6. Remaining risks

1. **Job Object assignment happens just after the process starts.** A child spawned in the first microseconds, before assignment, would sit outside the job. `node` and `uvicorn` do not spawn that early, and tree termination covers normal and failure paths regardless. A fully race-free start (`CREATE_SUSPENDED`) needs Win32 process creation instead of `subprocess`. Not worth it at this risk level.
2. **A hard-killed run leaves its run directory partly written:** logs and the 5 MB temporary `dist`, but no manifest. It is removed by normal pruning, after 10 newer runs.
3. **On non-Windows systems** only tree termination applies. There is no equivalent of the kill-on-close Job Object, so a hard kill of pytest there can still orphan servers. This is untested, since the project runs on Windows only.
4. **Each E2E run now takes about 24 s longer** (about 45 s in total) because it builds its own frontend. That is the price of never serving a stale or half-deleted bundle.
5. **Out of scope:** `tests/test_backend/test_api_routes_and_validation.py::test_uvicorn_live_server_startup_and_health` still uses the old `Popen(PIPE)` + `terminate()` pattern. It is safe in practice: one health request, and the venv launcher kills its child when terminated, as checked during this package. It could adopt `ManagedProcess` in a later package.
6. **Ctrl+C (KeyboardInterrupt) was not exercised separately.** It runs the same `finally` path as the failure scenario, which was verified. The harder case, hard termination, was verified directly.

## 7. Independent review checklist

- [ ] Diff reviewed: `git diff a181693 -- tests .gitignore` plus the new files
- [ ] Full suite reproduced: `.venv\Scripts\python.exe -m pytest -q` → 86 passed
- [ ] Standalone E2E reproduced (×2 or more), with `test-artifacts/e2e/*/run_manifest.json` showing `leaked: []`
- [ ] `git status reports/qa_screenshots_task005B reports/qa_screenshots_task005C` clean
- [ ] No listener left on the ports recorded in the manifest

## 8. Fixes after independent review

The independent review (`reports/TASK_006_PACKAGE_1_INDEPENDENT_REVIEW.md`) returned **APPROVED WITH MINOR FINDINGS**. The project owner approved fixing M-01 and L-02. The other Low and Info findings are left open, as recorded in that review.

| Finding | Fix | Verification |
|---|---|---|
| **M-01** (Medium): the evidence logs cited above were excluded by `*.log` in `.gitignore` | `.gitignore`: added `!reports/task006_*_evidence/*.log` straight after `*.log` | `git status` now lists `failure.log`, `interrupt.log` and `pytest_full.log`; other `*.log` files are still ignored |
| **L-02** (Low): if one server's `stop()` raised during cleanup, the remaining servers weren't stopped, no manifest was written, and the stop error replaced the test's own failure | `tests/test_frontend_e2e.py` `finally`: each `stop()` is in its own `try`, errors are collected in `stop_errors` and written to the manifest; a run that otherwise passed fails with `E2E server cleanup failed: …`; a run that already failed keeps its original error | Injected `RuntimeError` from the preview server's `stop()` through a conftest on a scratch copy of the test (`l02_injection_conftest.py`). **Pass path:** fails with the cleanup error, both backends stopped, manifest written. **Fail path:** the original Playwright error is reported, `stop_errors` recorded. In both, the unstopped preview server was killed by the Job Object when pytest exited: 0 leaks |

Re-verification on the fixed code:

| Run | Outcome |
|---|---|
| Full suite | **86 passed**, 184.6 s (`pytest_full_after_review_fixes.log`) |
| Standalone E2E (normal6) | 1 passed, 45.2 s; 0 leaks, 0 bystanders killed, 17/17 historical hashes unchanged (`normal6.json`) |
| Specification PDF | SHA-256 unchanged |
