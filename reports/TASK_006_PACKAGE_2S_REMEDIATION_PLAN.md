# TASK 006 — Package 2S: Cross-Run & Scientific Evidence Integrity Remediation Plan

**Baseline Commit:** `17f40a498bea2a4e776cf219288caa1631394e9d`  
**Input Reviews:**
- [`reports/TASK_006_PACKAGE_2_FRESH_ADVERSARIAL_REVIEW.md`](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_2_FRESH_ADVERSARIAL_REVIEW.md)
- [`reports/TASK_006_PACKAGE_2_REVIEW_EVIDENCE.md`](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_2_REVIEW_EVIDENCE.md)
- [`reports/TASK_006_PACKAGE_2R_FRESH_INDEPENDENT_REVIEW.md`](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_2R_FRESH_INDEPENDENT_REVIEW.md)
- [`reports/TASK_006_PACKAGE_2R_INDEPENDENT_EVIDENCE.md`](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_2R_INDEPENDENT_EVIDENCE.md)

**Scope Constraint:** Backend (`src/thermosim/backend/{core,schemas,services,validation}.py`), Frontend (`frontend/src/{App.tsx,api/client.ts,types/api.ts,components/{OverviewDashboard,VisualisationSuite}.tsx}`), tests (`tests/`), and reports (`PROGRESS.md`, `reports/`). Zero modifications to `src/thermosim/{physics,pinn,reference,parallel}`, `experiments/`, or `WCE_Hackathon_2027_PS3.pdf`.

---

## 1. Comprehensive Finding-to-Fix Matrix

### F-H1 (High) — Cross-Run Comparison Contamination & Unscoped State Attribution

- **Root Cause:**
  1. In [`App.tsx`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/App.tsx) (`handleRunComparison`), `const simId = results.simulation_id` is captured before `await apiClient.compareWithReference(simId, ...)`, and upon completion `setComparison(cmp)` executes unconditionally without checking whether `results` still displays `simId` or whether a run switch/new comparison occurred while in flight. Switching runs does not cancel/invalidate pending comparison generations.
  2. In [`VisualisationSuite.tsx`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/components/VisualisationSuite.tsx), `activeAssessment`, CSV header assembly (`buildFrameCsvContent`), Compare plots, and JSON export (`handleExportJson`) read `comparison` directly without verifying `comparison.simulation_id === results.simulation_id`, and allow `comparison.validation_assessment` to override the run's stored `metadata.validation_assessment`.
- **Affected Files & Functions:**
  - `frontend/src/App.tsx`: `handleRunComparison`, `loadSimulationOutput`, `handleSubmitSimulation`, `invalidateComparison` (new), refs `activeResultSimIdRef`, `compareGenRef`, `compareRunIdRef`, `compareAbortRef`.
  - `frontend/src/api/client.ts`: `requestJson`, `compareWithReference`, `getSimulationResults` (add optional `{ signal?: AbortSignal }` + explicit `AbortError` mapping so aborted requests are never misreported as `"network_unreachable"`).
  - `frontend/src/components/VisualisationSuite.tsx`: `buildFrameCsvContent`, `VisualisationSuite` (`activeComparison`, `comparePlots`, `activeAssessment` / stored-job-vs-comparison split, `handleExportJson`, Compare tab panel).
  - `src/thermosim/backend/schemas.py` & `src/thermosim/backend/services.py` & `frontend/src/types/api.ts`: Add `CompareResponse.job_validation_assessment: ValidationAssessment | None = None` returning the locked authoritative stored job assessment (`(job.metadata or snap_meta).validation_assessment`) so updating `results.metadata.validation_assessment` on authoritative comparison preserves strict backend provenance parity without cross-scope conflation.
