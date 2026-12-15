# TASK 006 — Package 3: Final Independent Review

**Reviewed:** the uncommitted Package 3 working tree on `master`, compared against `cd6a676`. It covers units U1, U2, U3, U4, U5, U6, U7a, U7b, U7c, U9 and U10.

**Reviewer mode:**
- Adversarial and independent. I fixed nothing and did not modify any implementation, test or configuration file. I made no commit, push or deployment.
- All probes ran against scratch directories or temp `runs_dir`s.
- Evidence is in [`TASK_006_PACKAGE_3_FINAL_INDEPENDENT_EVIDENCE.md`](TASK_006_PACKAGE_3_FINAL_INDEPENDENT_EVIDENCE.md). Probe scripts and logs are in [`task006_package3_final_review_evidence/`](task006_package3_final_review_evidence/).

## Verdict: **PASS WITH CONDITIONS**

- **No Critical or High findings, so commit is not blocked.**
- **Four Medium findings** (M-1 to M-4) must be fixed, or explicitly accepted with a documented reason, before commit.
  - M-1 is a dormant regression of a Package 2R safety property.
  - M-3 breaks the brief's UI/UX requirement ("polling failures do not create misleading status displays").
  - I recommend fixing both, not accepting them.
  - M-2 and M-4 mean the evidence for "closed (verified)" status in the risk register does not actually prove that status.

## 1. What holds up under adversarial testing

| Area | Result | Evidence |
|---|---|---|
| Deadline inside training | A 1 s limit ended training in 1.11 s (baseline 27.5 s), classified `failed/simulation_timeout` | Rerun of the baseline probe, §3 |
| Running cancel | Training stops in 0.06 s; reference solve stops in 1.24 s while the machine was loaded | §2 |
| GPU-wait cancel | 0.06 s (baseline 75 s); the worker is freed | §5 |
| Client wait timeout | The HTTP call returns `running` after 1.01 s. The job is **not** cancelled; it ends through its own deadline as `simulation_timeout`, not as a misattributed cancel | §3 |
| Compare admission | Beyond 2 concurrent compares, requests get 429. **A client disconnecting does not release the slot early:** the solver threads were still running, so the slots stayed held and the limit was never exceeded. An exception releases the slot | `probe_cmp`, U4 tests |
| Lifecycle atomicity | 120 jobs, 60 % cancelled at random times, 4 concurrent pollers, persistence on. **0 invariant violations:** memory matches the DB; every completed job has a file with a matching hash; cancelled jobs leave no file; no stray or `.tmp` files; 0 non-200 polls | `probe_race` |
| Graceful shutdown (real uvicorn, CTRL_BREAK) | Exits in 2.30 s with training running. The lifespan writes `failed/interrupted/job_interrupted`; on restart, `recovered_interrupted_jobs=0` | `probe_live` |
| Crash recovery | A hard kill leads to `failed/interrupted/job_interrupted` on restart (U7b test, rerun) | targeted tests |
| SQLite and lock | A second open in the same process is refused. Reopen after close works. A garbage `index.db` fails closed, and the lock is released after the failed open. 8×200 concurrent transitions pass (U7a) | `probe_race`, U7a |
| Results integrity | A flipped byte gives 409 `simulation_results_corrupt`. An `OSError` during the write leaves no orphan file. Eviction gives 410 for results while status still returns 200 | U7c tests, §8 rerun |
| Restart | Status 200 `completed`; fields bit-identical; compare metrics identical for the canonical cases | §7 rerun, U7c test |
| Sanitized errors | No `str(exc)` reaches the client; the traceback is logged | U1 tests, `probe_hang` stderr |
| Configuration | Strict environment validation; persistence off for `BackendSettings()`, on for the module-level `app`; every live-server test sets an isolated `THERMOSIM_RUNS_DIR` (guard test) | U6 tests |
| Scientific parity | 83 real compares across Case-0 through Case-2B × modes × resolutions × solvers. No crashes, and none changed the job's validation. The six canonical cases keep their statuses (U10) | `probe_prov_real` |
| Performance | No material regression. In an interleaved A/B against `cd6a676`, inference and reference times are identical; `train300` differs by about ±5 %, within noise. The 4× slowdown in the probe rerun came from an unrelated application (`osdagbridge_desktop`) loading the machine | `ab.py`, `ab2.py` |
| Governance | Branch `master`; HEAD `cd6a676`; PDF SHA-256 unchanged; no changes under `physics/`, `pinn/`, `reference/`, `parallel/`, `experiments/` or checkpoints; no `runs/` in the repository; no commit | §Governance in the evidence report |

