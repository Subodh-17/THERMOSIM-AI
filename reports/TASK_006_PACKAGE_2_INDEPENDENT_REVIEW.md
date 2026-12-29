# TASK 006 — Package 2 (Scientific Result Integrity) — Final Independent Re-Review

Re-review date: 2026-12-15 · Base commit: `17f40a4` · Branch: `master` (uncommitted working tree; `git diff 17f40a4 --stat` → 13 files changed, +954/−76; untracked `src/thermosim/backend/validation.py` 655 lines, `tests/test_package2_scientific_integrity.py` 355 lines)
Scope: read-only audit plus independent reproduction. The only repo file this review writes is this report. Scratch scripts are in `%TEMP%\p2review\` (`final.py` → `final_out.txt`; `repro.py` → `repro_final_out.txt`), outside the repo.

## Overall Verdict: **PASS**

- **MEDIUM-2 is FIXED.** `/compare` now computes a true max-over-time ΔU discrepancy: Case-1A 5.92%, Case-2B 3.11%. Both `/compare` and `/metadata` keep `energy_conservation_compliance.status == "pass_with_limitations"` and the stored-energy limitation. `delta_u_rel_diff_at_final` is still the final-step ratio.
- **HIGH-1 and MEDIUM-1 remain fixed.**
- **Both prior Low notes are fixed:**
  - NEW-LOW-A: the failed canonical reference label now reads "Canonical Reference Execution Failed".
  - NEW-LOW-B: Case-0 now uses `ic_diag_warn=0.05`.
- The hardcoded text noted under LOW-4 has been removed.
- **Findings 1, 2, 3 and 4 are intact.**
- 22/22 requested tests pass, and the PDF SHA-256 matches.
- No Critical, High or Medium issues remain. Two cosmetic/test-coverage Low notes are listed in §4.

---

## 1. Code inspection (latest edits)

### `src/thermosim/backend/services.py` (compare path)
- **`:1266-1270`:** `du_rel_diff = abs(job.delta_u_final_J - du_ref_final) / abs(du_ref_final)`. This is the final-step ratio. It is `None` when `|ΔU_ref(final)| <= 1e-9·E_scale`.
- **`:1271`:** `pinn_full_eb = audit_energy_conservation(prob, x, t, job.T_field, y=y)`. This is a full-window audit of the primary field on the same grid as `ref_full_eb`.
- **`:1272-1273`:** `du_mask = |ΔU_ref(t)| > 0.01·E_scale` and `du_max_rel_diff = max_t |ΔU_pinn(t) − ΔU_ref(t)| / |ΔU_ref(t)|` over the mask, or `None` if the mask is empty.
- **`:1343`:** `live_du_rel_diff=du_max_rel_diff` is passed to `build_validation_assessment`. This was previously the final-step value, which was the cause of MEDIUM-2.
- **`:1407`:** `EnergyComparisonPayload.delta_u_rel_diff_at_final=du_rel_diff` is still the final-step value, so the field name and its semantics match.

### `src/thermosim/backend/validation.py`
- **`:25`:** `CANONICAL_THRESHOLDS["Case-0"]["ic_diag_warn"] = 0.05` (`# Dimensionless case (|Delta T| = 1.0)`). All other cases use 2.0.
- **`:205`:** `ic_warn_lim = float(gates.get("ic_diag_warn", 2.0))`. This drives every IC branch, so the threshold is per-case.
- **`:389`, `:415-416`:** `effective_du = max(live_du_rel_diff, hist_du_max)` over the non-`None` values. A live value therefore can no longer hide the historical peak.
- **`:430-438`:** the limitation text cites both values, e.g. "live max-over-time |Delta U - Delta U_ref| = …; canonical baseline peak = …".
- **`:392`:** canonical reference and `reference_only` runs go to `not_applicable` / `not_run` energy with `threshold=None`.
- **`:577-586`:** a failed reference path gives `overall_label = f"Canonical Reference Execution {execution_status.title()}"` and model axis `f"Reference Execution {execution_status.title()}"`.
- `grep "drops below|final 1000|live max stored"` → no matches. The hardcoded claims flagged under LOW-4 are gone.

### `tests/test_package2_scientific_integrity.py`
- **`:69`:** asserts the "stored-energy discrepancy" limitation on Case-2B 101³ `/compare`.
- **`:221-222`:** asserts `pass_with_limitations` plus the same limitation on Case-1A `/compare`. This is the regression test MEDIUM-2 required.
- **`:270-283`:** Case-0 out-of-range IC (`live_ic_l_inf=50.0`) → `fail`.
- **`:307-318`:** Case-1A analytical/CN and Case-1C CN reference runs → `reference_only` / `True` / `not_applicable`.

---

## 2. Independent reproduction (`.venv\Scripts\python.exe`, CPU, `TestClient(create_app(BackendSettings()))`)

### 2.1 MEDIUM-2 — **FIXED**

