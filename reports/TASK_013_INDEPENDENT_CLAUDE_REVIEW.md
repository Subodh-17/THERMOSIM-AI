# TASK 013 — Independent Challenge Review Ledger

**Target Task:** TASK 013 (`master`, Packages A–F remediating `reports/CLAUDE_TASK_012_INDEPENDENT_REVIEW.md`)  
**Commits Audited:** `e4e94ed` (Packages A & B), `a85ab48` (Packages C & D), `f32fd62` (Package E), `2006f1d` (Package F)

---

## 1. Reviewer Environment & Tool Availability Disclosure

> [!IMPORTANT]
> **External Claude CLI Unavailability:** Invocation of the local `claude` CLI (`C:\Users\Subodh\AppData\Roaming\npm\claude.ps1`) failed during execution because the `@anthropic-ai/claude-code` binary (`bin/claude.exe`) is not installed on this workstation. Zero external `claude.exe` CLI runs were executed or claimed.

To enforce genuine independent fresh-context adversarial verification without self-approval bias, each package underwent two-round independent challenge review via isolated fresh-context subagents (`invoke_subagent` `self`, zero shared conversation history, read-only review mandate — reviewers created, modified, and deleted zero repository files).

---

## 2. Independent Review Summary Matrix

| Package | Finding(s) | Reviewer Conversation ID | Round 1 Verdict | Key Round 1 Conditions Raised | Round 2 Verdict | Commit |
|---|---|---|---|---|---|---|
| **A (`F-UI-01`)** | Empty scientific energy chart on all-Dirichlet runs | `1c4f52ce-dc39-467f-92fe-e0ca66a43efe` | `PASS` | None (passed R1; re-checked in R2 suite) | **`PASS`** | `e4e94ed` |
| **B (`B-MEM-01`)** | Unbounded `T_field` heap retention in `self._jobs` | `1c4f52ce-dc39-467f-92fe-e0ca66a43efe` | `PASS WITH CONDITIONS` | `[M-1]` ephemeral unpin-deferred eviction & concurrent race; `[L-1]` `replace_T_field` copy + byte budget; `[L-3]` `THERMOSIM_MAX_RESULT_CACHE_MB` env-var test & report updates | **`PASS`** | `e4e94ed` |
| **C (`B-ARCH-01`)** | Sync `_jobs_lock` / SQLite I/O blocking FastAPI event loop | `3487004e-6bb0-4bca-82a6-fd9a345d4460` | `PASS WITH CONDITIONS` | **High:** pre-existing self-deadlock on `self._jobs_lock` in `cancel_simulation` when cancelling evicted/SQLite-only jobs; `Low-2` `ping_status` close race; `Low-3` binary route + cancel test coverage | **`PASS`** | `a85ab48` |
| **D (`P-OPS-01`)** | Workstation-only boundary, security design, WAL backup/restore drill | `81b8c9f0-77ca-422d-ad58-242fdfe90a24` | `PASS WITH CONDITIONS` | Accurate severity (`High`), `THERMOSIM_ALLOW_REMOTE=1` + CLI/env host flags (`--host`, `THERMOSIM_HOST`, `UVICORN_HOST`), `api.py:162-177` & `store.py:116-120` refs, concurrent `evict()` backup note | **`PASS`** | `a85ab48` |
| **E (`F-UX-01`)** | Mobile nav `390px` tab clipping, keyboard nav & `BenchmarkLab` sync | `bfce47ef-2ccd-4085-a6bf-ee580d27405d` | `PASS WITH CONDITIONS` | `[M-1]`/`[M-2]` `genRef` guards in `BenchmarkLab.tsx` `finally`, `AbortSignal`-aware sleep, unmount cancellation cleanup; `[L-1]`/`[L-2]`/`[L-4]` `Navbar.tsx` `scrollTimerRef`, `44×44px` (`h-11 w-11`) chevrons, `inline: "center"`, Light+Dark E2E screenshot + test coverage | **`PASS`** | `f32fd62` |
| **F (`A-M-MOD`)** | `services.py` god-module extraction (`CanonicalCaseCatalog`) | `c81d45be-a7af-4a1e-9662-096d15b67478` | `PASS WITH CONDITIONS` | Exact Section 1 Responsibility Map line counts & boundaries (`3,012` -> `2,816`, `-196` net; `catalog.py` `236` lines), `_InspectedCase` frozen dataclass & unused import cleanup | **`PASS`** | `2006f1d` |

---

## 3. Package-by-Package Round-2 Closure Details

