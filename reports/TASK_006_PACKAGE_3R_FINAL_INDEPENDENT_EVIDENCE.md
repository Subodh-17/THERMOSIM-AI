# TASK 006 — Package 3R Final Independent Verification: Evidence

**Date:** 2026-12-16. Companion to [TASK_006_PACKAGE_3R_FINAL_INDEPENDENT_REVIEW.md](TASK_006_PACKAGE_3R_FINAL_INDEPENDENT_REVIEW.md).

**Location of raw logs and probe scripts:** [task006_package3r_final_review_evidence/](task006_package3r_final_review_evidence/). Probes ran from the session scratchpad against scratch `runs_dir` folders; nothing was written to `runs/` or to canonical outputs.

**Environment:**
- Windows 11, Python 3.11, FastAPI 0.141.1, uvicorn 0.52.4, torch 2.14.0+cu130.
- Edge via Playwright.
- An unrelated user process (pid 41084) was left untouched.

## E-1 Governance

```
branch: master   HEAD: cd6a6761eace95bb5b6d8d373cbe0075b6ee3335   stash: none
PDF sha256: 7011a8e7fc28b11e97426488b4785c0573d0dce86ccd58a3bd3d43033b7a35cf
git diff --stat cd6a676 -- src/thermosim/{physics,pinn,reference,parallel} experiments docs  -> (empty)
git status --short on the same paths -> (empty)
runs/ -> No such file or directory
git diff --stat cd6a676 -> 18 files changed, 1432 insertions(+), 265 deletions(-)
```

## E-2 M-1 (`probe_m1.py` → `probe_m1.log`)

The probe monkeypatches `build_validation_assessment` only when `live_compare_rel_l2` is passed, which is the compare path, to force a pass or fail outcome. The scientific code is untouched.

```
1 in-memory   : before ('pass_with_limitations', True) | compare(fail) -> ('fail','fail',False) | /status ('fail',False) | /metadata ('fail',False)
              : then compare(pass) -> ('pass','fail',False) | /status ('fail',False)
2 restarted   : before ('pass_with_limitations', True) | compare(fail) -> ('fail','fail',False) | /status ('fail',False) | /metadata ('fail',False)
              : then compare(pass) -> ('pass','fail',False) | /status ('fail',False)
  upgrade try : before ('pass_with_limitations', True) | compare(pass) -> ('pass','pass_with_limitations',True) | /status ('pass_with_limitations',True)
3 concurrent  : responses [(pass,pwl),(pass,pwl),(pass,pwl),(fail,fail),(pass,fail),(pass,fail)] | final /status ('fail',False) /metadata ('fail',False)
4 mem-evicted : in memory? False | compare(fail) -> ('fail','fail',False) | /status ('fail',False)
5 DB guard    : direct update_validation(pass) on failed row -> fail
```

Tuple formats:
- compare tuple = (compare-time assessment, `job_validation_status`, `job_scientifically_validated`);
- `/status` tuple = (`validation_status`, `scientifically_validated`).

Code read:
- `services.py:2192-2318`: shared `_monotonic_compare_outcome`, store re-read under `_jobs_lock`;
- `store.py:252`: SQL sticky-fail guard.

## E-3 M-2

**Real uvicorn** (`probe_live.log`):

```
thermosim.backend events in uvicorn log (event -> count): {'backend_startup': 1, 'job_submitted': 1, 'job_started': 1,
 'backend_shutdown_started': 1, 'shutdown_started': 1, 'job_interrupted': 1, 'shutdown_completed': 1, 'backend_shutdown_completed': 1}
raw lines lacking the handler format but naming an event: []
```

**In-process lifespans** (`probe_m2.py` → `m2_plain.log`, `m2_root.log`; 3 lifespans each):

```
plain: backend_startup lines=3, unhandled_exception lines=1 | handlers_on_thermosim.backend=1 root_handlers=0 propagate=True
root : backend_startup lines=3 (via ROOT formatter), unhandled_exception lines=1 | handlers_on_thermosim.backend=0 root_handlers=1
client response to injected RuntimeError("C:\secret\path\leak.txt"):
  500 {'error': {'code': 'internal_server_error', 'message': 'An unexpected internal server error occurred.', 'details': 'RuntimeError'}}
secret path present only in the server-side traceback (2 lines), never in the response
```

## E-4 M-3 (`probe_m3.py`, `probe_m3c.py` → `probe_m3.log`, `m3c_backend.log`)

Setup:
- real Edge (headless), `vite preview` on the isolated build, real uvicorn subprocess (`THERMOSIM_RUNS_DIR` = scratch);
- UI sampled every 250 ms; a line is logged on every change.

**A. Graceful restart:**
- reconnecting 2/11 → 6/11, then red `failed`.
- The red `failed` came only from the backend's persisted `job_interrupted`; the backend log shows `job_interrupted job_id=256c94d7ad944bbf` at 00:49:16.

**B. Hard kill + 45 s outage:**
- reconnecting 1/11 → 11/11 from t+0.3 s to t+28.1 s.
- t+32.1 s: `status unavailable (last confirmed: running/training_pinn)`, Run enabled, 2 × `Check status`.
- t+52.1 s: auto-resume.
- t+52.4 s: the real `failed`. Backend log: `store_recovery recovered_interrupted=1` at 00:50:19.
- No red chip at any sample before the backend answered.

**C. Status requests aborted 6 s (5 aborts):**
- reconnecting 1/11 → 5/11;
- t+8.2 s: reconnected, Results tab active (`aria-current=page`);
- backend `job_completed job_id=9151cad5d3024670` at 00:53:20.134, inside the outage.

