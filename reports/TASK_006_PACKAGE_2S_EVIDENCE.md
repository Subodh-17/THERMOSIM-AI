# TASK 006 — Package 2S: Cross-Run & Scientific Evidence Integrity Evidence Report

**Baseline Commit:** `17f40a4` (`17f40a498bea2a4e776cf219288caa1631394e9d`)  
**Verification Method:** Deterministic Playwright Chromium `window.fetch` barriers (`test_package2s_frontend.py`), isolated temp-directory adversarial API & unit probes (`test_package2s_remediation.py`), live 6-case `TestClient` API parity & provenance probe, and git/SHA-256 integrity checks.

---

## 1. Evidence by Finding (`F-H1`, `F-M1..F-M5`, `F-L1..F-L6`)

### F-H1 — Cross-Run Comparison Isolation & Exports (`test_package2s_frontend.py`)
- **Cross-Case Delayed Compare Race (Run A = `Case-1B` clean pass `101x201`; Run B = `Case-0` preview `101x21` `pass_with_limitations`):**
  - Run A's `POST /api/simulations/{simA}/compare` was held behind an explicit deterministic `window.__holdNext` gate in Chromium while switching to Workspace and running Run B (`Case-0`).
  - After Run B rendered (`overall-validation-badge` = `"Canonical Gates Passed (With Disclosed Limitations)"`), Run A's held `/compare` response was released (`window.__releaseHeld`).
  - **Verified Browser State After Release:**
    - Displayed Sim ID remained `sim_b`, grid remained `101x21`, header badge remained `"Canonical Gates Passed (With Disclosed Limitations)"`, `0` instances of `"Canonical Validated"` or `"Case-1B"` appeared on screen, and Compare tab showed the empty uncompared prompt (`"compute pointwise errors"`).
    - **Downloaded CSV Header:** `case_id=Case-0, simulation_id=<simB>`, `validation_status=pass_with_limitations`, `scientifically_validated=true`.
    - **Downloaded JSON Bundle:** `provenance.case_id == "Case-0"`, `provenance.simulation_id == <simB>`, `results.simulation_id == <simB>`, `validation_assessment.overall_status == "pass_with_limitations"`, `comparison == null`.
- **Same-Case Two-Run Switching (`Case-1B` `21x11` vs `Case-1B` `51x21`):**
  - Delayed `/compare` on `sim_c1` released after `sim_c2` rendered left `sim_c2` (`51x21`, uncompared tab) completely isolated.
- **API Request Identity Binding (`test_fl3_fl4_identity_mismatch_and_compare_concurrency`):**
  - Sending `expected_simulation_id = sid2` to `/api/simulations/{sid1}/compare` returned HTTP `409`.

### F-M1 — Coarse Reference Caveat Preservation (`test_fm1_coarse_reference_caveats_preserved_across_multiple_comparisons`)
- `Case-2B` `reference` runs at `21^3` and `9^3`:
  - Pre-compare: `reference_quality_kind == "coarse_on_grid_cn"`, `scientifically_validated == False`, label `"Canonical Reference Solver (Coarse Grid)"`, limitation `"Coarse/on-grid Crank-Nicolson..."`.
  - After two consecutive comparisons (`"auto"` and `"crank_nicolson"`): `provenance["reference_quality_kind"]` accurately reported `"validated_benchmark_subgrid"` (`21^3`) / `"validated_benchmark_interpolated"` (`9^3`), while `metadata.reference_quality_kind` remained `"coarse_on_grid_cn"`, `job_validation_label` remained `"Canonical Reference Solver (Coarse Grid)"`, and the coarse discretization limitation remained intact.
- `Case-0` (`101x201`) after coarse `crank_nicolson` comparison (`F-L1`): Results header, Recent Runs, CSV, and JSON all preserved stored clean `pass`, while Compare tab displayed `comparison-scope-assessment` (`Coarse On-Grid CN Parity`) and `"Non-Authoritative Comparison Reference:"`.

### F-M2 & F-L2 — Content-Addressed Cache & Timestamp-Preserved Invalidation (`test_fm2_fl2_content_addressed_cache_and_checkpoint_invalidation`)
- Tested on isolated temp copy of `Case-0` + `os.utime(..., ns=(atime_ns, mtime_ns))`:
  - **Same-size byte replacement with identical `mtime_ns` (`pde = 1.0`):** cache invalidated immediately → `validation_summary_status == "fail"`, `scientifically_validated == False`.
  - **Different-size replacement with identical `mtime_ns`:** immediately restored `pass` / `True`.
  - **Deletion, recreation, valid→corrupt→valid:** `insufficient_evidence` → `pass`.
  - **Checkpoint `model.pt` weight mutation with preserved timestamps + re-signed `eval_manifest.json`:** `CheckpointCache.get` detected SHA-256 change on disk, reloaded perturbed weights, and live `101x201` output shifted (`max diff > 0.1 K`).
  - **Concurrent reader/writer stress:** 4 reader threads + 1 writer thread (25 swaps) produced `0` exceptions and strictly valid states (`{"pass", "fail", "insufficient_evidence"}`).

### F-M3 — 401-Step Refinement Evidence Enforcement (`test_fm3_401_step_refinement_enforcement`)
- `[201, 401]` and `[101, 201, 401]` with `converged: True` → `pass` (`scientifically_validated=True`).
- `[101]`, `[101, 201]`, `[401]` (single-level), `[]`, `[401, 201]` (non-increasing), `[201, True]`, `[201, "401"]`, `max_imbalance` with `NaN` or wrong length, and deleted `energy_convergence` even at `101x201` validated grid → all rejected as `insufficient_evidence` (`scientifically_validated=False`).

