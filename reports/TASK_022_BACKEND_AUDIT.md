# TASK 022 — Backend Quality & Correctness Audit

## 1. Scope & Methodology

Audited the FastAPI + SciPy/PyTorch backend package ([`src/thermosim/backend/`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend)) across problem resolution, SI/dimensionless validation, execution device routing, SQLite job state management, CSP/security headers, and error handling. Three concrete correctness bugs were discovered, fixed, and covered with dedicated regression tests in [`tests/test_task022_backend_regressions.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_task022_backend_regressions.py).

---

## 2. Confirmed Defects & Fixes

### 2.1 Defect 1: `Case-0` with Material Override Bypassed SI Temperature Validation
- **Location:** [`src/thermosim/backend/problem_resolver.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/problem_resolver.py) (`L173-208`)
- **Root Cause:** `Case-0` defaults to dimensionless DeepXDE units (`is_si=False`). When a caller supplied a physical `material` override for `Case-0`, the resolver updated the output unit metadata label to `"SI (m, s, K, W, kg, J)"` while leaving `is_si=False` internally. Subsequent initial/boundary temperature validators therefore skipped positive-Kelvin (`> 0 K`) physical bounds checks.
- **Fix:** Updated unit classification when `material` is overridden on `Case-0` so `is_si` matches the emitted SI unit system, enforcing strict positive-Kelvin checks consistently.

### 2.2 Defect 2: Reference Solvers Could Accept or Misreport CUDA GPU Execution
- **Location:** [`src/thermosim/backend/problem_resolver.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/problem_resolver.py) (`L309-340`)
- **Root Cause:** Analytical and sparse Crank-Nicolson (`splu`) reference solvers always execute on CPU. Previously, requesting `execution_mode="reference"` paired with `parallel_backend="cuda_gpu"` was neither rejected nor coerced cleanly, allowing job specs/provenance metadata to report CUDA target devices for CPU numerical runs.
- **Fix:**
  - Rejected explicit `execution_mode="reference"` + `parallel_backend="cuda_gpu"` combinations with HTTP `422` (`conflicting_device`).
  - Forced `target_device="cpu"` on all `reference` execution requests so job metadata and VRAM telemetry accurately reflect CPU execution.

### 2.3 Defect 3: Failed Thread/Process Executor Submission Left Orphaned `'queued'` Rows in SQLite
- **Location:** [`src/thermosim/backend/services.py`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py) (`L374-396`)
- **Root Cause:** Simulation records were inserted into SQLite as `queued` prior to `self.runtime.executor.submit(...)`. If executor submission raised an exception (e.g., broken/shutdown pool or resource failure), the exception propagated without transitioning the SQLite record, leaving phantom `'queued'` jobs forever in `index.db`.
- **Fix:** Wrapped `self.runtime.executor.submit(...)` in a `try/except` block that transitions the persisted job status to failed/interrupted with error diagnostics and returns HTTP `503` (`executor_unavailable`).

---

## 3. Verification Results

Executed backend & scientific verification suite via `.venv\Scripts\python.exe -m pytest`:
- [`tests/test_task022_backend_regressions.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_task022_backend_regressions.py) (3 regression tests covering `Case-0` material SI validation, `reference` + `cuda_gpu` `422 conflicting_device` + CPU device metadata, and executor failure SQLite rollback `503`).
- [`tests/test_environment_and_specs.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_environment_and_specs.py), [`tests/test_analytical_and_crank_nicolson.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_analytical_and_crank_nicolson.py), [`tests/test_mms_and_convergence.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_mms_and_convergence.py), [`tests/test_energy_conservation.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_energy_conservation.py), [`tests/test_dependencies_lock.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_dependencies_lock.py), [`tests/test_package2_scientific_integrity.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_package2_scientific_integrity.py), [`tests/test_package8_api_cleanups.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_package8_api_cleanups.py), [`tests/test_frontend_csp.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_frontend_csp.py), [`tests/test_fullstack_integration.py`](file:///f:/wce%202027%20thermosim%20AI/tests/test_fullstack_integration.py).
- **Result:** **44 passed in `43.33 s`**, 0 failures (pytest tests run in isolated temporary directories). Local `runs/backend/index.db` retains `18` completed session rows (`13` prior baseline runs + `5` UI QA runs).
