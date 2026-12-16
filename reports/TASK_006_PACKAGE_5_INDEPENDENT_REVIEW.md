# TASK 006 Package 5 Independent Review Report — Persistent Simulation Run History (`G-11`)

**Date:** 2026-12-16  
**Final Verdict:** **PASS**  
**Review Scope:** Complete backend (`store.py`, `schemas.py`, `services.py`, `api.py`), frontend (`types/api.ts`, `client.ts`, `historyState.ts`, `validationStyles.ts`, `App.tsx`, `OverviewDashboard.tsx`), and automated tests (`test_history_api.py`, `historyHydration.test.tsx`, `test_package5_history_e2e.py`) on branch `master`.

---

## 1. Reviewers & Tooling Record

- **Independent Subagent Auditors (Read-Only):**
  1. `egm-codebase-details` (`76db45da-6b43-462e-add9-dfc738ccb646`) — Technical Security, SQLite Performance & Codebase Audit
  2. Fresh-context `self` (`ff9e9d69-32b2-4a54-bae2-1be7ce1cefe1`) — API Contract, State Lifecycle & Regression Re-Check
- **Third-Party Host CLI Status:** On this Windows host, `Get-Command claude` locates only `C:\Users\Subodh\AppData\Roaming\npm\claude.ps1` without a working standalone `claude.exe` runtime (consistent with Package 4 `L-P4-03`); therefore independent verification was executed via isolated read-only subagent auditors as documented above.

---

## 2. First-Pass Findings & Remediations Applied

Both read-only auditors initially identified **2 Medium** and **3 Low** findings (`PASS WITH CONDITIONS`). Every finding was remediated and re-verified before final acceptance:

| Severity | Finding | Remediation Implemented & Verified |
|---|---|---|
| **Medium** | `409` SHA-256 corrupt status discovered on `Inspect` could be overwritten back to `"available"` by an immediate `refreshHistory()` call; `sessionStorage` active ID also lingered on `409`/`410`. | Added `knownUnretrievableRef` in [`App.tsx`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/App.tsx) and [`mergeHistoryWithLiveRuns`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/utils/historyState.ts) to keep `409 corrupt` / `410 expired` sticky across refreshes, skipped redundant re-fetch on `409`, and cleared `thermosim.activeSimulationId` on `404`/`409`/`410`. |
| **Medium** | `preserveSessionIds` + `offset === 0` could prepend Page-2+ or evicted session-submitted runs onto Page 1 when navigating back (`Next` -> `Previous`). | Pruned `sessionSubmittedIdsRef` inside `refreshHistory` whenever backend pagination returns that `simulation_id`, limiting `sessionSubmittedIds` fallback strictly to unpersisted in-session / route-mocked runs. |
| **Low** | `JobStore.list_summaries` evaluated `int(res_bytes)` outside its `try/except` block and did not verify `st_size == expected_bytes`. | Moved `int(res_bytes)` inside `try/except (OSError, TypeError, ValueError)` and added exact `st_size == expected_bytes` verification inside [`store.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/store.py). |
| **Low** | `api.py:list_simulations` ran SQLite/stat calls directly on the asyncio event loop thread. | Wrapped `manager.list_simulations` in `await asyncio.to_thread(...)` inside [`api.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/api.py). |
| **Low** | Minor UI staleness/pagination races (`loadBootstrap` restore catch clearing newer `sessionStorage`, `onInspectSimulation` updating `activeJob` without `activeLoadIdRef` guard, optimistic `setHistoryOffset`, and `"unavailable (inspect)"` aria-label). | Added `bootstrapGenRef` + `activePollIdRef` + `activeLoadIdRef` guards, deferred `setHistoryOffset(resp.offset)` until response resolution, and added `"Unavailable"` button label in [`OverviewDashboard.tsx`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/components/OverviewDashboard.tsx). |

---

## 3. Final Post-Fix Verdict

Fresh-context reviewer `ff9e9d69-32b2-4a54-bae2-1be7ce1cefe1` re-checked every remediated line and re-ran read-only checks (`test_history_api.py` **4 passed**, Vitest **6 files / 30 tests passed**, `tsc --noEmit` exit `0`), issuing **Updated Verdict: PASS** with zero remaining Critical, High, or Medium findings.

Recorded Low observation retained for awareness: pre-completion `queued`/`running` jobs in SQLite mode read unnormalized request defaults (`nx=None` if omitted, `compute_device="auto"`), whereas `store=None` mode reads resolved `_SimulationJob` defaults (`nx=101`/`51`, `"cpu"`/`"cuda"`); once completed, both modes read identical resolved `metadata_json` values.