### Packages A & B (`1c4f52ce-dc39-467f-92fe-e0ca66a43efe`)
- **Package A (`F-UI-01`) Verified R1 -> R2:** Visual inspection of all 4 browser screenshots in `reports/task013_evidence/pkg_a_charts/` (`case2a_charts_dark.png`, `case2a_charts_light.png`, `case0_charts_dark.png`, `case1a_charts_dark.png`), `npx tsc --noEmit` (`0` errors), and `npx vitest run` (`10` test files, `60` tests passed).
- **Package B (`B-MEM-01`) Resolved Conditions:**
  - `[M-1]`: `BoundedFieldCache` (`src/thermosim/backend/core.py`) tracks evicted IDs via bounded `_evicted_ids` (`<= 4096`) across immediate eviction, unpin-deferred eviction in `_release_slot`, and oversize rejection; `SimulationManager` (`src/thermosim/backend/services.py`) calls `forget(jid)` on `_jobs` eviction and re-reads `cur_job.results_memory_expired` + `was_evicted(sim_id)` under `_jobs_lock`, deterministically returning `410 simulation_results_expired`.
  - `[L-1]` & `[L-3]`: `replace_T_field` copies inputs as `np.float64` (`copy=True`), rejects oversized replacements, updates MRU order, and evicts cleanly; `tests/test_backend/test_reliability_settings.py` and `tests/test_backend/test_task013_memory_bounds.py` (`test_bmem01_ephemeral_unpin_deferred_eviction_and_replace_budget`, `test_bmem01_env_var_max_result_cache_mb_parsing_and_validation`) passed R2 suite (`24 passed in 28.89s`).

### Package C (`3487004e-6bb0-4bca-82a6-fd9a345d4460`)
- **Resolved Conditions:**
  - **High (`cancel_simulation` self-deadlock):** Removed nested `self.get_status(sim_id)` inside `with self._jobs_lock:` (`src/thermosim/backend/services.py:1967-1994`), cleanly exiting the lock before delegating to `self.get_status(sim_id)` (`200` for persisted/evicted jobs in `JobStore`, `404` when absent).
  - **Low-2 & Low-3:** `JobStore.ping_status` (`src/thermosim/backend/store.py:188-194`) re-checks `if self._closed:` after probing SQLite; `tests/test_backend/test_task013_event_loop.py` covers all 13 manager routes (including `get_results_binary` and `compare_with_reference_binary`) plus `test_barch01_cancel_persisted_evicted_job_does_not_self_deadlock` (`5 passed`).
  - *(Non-blocking Low-1 retained cleanly: `shutdown(wait=False)` bounded executor teardown behavior already documented under `R-12`/`L-1`.)*

### Package D (`81b8c9f0-77ca-422d-ad58-242fdfe90a24`)
- **Verified Boundary Honesty & Resolved Conditions:** Confirmed `reports/TASK_013_PRODUCTION_SECURITY_DESIGN.md` explicitly distinguishes implemented loopback + admission/tamper guardrails (`validate_bind_host`, `THERMOSIM_ALLOW_REMOTE=1`, `--host`/`THERMOSIM_HOST`/`UVICORN_HOST`, SHA-256 verification, `allow_pickle=False`) from unimplemented multi-user production gates (OIDC/JWT AuthN, `SCHEMA_VERSION = 2` RBAC/tenant isolation, TLS termination, per-identity rate limiting).
- **Backup/Restore Verification:** Verified `reports/TASK_013_PRODUCTION_OPERATIONS.md` concurrency notes and re-ran `tests/test_backend/test_task013_backup_restore.py` -> **`1 passed in 4.71s`** (`test_pops01_hot_wal_backup_restore_bit_identical_and_tamper_409`).

### Package E (`bfce47ef-2ccd-4085-a6bf-ee580d27405d`)
- **Resolved Conditions:**
  - `BenchmarkLab.tsx`: Added `if (genRef.current === myGen)` guards in `finally`, made `150ms` `pollUntilComplete` sleep `AbortSignal`-aware, and cleared refs + invoked `onSuiteDoneRef.current?.()` cleanly in `.finally(...)` on unmount cancellation.
  - `Navbar.tsx`: Added `scrollTimerRef` cleanup, upgraded mobile chevrons (`nav-scroll-left`/`nav-scroll-right`) to `h-11 w-11` (`44×44px`), and used `inline: "center"` for `scrollIntoView`.
  - **R2 Gate Observed by Reviewer:** `npx tsc --noEmit` (`0` errors), `npx vitest run` (`11` test files, `64` tests passed including `4/4` in `mobileUxAndBenchmarkSync.test.tsx`), and Dark/Light responsive Playwright + axe-core evidence (`reports/task013_evidence/pkg_e_mobile/`).

### Package F (`c81d45be-a7af-4a1e-9662-096d15b67478`)
- **Resolved Conditions:** Corrected `reports/TASK_013_SIMULATION_MANAGER_REFACTOR.md` (`39` lines) Section 1 Responsibility Map line ranges/counts (`3,012` -> `2,816`, `-196` net; `src/thermosim/backend/catalog.py` `236` lines), introduced `@dataclass(frozen=True) class _InspectedCase` in `catalog.py:18-29`, and removed unused `import json` in `tests/test_backend/test_task013_catalog_refactor.py`.
- **R2 Gate Observed by Reviewer:** `14 passed in 20.47s` (`test_task013_catalog_refactor.py`, `test_package2r_remediation.py`, `test_package2s_remediation.py`) and clean `py_compile`; 0 remaining findings.
