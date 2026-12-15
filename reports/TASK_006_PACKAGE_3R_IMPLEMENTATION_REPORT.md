# TASK 006 — Package 3R: Independent Review Remediation Implementation Report

**Date:** 2026-12-15  
**Branch / Base Commit:** `master` @ `cd6a6761eace95bb5b6d8d373cbe0075b6ee3335` (`cd6a676`)  
**Status Classification:**
- **Implemented:** Complete (`M-1`, `M-2`, `M-3`, `M-4`, plus `R-12` `L-1` caveat)
- **Locally Tested:** Complete (`npm --prefix frontend run build` `23.61 s`, `157 passed in 397.43 s`, `probe_baseline.py` + persistent §7/§8 probes)
- **Independently Verified:** Package 3R `M-1..M-4` and `L-1` verified live in [TASK_006_PACKAGE_3R_FINAL_INDEPENDENT_REVIEW.md](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3R_FINAL_INDEPENDENT_REVIEW.md) (`157 passed in 413.14 s`); sole documentation condition **N-L1** (`L-2..L-5`, `I-3` registration) closed in [TASK_006_PACKAGE_3_RISK_REGISTER.md](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_RISK_REGISTER.md) §2b and audited in [TASK_006_PACKAGE_3R_DOC_VERIFICATION_REPORT.md](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3R_DOC_VERIFICATION_REPORT.md) (no commit, push, deployment, branch change, or Package 4 work started)

---

## 1. Remediations Implemented (`M-1` through `M-4`, plus `L-1`)

### M-1 — Reloaded, Evicted & Concurrent Comparison Validation Write-Back
- **[services.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py):** Extracted shared `_monotonic_compare_outcome(...)` helper applied inside `with self._jobs_lock:` uniformly to both:
  1. In-memory completed jobs (`self._jobs.get(sim_id)`), and
  2. Persistent-store reloaded or memory-evicted jobs (`self.store.get(sim_id)` re-read inside `_jobs_lock`).
