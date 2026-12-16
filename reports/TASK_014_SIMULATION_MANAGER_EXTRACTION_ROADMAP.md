# TASK 014 — Incremental `SimulationManager` Extraction Roadmap (Phase 4)

**Target Module:** [`src/thermosim/backend/services.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py) (`2,816` lines post-Phase 1; `SimulationManager` spans `L270–L2816`)  
**Guiding Constraint:** Preserve single-process FastAPI + `BackendRuntime` (`ADR-026`) architecture, zero public HTTP/schema regressions, zero changes to scientific math, compatibility for existing test monkeypatches (`_solve_reference_grid`, `_predict_on_grid`, `_gpu`, `_resolve_validated_case2b_reference`, `_validated_2b_ref_cache`), and strict lock-ordering safety (`_jobs_lock` never held across long compute or SQLite waits where already isolated).

---

## 1. Critical Evaluation of Candidate Boundaries

Before extracting code, coupling analysis of `services.py` (`2,816` lines) shows which boundaries are genuinely cohesive vs. harmful to split:

| Candidate Responsibility | Recommendation | Dependency & Lock Evidence |
|---|---|---|
| **Canonical Case Catalog** | **Completed (Phase 1)** | [`catalog.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/catalog.py) (`236` lines). Owns `_evidence_lock` + `_canonical_metrics_cache`. Remaining tie: `_resolve_problem_and_validate` still imports `get_canonical_case` directly (`services.py:417`). |
| **Cache & Memory Management** | **Do NOT split further** | Already cleanly isolated in `core.py` (`CheckpointCache` + `BoundedFieldCache` spanning `core.py:401–878`, `478` lines; `FieldSnapshot` + `BoundedFieldCache` at `core.py:628–878`, `251` lines) and `store.py` (`JobStore`). |
| **Simulation Lifecycle + Job State/Cancellation + Telemetry** | **Keep unified in thin `SimulationManager` facade** | `submit_simulation`, `_transition_locked`, `cancel_simulation`, `wait_for`, `get_status`, `list_simulations`, `health`, `system_info`, and `shutdown` all synchronize on `self._jobs` via `self._jobs_lock` (`services.py:283`) and `_transition_locked` (`L771–789`). Splitting state tracking from lifecycle locks invites cross-class lock-ordering bugs with zero modularity gain. |
| **Problem Resolution & Admission Validation** | **Extract (Phase 2)** | Pure config/physics-spec construction (`L110–118`, `L188–267`, `L413–674`); needs `BackendSettings` and `CheckpointCache` (uses `get_canonical_case` directly at `services.py:417`, and can optionally accept `CanonicalCaseCatalog`). Zero `_jobs_lock` or `JobStore` dependency. |
| **Result Snapshot Retrieval & Presentation** | **Extract (Phase 3)** | `L1824–2189` (`_open_completed_snapshot`, `_prepare_results_payload`, `_build_results_from_snapshot`, `get_results`, `get_results_binary`). Reads `_jobs` via callback/state reader, `JobStore`, and `BoundedFieldCache`. |
| **Shared Reference Solver Helpers** | **Extract BEFORE / WITH Phase 4 (`Phase 3.5`)** | `_solve_reference_grid` (`L1394–1422`) and `_classify_reference_quality` (`L1376–1392`) are called by **both** `_execute_job` (`L953–956`, Phase 5) and `_compute_comparison_from_snapshot` (`L2409, 2432–2433`, Phase 4), and `_solve_reference_grid` is monkeypatched in **8 test files** including `test_reliability_compare_admission.py`. Extracting `reference_runner.py` (or passing injected `solve_reference_grid` / `classify_reference_quality` callables through `SimulationManager`) prevents Phase 4 (`comparator.py`) from depending on Phase 5 (`executor.py`). |
| **Reference Comparison & Authoritative Case-2B Cache** | **Extract (Phase 4)** | `L2191–2816` (`_resolve_validated_case2b_reference`, `_prepare_comparison_payload`, `_compute_comparison_from_snapshot`, `compare_with_reference*`). Owns `_validated_2b_lock` and `_high_nt_2b_ref_cache`; interacts with lifecycle via a proposed `on_compare_outcome` callback replacing the inline `_jobs_lock` + `self.store.update_validation` + nested `@staticmethod _monotonic_compare_outcome` (`services.py:2559–2687`). |
| **Scientific Execution & Energy Audit Pipeline** | **Extract (Phase 5)** | `L836–1422` (`587` lines total: `_gpu` `11` L, `_execute_job` `488` L, `_predict_on_grid` `38` L, `_classify_reference_quality` `17` L, `_solve_reference_grid` `29` L, plus blank lines). Refactoring `_execute_job` to emit stage updates/commits via callbacks cleanly decouples scientific compute from persistence/eviction while honoring monkeypatchable hooks on `SimulationManager`. |