## 2. Findings

### M-1 (Medium): compare skips the validation write-back for jobs reloaded from the store

**What happens:**
- `compare_with_reference` applies the Package 2R/2S monotonic write-back only when the job is still in `self._jobs` (`services.py` ≈ 2195–2255).
- A job loaded from the store keeps its old validation. This applies after a restart, and **also after memory eviction in a running process with no restart**.
- Memory eviction (`max_stored_jobs`, counting failed and cancelled jobs too) runs before store-result eviction, so completed jobs with stored results fall into this path during normal long use.

**Reproduction:** `probe_prov.py` forces the compare-side assessment to `fail`. With the job in memory, `/status` becomes `fail`. With the job reloaded or evicted from memory:
- the compare response says `validation_assessment.overall_status=fail`;
- `job_validation_status` stays `pass_with_limitations`;
- `/status` keeps `scientifically_validated=True`.

**Dormant:** none of 83 real compares changes validation, so canonical data does not trigger it today. It is a regression of a safety property that an earlier package rated Blocker.

**Recommended fix:**
- Apply the same monotonic rule in the reload branch and persist it with a conditional `UPDATE`: never upgrade, and a fail is sticky.
- Add a test that forces a failing compare on a job loaded from the store, both after restart and after memory eviction.

### M-2 (Medium): lifecycle logs at INFO level are not emitted under uvicorn

**What happens:**
- Nothing attaches a handler to `thermosim.backend`.
- uvicorn configures only its own loggers, so records reach Python's last-resort handler, which prints WARNING and above only.
- In a real uvicorn run, the log contained **1** backend line (`job_interrupted`, a WARNING). It had no `backend_startup`, `job_submitted`, `job_started`, `job_completed`, `compare_*` or `shutdown_*` lines.
- The U1 tests use `caplog`, which captures records whether or not a handler exists. The risk register therefore marks D-07 "Closed (verified)" when, in deployment, it is only partly closed.

**Recommended fix:**
- At startup, attach a `StreamHandler` with a timestamp and level format if the logger has none, or ship a uvicorn `--log-config`.
- Add a subprocess test that asserts `job_submitted` appears in uvicorn's output.

### M-3 (Medium): polling failure shows a made-up "failed" status, and the retry window is shorter than a real restart

**Made-up status:**
- After a 4xx error, or after 5 retries, `pollJobStatus` writes `status: "failed"`, `stage: "polling_interrupted"`, `validation_status: "fail"` into `activeJob` (`App.tsx:276–288`).
- The workspace then shows a red **"Job <id>: failed"** chip (`SimulationWorkspace.tsx:432–443`), although the backend status is unknown and the job may still be running.
- Only the Recent Runs list says "Status Unknown". This is the misleading display the brief forbids.

**Short retry window:**
- The retry schedule `[250, 500, 1000, 1500, 2000]` ms gives up after about 5.25 s.
- A measured backend restart, from process start to healthy, takes **5.9–20.3 s** (`probe_live`; importing `thermosim.backend` alone took 19 s cold).
- A real restart therefore ends in the made-up "failed" state instead of the `job_interrupted` result that U9 was meant to reach. The U9 test only simulates 503s using route interception.
- No control is offered to resume polling.

**Recommended fix:**
- Keep the last known server status and add a distinct, neutral "Status unknown — polling stopped" state with a **Check status** action.
- For network or 5xx errors, retry over at least about 30 s, or until `/health` responds.
- Add a Playwright test against a real restart.

### M-4 (Medium): the "live graceful shutdown" test hard-kills the server

