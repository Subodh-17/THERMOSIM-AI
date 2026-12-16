# TASK 011 — Scientific Integrity Report

**Date:** 2026-12-16 · **Rule:** nothing scientific was changed. Equations, losses, BCs/ICs, materials, reference solvers, analytical solutions, metrics, thresholds, checkpoints, manifests and baselines are unmodified. `git status experiments/` was clean before and after every step, and `git diff b069457 -- src/thermosim/{physics,pinn,reference,parallel}` is empty.

## 1. Independent re-evaluation of canonical checkpoints (fresh)

Script: `reports/task011_evidence/scientific_and_performance/reverify.py` (read-only; loads each `model.pt` with the project's public loader, evaluates against the project's reference at Nt = 101, and runs the converged energy audit at Nt = 201/401).
Output: `…/reverify.json`. Environment: torch 2.14.0+cu130, CUDA 13.0, RTX 5070 Laptop GPU, `allow_tf32=False`. Wall time 12.6 s.

| Case | Checkpoint SHA-256 matches `eval_manifest.json` | Rel L2 ΔT fresh | Recorded | \|Δ\| | Gated ε_E fresh (Nt=401) | Recorded | Converged | Held-out PDE | Gates (unchanged) | Result |
|---|---|---:|---:|---:|---:|---:|---|---:|---|---|
| Case-0 | yes (`ad97c249596f`) | 0.046800 % | 0.046800 % | 7.2e-9 | 0.01678 % | 0.01678 % | yes | 1.31e-6 | L2 ≤ 1 %, ε ≤ 1 % | PASS |
| Case-1A | yes (`19023c61bb93`) | 0.199848 % | 0.199848 % | 0 | 0.71918 % | 0.71918 % | yes | 2.29e-4 | ≤ 2 %, ≤ 1 % | PASS |
| Case-1B | yes (`281d1f6f46f0`) | 0.029371 % | 0.029371 % | 1.4e-9 | 0.00175 % | 0.00175 % | yes | 8.16e-6 | ≤ 2 %, ≤ 0.5 % | PASS |
| Case-2A | yes (`4f3faa2575fb`) | 0.085212 % | 0.085212 % | 5.2e-9 | 0.03999 % | 0.03999 % | yes | 3.07e-6 | ≤ 2 %, ≤ 1 % | PASS |
| Case-2B | yes (`67861bf81e55`) | 0.305239 % | 0.305239 % | 0 | 0.41879 % | 0.41879 % | yes | 2.17e-4 | ≤ 3 %, ≤ 1.5 % | PASS |
| Case-1C | — | Reference-Only: no checkpoint by design | | | | | | | | n/a |

The tiny differences (≤ 7.2e-9 absolute in a fraction) are float32 non-associativity on the GPU; Case-1A and Case-2B reproduce bit-identically.

## 2. Equations, BCs/ICs, conservation, convergence

Reviewed against `docs/validation/MATHEMATICAL_SPECIFICATION.md`. The fresh baseline and final pytest runs include:
- `tests/test_mms_and_convergence.py` — FDM vs manufactured solutions (rel L2 < 1e-4 in 1D, < 5e-4 in 2D) with spatial and temporal convergence orders asserted in [1.90, 2.10]; `tests/test_analytical_and_crank_nicolson.py` — FDM vs analytical series (rel L2 < 1e-3; < 2e-3 for Case-1C). (Corrected again after round-2 review: the first correction attributed the MMS thresholds to the analytical comparison.) (Corrected after the independent review: an earlier draft said "< 1e-12", which is the PINN loss sign-parity figure.)
- `tests/test_analytical_and_crank_nicolson.py` — analytical series vs Crank–Nicolson, including Robin and Rannacher start-up.
- `tests/test_energy_conservation.py` and `test_nm2_numerical_201_vs_401_refinement_and_regression` — Simpson quadrature gates and Nt refinement.
- `tests/test_pinn/test_pinn_scientific_validation.py` — the five canonical gates (hardware-marked; run on the RTX 5070), held-out PDE < 0.01.
- `tests/test_pinn/test_pinn_autograd_and_losses.py` — PDE/BC residual sign parity against exact solutions.

All passed in the fresh baseline (216/216 on `b069457`) and in the final run (see the final acceptance report).

## 3. Live UI scientific checks

- Case-2A run on the UI preview grid (51×51×21, CUDA) and compared with the analytical reference from the browser gave rel L2 0.0891 %, RMSE 0.0207 K, L∞ 0.234 K. This is consistent with the canonical 0.0852 % at 101³; the UI states that the preview grid differs from the audited 101×101×101 grid.
- Comparison maps now show `x [m]`, `y [m]`, `T [K]` and `|ΔT| [K]` (previously no axis units were visible because of A-M-1).

## 4. Limitations preserved (unchanged wording in UI, API and docs)

- **Case-1C Reference-Only:** no validated PINN checkpoint; never labelled validated. Earlier reports describe Case-1C as having "two simultaneous t = 0 steps". The case definition has T_L = 400 K, T_R = 300 K, T₀ = 300 K, so only the left wall steps. The PPT kit uses the accurate wording; the historical reports were left untouched.
- **Case-2B step discontinuity:** full-interval ε_E ratio 44.82 % (informational), fixed-scale 1.16 %, gated post-step (t ≥ 20 s) 0.419 %.
- **Custom runs:** bounded training, always `unvalidated`.
- **Legacy manifests (G-23 / L-1):** unchanged; re-training would create new checkpoints (protected).

## 5. Benchmarks

No benchmark was re-run in a way that could overwrite `experiments/benchmarks/outputs/`. Historical figures stay labelled historical (commit `a181693`). Fresh, small-scope measurements are reported separately in `TASK_011_PERFORMANCE_REPORT.md` and are not compared with the isolated subprocess benchmarks.