| Case / grid / solver | `/metadata` energy | `/compare` energy | `/compare` ΔU limitation | `delta_u_rel_diff_at_final` | my recompute from `delta_u_final_*_J` | metrics.json `delta_u_vs_ref_max_rel` | `/compare` overall |
|---|---|---|---|---|---|---|---|
| Case-1A PINN 101×201, analytical | pass_with_limitations | **pass_with_limitations** ("Energy Gate Passed (Delta U Caveat)") | "…reaches **5.92%** (…; live max-over-time \|Delta U - Delta U_ref\| = 5.92%; canonical baseline peak = 5.92%)." | 0.0012558 | 0.0012558 | 0.05923001923277454 | pass_with_limitations |
| Case-2B PINN 101×101×101, CN | pass_with_limitations | **pass_with_limitations** | "…reaches **3.11%** (…; live max-over-time … = 3.11%; canonical baseline peak = 3.11%)." | 0.0021648 | 0.0021648 | 0.031068196865816793 | pass_with_limitations |

Observed `/compare` energy summaries:
- Case-1A: `"Run imbalance = 0.697% <= 1.00% (historical Nt=401: 0.719%); |Delta U - Delta U_ref| peaks at 5.92%."`
- Case-2B: `"Run imbalance = 0.398% <= 1.50% (historical Nt=401: 0.419%); |Delta U - Delta U_ref| peaks at 3.11%."`

The "live max-over-time" phrase appears only when `live_du_rel_diff is not None` (`validation.py:431-432`). This confirms that the live max value from `services.py:1273` reached the assessment, and that it equals the historical peak to 2 d.p.

### 2.2 HIGH-1 — **still FIXED** (all canonical reference runs at the validated grid → `/metadata`)

| Case | analytical | crank_nicolson |
|---|---|---|
| Case-0 | reference_only / True / not_applicable / 0.000329 / thr None | reference_only / True / not_applicable / 0.000379 / None |
| Case-1A | reference_only / True / not_applicable / 0.091692 / None | reference_only / True / not_applicable / 0.086057 / None |
| Case-1B | reference_only / True / not_applicable / 5.26e-16 / None | reference_only / True / not_applicable / 2.46e-13 / None |
| Case-1C | reference_only / True / not_applicable / 0.008272 / None | reference_only / True / not_applicable / 0.010110 / None |
| Case-2A (101³) | reference_only / True / not_applicable / 0.000329 / None | reference_only / True / not_applicable / 0.000364 / None |
| Case-2B (101³) | HTTP 422 `analytical_unavailable` (by design) | reference_only / True / not_applicable / 0.007474 / None |

Columns: overall_status / scientifically_validated / energy status / informational eps_E / threshold.

### 2.3 MEDIUM-1 + Case-0 0.05 threshold — **still FIXED** (direct `build_validation_assessment`, shipped `experiments/pinn/outputs/<case>/metrics.json`, `pinn_pretrained`, validated grid)

| Case | live_ic_l_inf | IC status | overall | sci_ok | IC threshold |
|---|---|---|---|---|---|
| Case-0 | **0.06** | **fail** | **fail** | **False** | 0.05 |
| Case-0 | 0.04 | pass | pass | True | 0.05 |
| Case-0 | 50.0 | fail | fail | False | 0.05 |
| Case-1A | 50.0 | fail | fail | False | 2.0 |
| Case-1B | 3.0 | fail | fail | False | 2.0 |
| Case-2A | 3.0 | fail | fail | False | 2.0 |
| Case-2B | 5.0 | fail | fail | False | 2.0 |

None of the failure summaries contains "(< 2.0" or "(<= 2.0". Example: `"Worst t=0 error is 5.000 K (exceeds 2.0 K diagnostic threshold)."`

### 2.4 Failed canonical reference label — **FIXED** (NEW-LOW-A)

Case-1A, Case-1C and Case-0 with `exec_mode="reference"` and `execution_status="failed"` → `overall_status=fail`, `sci_ok=False`, `overall_label="Canonical Reference Execution Failed"`, model axis label `"Reference Execution Failed"`.

### 2.5 Finding 1 (Case-2B validated vs coarse reference): **INTACT** (`repro.py`, exit 0)

| Request grid | mapping | live rel L2 ΔT | L∞ (K) | coarse CN rel L2 | gap | coarse dt |
|---|---|---|---|---|---|---|
| 101×101×101 | exact_identity | 0.003052 | 2.0013 | — | — | — |
| 51×51×51 | exact_aligned_subgrid | 0.002965 | 0.9056 | 0.006090 | 0.003125 | 20.0 s |
| 51×51×21 | exact_aligned_subgrid | 0.003405 | 0.9056 | 0.013423 | 0.010018 | 50.0 s |
| 31×31×31 | RegularGridInterpolator(linear) | 0.003194 | 0.9027 | 0.009242 | 0.006048 | 33.33 s |

All rows use `ref_solve_nx=101, ref_solve_nt=201, ref_solve_dt=5.0`. They are identical to the prior rounds.