---

## 2. Detailed Incremental Extraction Plan (Phases 2–5)

### Phase 2 — Extract `ProblemResolver` -> `src/thermosim/backend/problem_resolver.py` (~`350` lines)
- **Current Source & Exact Lines:** `services.py:30–36` (physics imports `BoundaryCondition`, `MaterialProperties`, `ProblemSpec`, `get_canonical_case`), `L110–118` (`_ResolvedProblem`), `L188–213` (`_build_ic_callable`), `L216–259` (`_has_t0_dirichlet_ic_mismatch`), `L262–267` (`_bc_to_domain`), `L413–674` (`_resolve_problem_and_validate`). Total extracted source blocks = `351` lines (`9 + 80 + 262`).
- **Proposed Boundary:** `ProblemResolver(settings: BackendSettings, checkpoint_cache: CheckpointCache)` exposing:
  - `resolve(req: SimulationRunRequest) -> _ResolvedProblem`
  - `reconstruct_problem_from_request(req: SimulationRunRequest) -> ProblemSpec` *(cleanly resolves deferred `P3-L-2` during `/compare` reload without re-running hardware/checkpoint admission gates!)*
- **Callers & Dependencies:**
  - `SimulationManager.submit_simulation` (`services.py:690`)
  - `_open_completed_snapshot` when `need_problem=True` (`services.py:1966`)
  - Test caller: [`tests/test_package8_api_cleanups.py:22`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package8_api_cleanups.py) imports `_has_t0_dirichlet_ic_mismatch` from `thermosim.backend.services` -> **must preserve re-export alias in `services.py`**.
- **Interface Compatibility:** Keep `mgr._resolve_problem_and_validate(req)` delegator and re-export `_has_t0_dirichlet_ic_mismatch` in `services.py`.
- **Required Contract Tests:** Direct unit tests verifying custom IC/BC/`t_max`/`dimension`/hardware RAM/VRAM admission errors (`422`), canonical lock checks, and `reconstruct_problem_from_request` reload succeeding even if GPU/checkpoint state changed post-run (`P3-L-2`).
- **Rollback Strategy:** Single-module `git revert`; re-inline `_resolve_problem_and_validate` with zero database or API schema side effects.
- **Risk & Complexity:** **Low Risk / Low Complexity** (`~330` net lines removed from `services.py` -> `~2,486` lines).

### Phase 3 — Extract `ResultsPresenter` -> `src/thermosim/backend/presenter.py` (~`380` lines)
- **Current Source & Exact Lines:** `services.py:1824–2043` (`_open_completed_snapshot`, `220` lines), `L2045–2066` (`_prepare_results_payload`), `L2068–2148` (`_build_results_from_snapshot`), `L2150–2189` (`get_results`, `get_results_binary`). Total = `366` lines.
- **Proposed Boundary:** `ResultsPresenter(settings: BackendSettings, field_cache: BoundedFieldCache, store: JobStore | None, problem_reconstructor: Callable[[SimulationRunRequest], ProblemSpec], read_mem_job: ...)` exposing `open_completed_snapshot(...)`, `get_results(...)`, `get_results_binary(...)`.
- **Callers & Dependencies:** `api.py` routes call `SimulationManager.get_results*`; `ReferenceComparator` consumes `open_completed_snapshot(..., need_problem=True)`. Uses locked callback `read_mem_job` / expiry update so `ResultsPresenter` never holds `_jobs_lock` during disk I/O or `verify_result_integrity`.
- **Interface Compatibility:** `SimulationManager.get_results`, `get_results_binary`, `_open_completed_snapshot`, `_prepare_results_payload` remain thin delegations.
- **Required Contract Tests:** Preserve `test_binary_transport.py`, `test_task013_memory_bounds.py` (`409` tamper, `410` ephemeral/persistent expiry, transient `0 MB` borrow), `test_package6_transport_e2e.py`, and `test_task013_event_loop.py`.
- **Rollback Strategy:** Revert module and restore methods onto `SimulationManager`; zero SQLite schema or `.npz` format impact.
- **Risk & Complexity:** **Medium Risk / Medium Complexity** (`~350` net lines removed from `services.py` -> `~2,136` lines).

