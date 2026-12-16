# TASK 013 — Package F: `SimulationManager` Responsibility Map & Incremental Extraction (`A-M-MOD`)

**Finding Addressed:** `A-M-MOD` (Low/Architectural Debt, from `reports/CLAUDE_TASK_012_INDEPENDENT_REVIEW.md`)  
**Scope:** Full responsibility map of `src/thermosim/backend/services.py` (`3,012` lines pre-extraction), target modular boundaries, and incremental extraction of `CanonicalCaseCatalog` into `src/thermosim/backend/catalog.py` (`236` lines cleanly structured, `2,816` lines post-extraction in `services.py`).  
**Baseline:** `master` @ `f32fd62`

---

## 1. Responsibility Map of `src/thermosim/backend/services.py` (Before Package F)

| Cohesive Responsibility Group | Pre-Extraction Methods / Symbols | Pre-Extraction Scope | Proposed Target Module | Extraction Status |
|---|---|---|---|---|
| **1. Canonical Case Catalog & Evidence** | `_read_canonical_evidence`, `_read_canonical_metrics`, `_case_checkpoint_info`, `list_cases`, `get_case`, `_evidence_lock`, `_canonical_metrics_cache` | `L288–L293, L298–L412, L512–L607` (~217 lines) | `src/thermosim/backend/catalog.py` (`CanonicalCaseCatalog`) | **Extracted in Package F** |
| **2. Problem Resolution & Admission Guard** | `_ResolvedProblem`, `_build_ic_callable`, `_has_t0_dirichlet_ic_mismatch`, `_bc_to_domain`, `_resolve_problem_and_validate` | `L111–L121, L189–L270, L609–L871` (~356 lines) | `src/thermosim/backend/problem_resolver.py` (`ProblemResolver`) | Proposed Phase 2 |
| **3. Simulation Execution & Abort / GPU Pipeline** | `_abort_requested`, `_raise_for_abort`, `_check_abort`, `_gpu`, `_execute_job`, `_predict_on_grid`, `_classify_reference_quality`, `_solve_reference_grid` | `L1002–L1619` (~618 lines) | `src/thermosim/backend/executor.py` (`SimulationExecutor`) | Proposed Phase 3 |
| **4. Results Snapshot Access & Binary Packing** | `_open_completed_snapshot`, `_prepare_results_payload`, `_build_results_from_snapshot`, `get_results`, `get_results_binary` | `L2019–L2386` (~368 lines) | `src/thermosim/backend/presenter.py` (`ResultsPresenter`) | Proposed Phase 4 |
| **5. Reference Comparison & Case-2B Audit** | `_resolve_validated_case2b_reference`, `_aligned_step`, `_prepare_comparison_payload`, `_compute_comparison_from_snapshot`, `_monotonic_compare_outcome`, `compare_with_reference`, `compare_with_reference_binary` | `L2387–L3012` (~626 lines) | `src/thermosim/backend/comparator.py` (`ReferenceComparator`) | Proposed Phase 5 |
| **6. Job Lifecycle, Store Sync, History & Health** | `SimulationManager` facade, `_SimulationJob`, `shutdown`, `health`, `system_info`, `submit_simulation`, `_transition_locked`, `wait_for`, `get_status`, `cancel_simulation`, `list_simulations`, `_history_item_from_*`, `get_metadata` | `L122–L188, L414–L511, L872–L1001, L1620–L2018` + module helpers (~827 lines) | `src/thermosim/backend/services.py` (`SimulationManager` coordinator) | Retained core facade |

---

## 2. Incremental Extraction Executed: `CanonicalCaseCatalog` (`catalog.py`)

### Boundary & Design Decisions
1. **Pure Domain/Artifact Isolation (`src/thermosim/backend/catalog.py`):**
   - `CanonicalCaseCatalog(outputs_dir)` encapsulates canonical checkpoint inspection (`manifest.json` + `model.pt` SHA-256 hashing), content-addressed caching of `metrics.json` + `eval_manifest.json` digests guarded by its own leaf `_evidence_lock`, and canonical `CaseSummaryResponse` / `CaseDetailResponse` construction.
   - Zero dependency on FastAPI, SQLite `JobStore`, or `_jobs_lock` — eliminating lock coupling and avoiding circular imports (`CanonicalCaseCatalog.get_case()` raises `KeyError`, which `SimulationManager.get_case()` translates into HTTP `404 case_not_found`).
2. **Eliminated Internal Duplication:**
   - Consolidated the shared checkpoint-info + evidence-verification + `build_validation_assessment` logic previously duplicated across `SimulationManager.list_cases` and `SimulationManager.get_case` into one helper `_inspect_case(prob)`.
3. **100% Backwards-Compatible Public & Internal Contracts:**
   - `SimulationManager.list_cases()`, `get_case(case_id)`, `_read_canonical_evidence(...)`, `_read_canonical_metrics(...)`, and `_case_checkpoint_info(...)` delegate cleanly to `self.catalog`, keeping every public API endpoint and existing internal/test hook intact.
   - Reduced `src/thermosim/backend/services.py` from `3,012` lines to `2,816` lines (`-196` net lines), moving catalog logic into a cohesive `236`-line module (`src/thermosim/backend/catalog.py`) with a typed `_InspectedCase` dataclass.

---

## 3. Verification

- **New Package F Contract Suite (`tests/test_backend/test_task013_catalog_refactor.py`):** **2 passed** verifying standalone `CanonicalCaseCatalog` evidence caching, file-mutation invalidation, `.pt` SHA-256 tamper rejection, `KeyError` -> `404` mapping, API route parity, and preserved internal `SimulationManager` delegator hooks.
- **Backend & Remediation Regression (`tests/test_backend/test_task013_catalog_refactor.py`, `tests/test_backend/test_api_routes_and_validation.py`, `tests/test_package2r_remediation.py`, `tests/test_package2s_remediation.py`, `tests/test_package2t_remediation.py`, `tests/test_package8_api_cleanups.py`):** **26 passed in 27.15s**.