### 2.6 Finding 2 (admission and memory): **INTACT**
- Canonical Case-2B 101³ `pinn_pretrained` → completed in 1.3 s.
- Custom Case-2B 101³ `reference` → 422 `resource_limit_exceeded` ("1,030,301 points exceeds general/custom limit=250,000 …").
- Canonical 101³ `pinn_train` → 422.
- 101×101×103 (1,050,703 points) → 422.
- Case-1A 401×401 (160,801 points) → 202.
- `max_estimated_ram_mb=10` → 422 `memory_budget_exceeded` ("Estimated host RAM (75.7 MB) exceeds max_estimated_ram_mb=10.0 MB.").
- `max_estimated_vram_mb=100` → 422 ("Estimated CUDA VRAM (212.0 MB) exceeds max_estimated_vram_mb=100.0 MB.").

### 2.7 Finding 3 (off-node interpolation and metric definitions): **INTACT**
- 31×31×31 → `RegularGridInterpolator(linear)` with rel L2 0.003194 (§2.5).
- `test_3_and_4_interpolation_consistency_and_metric_definitions` PASSED. It asserts `interpolated_to_request_grid=True`, rel L2 < 0.006, `coarse_reference_comparison` present, and exact RMSE/MAE/L∞/rel-L2-ΔT to 1e-12.

### 2.8 Finding 4 (provenance and gates): **INTACT**
- `METRIC_DEFINITIONS` has 6 keys: `l_inf, mae, max_energy_imbalance, relative_l2_abs, relative_l2_delta_t, rmse`.
- `CANONICAL_THRESHOLDS` (rel_l2_max, eps_e_max, ic_diag_warn, du_rel_diag_warn, reference_only):
  - Case-0: (0.01, 0.01, **0.05**, 0.02, False)
  - Case-1A: (0.02, 0.01, 2.0, 0.02, False)
  - Case-1B: (0.02, 0.005, 2.0, None, False)
  - Case-1C: (None, 0.01, 2.0, 0.02, True)
  - Case-2A: (0.02, 0.01, 2.0, 0.02, False)
  - Case-2B: (0.03, 0.015, 2.0, 0.02, False)
- The L2 and energy gates are unchanged and match the parametrised `test_canonical_checkpoints_scientific_and_conservation_gates` IDs. The only change is the intended Case-0 IC diagnostic threshold.
- `test_11_exported_scientific_metadata_and_provenance` PASSED.

---

## 3. Test suite and integrity checks

`.venv\Scripts\python.exe -m pytest tests/test_package2_scientific_integrity.py tests/test_pinn/test_pinn_scientific_validation.py tests/test_backend/test_api_routes_and_validation.py tests/test_backend/test_backend_scientific_integration.py -v`
```
test_package2_scientific_integrity.py::test_1_and_2_case2b_validated_vs_coarse_reference_comparison PASSED
test_package2_scientific_integrity.py::test_3_and_4_interpolation_consistency_and_metric_definitions PASSED
test_package2_scientific_integrity.py::test_5_and_6_resource_limits_and_memory_estimation_rejections PASSED
test_package2_scientific_integrity.py::test_7_8_and_9_validation_statuses_case1a_limitations_nullable_and_negative_gates PASSED
test_package2_scientific_integrity.py::test_11_exported_scientific_metadata_and_provenance PASSED
test_pinn_scientific_validation.py::test_pinn_determinism_tf32_and_checkpoint_roundtrip PASSED
test_pinn_scientific_validation.py::test_live_pinn_training_case_0 PASSED
test_pinn_scientific_validation.py::test_canonical_checkpoints_scientific_and_conservation_gates[Case-0/1A/1B/2A/2B] PASSED (5)
test_api_routes_and_validation.py (6 tests) PASSED
test_backend_scientific_integration.py (4 tests) PASSED
============================= 22 passed in 57.89s =============================
```

`certutil -hashfile the project specification PDF SHA256` → `7011a8e7fc28b11e97426488b4785c0573d0dce86ccd58a3bd3d43033b7a35cf`. This **matches** `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF`.

`git status --short -- the project specification PDF experiments/ src/thermosim/pinn src/thermosim/physics src/thermosim/reference` → no entries (only CRLF warnings for other files). Checkpoints, canonical `metrics.json`, PINN, physics and reference modules are unmodified.

---

## 4. Remaining notes (Low / non-blocking)

- **LOW-C (cosmetic):** The IC summaries format the threshold with `:.1f` (`validation.py`, IC branches after `:205`). For Case-0 the 0.05 threshold therefore prints as `0.1`, e.g. `"Worst t=0 error is 0.060 dimensionless (exceeds 0.1 dimensionless diagnostic threshold)."` The structured `threshold` field is correct (0.05), and so are the status and `sci_ok`.
- **LOW-D (test coverage):**
  - The Case-0 IC test uses `live_ic_l_inf=50.0`, which would also fail under the old 2.0 threshold. No test pins the 0.05 boundary; §2.3 verifies it manually (0.06 → fail, 0.04 → pass).
  - No test asserts the `"Canonical Reference Execution Failed"` label or the 5.92% / 3.11% numeric values on `/compare`. The tests assert only that the limitation is present.
- LOW-5, 7, 8 and 10 from earlier rounds were out of fix scope and are unchanged. For example, the coarse `warning` branch is still unreachable because `is_coarse_primary = not job.is_canonical and …`.

This review modified no source, test, frontend, checkpoint, canonical-output or PDF file. The only repo file written is this report.
