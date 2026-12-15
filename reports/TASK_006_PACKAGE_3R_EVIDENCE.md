# TASK 006 — Package 3R: Independent Review Remediation Evidence

**Date:** 2026-12-15  
**Branch / Base Commit:** `master` @ `cd6a6761eace95bb5b6d8d373cbe0075b6ee3335` (`cd6a676`)

---

## 1. Finding-to-Verification Evidence Matrix

| Finding | Independent Review Gap (Pre-3R) | Package 3R Proof (Observed Post-Edit) |
|---|---|---|
| **M-1** | `compare_with_reference` skipped monotonic validation write-back when job was evicted from `_jobs` or reloaded after restart; no concurrency test on reloaded job. | `test_m1_reloaded_and_memory_evicted_job_writes_back_monotonic_fail_and_is_sticky` & `test_m1_concurrent_competing_compares_against_reloaded_job_never_clobber_fail` **PASSED** (`pytest` `task-4250`): restart reload, live-process memory eviction (`sid not in mgr._jobs`), barrier-gated racing compares (`pass` vs `fail`), `/status`, `/metadata`, `/results`, and post-restart reloads all keep sticky `"fail"` & `scientifically_validated=False`. |
| **M-2** | `thermosim.backend` attached no `StreamHandler`; real `uvicorn` only emitted `WARNING+` via `lastResort` handler, losing all `INFO` startup/job/compare/shutdown logs. | `test_m2_live_uvicorn_subprocess_logs_startup_jobs_compare_and_shutdown_without_duplicates` **PASSED** (`pytest` `task-4250`, `8.74 s`): real uvicorn stdout/stderr contained single non-duplicate `[thermosim.backend]` `INFO`/`WARNING`/`ERROR` lines for `backend_startup`, `job_submitted`, `job_started`, `job_completed`, `job_cancelled`, `job_timeout`, `job_failed`, `compare_admitted`, `compare_started`, `compare_completed`, `shutdown_started`, `shutdown_completed duration_s=...`, `backend_shutdown_started`, `backend_shutdown_completed duration_s=...`, with secret path excluded from client HTTP response. |
| **M-3** | Frontend polling fabricated `status: "failed"` after ~5.25 s, shorter than measured 5.9–20.3 s cold restarts, with no resume control. | `test_m3_frontend_truthful_polling_restart_20s_failure_reconnect_and_run_switch` **PASSED** (`pytest` `task-4250`, `99.09 s`) + `test_package2r_frontend.py` **PASSED** (`39.47 s`): verified transient abort -> neutral `reconnecting`, real uvicorn **20.5 s** stop/restart recovery without false red `failed`, genuine failure -> red `failed`, `404` & `~31.75 s` exhaustion -> neutral `status unavailable` (`last confirmed: running/...`) + auto `/api/health` resume, and both AbortController + delayed-settled stale poll rejection on run switch. |
| **M-4** | `test_u5_live_uvicorn_subprocess_shutdown_prompt_and_clean` called `proc.stop()` (`TerminateProcess` hard kill) rather than Windows graceful shutdown. | `test_u5_live_uvicorn_subprocess_shutdown_prompt_and_clean` **PASSED** (`pytest` `task-4250`, `6.68 s`): spawned `uvicorn` with `CREATE_NEW_PROCESS_GROUP`, sent `signal.CTRL_BREAK_EVENT` via `graceful_stop()`, exited cleanly within grace budget (`leaked_pids=[]`, `graceful_timed_out=False`), verified shutdown handler logs & SQLite `index.db` `failed/interrupted/job_interrupted` **before restart**, and verified restarted `/api/health` reported `recovered_interrupted_jobs == 0`. Crash recovery remains separately tested by `test_u7b_hard_crash_recovery_marks_running_job_interrupted` (`4.89 s`, `PASSED`). |
| **L-1** | `R-12` omitted that native-call hangs bound lifespan wait, not OS interpreter exit. | Updated `R-12` in `reports/TASK_006_PACKAGE_3_RISK_REGISTER.md` documenting unbounded interpreter exit when native calls hang and operator kill requirement. |

---

## 2. Governance, Scientific Integrity & Probe Metrics

- **Complete Pytest Run:** `157 passed in 397.43s (0:06:37)` (`0` failed, `0` skipped).
- **Frontend Build:** `npm --prefix frontend run build` passed (`✓ built in 23.61s`).
- **Original Baseline Probe Rerun (`probe_baseline.py`, `exit 0`):**
  - `§2`: cancel `0.05 s` (CPU training), `0.16 s` (Case-2B reference).
  - `§3`: `timeout=1.0s` -> `failed stage=timeout err=simulation_timeout wall=1.07s`; `wait_for_completion` returned at `1.00 s` (`running`) -> job ended `simulation_timeout`.
  - `§4`: 8 concurrent compares under full queue -> `statuses=[200, 429] total 0.9s`, `health active=1 queued=1`, threads `148->160`.
  - `§5`: GPU lock wait cancel -> `cancelled after 0.05s more`.
  - `§6`: lifespan shutdown -> `blocked for 0.01s`.
- **Canonical Cases & Checksums:**
  - `Case-0 pass validated= True` (`model.pt=ad97c249596f86f7`, `metrics.json=228b75a6d3fe2e1e`)
  - `Case-1A pass_with_limitations validated= True` (`model.pt=19023c61bb93d593`, `metrics.json=bdb7b41442ee155f`)
  - `Case-1B pass validated= True` (`model.pt=281d1f6f46f0c331`, `metrics.json=2b3637ac72ea03cc`)
  - `Case-1C reference_only validated= False`
  - `Case-2A pass validated= True` (`model.pt=4f3faa2575fb99dd`, `metrics.json=0ff07f919a1dec41`)
  - `Case-2B pass_with_limitations validated= True` (`model.pt=67861bf81e55c8f6`, `metrics.json=2c8ee18815009ce2`)
  - `WCE_Hackathon_2027_PS3.pdf` SHA-256: `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF`
- **Repository Hygiene:** Branch `master`, `HEAD` `cd6a6761eace95bb5b6d8d373cbe0075b6ee3335`, `protected_exit=0`, `Test-Path runs == False`, uncommitted awaiting independent review and commit authorization.
