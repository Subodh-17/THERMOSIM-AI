# TASK 006 — Package 3: Risk Register

**Scope:** risks of the current backend that remain after Package 3, and risks introduced by the Package 3 plan itself.

**Severity scale:**
- **High:** blocks correct use or loses data.
- **Med:** degrades reliability.
- **Low:** minor, or has a workaround.

## 1. Defect disposition

| Defect | Sev | Disposition | Unit | Status (Post-U10) |
|---|---|---|---|---|
| D-01 No durable job or result state | High | Fix | U7a/U7b/U7c | **Closed (verified)** |
| D-02 Timeout not enforced inside training; result discarded at commit | High | Fix | U2 | **Closed (verified)** |
| D-03 GPU-wait cannot be aborted; worker head-of-line blocking | Med | Fix | U2 | **Closed (verified)** |
| D-04 Compare has no admission control | Med | Fix | U4 | **Closed (verified)** |
| D-05 Shutdown blocks on running jobs | Med | Fix | U5 | **Closed (verified)** |
| D-06 `wait_for_completion` cancels the job and misattributes the error | Med | Fix | U3 | **Closed (verified)** |
| D-07 No logging; `str(exc)` leaked to clients | Med | Fix | U1 | **Closed (verified)** |
| D-08 Evicted job looks the same as an unknown id | Low | Fix (410) | U7b | **Closed (verified)** |
| D-09 Lifecycle written outside the lock | Low | Fix | U2 | **Closed (verified)** |
| D-10 No idempotency | Low | **Defer**. The UI prevents double submits, and duplicates are bounded by the 429 queue cap. Revisit if the API is used by scripts | — | **Deferred** |
| D-11 CPU thread oversubscription; memory bounded per job only | Low | **Accept**. Aggregate memory is bounded structurally (architecture §2.3). The thread default is unchanged pending measurement (OD-7) | U6 (knob) | **Accepted (`torch_threads` knob verified)** |
| D-12 Settings not configurable | Low | Fix | U6 | **Closed (verified)** |
| D-13 Health never degraded | Low | Partial fix with additive fields | U4/U7b | **Closed within scope** (`compares_in_flight`, `store`, `recovered_interrupted_jobs`) |
| D-14 Frontend polling gives up on the first error | Low | Fix (optional per OD-8) | U9 | **Closed (verified)** |
| D-15 No job list | Info | Excluded from authorized Package 3 unit list (`U8` optional) | U8 | **Deferred (not in scope)** |

## 2. Implementation and residual risks