- **Proposed Correction:**
  1. Maintain `activeResultSimIdRef`, `compareGenRef`, `compareRunIdRef`, and `compareAbortRef` in `App.tsx`. Whenever runs switch (`loadSimulationOutput(simId)` start/completion) or a new run is submitted (`handleSubmitSimulation`), invoke `invalidateComparison()` which increments `compareGenRef.current`, clears `compareRunIdRef.current`, aborts any pending `/compare` `AbortController`, resets `isComparing=false`, and clears `comparison=null`.
  2. In `handleRunComparison(solver)`: capture `simId = results.simulation_id`, increment `compareGenRef.current` into `myGen`, set `compareRunIdRef.current = simId`, attach a fresh `AbortController`. Send `expected_simulation_id: simId` in the `CompareRequest` body alongside `/api/simulations/${simId}/compare` (backend verifies `req.expected_simulation_id == sim_id` or returns HTTP 409) so every comparison request carries an immutable run identity in both URL and payload. Ignore `request_aborted` errors. Before **any** state write (`setComparison`, `setRecentRuns`, `setResults`, `setBannerError`, `setIsComparing`) and inside functional state updaters (`prev`), enforce: `compareGenRef.current === myGen && activeResultSimIdRef.current === simId && cmp.simulation_id === simId`. Inside `setResults((prev) => ...)`, explicitly overwrite `metadata.validation_assessment` with `cmp.job_validation_assessment ?? prev.metadata.validation_assessment` alongside `metadata.scientifically_validated` (`storedSci`), `metadata.validation_disclaimer` (`storedLabel`), and `metadata.reference_solver` (when authoritative) so the stored 8-axis panel refreshes cleanly after same-run comparisons without stale pre-comparison axes (Challenger Blocker 2). Any delayed/mismatched response is discarded completely without mutating any state.
  4. In `VisualisationSuite.tsx`: derive `const activeComparison = comparison && comparison.simulation_id === results.simulation_id ? comparison : null;`. Drive header badge, 8-axis stored-verdict panel, CSV header (`validation_status`, `validation_label`, `scientifically_validated`), Provenance panel, and JSON export top-level `validation_assessment` strictly from the **stored job verdict** (`metadata.validation_assessment`). Display `activeComparison.validation_assessment` strictly inside the PINN vs Reference tab as comparison-scope assessment (also exported as `comparison_validation_assessment` + `comparison: activeComparison` in JSON). Only pass `activeComparison` into `buildFrameCsvContent`, which independently verifies `activeComparison?.simulation_id === results.simulation_id` as defense-in-depth!
