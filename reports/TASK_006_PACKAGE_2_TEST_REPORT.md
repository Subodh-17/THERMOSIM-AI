# TASK 006 — Package 2: Test & Verification Report

**Baseline Commit:** `17f40a4`  
**Verification Date:** 2026-12-15  
**Full Regression Run:** `.venv\Scripts\python.exe -m pytest -v` -> **`91 passed in 172.61s (0:02:52)`** (0 failed, 0 skipped)  
**Frontend Production Build:** `npm --prefix frontend run build` (`tsc --noEmit && vite build`) -> **`✓ built in 23.36s`** (`0` TypeScript errors)  
**Independent Claude Review:** [`reports/TASK_006_PACKAGE_2_INDEPENDENT_REVIEW.md`](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_PACKAGE_2_INDEPENDENT_REVIEW.md) -> **PASS** (`22 passed in 57.89s`)

---

## 1. Required Test Coverage Matrix (`1..12` + Negative Checks)

| Requirement / Test Item | Verification Location & Exact Observed Behavior | Result |
|---|---|---|
| **(1) `Case-2B` live comparison at `101x101x101`** | [`test_1_and_2_case2b_validated_vs_coarse_reference_comparison`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package2_scientific_integrity.py#L22-L94): runs `Case-2B` at `101x101x101`, `/compare` solves CN at `101x101x201 (dt=5.0s)`, asserts `abs(relative_l2_delta_t - 0.00305238668) < 1e-4`, `interpolated_to_request_grid is False`, `coarse_reference_comparison is None`, `canonical_validation_baseline is not None`. | **PASS** |
| **(2) `Case-2B` comparison on coarse `51x51x51` vs `51x51x21` grids** | [`test_1_and_2_case2b_validated_vs_coarse_reference_comparison`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package2_scientific_integrity.py#L69-L94): runs `51x51x51`, `/compare` reports `exact_aligned_subgrid` validated `relL2 < 0.0035` (`~0.2997%`) separately from `coarse_reference_comparison` (`abs(relL2 - 0.00609) < 5e-4`, `discretization_gap_rel_l2 > 0.002`). | **PASS** |
| **(3) Interpolation consistency (`RegularGridInterpolator`)** | [`test_3_and_4_interpolation_consistency_and_metric_definitions`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package2_scientific_integrity.py#L96-L135): runs off-node `31x31x31` `Case-2B`, asserts `interpolated_to_request_grid is True`, `"RegularGridInterpolator"` method, `relL2 < 0.006`, plus separate `coarse_reference_comparison`. | **PASS** |
| **(4) Mathematical error metric definition parity** | [`test_3_and_4_interpolation_consistency_and_metric_definitions`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package2_scientific_integrity.py#L122-L135): verifies exact analytical equality (`< 1e-12`) for `rmse`, `mae`, `l_inf`, and `relative_l2_delta_t` (`T_base = 300.0`). | **PASS** |
| **(5) Canonical 2D grid admission + custom `250,000` cap preservation** | [`test_5_and_6_resource_limits_and_memory_estimation_rejections`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package2_scientific_integrity.py#L137-L163): custom Copper `101x101x101` rejected HTTP `422` (`resource_limit_exceeded`); over-limit canonical `151x151x101` rejected HTTP `422` (`resource_limit_exceeded`); un-strided `/results` on `101x101x101` rejected HTTP `422` while `auto_downsample=true` returns `<= 250,000` points with `original_shape == [101, 101, 101]`. | **PASS** |
| **(6) Pre-allocation RAM & VRAM budget rejections** | [`test_5_and_6_resource_limits_and_memory_estimation_rejections`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package2_scientific_integrity.py#L164-L184): low RAM cap (`max_estimated_ram_mb=5.0`) -> HTTP `422` `memory_budget_exceeded`; low CUDA VRAM cap (`max_estimated_vram_mb=100.0`) -> HTTP `422` `memory_budget_exceeded`. | **PASS** |
| **(7) No blanket green badge on `Case-1A` / `Case-2B`** | [`test_7_8_and_9_validation_statuses_case1a_limitations_nullable_and_negative_gates`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package2_scientific_integrity.py#L186-L216) & [`tests/test_frontend_e2e.py`](file:///F:/wce%202027%20thermosim%20AI/tests/test_frontend_e2e.py): verifies `Case-1A` (`8.47 K` IC warning + `5.92%` `Delta U` caveat) & `Case-2B` yield `overall_status == "pass_with_limitations"` (`!= "pass"`), all 8 axes populated, clean `Case-0` yields `"pass"`. | **PASS** |
| **(8) Nullable `delta_u_rel_diff_at_final` preserved (`Case-1B`)** | [`test_7_8_and_9_validation_statuses_case1a_limitations_nullable_and_negative_gates`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package2_scientific_integrity.py#L250-L256) & `test_custom_reference_and_case1b_inapplicable_delta_u_null_not_zero`: verifies `delta_u_rel_diff_at_final is None` (never coerced to `0`). | **PASS** |
| **(9) Negative test: gate failure propagation** | [`test_7_8_and_9_validation_statuses_case1a_limitations_nullable_and_negative_gates`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package2_scientific_integrity.py#L218-L241): passing failing `relL2`, `eps_e`, and `pde` to `build_validation_assessment(...)` forces `overall_status == "fail"`, `scientifically_validated is False`, and `"fail"` on `model_validation`, `energy_conservation_compliance`, `pde_residual_compliance`, `reference_comparison_quality`. | **PASS** |
| **(10) Comparison/Baseline provenance + live vs historical clarity** | [`test_11_exported_scientific_metadata_and_provenance`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package2_scientific_integrity.py#L258-L277): verifies `checkpoint_sha256` (`67861bf81e55...`), `allow_tf32 is False`, `METRIC_DEFINITIONS`, `numerical_tolerances`, `ref_solve_nt == 201`, and `historical_vs_live_note`. | **PASS** |
| **(11) Full provenance in UI JSON/CSV exports** | [`tests/test_frontend_e2e.py`](file:///F:/wce%202027%20thermosim%20AI/tests/test_frontend_e2e.py): real browser Chromium workflow clicks `Export Full JSON`, intercepts download, parses JSON, and asserts `provenance.checkpoint_identity.checkpoint_sha256` starts with `67861bf81e55`, `validation_assessment.overall_status == "pass_with_limitations"`, and `comparison.coarse_reference_comparison is not None`. | **PASS** |
| **(12) Full Playwright E2E + Scientific Regression** | Isolated E2E (`tests/test_frontend_e2e.py`) passed (`1 passed in 45.15s`, `0` console/page errors); complete workspace regression suite (`pytest -v`) passed **`91 passed in 172.06s`** with `test_retained_historical_qa_evidence_is_unchanged` verified. | **PASS** |

---

## 2. Sub-Suite Breakdown From Latest Full Run (`91 passed in 172.61s`)

- `tests/test_analytical_and_crank_nicolson.py`: `7 passed`
- `tests/test_backend/test_api_routes_and_validation.py`: `6 passed`
- `tests/test_backend/test_backend_scientific_integration.py`: `4 passed`
- `tests/test_energy_conservation.py`: `3 passed`
- `tests/test_environment_and_specs.py`: `5 passed`
- `tests/test_frontend_e2e.py`: `1 passed` (Chromium real Vite + FastAPI E2E)
- `tests/test_fullstack_integration.py`: `8 passed`
- `tests/test_mms_and_convergence.py`: `5 passed` (including all spatial/temporal order checks)
- `tests/test_package2_scientific_integrity.py`: `5 passed` (**new**)
- `tests/test_parallel/`: `17 passed` (7 prediction + 10 training/benchmarks/CLI/provenance)
- `tests/test_pinn/`: `23 passed` (6 autograd/losses + 7 live/canonical scientific validation + 10 step-lifted integration)
- `tests/test_test_infrastructure.py`: `7 passed`

**Total:** **`91 passed, 0 failed, 0 skipped`**.