| ID | Risk | Likelihood | Impact | Mitigation | Residual |
|---|---|---|---|---|---|
| R-01 | Tests or E2E write into the repository's `runs/` once the module-level `app` persists by default | Med | Low | `BackendSettings()` defaults to `runs_dir=None`. Every live-server launch sets `THERMOSIM_RUNS_DIR` to a temp dir, and a guard test enforces it (U6) | Low |
| R-02 | SQLite on Windows: locking, antivirus scanning, slow `fsync` | Low | Med | WAL, one connection plus a lock, short transactions. U7a concurrency test (8×200 transitions). `runs_dir` must be on a local disk (documented) | Low |
| R-03 | Partial or corrupt result file served as valid | Low | **High** (wrong science shown) | tmp → fsync → `os.replace` → DB row. sha256 checked on every load; fails closed with 409. Recovery deletes orphans (U7a/U7c) | Low |
| R-04 | A second instance's recovery marks a live instance's running jobs as interrupted | Low | Med | OS file lock on `runs_dir`; a second instance refuses to start (U7a) | Low |
| R-05 | Restored job shows validation that a fresh run would no longer show, for example after canonical evidence changed | Low | Med | Same snapshot rule as today: the assessment belongs to the run that produced it. Checkpoint and evidence hashes are stored in `metadata_json`. A reload never recomputes the assessment, so it never upgrades it (U7c) | Low, documented |
| R-06 | Deadline check changes training numerics | Very low | High | The check only reads a clock and an event. The U2 parity test requires an identical state-dict hash for a fixed seed | Very low |
| R-07 | Changing `torch.set_num_threads` changes bitwise results or performance figures in the 004F benchmarks | Med if changed | Med | **Default not changed.** The knob is opt-in. Any change needs a benchmark plus a parity run (OD-7) | Low |
| R-08 | Abortable GPU acquire adds latency or starves jobs | Low | Low | Retries every 100 ms; the lock is still FIFO-ish under the GIL. Measured in U2 | Low |
| R-09 | A wait-timeout job keeps running after its HTTP client has gone | Med | Low | Bounded by its own `job_timeout_s`, now enforced inside training (U2 before U3) | Low |
| R-10 | Compare 429 seen in normal UI use | Low | Low | 2 slots; the UI starts one compare at a time and disables the button while it runs (2S). U4 runs the 2S Playwright suite | Low |
| R-11 | Windows uvicorn shutdown: Ctrl+C or a second Ctrl+C hard-kills before the grace period ends | Med | Low | Recovery marks the jobs `job_interrupted` on the next start, so nothing is lost silently | Low |
| R-12 | **A native call hangs (CUDA driver, BLAS) and cooperative cancel cannot stop it** | Low | Med | Lifespan shutdown wait is bounded (`shutdown_grace_s`), and recovery marks surviving rows `job_interrupted` on restart; **however, Python interpreter process exit is NOT bounded while non-daemon executor threads remain stuck in native code (`L-1`), so an operator must forcibly kill a hung process**. Escalate to process isolation if any unabortable stage exceeds 10 s or hangs under accepted caps | **Med, accepted (with L-1 process-exit caveat)** |
| R-13 | The synchronous npz write lengthens job latency | Low | Low | About 8 MB at most per job. Overhead measured in U7c | Low |
| R-14 | Disk growth | Low | Low | `max_stored_jobs` result files (about 0.5 GB at most) plus `max_job_history` rows. Eviction runs on every commit (U7a) | Low |
| R-15 | Schema change later breaks old `runs/` data | Low | Low | `PRAGMA user_version`. An unknown version means startup refuses with guidance; the data can be regenerated and is safe to delete | Low |
| R-16 | Scope creep or speculative redesign | Med | Med | Units map one-to-one to confirmed defects. D-10 deferred, D-11 accepted. No scientific module touched; each unit's acceptance criteria require a `git diff` scope check | Low |
| R-17 | Suite runtime grows | Med | Low | The new tests stop real jobs early (≤ about 3 s each) and use gates. Expected under 60 s added to about 280 s | Low |
| R-18 | The brief's PostgreSQL premise and this plan disagree | — | Process | Resolved by approved OD-1: SQLite WAL + local `.npz` (`store.py`, ADR-004); no PostgreSQL | Low (resolved) |

## 2b. Independent Review Low Findings & Informational Durability Notes (`L-1..L-5`, `I-3`)

Added to close documentation condition **N-L1** from [`TASK_006_PACKAGE_3R_FINAL_INDEPENDENT_REVIEW.md`](TASK_006_PACKAGE_3R_FINAL_INDEPENDENT_REVIEW.md), recovering verbatim scope and classifications from [`TASK_006_PACKAGE_3_FINAL_INDEPENDENT_REVIEW.md`](TASK_006_PACKAGE_3_FINAL_INDEPENDENT_REVIEW.md) (§2 Low / Info) and [`TASK_006_PACKAGE_3_FINAL_INDEPENDENT_EVIDENCE.md`](TASK_006_PACKAGE_3_FINAL_INDEPENDENT_EVIDENCE.md). *(Note: `L-1` native-call hang process-exit behavior is recorded directly in `R-12` above.)*

### Low Findings (`L-2` through `L-5`)