- **Regression Test:** `tests/test_package2s_frontend.py` — Playwright Chromium deterministic delayed-response interception via `page.route`:
  1. Run A (`Case-1B`, `101x201`, clean `pass`), trigger `/compare` and hold response behind a controlled promise/barrier.
  2. Switch to Workspace, run B (`Case-0`, `101x21`, `pass_with_limitations`), allow B's results to render (`Canonical Gates Passed (With Disclosed Limitations)`).
  3. Release A's delayed `/compare` response. Verify B's Results header, 8-axis panel, resolution (`101x21`), Compare tab empty prompt (NOT A's metrics/heatmap), exported CSV header (`Case-0`, `simulation_id=B`, `validation_status=pass_with_limitations`, `scientifically_validated=true`), and exported JSON (`validation_assessment.overall_status == "pass_with_limitations"`, `comparison is null`, `provenance.case_id == "Case-0"`, `0` `"Canonical Validated"` badges) remain exclusively B's.
  4. Also test switching between two distinct runs of the **same case** (`Case-1B` run 1 `21x11` vs `Case-1B` run 2 `101x201`) with a delayed `/compare` on run 1 returning after run 2 loads -> run 2 displays only run 2's ID, resolution, and empty comparison state.
- **Acceptance Criterion:** Delayed `/compare` responses (cross-case or same-case) never alter any visible badge, metric, chart, provenance panel, CSV download, or JSON download of the active run, nor throw unhandled/misleading errors.

---

### F-M1 (Medium) — Preserve Coarse Reference Caveats Across Comparisons

- **Root Cause:** In `services.py:1550-1569` (`compare_with_reference`), `reference_quality_kind=ref_quality_kind` passes the **comparison** solver's quality kind (e.g. `validated_benchmark_subgrid`) into `build_validation_assessment(...)` instead of the primary reference job's own quality kind (`job.reference_quality_kind`, e.g. `coarse_on_grid_cn`). `validation.py:266, 915` therefore drops `"Coarse/on-grid Crank-Nicolson discretization..."` and overwrites `"Canonical Reference Solver (Coarse Grid)"` with `"Canonical Reference Solver"`, causing Recent Runs (`OverviewDashboard.tsx:115`) to flip from amber `"Reference (Coarse Grid)"` to cyan `"Reference Solver"`.
- **Affected Files & Functions:**
  - `src/thermosim/backend/validation.py`: `build_validation_assessment` (add `comparison_reference_quality_kind: str | None = None`).
  - `src/thermosim/backend/services.py`: `compare_with_reference` (snapshot `snap_ref_quality_kind = job.reference_quality_kind`, pass primary `reference_quality_kind=(snap_ref_quality_kind if snap_exec_mode == "reference" else ref_quality_kind)` and `comparison_reference_quality_kind=ref_quality_kind`; enforce monotonic preservation of coarse-grid limitations/labels on `job.metadata` write-back).
- **Proposed Correction:**
  - Separate primary run quality (`reference_quality_kind`) from comparison reference quality (`comparison_reference_quality_kind`).
  - Explicitly update `validation.py:743` so axis 7 consumes `comparison_reference_quality_kind` first: `eff_ref_kind = comparison_reference_quality_kind or reference_quality_kind or ("coarse_on_grid_cn" if live_compare_is_coarse else "analytical_exact")` (Challenger Blocker 1). Meanwhile, run-level M-3 coarse caveats and model labels (`validation.py:266, 915`) read strictly the primary run's `reference_quality_kind` (`"coarse_on_grid_cn"`), so running a subgrid-validated comparison on a coarse `Case-2B` CN run reports `validated_benchmark_subgrid` on axis 7 while preserving the run's own `coarse_on_grid_cn` metadata, `"Canonical Reference Solver (Coarse Grid)"` label, and coarse discretization caveat.
  - In `compare_with_reference` locked write-back, explicitly ensure `job.metadata.reference_quality_kind` is never upgraded from `"coarse_on_grid_cn"` and `"Coarse Grid"` / coarse limitations are monotonically preserved across multiple comparisons. Also add a mid-flight client-disconnect / concurrent compare-vs-lock write-back test (`test_package2s_remediation.py`).
- **Regression Test:** `tests/test_package2s_remediation.py` — Run `Case-2B` `reference` at `21x21x21` and `9x9x9`, assert pre-compare label `"Canonical Reference Solver (Coarse Grid)"`, `reference_quality_kind == "coarse_on_grid_cn"`, and coarse limitation; run 2 consecutive `/compare` (`auto` and `crank_nicolson`); verify `metadata`, `status`, `CompareResponse.job_validation_label`, CSV/overview badge alignment all still preserve `"Canonical Reference Solver (Coarse Grid)"`, `reference_quality_kind == "coarse_on_grid_cn"`, and the coarse discretization caveat.
- **Acceptance Criterion:** Coarse canonical reference runs retain `(Coarse Grid)` label, `coarse_on_grid_cn` metadata, and amber UI badge before and after any sequence of `/compare` calls.

---

### F-M2 (Medium) — Content-Addressed Evidence Cache & Thread-Safe Validation (`F-L2` paired)

- **Root Cause:** `_canonical_metrics_cache` in `services.py:199-264` is keyed solely on `(m_mtime_ns, e_mtime_ns, pt_mtime_ns)` without locking (`threading.Lock`) or content verification. Replacing `metrics.json` or `model.pt` while restoring `st_mtime_ns` (e.g. `os.utime`) serves stale passing cached metrics. Furthermore, on Windows `st_ctime_ns` is file creation time rather than metadata change time, so stat-only checks cannot safely detect in-place overwrites with preserved timestamps. Similarly `CheckpointCache.get` (`core.py:125`) never checks on-disk changes to `model.pt`/`manifest.json` (`F-L2`).
- **Affected Files & Functions:**
  - `src/thermosim/backend/services.py`: `SimulationManager.__init__`, `_read_canonical_evidence`.
  - `src/thermosim/backend/core.py`: `CheckpointCache.get`, `CachedCheckpoint` (add `manifest_sha256: str`).
- **Proposed Correction:**
  - Add `self._evidence_lock = threading.Lock()` in `SimulationManager`.
  - In `_read_canonical_evidence`:
    - Read raw bytes of `metrics.json` (~2.3 KB) and `eval_manifest.json` (~2.5 KB) and compute `(len(b), hashlib.sha256(b).hexdigest())` on every lookup; only reuse the cached parsed JSON dicts/validation tuple under `_evidence_lock` when BOTH `metrics_digest` and `eval_manifest_digest` match. Any byte change (even same-size + same-mtime) immediately triggers clean re-parse & re-verification, and atomic snapshot under `_evidence_lock` prevents exposing partially populated entries.
    - Compute SHA-256 directly on `model.pt` bytes (observed canonical checkpoints are `54 KB–407 KB`, taking `<0.3 ms` per file in C/OpenSSL — zero stat-blindness on Windows `os.utime` + same-size replacement!) OR verify inside `_evidence_lock` against `cached_pt_sha`. Hashing `54–407 KB` directly makes same-size, preserved-timestamp checkpoint replacement 100% detectable on Windows & POSIX without expensive `torch.load` deserialization.
  - Pair with **F-L2** in `core.py` `CheckpointCache.get`: inside `self._lock`, hash on-disk `model.pt` and `manifest.json` (`<0.3 ms`); if files were deleted or `(model_sha, manifest_sha)` differs from cached `CachedCheckpoint`, evict `(case_id, *)` entries and reload cleanly from disk (avoiding `torch.load` whenever hashes match!).
- **Regression Test:** `tests/test_package2s_remediation.py` —
  1. Same-size replacement of `metrics.json` (`"pde": 1e-6` -> `"pde": 1e+0` padded to identical byte length) with `os.utime` preserving exact `(atime_ns, mtime_ns)`.
  2. Different-size replacement of `metrics.json` with preserved `mtime_ns`.
  3. Deletion and recreation, corrupt-to-valid, and valid-to-corrupt transitions.
  4. Same-size / timestamp-preserved replacement of `model.pt` verifying cache + `CheckpointCache` invalidation.
  5. Multi-threaded concurrent assessment + invalidation stress test verifying zero partial cache reads or crashes.
- **Acceptance Criterion:** Cache hit never serves stale parsed metrics or stale model weights under same-size, different-size, deleted, corrupt, concurrent, or preserved-timestamp file mutations, while avoiding redundant JSON parsing and `torch.load` when content hashes match.

---

### F-M3 (Medium) — Enforce Required 401-Step Refinement Evidence

- **Root Cause:** `src/thermosim/pinn/evaluate.py:191-229` (`audit_pinn_energy_convergence`) and all 5 canonical `metrics.json` files specify multi-level temporal refinement ending at `nt = 401` (`nt_levels: [101, 201, 401]` or default `(201, 401)` in `test_pinn_scientific_validation.py:107`), where `"The gated value is the finest level; it counts only if the last two levels agree"`. In `validation.py:611-686`, `nt_verified_401` only altered summary text (`"Nt=401"` vs `"converged"`), so synthetic evidence with `nt_levels = [101]` (`converged: true`) falsely passed. Moreover, at validated grid (`at_val_grid` where live `nt` is `101` or `201`), `(evidence_error is not None or hist_eps is None) and not (at_val_grid and live_eps is not None)` allowed a missing `metrics.json` energy section to bypass the 401-step historical gate!
- **Affected Files & Functions:**
  - `src/thermosim/backend/validation.py`: `build_validation_assessment` (energy conservation branch lines `604-725`).
- **Proposed Correction:**
  - Verify exact refinement requirements in `validation.py`:
    1. `nt_levels` must be a `list` of at least `2` strict integers (rejecting `bool`, `str`, `float`, `None`, non-list), strictly increasing (`all(nt_levels[i] < nt_levels[i+1])`), and ending at `nt_levels[-1] == 401`.
    2. If `max_imbalance` list is present inside `energy_convergence`, verify it is a list of same length containing finite numbers (no `NaN`/`Inf`/`bool`).
    3. `ec.get("converged")` must be strictly `True` (whereas explicit `False` triggers `fail` `"Energy Convergence Failed"`).
    4. Require BOTH verified `nt_verified_401` (`len >= 2`, strict ints, `nt_levels[-1] == 401`) AND finite `hist_eps` for canonical PINN energy validation — removing the `and not (at_val_grid and live_eps is not None)` bypass so live `101`/`201` execution NEVER substitutes for missing/sub-401 refinement evidence. If `not nt_verified_401` (e.g. `[101]`, `[101, 201]`, `[401]`, empty, malformed, missing), emit `status="insufficient_evidence"`, `"Energy Evidence Unavailable (Missing 401-Step Refinement)"`, setting `overall_status="insufficient_evidence"`, `scientifically_validated=False`.
    5. Preserve `Case-1B` legitimate adiabatic `delta_u_vs_ref_max_rel = null` and reference-only runs cleanly.
- **Regression Test:** `tests/test_package2s_remediation.py` — Test `nt_levels=[101]`, `nt_levels=[101, 201]`, `nt_levels=[401]` (single-level without convergence pair), `nt_levels=[201, 401]` (valid 2-level pass), `nt_levels=[101, 201, 401]` (valid 3-level pass), missing `nt_levels`, malformed (`[201, True]`, `["401"]`, `max_imbalance` with `NaN`), and missing `energy_convergence` at `at_val_grid` (`101x201`) -> all non-401/malformed return `insufficient_evidence` (`scientifically_validated=False`), valid 401 passes.
- **Acceptance Criterion:** Only complete, converged, multi-level temporal refinement ending at `nt=401` satisfies canonical PINN energy validation.

---

### F-M4 (Medium) — High-Nt (`nt > 201`) `Case-2B` Reference & Wall-Step Discontinuity Integrity

- **Root Cause:** In `services.py:1346-1357`, for `Case-2B` when `nt > 201` (`dt < 5.0 s`), `_resolve_validated_case2b_reference` used `RegularGridInterpolator` across the cached `101x101x201` (`dt=5.0 s`) solution. Because `crank_nicolson.py` holds initial `T(0, x=0) = 300 K` and jumps left wall Dirichlet to `350 K` at `t > 0`, linear interpolation between `t=0` and `t=5 s` yields `325 K` at `t=2.5 s` (`25 K` error) and `~1.61%` reference error, AND `"validated_benchmark_upsampled"` was listed in `AUTHORITATIVE_REFERENCE_KINDS` (`validation.py:83`) enabling permanent job verdict write-back.
- **Affected Files & Functions:**
  - `src/thermosim/backend/services.py`: `_resolve_validated_case2b_reference`, `compare_with_reference`, `SimulationManager` cache (`_validated_2b_ref_cache`, `_high_nt_2b_ref_cache`).
  - `src/thermosim/backend/validation.py`: `AUTHORITATIVE_REFERENCE_KINDS`, `build_validation_assessment` (comparison axis lines `778-833`).
  - `tests/test_package2r_remediation.py`: Update `L437-443` string assertion that encoded the F-M4 behavior.
- **Proposed Correction:**
  1. **Remove `"validated_benchmark_upsampled"` from `AUTHORITATIVE_REFERENCE_KINDS`** permanently — any `nt > 201` comparison is **never** labelled an authoritative canonical benchmark and **never** writes back to stored job status (`is_authoritative_ref = False`).
  2. When `Case-2B` comparison requests `nt > 201` (`dt < 5.0 s`), **never** linearly upsample `101x101x201` in time across the `t=0` wall discontinuity. Instead:
     - Solve CN directly at `(101, 101, nt)` (if estimated allocation `(101 * 101 * nt * 8)` fits safely within memory bounds, e.g. `nt <= self.settings.max_time_steps = 401`, ~`32.7 MB`, solved in ~`2.3s` and cached in a small thread-safe bounded cache on `SimulationManager`, `max=2` entries, read-only array) and map spatially `(x, y)` onto `(x, y)` at **exact** time points `t` (eliminating the `25 K` wall-step distortion cleanly without altering the PINN output!).
     - Classify this reference explicitly as `reference_kind = "non_authoritative_high_nt_cn"` (`interpolation_method = "exact_time_high_nt_cn"` or `"exact_time_spatial_linear_high_nt_cn"`), distinct from `validated_benchmark_*` and `coarse_on_grid_cn`.
     - If `nt > self.settings.max_time_steps` or direct high-nt CN is infeasible, return an explicit `"unsupported_high_nt"` / `422` refusal or limited-quality state (never silently returning a 25 K distorted linear upsample!).
     - Wait: what if `nt <= 201` has non-integer alignment (e.g., `nt = 151`, `dt = 6.67 s`, where `t[1] > 5.0 s`)? Notice every interior time point `t[k>=1] >= 5.0 s` lies **at or after** `t_v[1] = 5.0 s`, so NO interpolation crosses `(0, 5.0)`! (Add explicit verification assert in `_resolve_validated_case2b_reference` verifying `t[1] >= t_v[1] - 1e-9` whenever `t_v` interpolation runs for `nt <= 201`!).
  3. In `validation.py` `cmp_axis`: for `eff_ref_kind == "non_authoritative_high_nt_cn"` (and `"unsupported_high_nt"`), set `status="warning"`, `label="Non-Authoritative High-Nt CN (Unaudited nt > 201)"`, clearly explaining in `summary` & `limitations` that `nt > 201` is finer than the canonical `101x101x201 (dt=5.0s)` audited methodology (temporal upsampling across `t=0` wall step avoided; non-authoritative informational parity only). Mirror this exact warning branch in `services.py::compare_with_reference`'s `limitations` list (`elif ref_quality_kind == "non_authoritative_high_nt_cn": ...`) alongside `coarse_on_grid_cn` (`services.py:1499`) so `CompareResponse.limitations` and the PINN vs Reference tab always match the assessment disclosure (Challenger Blocker 3).
- **Regression Test:** `tests/test_package2s_remediation.py` — Compare `Case-2B` PINN at `21x21x201`, `21x21x401`, and non-integer aligned grids (`21x21x151` and `21x21x252` / `301`):
  - Verify values at `t=0` (`300 K` left wall), `t[1]` immediately after step (`350.0 K`, **0 K wall-step error**, never `325 K`), and `t=10.0 s` against independent `solve_reference(..., nt=401)` / `solve_reference(..., nt=252)`.
  - Verify `reference_kind == "non_authoritative_high_nt_cn"` for `nt > 201`, `cmp_axis.status == "warning"`, zero stored job verdict write-back (`job.metadata.validation_assessment` preserved), and `PINN` output field bit-identical before & after `/compare`.
- **Acceptance Criterion:** Zero 25 K startup wall-step distortion on `nt > 201`, zero authoritative status / write-back for `nt > 201`, and non-integer `nt` handled accurately.

---

### F-M5 (Medium) — Required $\Delta U$ Baseline Integrity for Gated Cases

- **Root Cause:** In `validation.py:614-620, 675`, `hist_du_max = _finite_float(canonical_metrics.get("delta_u_vs_ref_max_rel"))` treats absent, deleted, `null`, or malformed `delta_u_vs_ref_max_rel` identically to `Case-1B`'s legitimate `null`. Thus deleting `delta_u_vs_ref_max_rel` from `Case-2B` (`3.11%`) or `Case-1A` (`5.92%`) silently erases their disclosed limitation and produces a clean `pass`, while `Case-0` (`du_rel_diag_warn=0.02`) passes cleanly with null $\Delta U$.
- **Affected Files & Functions:**
  - `src/thermosim/backend/validation.py`: `build_validation_assessment` (energy branch lines `604-725`).
- **Proposed Correction:**
  - For canonical PINN cases (`is_canon_pinn and eps_lim is not None`):
    - If `du_warn_lim is not None` (`Case-0`, `Case-1A`, `Case-2A`, `Case-2B`), `delta_u_vs_ref_max_rel` is a **required** historical baseline field. If `hist_du_max is None` (missing key, `null`, `NaN`, `Inf`, `bool`, `str`), mark `energy_axis` `status="insufficient_evidence"`, `label="Delta-U Baseline Unavailable"`, `summary="Required canonical delta_u_vs_ref_max_rel baseline is missing, null, or non-finite; stored-energy consistency cannot be verified."` -> forces `overall_status="insufficient_evidence"`, `scientifically_validated=False`.
    - Also reject malformed non-null `delta_u_vs_ref_max_rel` (e.g. `NaN`/`Inf`/`bool`/`str`) on `Case-1B` (`du_warn_lim is None`), while continuing to accept legitimate `Case-1B` `None` (`null`).
    - Never waive missing canonical `hist_du_max` on `/compare` or cache refresh; `Case-1A` (`5.92%`) and `Case-2B` (`3.11%`) caveats remain permanently enforced whenever canonical evidence is present.
- **Regression Test:** `tests/test_package2s_remediation.py` — Test missing, `null`, `NaN`, `Inf`, `bool`, and string `delta_u_vs_ref_max_rel` on `Case-0`, `Case-1A`, `Case-2A`, `Case-2B` (via direct `build_validation_assessment` and full API `/cases`, `/run`, `/compare`) -> all return `insufficient_evidence` (`scientifically_validated=False`); test intact `Case-1A` (`5.92%`) and `Case-2B` (`3.11%`) caveats preserved pre- and post-`/compare`; test `Case-1B` with legitimate `null` still passes while malformed non-null on `Case-1B` gives `insufficient_evidence`.
- **Acceptance Criterion:** Missing or invalid $\Delta U$ baselines fail closed to `insufficient_evidence` for all cases with `du_rel_diag_warn != None`, while `Case-1B` `null` remains valid.

---

### Low Findings (`F-L1` .. `F-L6`) — Remediation vs. Deferral Decisions

| ID | Decision | Implementation Plan | Verification |
|---|---|---|---|
| **F-L1** | **FIX** | Fixed structurally with `F-H1`: Results header badge, 8-axis panel, CSV header, Provenance panel, and JSON `validation_assessment` read strictly from stored job `metadata.validation_assessment` (kept synced with Recent Runs via `cmp.job_validation_assessment`). Comparison-scope assessment renders in the PINN vs Reference tab & JSON `comparison_validation_assessment`. | Playwright E2E + `test_package2s_remediation.py` assert Recent Runs == Results header == CSV == JSON after coarse CN compare on `Case-0` clean pass. |
| **F-L2** | **FIX** | In `core.py` `CheckpointCache.get`, hash on-disk `model.pt` and `manifest.json` inside `self._lock`; evict and reload whenever files are deleted or `(model_sha, manifest_sha)` changes. | Unit/API test replacing `model.pt` on disk with preserved timestamps -> cache invalidates and loads new weights cleanly. |
| **F-L3** | **FIX** | In `validation.py:375, 388`, when `hist_ic_kind == "t0_rmse"` use `"Live t=0 L_inf Pending (Hist RMSE Available)"` with `threshold=None`; when `"ic_linf"` use `"Live t=0 L_inf Pending (Hist L_inf Available)"` with `threshold=ic_warn_lim`; for `Case-1A` derive dynamic label `f"Historical Global L_inf Proxy ({hist_ic:.2f} {temp_unit})"`. | Unit tests in `test_package2s_remediation.py` checking `t0_rmse` `threshold is None` and dynamic `Case-1A` proxy label (`e.g. 9.12 K`). |
| **F-L4** | **FIX** | Move `validated_2b_ref_cache` from per-`_SimulationJob` to a single shared read-only `(x_v, y_v, t_v, T_v)` cache on `SimulationManager` (with `T_v.setflags(write=False)` under `self._validated_2b_lock`), plus bounded 2-slot cache for high-nt `Case-2B` CN. Memory stays capped at `~16.4 MB` (`+ <= 65 MB` max bounded high-nt) instead of `64 * 16.4 MB`. | Unit test verifying 2 distinct `Case-2B` jobs share exact cached object identity / constant memory footprint. |
| **F-L5** | **FIX** | Guard `loadSimulationOutput` in `App.tsx` with `loadGenRef`/`activeLoadIdRef`; guard `loadBootstrap` with `bootstrapGenRef` and clear `cases`/`caseDetail` fail-closed on bootstrap failure. | `test_package2s_frontend.py` tests delayed `/results` race across two runs and bootstrap failure clearing stale catalog badges. |
| **F-L6** | **FIX** | Add comprehensive deterministic regression suites `tests/test_package2s_remediation.py` and `tests/test_package2s_frontend.py` covering `F-H1`, `F-M1..F-M5`, and `F-L1..F-L5`, replacing the weak upsampling string check in `test_package2r_remediation.py`. | Executed cleanly in full `pytest` run. |

*(Pre-existing Info findings `I-1` `wait_for_completion` cancel-on-timeout semantics and `I-2` child-process `PYTHONPATH` dependency remain documented as low-risk environmental/behavioral notes; notice `tests/_e2e_support.py` already handles subprocess `PYTHONPATH` cleanly in E2E tests.)*

---

## 2. Execution Order After Plan Sign-Off
1. Challenge this plan with Claude CLI (`claude`) and address any architecture blockers prior to edits.
2. Backend changes (`core.py`, `schemas.py`, `validation.py`, `services.py`).
3. Frontend changes (`api/client.ts`, `types/api.ts`, `App.tsx`, `VisualisationSuite.tsx`).
4. Regression test additions (`tests/test_package2s_remediation.py`, `tests/test_package2s_frontend.py`, `tests/test_package2r_remediation.py`, `tests/test_frontend_e2e.py`).
5. Phase 9 verification (`tsc --noEmit && vite build`, complete `pytest` sequentially with no concurrent load, 6-case parity + provenance probes).
6. Phase 10 reports (`IMPLEMENTATION_REPORT`, `TEST_REPORT`, `EVIDENCE`, `PROGRESS.md`, gap register) and stop for fresh independent adversarial review.
