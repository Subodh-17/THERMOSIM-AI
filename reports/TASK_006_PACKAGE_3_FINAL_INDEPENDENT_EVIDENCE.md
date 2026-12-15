# TASK 006 — Package 3: Final Independent Evidence

This report supports [`TASK_006_PACKAGE_3_FINAL_INDEPENDENT_REVIEW.md`](TASK_006_PACKAGE_3_FINAL_INDEPENDENT_REVIEW.md).

Raw scripts and logs are in [`task006_package3_final_review_evidence/`](task006_package3_final_review_evidence/).

**How the probes ran:**
- Every probe used scratch or temporary `runs_dir`s under the session scratchpad.
- Canonical outputs were only read; nothing wrote to them.
- No probe ran at the same time as the full suite.

**Environment:**
- Windows 11, Python 3.11, torch 2.14.0+cu130, RTX 5070 Laptop GPU.
- **Note on load:** an unrelated user application (`osdagbridge_desktop`) and OneDrive sync were loading the machine during part of the probe window. The A/B timing in §6 separates that load from the code.

## 1. Governance

| Check | Result |
|---|---|
| Branch | `master` |
| HEAD | `cd6a676` (`cd6a6761eace95bb5b6d8d373cbe0075b6ee3335`) |
| PDF SHA-256 | `7011a8e7fc28b11e97426488b4785c0573d0dce86ccd58a3bd3d43033b7a35cf`, unchanged |
| `git diff --stat cd6a676 -- src/thermosim/{physics,pinn,reference,parallel} experiments docs` | empty (no changes) |
| Modified tracked files | 15: backend (5), frontend (3), test env-isolation edits (4), `README.md`, `PROGRESS.md`, the gap register |
| New files | `store.py`, 9 test files, Package 3 reports and the evidence directory |
| `runs/` in the repository | absent. No persistence data was written into the repository |
| Commit, push or deploy | none |
| Existing tests | Only `THERMOSIM_RUNS_DIR` environment lines were added. No assertion was weakened |

## 2. Re-running the baseline probe with persistence on (`probe_baseline_rerun.log`)

| § | Baseline (`cd6a676`) | Package 3 |
|---|---|---|
| 2 Cancel during training | 0.05 s | 0.06 s |
| 3 Timeout 1 s, training | 27.5 s, then discarded | **1.11 s** `failed/simulation_timeout` |
| 3 Wait timeout | job cancelled and misattributed | returns `running` at 1.01 s; the job ends `simulation_timeout` through its own deadline |
| 4 Compares while the run queue is full | 8 × 200 | `[200, 429]` |
| 5 Cancel while waiting on the GPU | 75 s | **0.06 s** |
| 6 Lifespan shutdown with training running | 25.3 s | **0.03 s** |
| 7 Restart | 404 | **200 completed** |
| 8 Evicted job | 404 | results **410**, status 200 |
| 9 Duplicate POST | two jobs | two jobs (D-10 deferred) |

§1 durations in this rerun were inflated by the external load. CPU max-config training reached the 120 s timeout, and CUDA training took 116 s. §6 shows this is not caused by the code.

## 3. Test verification (run independently)

| Run | Result |
|---|---|
| Targeted: the 7 `test_reliability_*.py` files, `test_store.py`, `test_package3_frontend_polling.py` | **47 passed** in 76.8 s (`targeted.log`) |
| Full suite, run alone: `python -m pytest -q --durations=15` | **154 passed** in 348.5 s, rc 0 (`full_suite.log`) |
| `npx tsc --noEmit` | rc 0 |
| `npx vite build`, output in scratch | rc 0. The only warning is the existing one about chunks over 500 kB |

## 4. Adversarial probes