| ID | Classification | Affected Component | Exact Finding & Impact | Evidence | Mitigation / Handling | Status & Owner / Target |
|---|---|---|---|---|---|---|
| **L-2** | **Low** | `src/thermosim/backend/services.py` (`_load_completed_snapshot`, `_resolve_problem_and_validate`) | **Compare on a reloaded job re-runs full admission.** `_load_completed_snapshot(need_problem=True)` calls `_resolve_problem_and_validate(request_json)`, so a CUDA job compared after a CPU-only restart, a missing checkpoint, or tighter caps in the environment gives HTTP `422` (`cuda_unavailable`, `checkpoint_unavailable`, or a cap error). | Original Package 3 review §2 `L-2` & evidence §5 (`services.py:709–778`); 3R review §8 & §E-8 (`services.py:1738`). | Rebuild `ProblemSpec` for already-completed reloaded runs without re-running resource/hardware admission. | **FIXED in TASK 015** (`_open_completed_snapshot` calls `problem_resolver.build_problem_spec(req_orig)` without admission gates; regression `tests/test_backend/test_task015_problem_resolver.py`) |
| **L-3** | **Low** | `src/thermosim/backend/__init__.py`, `src/thermosim/backend/app.py` | **Importing the package has a side effect.** `thermosim/backend/__init__.py` imports `.app`, which runs `create_app(BackendSettings.from_env())` at import time. An invalid `THERMOSIM_*` value or a relocated outputs directory then breaks even `from thermosim.backend import create_app` or `from thermosim.backend.store import JobStore` for tests and tools. | Original Package 3 review §2 `L-3` & evidence §4 (`THERMOSIM_MAX_WORKERS=abc`); 3R evidence §E-8 (`ValueError: THERMOSIM_MAX_WORKERS must be an integer >= 1, got 'abc'.`). | Switch uvicorn launch to `--factory` or use lazy construction for module-level `app`. | **Open / Deferred** (Owner: backend / Target: Package 9 Lows) |
| **L-4** | **Low** | `src/thermosim/backend/app.py` (lifespan, `torch.set_num_threads`) | **Lifespan details.** (1) `JobStore.open` runs before `BackendRuntime(cfg)` and `SimulationManager(...)` are constructed (outside `try:` at `app.py:47–62`), so a failure there leaves the OS store lock held until the process exits. (2) `torch.set_num_threads` is process-global and stays in effect after the app shuts down. | Original Package 3 review §2 `L-4` & evidence §5 (`app.py`); 3R review §8 & §E-8 (`app.py:47–62`). | Wrap post-open construction in `try/except` to close `store` on startup failure; keep `torch_threads` opt-in (`None` default) and consider restoring previous thread count on shutdown. | **Part (1) FIXED in TASK 011** (store closed on any post-open startup failure; regression `tests/test_backend/test_task011_store_lifecycle.py::test_l4_*`, see `TASK_011_BACKEND_QUALITY_REPORT.md`). **Part (2) Open / Deferred** (process-global `torch.set_num_threads`, opt-in only). |
| **L-5** | **Low** | `src/thermosim/backend/store.py` (`JobStore.evict`) | **Eviction ordering.** `JobStore.evict` unlinks result `.npz` files inside `with self._conn:` before the SQLite transaction commits. If the commit fails, the DB row still points to a deleted file. This fails closed (`HTTP 409 simulation_results_corrupt`) and is never served wrongly. | Original Package 3 review §2 `L-5` & evidence §5 (`store.py`); 3R review §8 & §E-8. | Commit the SQLite `results_expired = 1, result_path = NULL` transaction first before unlinking `.npz` files (startup recovery cleans any orphan files). Fail-closed `409` preserves scientific honesty until fixed. | **FIXED in TASK 011** (`evict` unlinks only after COMMIT; regression `test_l5_evict_unlinks_result_files_only_after_commit`, see `TASK_011_BACKEND_QUALITY_REPORT.md`). |

### Informational Durability Note (`I-3` — Not a Defect)