- Re-reading the latest row under `_jobs_lock` ensures concurrent competing comparisons on a reloaded job serialize cleanly and never overwrite an earlier sticky `"fail"` with `"pass_with_limitations"` or `"pass"`. Returning response fields (`job_validation_status`, `job_validation_label`, `job_scientifically_validated`, `job_validation_assessment`) reflect the authoritative serialized store state.
- **[store.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/store.py):** Hardened [`JobStore.update_validation`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/store.py#L234-L261) with `WHERE simulation_id = ? AND status = 'completed' AND validation_status != 'fail'` so sticky `"fail"` is enforced atomically inside SQLite as well.

### M-2 — Real `uvicorn` Runtime Logging Visibility Without Duplicates
- **[app.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/app.py):** Added `_configure_backend_logging(cfg.log_level)` attaching a single `_thermosim_backend_handler`-tagged `StreamHandler` (`%(asctime)s %(levelname)s [%(name)s] %(message)s`) to `thermosim.backend` when neither `thermosim.backend` nor root has a `StreamHandler`. Preserves `propagate = True` so pytest `caplog` continues capturing records without duplication, while real `uvicorn` subprocesses emit `INFO`/`WARNING`/`ERROR` lines directly once per event.
- Added structured `backend_shutdown_started` and `backend_shutdown_completed duration_s=... store_closed=...` events in `lifespan`.
- **[api.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/api.py) & [services.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py):** Added `compare_admitted`, `compare_rejected` (`too_many_compares`), queued `job_cancelled`, queued `job_interrupted`, and `duration_s=` / `status=` / `validation_status=` structured fields on `compare_completed` and `shutdown_completed`, keeping client `execution_failed` sanitized without raw exception strings.

### M-3 — Truthful Frontend Polling State & `>= 20 s` Restart Recovery
- **[types/api.ts](file:///F:/wce%202027%20thermosim%20AI/frontend/src/types/api.ts):** Added explicit `PollingStatusState` union (`idle`, `polling`, `reconnecting`, `unavailable`) and `RecentRunSummary.status_unavailable?: boolean`.
- **[App.tsx](file:///F:/wce%202027%20thermosim%20AI/frontend/src/App.tsx):**
  - Replaced misleading `"failed"` fabrication with separate `pollingState`, leaving `activeJob` and `recentRuns[i].status` untouched at the last confirmed server status.
  - Configured bounded exponential backoff `POLL_BACKOFF_SCHEDULE_MS = [250, 500, 1000, 2000, 4000, 4000, 4000, 4000, 4000, 4000, 4000]` (`31.75 s` across `11` retries), clearing `>= 20 s` backend restarts.
  - Added generation-guarded automatic connectivity probe (`HEALTH_RECOVERY_INTERVAL_MS = 2500`, using post-`stopPolling()` `probeGen = pollGenRef.current`) plus Navbar refresh resume and manual **"Check status"** trigger, automatically resuming polling when `/api/health` returns `200 OK`.
  - Maintained `pollGenRef`, `activePollIdRef`, and `AbortController` guards so delayed/stale responses after run switching are dropped.
- **[SimulationWorkspace.tsx](file:///F:/wce%202027%20thermosim%20AI/frontend/src/components/SimulationWorkspace.tsx) & [OverviewDashboard.tsx](file:///F:/wce%202027%20thermosim%20AI/frontend/src/components/OverviewDashboard.tsx):**
  - Reserved rose-red `"Job ...: failed"` chip strictly for genuine backend `"failed"` responses.
  - Rendered neutral amber/slate `[data-testid="workspace-polling-status"]` chips for `reconnecting` and `status unavailable (last confirmed: <status>/<stage>)` plus a neutral `[data-testid="polling-status-banner"]` banner, unblocking `Run Simulation` when `status unavailable` and rendering amber `"Status Unknown"` + `<status> (unavailable)` in Overview.

### M-4 & L-1 — Genuine Windows `CTRL_BREAK_EVENT` Graceful Shutdown Test & Risk Documentation
- **[tests/_e2e_support.py](file:///F:/wce%202027%20thermosim%20AI/tests/_e2e_support.py):** Added `creationflags: int = 0` on `ManagedProcess.__init__` and `ManagedProcess.graceful_stop(timeout)` sending `signal.CTRL_BREAK_EVENT` on Windows (or `SIGTERM` on POSIX) and waiting boundedly without killing first.
- **[test_reliability_shutdown.py](file:///F:/wce%202027%20thermosim%20AI/tests/test_backend/test_reliability_shutdown.py):** Upgraded `test_u5_live_uvicorn_subprocess_shutdown_prompt_and_clean` to spawn uvicorn with `CREATE_NEW_PROCESS_GROUP`, signal graceful shutdown via `graceful_stop()`, assert shutdown logs (`shutdown_started`, `job_interrupted`, `shutdown_completed`, `backend_shutdown_completed`) and clean exit within `shutdown_grace_s`, inspect SQLite `index.db` **before restart** (`failed/interrupted/job_interrupted`), and assert restarted `/api/health` reports `recovered_interrupted_jobs == 0`. Hard-kill crash recovery remains tested separately in `test_u7b_hard_crash_recovery_marks_running_job_interrupted`.
- **[TASK_006_PACKAGE_3_RISK_REGISTER.md](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_3_RISK_REGISTER.md):** Updated `R-12` to explicitly state the `L-1` caveat that native hangs bound lifespan wait but not interpreter process exit (operator must kill a hung process).

---

## 2. Diff Summary (`git diff --stat -- src frontend tests README.md`)

`16 files changed, 1418 insertions(+), 252 deletions(-)` across `src/thermosim/backend/`, `frontend/src/`, `tests/`, and `README.md` (zero edits under `src/thermosim/{physics,pinn,reference,parallel}`, `experiments/`, `docs/`, or `WCE_Hackathon_2027_PS3.pdf`).