| Probe | Question | Result |
|---|---|---|
| `probe_live.py` | Real uvicorn: **graceful** CTRL_BREAK while training runs | Exit rc 3 after **2.30 s**. DB row `('failed','interrupted', job_interrupted …)` written by the lifespan. Restart: `recovered_interrupted_jobs=0`, `store=ok`, job `failed/interrupted/job_interrupted` |
| `probe_live.py` | Are backend logs visible under uvicorn? | **1** `thermosim.backend` line in the uvicorn log: `job_interrupted`, a WARNING through the last-resort handler. No INFO lifecycle lines (M-2) |
| `probe_live.py` | Backend restart time, process start to healthy | 20.34 s, 18.68 s, 5.89 s, 6.04 s. All exceed the frontend retry window of about 5.25 s (M-3) |
| `probe_hang.py` | Stage that ignores abort for 15 s; `shutdown_grace_s=1` | Lifespan exit after **1.05 s**. Interpreter exit about 15 s later: `real 35.5 s` = 19.4 s import + 1.15 s + about 15 s join. DB row stays `running`, recovered on the next start (L-1) |
| `probe_cmp.py` | In-process uvicorn: compare clients disconnect after 0.5 s | After the disconnect, `compares_in_flight=2` and the solver threads were still running. The next 4 compares all got 429. Peak concurrent solvers was 2, so the limit held. Slots were released when the gate opened |
| `probe_prov.py` | Validation write-back from a compare (forced compare failure) | In memory: `/status` becomes `fail`. **After restart:** compare reports `fail`, but `job_validation_status=pass_with_limitations` and `/status` still `pass_with_limitations`, validated True. **After memory eviction with no restart:** the same (M-1) |
| `probe_prov_real.py` | Can real data trigger M-1? | 83 real compares (Case-0 to Case-2B × modes × resolutions × solvers); **0** changed the job's validation. M-1 is dormant |
| `probe_race.py` | 120 jobs, 60 % cancelled at random, 4 concurrent pollers, persistence on | Statuses 83 completed and 37 cancelled; 0 polls that were not 200; **0 invariant violations** (memory matches the DB; completed jobs have a file with a matching hash; cancelled or expired jobs have no file); no stray or `.tmp` files |
| `probe_race.py` | Store edge cases | Second open in the same process: refused. Reopen after close: works. Garbage `index.db`: `DatabaseError`, fails closed, and the lock is released afterwards |
| Import check | `THERMOSIM_MAX_WORKERS=abc` then `from thermosim.backend import create_app` | `ValueError` at import, because the package `__init__` builds the module-level app (L-3) |

## 5. Code-reading evidence

| Finding | Location |
|---|---|
| M-1 | `services.py:2194–2253`: the write-back runs only if `self._jobs.get(sim_id)` finds the job; otherwise the store snapshot is returned unchanged |
| M-2 | No `addHandler`, `basicConfig` or `dictConfig` anywhere in `src/thermosim/backend/`. `app.py` only calls `log.setLevel`. The U1 tests rely on `caplog` |
| M-3 | `App.tsx:201–202` sets the retry budget (5 tries, 250–2000 ms). `App.tsx:276–288` sets the made-up `status:"failed"`. `SimulationWorkspace.tsx:432–443` renders the red "Job <id>: failed" chip |
| M-4 | `tests/_e2e_support.py:170–185`: `stop()` calls `psutil.terminate()`, which is `TerminateProcess` on Windows. `TASK_006_PACKAGE_3_U5_TEST_REPORT.md:7`: the red phase ran with `-k "not live_uvicorn"` |
| L-2 | `_load_completed_snapshot(need_problem=True)` calls `_resolve_problem_and_validate(request_json)`, which can raise `cuda_unavailable`, `checkpoint_unavailable` or a cap error (`services.py:709–778`) |
| L-4 | `app.py` lifespan: `JobStore.open` runs before `BackendRuntime(cfg)` and `SimulationManager(...)`, with no close if either fails |
| L-5 | `store.py` `evict()` calls `unlink` inside `with self._conn:` before the commit |

## 6. Performance A/B (`ab.py`, `ab2.py`)

- **Method:** `git archive cd6a676 src` was extracted to scratch. The baseline and current code then ran alternately, in both orders, with the same workloads and the same `outputs_dir`.

| Workload | `cd6a676` | Package 3 |
|---|---|---|
| Case-2B PINN inference, CPU, 101³ | 0.82–0.86 s | 0.85–0.89 s |
| Case-2B reference, 101³ | 0.37–0.39 s | 0.35–0.38 s |
| `pinn_train` 300 steps, `train_pinn` only | 5.53–5.71 s (warm 3.15) | 5.63–6.05 s (warm 3.31–3.37) |

- **Interpretation:** the `pinn` module is unchanged. The difference of about 5 % sits entirely inside `train_pinn`, overlaps between runs, and is within noise under the external load. The added per-step `cancel_check` costs microseconds.
- **Conclusion:** no material regression.