### Phase 3.5 — Shared Reference Solver Helper -> `src/thermosim/backend/reference_runner.py` (~`65` lines)
- **Current Source & Exact Lines:** `services.py:1376–1392` (`_classify_reference_quality`, `17` lines) and `L1394–1422` (`_solve_reference_grid`, `29` lines).
- **Why Mandatory Before Phase 4:** `_compute_comparison_from_snapshot` (`L2409, 2432, 2433`) and `_execute_job` (`L953–956`) both call these two methods. Moreover, **8 test files** directly monkeypatch `mgr._solve_reference_grid`:
  - [`test_api_routes_and_validation.py:154-185`](file:///F:/wce%202027%20thermosim%20AI/tests/test_backend/test_api_routes_and_validation.py)
  - [`test_reliability_compare_admission.py:34-119`](file:///F:/wce%202027%20thermosim%20AI/tests/test_backend/test_reliability_compare_admission.py) *(exercises `/compare` admission concurrency)*
  - [`test_reliability_logging.py:53-72`](file:///F:/wce%202027%20thermosim%20AI/tests/test_backend/test_reliability_logging.py)
  - [`test_reliability_persistence.py:414-436`](file:///F:/wce%202027%20thermosim%20AI/tests/test_backend/test_reliability_persistence.py)
  - [`test_reliability_shutdown.py:97-104`](file:///F:/wce%202027%20thermosim%20AI/tests/test_backend/test_reliability_shutdown.py)
  - [`test_reliability_wait.py:20-170`](file:///F:/wce%202027%20thermosim%20AI/tests/test_backend/test_reliability_wait.py)
  - [`test_task013_event_loop.py:259-322`](file:///F:/wce%202027%20thermosim%20AI/tests/test_backend/test_task013_event_loop.py)
  - [`test_package2r_remediation.py:234-294`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package2r_remediation.py)
- **Compatibility Strategy:** Move implementation to `reference_runner.py` (`solve_reference_grid`, `classify_reference_quality`) and inject dynamic lookup callables (`lambda ...: self._solve_reference_grid(...)`) into `ReferenceComparator` & `SimulationExecutor` (or update tests intentionally in the same PR), keeping `SimulationManager._solve_reference_grid` as the thin monkeypatchable seam during transition.
- **Risk & Complexity:** **Low Risk / Low Complexity** (`~45` net lines removed -> `~2,091` lines).

### Phase 4 — Extract `ReferenceComparator` -> `src/thermosim/backend/comparator.py` (~`640` lines)
- **Current Source & Exact Lines:** `services.py:2191–2331` (`_resolve_validated_case2b_reference`, `141` lines), `L2333–2354` (`_prepare_comparison_payload`), `L2356–2781` (`_compute_comparison_from_snapshot`, `426` lines), `L2783–2816` (`compare_with_reference*`). Move `_validated_2b_lock`, `_validated_2b_ref_cache`, `_high_nt_2b_ref_cache`, and `RegularGridInterpolator` cleanly.
- **Proposed Boundary & Test Compatibility:** `ReferenceComparator(settings, presenter, solve_reference_grid, classify_reference_quality, on_compare_outcome)` exposing `compare`, `compare_binary`, and `resolve_validated_case2b_reference`.
  - **Crucial Test Hook [`test_package2s_remediation.py:459-482`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package2s_remediation.py):** Monkeypatches `mgr._resolve_validated_case2b_reference` **and** asserts `mgr._validated_2b_ref_cache is not None` and `mgr._validated_2b_ref_cache[3].flags.writeable is False`. Therefore, `SimulationManager` MUST expose a forwarding property `_validated_2b_ref_cache` (delegating getter/setter to `self.comparator._validated_2b_ref_cache`) and `ReferenceComparator` must route Case-2B resolution via injected `resolve_2b_ref` (calling `self._resolve_validated_case2b_reference` on manager) or migrate that test alongside extraction.
- **Interface Compatibility & Outcomes:** Replace inline `_jobs_lock` + `self.store.update_validation` + nested `_monotonic_compare_outcome` (`L2559–2687`) with `SimulationManager._apply_compare_outcome` (`on_compare_outcome` callback).
- **Required Contract Tests:** `test_backend_scientific_integration.py`, `test_package2s_remediation.py`, `test_package2r_remediation.py`, `test_package2t_remediation.py`, `test_binary_transport.py`, `test_reliability_compare_admission.py`.
- **Rollback Strategy:** Revert file cleanly; cached 2B reference tensors are lazy in-memory only.
- **Risk & Complexity:** **Medium Risk / Medium Complexity** (`~610` net lines removed from `services.py` -> `~1,481` lines).

### Phase 5 — Extract `SimulationExecutor` -> `src/thermosim/backend/executor.py` (~`550` lines)
- **Current Source & Exact Lines:** `services.py:836–846` (`_gpu`, `11` lines), `L848–1335` (`_execute_job`, `488` lines), `L1337–1374` (`_predict_on_grid`, `38` lines) = `537` source lines remaining after Phase 3.5.
- **Proposed Boundary & Test Compatibility:** Extract compute/training/inference/energy-audit orchestration into `SimulationExecutor.run(...)` using stage/abort/persistence callbacks (`on_stage`, `check_abort`, `commit_success`, `commit_failure`).
  - **Crucial Test Hooks:** [`test_reliability_abort.py:189-254`](file:///F:/wce%202027%20thermosim%20AI/tests/test_backend/test_reliability_abort.py) and [`test_package2r_remediation.py:206-213`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package2r_remediation.py) directly monkeypatch `mgr._predict_on_grid` and call/enter `mgr._gpu()`. Preserve `SimulationManager._predict_on_grid` and `_gpu` thin delegates with dynamic callback wiring (`lambda ...: self._predict_on_grid(...)`, `self._gpu(...)`) until tests target `SimulationExecutor` directly.
- **Interface Compatibility & Sequencing:** Must execute last because `_execute_job` touches GPU mutex, TF32 guard, canonical evidence (`catalog`), PINN training/inference, `.npz` atomic persistence + late-abort unlink, and `BoundedFieldCache.put`.
- **Required Contract Tests:** Full suite (`235+` tests) covering `test_reliability_abort.py`, `test_reliability_persistence.py`, `test_reliability_shutdown.py`, `test_task013_memory_bounds.py`, and `reverify.py`.
- **Rollback Strategy:** Atomic revert to `SimulationManager._execute_job`; zero persistent format changes.
- **Risk & Complexity:** **Medium-High Risk / High Complexity** (`~510` net lines removed from `services.py` -> `~971` focused facade lines).

---

## 3. Target Module Size Projection (`services.py`)

| Milestone | Module(s) Added / Updated | Est. Net Change | Estimated `services.py` Line Count |
|---|---|---|---|
| **Current (`3b5bd13`, Post-Phase 1)** | `catalog.py` (`236` lines) | `-196` | **`2,816`** |
| **After Phase 2** | `problem_resolver.py` (~`350` lines) | `~-330` | `~2,486` |
| **After Phase 3** | `presenter.py` (~`380` lines) | `~-350` | `~2,136` |
| **After Phase 3.5** | `reference_runner.py` (~`65` lines) | `~-45` | `~2,091` |
| **After Phase 4** | `comparator.py` (~`640` lines) | `~-610` | `~1,481` |
| **After Phase 5** | `executor.py` (~`550` lines) | `~-510` | `~971` (thin thread-safe manager facade) |