The first `probe_m3.py` run's stage C/D aborted on a probe bug: the UI correctly switches to Results on completion, which hid the Run button. Stage C was re-run correctly as `probe_m3c.py`. Real-failure rendering is evidenced by A and B and by the passing 3R `test_package3_frontend_polling.py`.

## E-5 M-4 (`probe_live.log` and probe_m3 B)

**Graceful (CTRL_BREAK_EVENT on CREATE_NEW_PROCESS_GROUP):**

```
graceful CTRL_BREAK with running training: process exited rc=3 after 1.97s
DB row after graceful shutdown: ('failed', 'interrupted', '{"code":"job_interrupted",...}')
uvicorn: Shutting down / Waiting for application shutdown / ... / Application shutdown complete / Finished server process
restart healthy after 5.38s; health.recovered_interrupted_jobs=0 store=ok; job -> failed/interrupted/job_interrupted
cold starts: 5.60 s, 5.41 s, 5.41 s
```

**Hard kill (TerminateProcess):** the row was left `running`. The next start logged `store_recovery recovered_interrupted=1 orphans_removed=0`.

Graceful exit code 3 is the C runtime's default for a re-raised SIGBREAK.

## E-6 Re-run of the Package 3 review probes (logs in `probe_hang.log`, `probe_cmp.log`, `probe_race.log`)

```
probe_hang: lifespan exit after 1.04s (grace 1.0s); script end reached at 1.08s;
            stub stage finished at +15 s (job_failed logged), process lived until then; index.db row: ('running','solving_reference')
probe_cmp : round 1 clients give up after 0.5 s -> compares_in_flight=2, solver threads still running=2
            round 2: [429, 429, 429, 429], peak concurrent solver threads=2 (limit 2); released: compares_in_flight=0
probe_race: jobs: 120 statuses: {'completed': 109, 'cancelled': 11} | poll non-200: 0 | invariant violations: [] 0
            stray files in results/: [] | second open in same process: refused | reopen after close: ok
            garbage index.db: startup fails -> DatabaseError; lock released after failed open
```

## E-7 Six canonical cases, cd6a676 vs 3R (`probe_sixcase.py` → `six_base.log`, `six_3r.log`)

`diff six_base.log six_3r.log` → **IDENTICAL** across 12 runs (6 cases × {pinn_pretrained, reference} + compare each).

| Case | PINN (status / validation / validated / after compare) | Checkpoint sha256 prefix | Reference kind |
|---|---|---|---|
| Case-0 | completed / pass_with_limitations / True / pass_with_limitations | ad97c249596f86f7 | analytical_exact |
| Case-1A | completed / pass_with_limitations / True / pass_with_limitations | 19023c61bb93d593 | analytical_exact |
| Case-1B | completed / pass_with_limitations / True / pass_with_limitations | 281d1f6f46f0c331 | analytical_exact |
| Case-1C | `checkpoint_unavailable` (both base and 3R) | — | analytical_exact |
| Case-2A | completed / pass_with_limitations / True / pass_with_limitations | 4f3faa2575fb99dd | analytical_exact |
| Case-2B | completed / pass_with_limitations / True / pass_with_limitations | 67861bf81e55c8f6 | coarse_on_grid_cn |

## E-8 Low and deferred risk inventory

```
grep "L-2|L-3|L-4|L-5|I-3|synchronous" over the Package 3 risk register, the gap register, the 3R reports, PROGRESS.md and README.md
-> no Package 3 L-2..L-5 / I-3 entry
   (gap register L-2/L-3/L-4 are Package 2S items; R-13 'synchronous npz write' is unrelated)
R-12 row: "...Python interpreter process exit is NOT bounded while non-daemon executor threads remain stuck in native code (L-1)..."
D-10: Deferred | D-15: Deferred (not in scope) | OD-6 / U8: Deferred
```

Live re-checks:
- **L-3:** `THERMOSIM_MAX_WORKERS=abc python -c "from thermosim.backend.store import JobStore"` → `ValueError: THERMOSIM_MAX_WORKERS must be an integer >= 1, got 'abc'.`
- **L-5:** `store.evict` still unlinks result files before the transaction commits.
- **L-2:** `_load_completed_snapshot` still calls `_resolve_problem_and_validate` at `services.py:1738`.
- **L-4:** `app.py:47-62` still opens the store before building the runtime, outside the `try`.

## E-9 Tests and build

```
targeted (9 files: test_reliability_{abort,compare_admission,logging,persistence,settings,shutdown,wait}.py, test_store.py,
          test_package3_frontend_polling.py): 50 passed in 150.28s (0:02:30)   -> targeted.log
full suite, .venv\Scripts\python.exe, alone: 157 passed in 413.14s (0:06:53), rc=0   -> full_suite_venv.log
full suite, system python (no venv; first attempt): 4 failed, 153 passed in 571.41s -> full_suite.log
   failures = test_uvicorn_live_server_startup_and_health, test_frontend_real_backend_e2e_and_visual_qa,
   test_package2r_frontend_badges_polling_race_and_csv_provenance, test_empty_shard_weighted_loss_no_nan_and_cli_happy_path;
   all from child processes failing with "ModuleNotFoundError: No module named 'thermosim'" (interpreter without the
   editable install). Environmental; all four pass under the project venv.
post-run: HEAD cd6a676, 18 tracked modified files (unchanged), only the user's python pid 41084 running
npx tsc --noEmit: rc=0
vite build --outDir <scratch>/vite_out --emptyOutDir: "✓ built in 23.66s", rc=0 (chunk >500 kB warning, pre-existing)
git status --short frontend -> only the 5 expected modified source files (no dist/ change)
```
