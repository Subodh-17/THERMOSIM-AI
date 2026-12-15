# TASK 004F.7 — Conditional Promotion Gate Report (`C3_erfc_step_lifted`)

**Date:** 2026-12-15  
**Decision:** **`FAIL — C3 RETAINED AS CANDIDATE`** *(Mathematical/scientific metrics PASS every threshold, but codebase-integration, serialization, and independent-review Blockers prevent direct promotion into `experiments/pinn/outputs/Case-2B/` without dedicated refactoring in `src/thermosim/`.)*  
**Active Canonical `Case-2B` Preserved:** `p=1.0` (`experiments/pinn/outputs/Case-2B/model.pt`, SHA-256 prefix `384763f4b6cb95e6`)  
**Recommended Candidate Retained Untouched:** `C3_erfc_step_lifted` (`experiments/pinn/outputs/candidates_task004F6/C3_erfc_step_lifted/model.pt`, SHA-256 prefix `ed7744d998c679db`)  
**Rollback Manifest:** [`experiments/pinn/outputs/candidates_task004F6/ROLLBACK_MANIFEST_TASK004F7.json`](file:///F:/wce%202027%20thermosim%20AI/experiments/pinn/outputs/candidates_task004F6/ROLLBACK_MANIFEST_TASK004F7.json)

---

## 1. Promotion Gate Scorecard (Strict 7-Condition Verification)

| Gate # | Required Promotion Condition | Result | Evidence |
|---|---|---|---|
| **Gate 1** | Every existing formal scientific acceptance gate passes on `C3` (`relL2 <= 3%`, converged `epsE <= 1.5%`, `heldout PDE < 0.01`) | **PASS** *(Candidate Metrics)* | `relL2 = 0.272% <= 3%`; converged `epsE = 0.4851%` (`101^2x401`) & `0.4858%` (`201^2x401`) `<= 1.5%`; `heldout PDE = 2.16e-4 < 0.01`. |
| **Gate 2** | Analytical `erfc` step-lifting derivation mathematically justified | **PASS** | Solves heat PDE identically (`3.33e-16` float64 residual); `t=0` zero mask removes `34 K` jump cleanly; exact unclamped wall flux (`35,728 W/m` vs `35,967 W/m`). |
| **Gate 3** | All Task 004F.6 reported metrics reproduce independently | **PASS** | Independently reproduced `relL2 = 0.2717%`, `IC Linf = 0.8664 K`, `dU_10s = +0.3165%` vs fine CN801 / `+3.133%` vs coarse CN201, `dU_1000s = -0.2445%` / `-0.2484%`, `epsE = 0.4851%`, `PDE = 2.158e-4`. |
| **Gate 4** | Original PDE, IC, BC, and energy conservation requirements satisfied | **PASS** *(with disclosure)* | Mixed BCs & Gaussian IC enforced via PDE residual without reference-data training leakage; analytic half-space subtraction disclosed cleanly. |
| **Gate 5** | Independent reviews identify **no unresolved Critical or High-severity issues** | **FAIL (BLOCKED)** | **Both** Claude Code Pro (`task-1396`: `2 Critical`, `2 High`) and Gemini Fresh-Context (`4b39a06e`: `3 Critical`, `2 High`) rejected direct promotion as-is because `StepLiftedHeatPINN` (`residual_net.net.*` keys) crashes all 10 production loaders & parallel benchmarks and hardcodes `delta_theta_step=0.5`. |
| **Gate 6** | All previous canonical & candidate checkpoints remain preserved | **PASS** | `ROLLBACK_MANIFEST_TASK004F7.json` hashes verified across `Case-2B` (`384763f4b6cb95e6`), `Case-2B_p1_previous_canonical`, `Case-2B_p15` (`61c57249ff90c0d9`), `C1`, `C2`, `C3` (`ed7744d998c679db`), and `WCE_Hackathon_2027_PS3.pdf` (`69,179 B`). |
| **Gate 7** | Full `pytest` tests & regression checks pass | **FAIL (BLOCKED)** | Canonical `Case-2B` (`p=1.0`) fails converged `Nt=401` (`0.01686 > 0.015`) without relaxing gates; swapping `C3` directly would fail `_load_checkpoint_model` & `test_canonical_fields_npz_provenance_and_energy_reporting` until `src/thermosim/` supports `StepLiftedHeatPINN`. |

---

## 2. Preserved Rollback & Candidate Inventory

No files in `src/thermosim/`, `tests/`, or canonical `Case-2B/` were altered during Task 004F.7; all artifacts remain cleanly reversible per `ROLLBACK_MANIFEST_TASK004F7.json`:
- Active canonical `Case-2B` (`p=1.0`): `experiments/pinn/outputs/Case-2B/model.pt` -> `384763f4b6cb95e6` (`configs.json` matches `p=1.0`).
- Preserved `p=1.0` backup: `experiments/pinn/outputs/candidates_task004F5/Case-2B_p1_previous_canonical/model.pt` -> `384763f4b6cb95e6`.
- Preserved `p=1.5` candidate: `experiments/pinn/outputs/candidates_task004F5/Case-2B_p15/model.pt` -> `61c57249ff90c0d9`.
- Retained `C1`, `C2`, `C3` candidates: `experiments/pinn/outputs/candidates_task004F6/{C1_modmlp_spatiotemporal,C2_bl_similarity_features,C3_erfc_step_lifted}/`.

---

## 3. Exact Remediation Path Required Before Safe Promotion of `C3`

Per Gate #5 blockers (and deferred cleanly so Task 004F.7 does not violate Section 8 read-only/minimal-scope rules):
1. Move `StepLiftedHeatPINN` into `src/thermosim/pinn/model.py` (`t_t = z_tilde[:, -1:]`), store `fo_max` and `delta_theta_step` as buffers / explicit `PINNConfig` fields, and derive/validate `delta_theta_step` cleanly from `ProblemSpec` for constant-step Dirichlet faces.
2. Add a unified manifest-driven `build_pinn_model` / `load_checkpoint_model` helper across `trainer.py`, `run_validation_suite.py`, `tests/test_pinn/test_pinn_scientific_validation.py`, and `src/thermosim/parallel/{prediction,training,benchmark,_cli}.py`.
3. Re-generate canonical `Case-2B` (`metrics.json`, `eval_manifest.json`, `results_summary.json`, `fields.npz`, PNGs), re-run `Case-2B` parallel prediction & training benchmarks with the identical architecture, update `PS3_REQUIREMENTS_TRACEABILITY.md` / `ADR-024`, and verify `100%` `pytest` pass without touching any thresholds.