| ID | Classification | Affected Component | Exact Description | Evidence | Handling | Status & Owner |
|---|---|---|---|---|---|---|
| **I-3** | **Info** *(informational durability note, not a defect)* | `src/thermosim/backend/store.py` (`PRAGMA synchronous = NORMAL`, `put_result`, `recover`) | `synchronous=NORMAL` in SQLite WAL mode can lose the last transactions on **OS power loss**, but **not** on a process crash. The write order (`.npz` written and `fsync`ed before inserting/updating the completed DB row) together with startup `recover()` (marking incomplete `queued`/`running` rows as `failed/interrupted/job_interrupted` and removing orphan `.npz`/`.tmp` files) keeps the result state self-consistent, ending in `job_interrupted`. | Original Package 3 review §2 `I-3`; 3R review §5 (`probe_m3` B `TerminateProcess` recovery `recovered_interrupted=1`), §6 (`probe_race` crash consistency), `test_u7b_hard_crash_recovery_marks_running_job_interrupted`. | Intentional WAL performance/durability trade-off (ADR-004). Fail-safe recovery guarantees partial runs never masquerade as completed results even after crash or sudden loss. | **Accepted (Informational Note)** (Owner: backend / Package 3 architecture) |

## 3. Owner decisions

The approved decisions applied across Package 3 execution:

| ID | Decision | Approved Outcome | Implemented Unit |
|---|---|---|---|
| **OD-1** | Persistence engine: stdlib SQLite (ADR-004), JSON files, or PostgreSQL | **Approved: SQLite WAL + local `.npz` (`store.py`, ADR-004)**; no PostgreSQL | U7a–U7c |
| **OD-2** | What happens to jobs interrupted by a crash or restart | **Approved: Mark `failed/interrupted/job_interrupted` on restart**; never auto-re-execute | U7b |
| **OD-3** | Persistence default for module-level `app` | **Approved: Enabled by default** (`<repo>/runs/backend`), `THERMOSIM_RUNS_DIR=""` disables; `BackendSettings()` defaults `runs_dir=None` | U6/U7b |
| **OD-4** | Retention defaults (`max_stored_jobs`, `max_job_history`) | **Approved: `64` result files and `1,000` history rows** (`THERMOSIM_MAX_STORED_JOBS`, `THERMOSIM_MAX_JOB_HISTORY`) | U6/U7a |
| **OD-5** | `max_concurrent_compares` | **Approved: `2`** (`HTTP 429 too_many_compares`) | U4 |
| **OD-6** | Include `GET /api/simulations` (`U8`) | **Deferred:** `U8` omitted from authorized unit list (`U2->U5->U4->U3->U1->U6->U7a->U7b->U7c->U9->U10`) | — |
| **OD-7** | Change torch intra-op thread default (`D-11`) | **Approved: Keep default unchanged**; opt-in `THERMOSIM_TORCH_THREADS` knob added | U6 |
| **OD-8** | Polling retry in the frontend (`U9`) | **Approved: Include `U9` in Package 3** | U9 |
| **OD-9** | Branching and commit policy | **Approved: Stay on `master`**; do not commit/push/deploy without separate authorization | All |

## 4. Close-Out Status

