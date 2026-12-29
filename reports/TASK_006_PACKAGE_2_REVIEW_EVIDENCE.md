# TASK 006 — Package 2 Fresh Adversarial Review: Evidence

**Reviewer:** Claude, fresh adversarial review. I did not implement Package 2.
**Date:** 2026-12-15 · **HEAD:** `17f40a498bea2a4e776cf219288caa1631394e9d` · **Reviewed:** uncommitted Package 2 working tree

All commands were run from the workspace root on Windows 11, with Python 3.11.0 (`.venv`), CPU device and Node 22.18.0. Probes used `fastapi.testclient.TestClient(create_app(BackendSettings(...)))` with `PYTHONPATH=src`. No workspace source, test, configuration or report file was modified, apart from creating this file and the review report. Probes that needed altered evidence used a scratch copy of the outputs directory, never `experiments/pinn/outputs`.

## 1. Baseline and scope checks

| Check | Command | Observed | Result |
|---|---|---|---|
| HEAD | `git log --oneline -1` | `17f40a4 TASK 006 Package 1 …` | OK |
| Package 2 change set | `git status --short`, `git diff --stat HEAD` | 12 modified: `PROGRESS.md`, 5 frontend files, `reports/TASK_006_GAP_AND_RISK_REGISTER.md`, 4 backend files, `tests/test_frontend_e2e.py`. 6 new: `src/thermosim/backend/validation.py`, `tests/test_package2_scientific_integrity.py`, 4 Package 2 reports. Total +954/−76 in tracked files | — |
| Scientific modules untouched | `git diff --quiet HEAD -- src/thermosim/physics src/thermosim/pinn src/thermosim/reference src/thermosim/parallel experiments` | exit 0, no diff | PASS |
| specification PDF | `sha256sum the project specification PDF | `7011a8e7fc28b11e…` (matches the recorded hash) | PASS |

## 2. Tests and build actually executed

| Run | Command | Result |
|---|---|---|
| Full suite | `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider` | **91 passed, 0 failed** in 707.1 s (first run) |
| Full suite with timings | same + `--durations=10` | **91 passed** in 183.5 s |
| Package 2 + backend tests | `pytest tests/test_package2_scientific_integrity.py tests/test_backend -q` | **15 passed** in 38.2 s |
| Frontend type check | `cd frontend; npx tsc --noEmit` | exit 0 |
| Frontend production build | `cd frontend; npm run build` | exit 0, built in 23.3 s; one 5.18 MB chunk (warning existed before Package 2, see the Phase 0 audit) |
| E2E coverage | read `git diff HEAD -- tests/test_frontend_e2e.py` | Adds checks for the `(Caveats)` pills, overall badge text, assessment, coarse and baseline panels, and JSON export provenance. It does **not** check the Recent Runs table or the CSV export (findings H-2, M-4, M-5) |

### 2a. Suite duration

The first full run took 707.1 s. A second run with `--durations=10` gave **91 passed in 183.5 s**, in line with Package 1 (184.6 s). The first run's time was environmental (another workload was running on the machine), not a regression. Slowest tests in the second run:

| Time | Test |
|---|---|
| 46.2 s | `test_frontend_e2e.py::test_frontend_real_backend_e2e_and_visual_qa` |
| 32.0 s | `test_pinn/test_pinn_scientific_validation.py::test_live_pinn_training_case_0` |
| 16.7 s | `test_pinn/test_step_lifted_integration.py::test_parallel_training_and_validation_runner_step_lifted` |
| 10.8 s | `test_pinn/test_step_lifted_integration.py::test_parallel_prediction_modes_on_step_lifted_model` |
| 10.7 s | `test_parallel/test_parallel_prediction.py::test_empty_grid_and_mp_capacity_error_handling` |

No Package 2 test is among the 10 slowest; the Package 2 file runs in about 38 s in total.

## 3. Review 1 — Case-2B comparison reproduction

Run with Case-2B `pinn_pretrained` on CPU, then `POST /compare {"reference_solver":"auto"}`.

| Request grid | Primary (validated) rel L2 ΔT | L∞ (K) | Reference mapping | Coarse on-grid CN rel L2 | Compare assessment (overall / comparison axis) |
|---|---|---|---|---|---|
| 101×101×101 | **0.3052%** | 2.001 | `exact_identity` | — (not produced) | pass_with_limitations / pass |
| 51×51×51 | 0.2970% | 0.906 | `exact_aligned_subgrid` | 0.6090% | pass_with_limitations / pass |
| 51×51×21 | 0.3400% | 0.906 | `exact_aligned_subgrid` | 1.3423% | pass_with_limitations / pass |
| 31×31×31 (off-node) | 0.3194% | 0.903 | `RegularGridInterpolator(linear)` | 0.9242% | pass_with_limitations / pass |

The 101³ value reproduces the historical `metrics.json` value of 0.3052%. The PINN field is passed to `compute_error_metrics` unmodified in every path (`services.py:1217`, `:1244`).

### 3a. Off-node interpolation bias at 31×31×31, against an independent ground truth

I solved CN at 301×301×301 (24.5 s). Every 31-grid and 101-grid node is an exact node of that grid, so `truth = T_301[::10, ::10, ::10]`. Grid alignment was asserted with `np.allclose`.

| Quantity | Value |
|---|---|
| PINN vs ground truth, rel L2 ΔT | **0.3156%** |
| PINN vs backend's interpolated reference (reported) | 0.3194% |
| Backend interpolated reference vs ground truth, rel L2 | 0.0405% (L∞ 0.178 K, at t = 33 s) |
| Same interpolation **without** the `t[::2]` decimation (`services.py:1143`) | 0.0236% |
| Interpolation error at t = 0 (IC slice), max | 0.098 K |
| Interpolation error on the boundary faces, max | 0.145 K |
| Per-time L∞ of interpolation error, first 5 output times (K) | 0.098, 0.178, 0.095, 0.028, 0.039 |

The reported error is biased high (conservative) by +0.004 percentage points, a 1.2% relative overstatement. The decimation of the validated 201-step CN to 101 steps before interpolating roughly doubles the reference's own interpolation error. This is finding L-1.

### 3b. Case-2A comparison against an on-grid Crank–Nicolson reference

| Grid | Analytical rel L2 | On-grid CN rel L2 | `reference_kind` | Coarse block present | Comparison axis label |
|---|---|---|---|---|---|
| 21×21×21 | 0.1042% | 0.1142% | `on_grid_crank_nicolson` | no | pass, "Reference Comparison Compliant: Live comparison against validated reference …" |
| 31×31×31 | 0.0958% | 0.0971% | `on_grid_crank_nicolson` | no | same |

The coarse on-grid CN is labelled as the validated reference. This is finding M-2.

## 4. Review 2 — auto-downsampling

`compute_auto_strides(nx, ny, nt, 250_000)` was called directly. The kept-sample counts were computed with `len(range(0, n, stride))`.

| Grid | Full points | (t, spatial) strides | Returned points | Fits | Last time kept | Far wall x = L kept |
|---|---|---|---|---|---|---|
| 101×101×101 | 1,030,301 | (2, 2) | 132,651 | yes | yes | yes |
| 101×201 (1D) | 20,301 | (1, 1) | 20,301 | yes | yes | yes |
| 401×401 (1D) | 160,801 | (1, 1) | 160,801 | yes | yes | yes |
| 3×401 (1D) | 1,203 | (1, 1) | 1,203 | yes | yes | yes |
| 401×401×3 | 482,403 | (1, 2) | 121,203 | yes | yes | yes |
| 101×101×51 | 520,251 | (1, 2) | 132,651 | yes | yes | yes |
| **100×100×100** | 1,000,000 | (1, 2) | 250,000 | yes | yes | **no** (x index 98 is the last kept) |
| 2×2 (1D) | 4 | (1, 1) | 4 | yes | yes | yes |

- `/results` returns `original_shape` alongside `shape`, `t_stride`, `spatial_stride` and `downsampled` (`services.py:1117-1124`).
- Coordinates are sliced with the same strides as the field (`services.py:1084-1091`).
- Energy metrics are computed on the full field before slicing.
- The CSV export header prints the full grid (`grid=${metadata.resolution.nx}x…`, `VisualisationSuite.tsx:403`) but the rows come from the strided preview, and no stride or downsampled flag is written. This is finding M-4.

## 5. Review 3 — validation state

### 5a. Canonical PINN runs at their validated resolution (`/metadata`, then `/compare auto`)

| Case | Metadata overall | IC axis (measured) | Compare overall | rel L2 | Energy axis | `delta_u_rel_diff_at_final` |
|---|---|---|---|---|---|---|
| Case-0 (101×201) | pass | pass (0.000195) | pass | 0.048% | pass | 1.54e-5 |
| Case-1A (101×201) | pass_with_limitations | **warning (8.470 K)** | pass_with_limitations | 0.166% | pass_with_limitations (limitation: early-window ΔU **5.92%**) | 1.26e-3 |
| Case-1B (101×201) | pass | pass (0.095 K) | pass | 0.029% | pass | **null** (preserved) |
| Case-2A (101×101×101) | pass | pass (0.166 K) | pass | 0.085% | pass | 9.48e-5 |
| Case-2B (101×101×101) | pass_with_limitations | pass_with_limitations (startup smoothing) | pass_with_limitations | 0.305% | pass_with_limitations (ΔU caveat) | — |

These are consistent with the claimed Case-1A, Case-1B and Case-2B behaviour.

### 5b. Missing canonical evidence (finding H-1)

Scratch outputs directory containing only `Case-2A/manifest.json` and `Case-2A/model.pt`, with **no `metrics.json`**; `BackendSettings(outputs_dir=<scratch>)`.

| Endpoint | Observed |
|---|---|
| `GET /api/simulations/cases` (Case-2A) | `checkpoint_available: true`, **`scientifically_validated: true`**, **`validation_summary_status: "pass"`** |
| `GET /api/simulations/cases/Case-2A` | `scientifically_validated: true`; overall **"Canonical Validated — All Gates & Diagnostics Clean"**; energy axis **`pass`**, scope `historical_canonical`, summary built from `(hist_eps or 0)` giving "Canonical converged imbalance = 0.000% …" (`validation.py:457,462`) |
| `POST /run` 31×31×31, then `/metadata` | **`scientifically_validated: true`**, overall `pass_with_limitations`; BC and PDE axes `unvalidated` (scope `none`) yet overall still validated |

Direct call: `build_validation_assessment(case_id="Case-2A", is_canonical=True, exec_mode="pinn_pretrained", execution_status="completed", canonical_metrics=None, nx=101, ny=101, nt=101, temp_unit="K")` returns `(…overall "pass", True)`. With `canonical_metrics={"relative_l2_delta_t":0.001,"heldout_residuals":{"pde":1e-4,"bc":1e-4}}` (no energy key) it also returns `pass`, with the energy axis showing `pass`.

### 5c. Incomplete and cancelled executions (finding H-2)

| Scenario | `GET /status` observed |
|---|---|
| Case-2B `pinn_pretrained` 101³ submitted with `wait_for_completion: false`, polled immediately | `status: "running"`, **`scientifically_validated: true`** |
| `BackendSettings(job_timeout_s=0.001)`, Case-2B 101³ with `wait_for_completion: true` | `status: "cancelled"`, error `simulation_cancelled`, **`scientifically_validated: true`** |

The flag comes from the pre-execution assessment run with `execution_status="queued"` (`services.py:600-610`), copied into the job (`:643`). It is only overwritten on success (`:895`). On the frontend:
- The Recent Runs row is created from the submit response (`App.tsx:160`).
- Completion, status polling and cancellation update only `status`, `model_type`, device and time (`App.tsx:95-107, 120-125, 188-190`).
- The table renders a green **"Canonical Validated"** badge from that flag (`OverviewDashboard.tsx:271`).

The UI part is confirmed by reading the code; it was not exercised in a browser.

### 5d. Contradictory status on canonical reference runs (finding M-1)

Case-2B `reference` mode at n×n×n, then `/compare auto`:

| n | rel L2 vs validated CN | Compare overall / label | Model axis summary |
|---|---|---|---|
| 5 | 7.87% | **fail / "Canonical Reference Execution Completed"** | "Canonical reference simulation **did not complete** (status='completed')." |
| 7 | 4.62% | fail / same | same |
| 9 | 3.49% | fail / same | same |
| 11 | 2.79% | reference_only / "Canonical Reference Solver" | "Executed authoritative …" |
| 21 | 1.32% | reference_only, comparison axis "pass … against validated reference" | — |

For the same 21³ run, `/metadata` reports `reference_only` with `scientifically_validated: true` and no grid caveat. This is finding M-3.

## 6. Other observations

- `wait_for_completion` timeout: `services.py:659-661` sets `cancel_event`, so a timeout is reported as `cancelled` / "Simulation cancelled by request." rather than `simulation_timeout`. This predates Package 2 (Info).
- `PROGRESS.md` and `reports/TASK_006_GAP_AND_RISK_REGISTER.md` (working tree) already mark Package 2 "DONE (`PASS`)" and G-03, G-18 and G-19 "CLOSED — Claude Review PASS". They also record Package 1 as "DONE (`PASS`)", although its independent review verdict was APPROVED WITH MINOR FINDINGS (L-6).

## 7. Probe scripts

Scratch location, not part of the deliverable: `<user-home>\AppData\Local\Temp\claude\s\575115057217\scratchpad\review_p2\`
- `probe_p2.py`: grids, refmode, case2a_cn, missing_metrics, status_flag, strides, direct
- `probe_contra.py`: §5d
- `probe_1d.py`: §5a
- raw outputs `fast.json` and `heavy.json`; pytest logs

Each table above records the exact request body or call needed to reproduce it without the scripts.
