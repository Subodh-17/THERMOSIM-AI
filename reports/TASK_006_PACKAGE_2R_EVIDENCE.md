# TASK 006 — Package 2R: Validation Integrity Remediation Evidence Report

**Baseline Commit:** `17f40a4` (`17f40a498bea2a4e776cf219288caa1631394e9d`)  
**Verification Method:** Direct `TestClient` / FastAPI API probes, Playwright Chromium E2E runs (`tests/test_package2r_frontend.py` and `tests/test_frontend_e2e.py`), adversarial backend probes (`tests/test_package2r_remediation.py`), and git/hash integrity checks executed after remediation edits.

---

## 1. Evidence by Review Finding (`H-1`, `H-2`, `M-1..M-5`, `L-1`, `L-4`, `L-6`)

### H-1 — Missing / Null / Corrupt / Unverified Evidence Must Fail Closed
- **Observed Probe (isolated temp `outputs_dir` copy of `Case-0` with `eval_manifest.json` deleted and `metrics.json["rel_l2_max"] = null`):**
  - Catalog entry `/api/simulations/cases`: `validation_summary_status = "insufficient_evidence"`, `scientifically_validated = false`.
  - Live run `POST /api/simulations/run` (`Case-0`, `pinn_pretrained`, `cpu`, `21x11`): `validation_status = "insufficient_evidence"`, `validation_label = "Insufficient Canonical Evidence"`, `scientifically_validated = false`.
- **Adversarial Automated Checks (`tests/test_package2r_remediation.py`):** Verified deleted `metrics.json`, deleted `model.pt`, mismatched `checkpoint_sha256`, corrupt JSON, non-dict payloads, booleans/strings/`null`, `energy_convergence.converged=false`, `Case-1B` missing flux faces, `NaN` live `T_field` (`fail`), and preserved legitimate `Case-1B` adiabatic `delta_u_rel_diff_at_final=null`. Also verified zero `or 0)` / `or 0.0)` fallbacks remain in [`validation.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/validation.py).

### H-2 — Lifecycle Status & Monotonic Validation Updates
- **Backend Lifecycle & `/compare` Write-Back (`test_h2_lifecycle_queued_running_cancelled_failed_and_compare_writeback`):**
  - Queued/running jobs expose `scientifically_validated = false`, `validation_status = "pending"` until atomic commit under `self._jobs_lock` in [`services.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py).
  - Queued cancellations, late in-flight cancellations, timed-out waits settling to terminal `cancelled`/`failed`, and deterministic worker exceptions (`TimeoutError` -> `status="failed"`) return `scientifically_validated = false` and `validation_status = "fail"`.
  - Live `Case-2A` (`pinn_pretrained`, `21x21x11`) `POST /api/simulations/{sid}/compare` (`crank_nicolson`) returned:
    - `job_validation_status = "pass_with_limitations"`, `job_validation_label = "Canonical Gates Passed (With Disclosed Limitations)"`, `job_scientifically_validated = true` (stored verdict preserved under coarse `crank_nicolson` comparison).
- **Frontend Stale-Poll & Error Guard (`tests/test_package2r_frontend.py`):** Verified via Playwright Chromium `window.fetch` interception that a slow in-flight poll (`simA_race`) does not overwrite a cancelled job (`Cancelled (Not Validated)`), and network poll failure transitions the badge to `Status Unknown` (rose alert).

### M-1, M-2, M-3 — Single Meaning of `scientifically_validated` & Reference Quality Classification
- **Live `Case-1C` (`reference`, `101x201`):**
  - `overall_status = "reference_only"`, `overall_label = "Canonical Reference Solver"`, `scientifically_validated = false`, `reference_quality_kind = "analytical_exact"`, `execution_status.status = "pass"`.
- **Live `Case-2B` (`reference`, `101x101x101`):**
  - `overall_status = "reference_only"`, `overall_label = "Canonical Reference Solver"`, `scientifically_validated = false`, `reference_quality_kind = "validated_benchmark_exact"`, `energy_conservation_compliance.status = "not_applicable"`, `reference_comparison_quality.status = "not_applicable"` (`rel_l2 = 0.0`).
- **Live `Case-2A` (`pinn_pretrained`, `21x21x11`) compared vs. `crank_nicolson`:**
  - `reference_method = "2D Sparse Crank-Nicolson (splu)"`, `reference_config.reference_kind = "coarse_on_grid_cn"`, `metrics.relative_l2_delta_t = 0.0019346175970100634`.

### M-4 & L-2 — CSV Downsampling & Boundary-Drop Provenance
- **Live `Case-2B` (`reference`, `101x101x101`) `GET /api/simulations/{sid}/results?auto_downsample=true`:**
  - Observed JSON response: `downsampled = true`, `t_stride = 2`, `spatial_stride = 2`, `original_shape = [101, 101, 101]`, `shape = [51, 51, 51]`.
- **Browser CSV Verification (`tests/test_package2r_frontend.py` & `tests/test_frontend_e2e.py`):** Confirmed exported Chromium CSV headers contain `# case_id=..., is_canonical=..., execution_mode=..., validation_status=..., validation_label="..."`, `t_stride`, `spatial_stride`, `original_shape`, `exported_shape`, `exported_frame_index`, `original_time_index`, and `far_boundary_dropped_x/y` (explicitly `true` for non-divisible `100x100x100` mock payloads and `far_boundary_dropped_y` omitted on 1D exports).

