# TASK 006 — Package 3R Final Independent Verification

**Date:** 2026-12-16
**Reviewer role:** independent adversarial reviewer. No implementation, test, configuration or Git change was made.
**Scope:** the full uncommitted Package 3 + Package 3R diff against `cd6a676`. That is 18 tracked files (+1432/−265), plus the new `store.py`, 9 new test files and the 3R reports.
**Evidence:** [TASK_006_PACKAGE_3R_FINAL_INDEPENDENT_EVIDENCE.md](TASK_006_PACKAGE_3R_FINAL_INDEPENDENT_EVIDENCE.md), with raw logs and probes in [task006_package3r_final_review_evidence/](task006_package3r_final_review_evidence/).

## Verdict: **PASS WITH CONDITIONS**

All four Medium findings from the Package 3 review (M-1 to M-4) are fixed. I verified each one live, with my own probes, outside pytest.

There are no Critical, High or Medium findings, and no regression against Packages 1–2T or the canonical scientific results.

**The one condition is documentation only.** Four Low findings from the Package 3 review (L-2 to L-5) and the durability note I-3 appear in no risk register, report or progress file. They have not been fixed, and they have not been marked closed: they have simply dropped out of the record. Record them as open, deferred or accepted residual risks before the commit (finding **N-L1**).

| # | Item | Result |
|---|---|---|
| M-1 | Monotonic validation write-back for reloaded, evicted and concurrently compared jobs | **Fixed, verified live** |
| M-2 | Real uvicorn logging, handler, duplicates and exception safety | **Fixed, verified live** |
| M-3 | Truthful frontend status during network loss, restart, failure and reconnect | **Fixed, verified live in a real browser** |
| M-4 | Genuine Windows graceful shutdown vs hard-kill crash recovery | **Fixed, verified live** |
| L-1 / R-12 | Native hang: lifespan wait is bounded, process exit is not | **Documented in R-12; behaviour re-confirmed** |
| L-2 to L-5, I-3 | Earlier Low and Info findings | **Still present in code; not registered (N-L1)** |
| D-10, D-15/U8 | Idempotency, job list | **Still deferred, correctly labelled** |

---

## 1. Governance

| Check | Result |
|---|---|
| Branch / HEAD | `master` @ `cd6a6761eace95bb5b6d8d373cbe0075b6ee3335`, unchanged. No stash, no new commit, no push, no branch switch |
| PDF SHA-256 | `7011a8e7fc28b11e97426488b4785c0573d0dce86ccd58a3bd3d43033b7a35cf`, unchanged |
| Protected paths | `git diff --stat cd6a676 -- src/thermosim/{physics,pinn,reference,parallel} experiments docs` is empty, and `git status` shows nothing under them |
| `runs/` in the repository | Absent. Every probe used scratch `runs_dir` folders |
| Deployment / Package 4 | None observed |

---

## 2. M-1: monotonic validation write-back (fixed)