**What happens:**
- `test_u5_live_uvicorn_subprocess_shutdown_prompt_and_clean` calls `ManagedProcess.stop()`, which uses `psutil.terminate()`. On Windows that is `TerminateProcess`, a hard kill. The lifespan never runs.
- The test would pass at `cd6a676`. The U5 red phase excluded it with `-k "not live_uvicorn"`.
- The U5 evidence's claim that it "stops a live uvicorn subprocess" therefore gives no evidence for graceful shutdown.
- The behaviour itself is correct: my CTRL_BREAK probe gave 2.30 s and a DB row with `job_interrupted` written by the lifespan.

**Recommended fix:**
- Start the server with `CREATE_NEW_PROCESS_GROUP` and send `CTRL_BREAK_EVENT`.
- Assert that the row is `job_interrupted` before restarting, and that `recovered_interrupted_jobs == 0` after restarting.

### Low

- **L-1: a native-call hang bounds the lifespan but not process exit.**
  - With a stub that ignores abort for 15 s and `shutdown_grace_s=1`, the lifespan ended after 1.05 s.
  - The interpreter then waited for the non-daemon executor thread, so the process exited about 15 s later.
  - The DB row stayed `running` and is recovered on the next start.
  - The store lock is released while the old process is still alive. The late writes are self-correcting: the npz is unlinked when the transition to the closed store fails.
  - R-12 should say that process exit is not bounded, and that an operator must kill a hung process.
- **L-2: compare on a reloaded job re-runs full admission.** It calls `_resolve_problem_and_validate(request_json)`, so a CUDA job compared after a CPU-only restart, a missing checkpoint, or tighter caps in the environment gives a 422 (`cuda_unavailable` and similar). Rebuild the `ProblemSpec` without resource admission.
- **L-3: importing the package has a side effect.**
  - `thermosim/backend/__init__.py` imports `.app`, which runs `create_app(BackendSettings.from_env())` at import time.
  - An invalid `THERMOSIM_*` value or a relocated outputs directory then breaks `from thermosim.backend import create_app` for tests and tools; this was reproduced with `THERMOSIM_MAX_WORKERS=abc`.
  - Fix with a uvicorn `--factory` or lazy construction.
- **L-4: lifespan details.**
  - The store is opened before `BackendRuntime` and `SimulationManager` are constructed. A failure there leaves the lock held until the process exits.
  - `torch.set_num_threads` is process-global and stays in effect after the app shuts down.
- **L-5: eviction ordering.** `JobStore.evict` unlinks result files before the DB transaction commits. If the commit fails, the row still points to a deleted file. This fails closed (409 corrupt) and is never served wrongly.

### Info

- **I-1:** D-10 (idempotency) remains deferred and is acceptable: the UI disables resubmission and the queue cap applies.
- **I-2:** D-15 (U8 job list) remains deferred. As a result, a client that loses its React state cannot find jobs again after a restart. Documented and acceptable.
- **I-3:** `synchronous=NORMAL` in WAL mode can lose the last transactions on **power loss**, but not on a process crash. The write order (npz fsync before the row) together with recovery keeps the result consistent, ending in `job_interrupted`.
- **I-4:** The 5.19 MB JS bundle predates this package and is not Package 3 scope.

## 3. Deferred risks re-checked

| Risk | Status |
|---|---|
| Native-call hang (R-12) | Accepted. Behaviour measured (L-1); the documentation needs the process-exit caveat |
| Idempotency (D-10) | Deferred; acceptable |
| Job list (D-15/U8) | Deferred; acceptable. It limits end-to-end recovery after both a browser reload and a backend restart |

## 4. Conditions for commit

1. Fix M-1 (recommended) or accept it in writing as a dormant regression of the 2R write-back.
2. Fix M-3. UI/UX requirement in the brief.
3. Fix M-2 and M-4, or downgrade D-07 and the U5 evidence in the risk register from "Closed (verified)" to what is actually proven.
4. Update R-12 per L-1. The other Lows are optional.

## 5. Verification summary

| Check | Result |
|---|---|
| Targeted Package 3 tests (9 files) | **47 passed** in 76.8 s |
| Full suite, run alone | **154 passed** in 348.5 s, rc 0 |
| TypeScript (`tsc --noEmit`) | rc 0 |
| Production build (`vite build`, written to a scratch output directory) | rc 0. The only warning is the existing one about chunks over 500 kB |
| Governance | Clean (evidence report §1) |