### M-5 & UI Fail-Closed Badges
- **Playwright Chromium Assertions (`tests/test_package2r_frontend.py`, `tests/test_frontend_e2e.py`):** Verified exhaustive fail-closed rendering in [`OverviewDashboard.tsx`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/components/OverviewDashboard.tsx) and [`VisualisationSuite.tsx`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/components/VisualisationSuite.tsx): zero `Canonical Validated` badges displayed for `pass_with_limitations`, `unvalidated`, `cancelled`, `insufficient_evidence`, or `unknown` runs.

### L-1 — Full 201-Step `Case-2B` Cache Accuracy & Classification
- Verified in [`test_l1_case2b_full_201_step_cache_accuracy_and_upsampling`](file:///F:/wce%202027%20thermosim%20AI/tests/test_package2r_remediation.py) (`101^3` exact identity, `nt=9` subgrid alignment, `nt=251` upsampled classification, `31^3` interpolation accuracy vs. `301^3` reference) and live `Case-2B` `reference` run at `101x101x101` (`reference_quality_kind = "validated_benchmark_exact"`, `rel_l2 = 0.0`).

### L-4 & L-6 — Catalog vs. Live Distinction & Governance Records
- **Catalog (`/api/simulations/cases`) Verified Output:**
  - `Case-0`: `validation_summary_status = "pass"`, `scientifically_validated = true` (`101x201`)
  - `Case-1A`: `validation_summary_status = "pass_with_limitations"`, `scientifically_validated = true` (`101x201`)
  - `Case-1B`: `validation_summary_status = "pass"`, `scientifically_validated = true` (`101x201`)
  - `Case-1C`: `validation_summary_status = "reference_only"`, `scientifically_validated = false` (`101x201`)
  - `Case-2A`: `validation_summary_status = "pass"`, `scientifically_validated = true` (`101x101x101`)
  - `Case-2B`: `validation_summary_status = "pass_with_limitations"`, `scientifically_validated = true` (`101x101x101`)
- **Governance Records:** Updated [`PROGRESS.md`](file:///F:/wce%202027%20thermosim%20AI/PROGRESS.md) and [`reports/TASK_006_GAP_AND_RISK_REGISTER.md`](file:///F:/wce%202027%20thermosim%20AI/reports/TASK_006_GAP_AND_RISK_REGISTER.md) to reflect Package 1 (`APPROVED WITH MINOR FINDINGS`) and Package 2/2R (`IN REMEDIATION` awaiting fresh independent adversarial review).

---

## 2. Live 6-Case Canonical Parity Verification (Validated Resolutions)

| Case | Mode | Grid (`nx × [ny ×] nt`) | `overall_status` | `scientifically_validated` | Rel-$L_2$ ($\Delta T$) / Ref Parity | Max Energy Imbalance | IC $L_\infty$ Error |
|---|---|---|---|---|---|---|---|
| `Case-0` | `pinn_pretrained` | `101 × 201` | `pass` | `true` | `0.0004755` (`0.0476%`) | `0.0001675` (`0.0168%`) | `0.000195` (`pass`) |
| `Case-1A` | `pinn_pretrained` | `101 × 201` | `pass_with_limitations` | `true` | `0.0016616` (`0.1662%`) | `0.0069687` (`0.6969%`) | `8.470452 K` (`warning`) |
| `Case-1B` | `pinn_pretrained` | `101 × 201` | `pass` | `true` | `0.0002936` (`0.0294%`) | `0.0000175` (`0.0018%`) | `0.095070 K` (`pass`) |
| `Case-2A` | `pinn_pretrained` | `101 × 101 × 101` | `pass` | `true` | `0.0008521` (`0.0852%`) | `0.0002803` (`0.0280%`) | `0.165556 K` (`pass`) |
| `Case-2B` | `pinn_pretrained` | `101 × 101 × 101` | `pass_with_limitations` | `true` | `0.0030524` (`0.3052%`) | `0.0039836` (`0.3984%`, $t \ge 20\,\text{s}$) | `0.906808 K` (`pass_with_limitations`) |
| `Case-1C` | `reference` | `101 × 201` | `reference_only` | `false` (`analytical_exact`) | `0.0` (`not_applicable`) | `0.0082722` ($t \ge 6\,\text{s}$, `not_applicable`) | `0.0 K` (`pass`) |
| `Case-2B` | `reference` | `101 × 101 × 101` | `reference_only` | `false` (`validated_benchmark_exact`) | `0.0` (`not_applicable`) | `0.0074742` ($t \ge 20\,\text{s}$, `not_applicable`) | `0.0 K` (`pass`) |

---

## 3. Repository State & Protected Baseline Hashes

- **PDF Spec SHA-256 ([`WCE_Hackathon_2027_PS3.pdf`](file:///F:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf)):** `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF`
- **Protected Directories Diff vs. `17f40a4`:** `git diff --quiet 17f40a4 -- src/thermosim/physics src/thermosim/pinn src/thermosim/reference src/thermosim/parallel experiments` -> **`protected_exit=0`**
- **Tracked Diff Summary (`git diff --stat 17f40a4`):** `13 files changed, 1728 insertions(+), 255 deletions(-)`
- **Git Actions:** No commits, pushes, PRs, deployments, or branch switches performed.