**Code** ([services.py:2192-2318](../src/thermosim/backend/services.py#L2192)):
- A shared `_monotonic_compare_outcome` now serves both kinds of job. In-memory jobs are updated through `self._jobs`. Reloaded and evicted jobs are updated by re-reading `self.store.get(sim_id)` inside `_jobs_lock`.
- SQLite enforces sticky-fail independently ([store.py:252](../src/thermosim/backend/store.py#L252)): `WHERE ... status='completed' AND validation_status != 'fail'`.
- The compare response's `job_*` fields come from the state that was actually stored.

**Live probe** (`probe_m1.py`; it forces a compare-time outcome without touching scientific code):

| Scenario | Before | Compare | `/status` and `/metadata` afterwards | Later passing compare |
|---|---|---|---|---|
| In memory | pass_with_limitations | fail | fail / validated False | stays fail |
| **After restart (reloaded)** | pass_with_limitations | fail | **fail / False** (was pass_with_limitations in the Package 3 review) | stays fail |
| **Memory-evicted** (`max_stored_jobs=3`, not in `_jobs`) | pass_with_limitations | fail | **fail / False** | — |
| Upgrade attempt after reload | pass_with_limitations | pass | pass_with_limitations (no upgrade) | — |
| **6 concurrent compares, barrier-gated, on a reloaded job** (5 pass, 1 fail) | pass_with_limitations | mixed | final **fail**; every response after the fail reports `fail` | — |
| Direct `JobStore.update_validation(pass)` on a failed row | fail | — | stays **fail** (SQL guard) | — |

With the default `max_concurrent_compares=2`, 4 of the 6 concurrent compares on a reloaded job got `429 too_many_compares`, so admission still applies to reloaded jobs.

---

## 3. M-2: real uvicorn logging (fixed)

**Code** ([app.py:24-35](../src/thermosim/backend/app.py#L24)): `_configure_backend_logging` attaches one tagged `StreamHandler` to `thermosim.backend`. It does so only when neither that logger nor root already has a `StreamHandler`, and it keeps `propagate=True` so `caplog` still works. The lifespan adds `backend_shutdown_started/completed` events.

**Live evidence:**
- **Real uvicorn subprocess** (`probe_live.log`): every event appears exactly once:
  - `backend_startup`, `job_submitted`, `job_started`
  - `backend_shutdown_started`, `shutdown_started`, `job_interrupted`, `shutdown_completed`, `backend_shutdown_completed`

  In the Package 3 review, only one WARNING line reached the log.
- **Duplicate prevention** (`probe_m2.py`, 3 consecutive app lifespans in one process):
  - Plain host: 1 handler on `thermosim.backend`, `backend_startup` printed 3 times (once per lifespan, not multiplied).
  - Root already configured with `basicConfig`: 0 handlers attached; records go through root once each.
- **Exception safety:** an injected `RuntimeError("C:\secret\path\leak.txt")` in a route produced HTTP 500 `{"code":"internal_server_error","details":"RuntimeError"}` to the client. The traceback, including the path, went to the server log only, logged once.

Residual edge case (Info, N-I2): if a host configures root logging *after* the first lifespan, records print twice. This does not happen under uvicorn or pytest as used here.

---

## 4. M-3: truthful frontend status (fixed)

**Code:**
- The `"failed"` fabrication is gone. A separate `pollingState` (`idle`, `polling`, `reconnecting`, `unavailable`) carries connection state, and `activeJob.status` keeps the last confirmed server state ([App.tsx:342](../frontend/src/App.tsx#L342)).
- Retries back off over 11 attempts, about 31.75 s in total ([App.tsx:23](../frontend/src/App.tsx#L23)). After that, a health probe re-runs every 2.5 s and is generation-guarded.
- The red chip is shown only for real backend `failed`. Reconnecting and unavailable states get neutral amber and slate chips ([SimulationWorkspace.tsx:459-490](../frontend/src/components/SimulationWorkspace.tsx#L459)). The Overview shows `<status> (unavailable)`.
- `stopPolling` increments the poll generation, aborts in-flight fetches and clears both timers, so stale responses and stale recovery probes are dropped.

**Live evidence** (real Edge browser, vite preview, real uvicorn; UI sampled every 250 ms; `probe_m3.log`):

| Scenario | What the UI showed | Truthful? |
|---|---|---|
| A. Graceful backend restart during training (≈3 s down + 5.5 s boot) | `reconnecting 2/11 → 6/11 (last confirmed: running/training_pinn)`. Red `failed` appeared only after the restarted backend reported the job's persisted `job_interrupted` | Yes: the failure is real, recorded by the backend at shutdown |
| B. Hard kill, backend away 45 s (longer than the 31.75 s budget) | `reconnecting 1/11 → 11/11`, then `status unavailable (last confirmed: running/training_pinn)` with Run enabled and a `Check status` button. No red chip at any point. When the backend returned, it auto-resumed and showed the real `failed` (crash recovery `recovered_interrupted=1`) | Yes |
| C. Status requests dropped 6 s while the job **completes on the backend during the outage** | `reconnecting 1/11 → 5/11`, then reconnected, loaded the completed results and switched to the Results tab | Yes |
| Genuine failure | Covered by A and B (real backend `failed` rows) and by `test_package3_frontend_polling` (`execution_failed`) | Yes |

The 3R test `test_m3_frontend_truthful_polling_restart_20s_failure_reconnect_and_run_switch` passed in my targeted run. It covers a 20.5 s real-uvicorn outage and a run-switch stale-response guard.

---

## 5. M-4: graceful shutdown vs hard kill (fixed)

**Code:**
- `ManagedProcess.graceful_stop()` ([_e2e_support.py:215](../tests/_e2e_support.py#L215)) sends `CTRL_BREAK_EVENT` to a `CREATE_NEW_PROCESS_GROUP` child and waits. It kills the process only if the wait times out, and records `graceful_timed_out`.
- `test_u5_live_uvicorn_subprocess_shutdown_prompt_and_clean` now:
  - asserts `graceful_timed_out` is False and that the process exited within 10 s;
  - asserts the shutdown log lines;
  - asserts the `index.db` row reads `failed/interrupted/job_interrupted` *before* restart;
  - asserts `recovered_interrupted_jobs == 0` after restart.

  Hard-kill recovery stays in a separate test, `test_u7b_hard_crash_recovery_marks_running_job_interrupted`.

**Independent live evidence:**
- **Graceful** (`probe_live.log`):
  - CTRL_BREAK with a running training job: exited in 1.97 s, with log lines through `Application shutdown complete` and `Finished server process`.
  - DB row `failed/interrupted/job_interrupted`; restart reported `recovered_interrupted_jobs=0`.
- **Hard kill** (probe_m3 B): `TerminateProcess` left the row `running`. The next start logged `store_recovery recovered_interrupted=1`, and the job read `failed/interrupted`.

The two paths are now genuinely different and each is evidenced.

Note (Info, N-I3): after a graceful CTRL_BREAK the exit code is **3**, not 0. uvicorn re-raises SIGBREAK and the Windows C runtime's default action exits with 3. A supervisor that treats any non-zero code as a crash would misread a clean shutdown.

---

## 6. Other adversarial areas

| Area | Result |
|---|---|
| SQLite durability and crash consistency | `probe_race`: 120 jobs with random cancel timing and concurrent pollers. 0 invariant violations, 0 stray result files. A second open in the same process is refused (lock), reopen after close works, and a garbage `index.db` fails startup with `DatabaseError` and releases the lock. Hard kill → recovered on restart (§5) |
| Shutdown with a non-cooperative native call | `probe_hang`: lifespan exit 1.04 s (grace 1.0 s), but the process stayed alive until the 15 s stub returned, and the DB row stayed `running` (recovered next start). Matches the updated R-12 / L-1 wording |
| Compare admission and slot release | `probe_cmp`: disconnecting clients keep their slots until the solver finishes (2 in flight); 4 more get 429; peak concurrency 2 = limit; slots released to 0 afterwards |
| GPU lock and cancellation | Unchanged by 3R (no diff in `_gpu`). Covered by `test_reliability_abort.py` (passing) and the 3R `probe_baseline` §5 (cancel 0.05 s) |
| Frontend generation guards / stale polling | `stopPolling` bumps the generation, aborts the fetch and clears the poll and recovery timers. The health probe captures the generation *after* `stopPolling`. The response check includes `st.simulation_id === simId`. The 3R test's run-switch case passes |
| Scientific provenance, six canonical cases | `probe_sixcase.py` on `cd6a676` and on 3R: **byte-identical output** for all 12 runs. Field hashes, checkpoint sha256, compare metrics, validation status before and after compare, and `reference_quality_kind` all match. `Case-1C` PINN is `checkpoint_unavailable` on both (pre-existing) |
| Compatibility with Packages 1–2T | Full suite (§7). Health fields are additive only; there is no API contract removal |
| Windows process and lock handling | `msvcrt` store lock refusal works (probe_race). Graceful vs hard stop (§5). No orphan processes after any probe: only the user's unrelated `python.exe` pid 41084 remained |

---

## 7. Independent test and build runs

| Run | Result |
|---|---|
| Targeted Package 3/3R tests (9 files) | **50 passed in 150.28 s** |
| Full suite, project venv `.venv\Scripts\python.exe` (run alone) | **157 passed in 413.14 s, rc 0** |
| Full suite, system `python` without the venv (first attempt) | 153 passed, 4 failed, all because subprocess-spawning tests hit `ModuleNotFoundError: No module named 'thermosim'` (wrong interpreter, not a defect). The 3R report also uses the venv. Kept in `full_suite.log` for transparency |
| `npx tsc --noEmit` | rc 0 |
| `vite build --outDir <scratch>` | rc 0, built in 23.66 s; the 5.19 MB chunk warning predates this package (I-4) |

---

## 8. Findings

### N-L1 (Low): Package 3 review Lows L-2 to L-5 and I-3 are untracked
**Evidence:** `grep` across `TASK_006_PACKAGE_3_RISK_REGISTER.md`, `TASK_006_GAP_AND_RISK_REGISTER.md`, the 3R reports, `PROGRESS.md` and `README.md` finds no entry for them. (The `L-2`/`L-3`/`L-4` IDs in the gap register belong to *Package 2S*.) All of them are still present in the code:
- **L-2:** compare on a reloaded job re-runs full admission (`services.py:1738`, `_resolve_problem_and_validate`).
- **L-3:** importing the package runs `from_env`. `THERMOSIM_MAX_WORKERS=abc` makes even `from thermosim.backend.store import JobStore` fail with `ValueError` (re-run).
- **L-4:** the store is opened before `BackendRuntime` and the manager are built, outside the `try` ([app.py:47-62](../src/thermosim/backend/app.py#L47)), so a failure there leaks the store lock until process exit. `torch.set_num_threads` is still process-global.
- **L-5:** `JobStore.evict` unlinks result files before the transaction commits.
- **I-3:** `synchronous=NORMAL` can lose the last transactions on power loss.

None is marked closed, but none is recorded either, which the brief forbids in spirit.
**Action (the closing condition):** add L-2 to L-5 and I-3 to `TASK_006_PACKAGE_3_RISK_REGISTER.md` as open, deferred or accepted, each with an owner or target package.

### N-I1 (Info): the unavailable banner can show a misleading cause
Behind the vite proxy, a down backend shows as `(http_error): Request failed with HTTP 500`. The state is truthful (unavailable, last status kept); only the cause wording is misleading. Consider wording it as "backend unreachable" when a 5xx comes from a proxy.

### N-I2 (Info): handler duplication edge case
See §3. Output prints twice only if root logging is configured after the first lifespan. Not reachable in the shipped launch paths.

### N-I3 (Info): graceful exit code is 3 on Windows
See §5. Document it for any supervisor or service wrapper.

### N-I4 (Info): 3R report wording on canonical statuses
The 3R evidence lists `Case-0 pass` and `Case-1B pass`. The API returns `pass_with_limitations` for the default PINN runs on **both** `cd6a676` and 3R. The 3R figures come from the canonical metrics files, not the API. This is not a regression, but the reports should name their source.

### Still deferred (correctly labelled)
- **D-10:** idempotency.
- **D-15/U8:** job list.
- **R-12:** native-hang process exit; accepted Medium with the L-1 caveat.

**I-4:** the bundle size predates this package.

---

## 9. Closure statement

Package 3R closes M-1 to M-4 with live evidence that does not depend on pytest assertions. No Critical, High or Medium finding remains.

The package can be committed once N-L1 is resolved by registering the untracked Lows. That is a documentation edit to the risk register and needs no code change. Commit, push and Package 4 remain the owner's decisions; this review performed none of them.