**PACKAGE 3 + PACKAGE 3R (`M-1..M-4`) & DOCUMENTATION CONDITION `N-L1` RESOLVED (`157 passed in 413.14 s` independently verified; pending owner commit authorization).**
- Package 3 executed `U2 -> U5 -> U4 -> U3 -> U1 -> U6 -> U7a -> U7b -> U7c -> U9 -> U10`; independent review (`TASK_006_PACKAGE_3_FINAL_INDEPENDENT_REVIEW.md`) returned `PASS WITH CONDITIONS` flagging `M-1..M-4` + `L-1..L-5` + `I-3`.
- Package 3R resolved all four Medium findings (`M-1` reloaded/evicted & concurrent compare write-back, `M-2` live uvicorn handler + `StreamHandler`, `M-3` truthful status-unavailable polling & `31.75 s` restart recovery, `M-4` genuine Windows `CTRL_BREAK_EVENT` graceful shutdown test) and documented `L-1` in `R-12`.
- Package 3R independent review (`TASK_006_PACKAGE_3R_FINAL_INDEPENDENT_REVIEW.md`) verified `M-1..M-4` live (`157 passed in 413.14 s`, `npx tsc --noEmit` & `vite build` pass) with sole remaining condition **N-L1** (register `L-2..L-5` and `I-3`).
- Section **2b** above records `L-2..L-5` (Open / Deferred to Package 9) and `I-3` (Accepted Informational durability note, not a defect) to close `N-L1` without modifying code or tests.
- Remaining deferred/accepted items: `D-10` (idempotency), `D-15`/`U8` (`GET /api/simulations`), `R-12` (accepted Medium residual risk with `L-1` process-exit caveat), `L-2..L-5` (Open / Deferred Low findings), and `I-3` (Accepted Informational durability note). Commit, push, and Package 4 remain strictly gated on owner authorization.
- **TASK 011 (2026-12-16):** `L-4` part (1) and `L-5` fixed with failing-first regression tests; `L-2`, `L-3`, `L-4` part (2), `R-12`, `D-10` remain Open / Deferred or Accepted, unchanged. No row was removed.
- **TASK 013 (2026-12-16):** Resolved TASK 012 findings `F-UI-01` (all-Dirichlet fallback chart), `B-MEM-01` (bounded `32 MB` `BoundedFieldCache` + `.npz` lazy reload / `410` expiry / `409` SHA-256 tamper guard), `B-ARCH-01` (event-loop isolation via `telemetry`/`control`/`data` threadpools + pre-existing `cancel_simulation` `_jobs_lock` self-deadlock fix), `F-UX-01` (mobile nav scroll/keyboard nav + `BenchmarkLab` sync), and `A-M-MOD` Phase 1 (`CanonicalCaseCatalog` extraction into `catalog.py`); closed `P-OPS-01` workstation boundary & hot WAL backup/restore verification while keeping multi-user OIDC/JWT AuthN, TLS termination, RBAC (`owner_sub`), rate limiting, Phase 2–5 `services.py` refactoring, `P-ENV-01`, `L-2` (`P3-L-2`), `L-3` (`P3-L-3`), `L-4` part (2), `R-12`, and `D-10` explicitly documented as gated/deferred. No row was removed.
- **TASK 014 (2026-12-16):** Independent post-closeout integrity audit verified `3b5bd13` matches `9f9123b` across all source/tests/science (`reverify.py` 5/5, `235` pytest, `11/64` Vitest remain valid) and confirmed `deliverables/` untouched (`130/130`). Assessed Packages A–F & 12 production areas (`1` Implemented & Verified, `8` Partially Implemented, `3` Documented Only: AuthN, RBAC/`owner_sub`, TLS/Proxy), cataloged hot-cache `.npz` re-hash cost & `BenchmarkLab` timing-header copy note (Low), documented `services.py` Phase 2–5 incremental roadmap (incl. `reference_runner.py` shared seam & test hook preservation), and prepared Tracks A/B/C roadmap without altering existing registered risk rows.
- **TASK 015 (2026-12-16):** Extracted `ProblemResolver` (`src/thermosim/backend/problem_resolver.py`, `390` lines) from `SimulationManager`, moved `BackendError` to `core.py` (`0` circular imports), reduced `services.py` to `2,456` lines, and fixed **`L-2` (`P3-L-2`)** so `/compare` reload reconstructs `ProblemSpec` via `build_problem_spec` without re-running hardware/checkpoint/cap admission gates (`152 passed in 88.81s`; `reverify.py` `5/5 ALL PASS`; independent review `0aad5459` `PASS`). `L-3`, `L-4` part (2), `R-12`, and `D-10` remain Open / Deferred or Accepted. No row was removed.
- **TASK 016 (2026-12-16):** Post-TASK-015 full gate verified on `master @ 13d45ce` (after fixing lazy-mount `findByRole` timeout in `mobileUxAndBenchmarkSync.test.tsx`): **`238 passed in 527.32s`** (`pytest`), `tsc` `0`, Vitest `11/64` (`3.58s`), Vite build `17.63s`, `reverify.py` `5/5 ALL PASS`, backend AST `CYCLES: []`, `deliverables/` untouched (`130/130`), and independent review (`3f9e6ad4`) **`PASS`**. `L-3`, `L-4` part (2), `R-12`, and `D-10` remain unchanged. No row was removed.