### F-M4 — High-Nt (`nt > 201`) `Case-2B` Discontinuity & Non-Authoritative Classification (`test_fm4_case2b_high_nt_wall_step_discontinuity_and_non_authoritative`)
- `nt=201` (`21x21x201`, `dt=5.0s`): `validated_benchmark_subgrid`, left wall `t=0` matches `eval_ic` (`~300.0335 K`) and `t[1]=5.0s` = `350.000 K`.
- `nt=401` (`21x21x401`, `dt=2.5s`): `reference_kind == "non_authoritative_high_nt_cn"`, `reference_comparison_quality.status == "warning"`, `CompareResponse.limitations` discloses 25 K upsampling avoidance and non-authoritative scope, stored `metadata.validation_assessment` unchanged, PINN `T_field` bit-identical (`np.array_equal`), left wall `t=0` = `ic_left_mid`, `t[1]=2.5s` = `350.000 K` (eliminating the previous `325.0 K` upsampling smear; matches independent `solve_reference(..., nt=401)` to `< 1e-9` and rel-$L_2$ parity to `< 1e-12`).
- Non-integer alignment odd `nt=303` (`dt ~= 3.311s`) & coarse non-integer `nt=151` (`dt ~= 6.667s > 5.0s`): both reproduce exact step (`t=0` IC, `t[1]` = `350.000 K`), classified cleanly as `non_authoritative_high_nt_cn` and `validated_benchmark_interpolated` respectively.

### F-M5 — Required $\Delta U$ Baseline Integrity (`test_fm5_required_delta_u_baseline_integrity`)
- Deleting `delta_u_vs_ref_max_rel` on `Case-0`, `Case-1A`, `Case-2A`, `Case-2B` forced `insufficient_evidence` (`scientifically_validated=False`) pre- and post-`/compare`; non-finite/`null`/`bool`/`str` values on `Case-1A` also failed closed.
- Intact `Case-1A` (`5.92%`) and `Case-2B` (`3.11%`) caveats remained present across `/metadata` and `/compare`.
- `Case-1B` legitimate `null` remained `pass` (`True`), while malformed non-null (`NaN`, `True`, `"null"`) on `Case-1B` returned `insufficient_evidence` (`False`).

### F-L3, F-L4 & F-L5
- **F-L3:** `Case-1A` with synthetic `l_inf=9.12` emitted dynamic `"Historical Global L_inf Proxy (9.12 K)"`; `Case-0` `not_started` emitted `"Hist RMSE Available"` with `threshold=None`.
- **F-L4:** Two `Case-2B` jobs shared single `SimulationManager._validated_2b_ref_cache` (`T_v.flags.writeable is False`).
- **F-L5:** Out-of-order `/results` inspection left active run `sim_c0` intact; failed `/api/simulations/cases` bootstrap cleared catalog cards (`article.count() == 0`).

---

## 2. Live 6-Case Canonical Parity Verification (Post-Edits)

| Case | Mode | Grid | `overall_status` | `scientifically_validated` | `provenance.reference_quality_kind` | Rel-$L_2$ ($\Delta T$) | Max Imbalance | IC Status (`measured`) |
|---|---|---|---|---|---|---|---|---|
| `Case-0` | `pinn_pretrained` | `101 × 201` | `pass` | `true` | `analytical_exact` | `0.0004755` (`0.0476%`) | `0.0001675` | `pass` (`0.000195`) |
| `Case-1A` | `pinn_pretrained` | `101 × 201` | `pass_with_limitations` | `true` | `analytical_exact` | `0.0016616` (`0.1662%`) | `0.0069687` | `warning` (`8.470452 K`) |
| `Case-1B` | `pinn_pretrained` | `101 × 201` | `pass` | `true` | `analytical_exact` | `0.0002936` (`0.0294%`) | `0.0000175` | `pass` (`0.095070 K`) |
| `Case-2A` | `pinn_pretrained` | `101 × 101 × 101` | `pass` | `true` | `analytical_exact` | `0.0008521` (`0.0852%`) | `0.0002803` | `pass` (`0.165556 K`) |
| `Case-2B` | `pinn_pretrained` | `101 × 101 × 101` | `pass_with_limitations` | `true` | `validated_benchmark_exact` | `0.0030524` (`0.3052%`) | `0.0039836` | `pass_with_limitations` (`0.906808 K`) |
| `Case-1C` | `reference` | `101 × 201` | `reference_only` | `false` | `analytical_exact` | `0.0` | `0.0082722` | `pass` (`0.0 K`) |

*(All 6 cases confirmed `cmp['job_validation_assessment'] == meta['validation_assessment']` = `true`; `Case-1A` preserves `8.47 K` + `5.92%` $\Delta U$ limitations; `Case-2B` preserves `0.907 K` + `3.11%` $\Delta U$ limitations.)*

---

## 3. Repository State & Protected Baseline Verification

- **Baseline Commit (`git rev-parse HEAD`):** `17f40a498bea2a4e776cf219288caa1631394e9d` (`master`, zero commits/stashes/pushes).
- **PDF Spec SHA-256 ([`WCE_Hackathon_2027_PS3.pdf`](file:///F:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf)):** `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF`.
- **Protected Science Code Check:** `git diff --quiet 17f40a4 -- src/thermosim/physics src/thermosim/pinn src/thermosim/reference src/thermosim/parallel experiments` → **`protected_exit=0`**.
- **Tracked Diff (`git diff --stat 17f40a4`):** `13 files changed, 2049 insertions(+), 304 deletions(-)`.
