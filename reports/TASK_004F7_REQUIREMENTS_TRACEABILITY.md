# TASK 004F.7 — Original PDF (`PS3`) Traceability & Gap Status Matrix

**Controlling Authority:** [`WCE_Hackathon_2027_PS3.pdf`](../WCE_Hackathon_2027_PS3.pdf) (`69,179` bytes, 2 pages, exact unchanged SHA-256 `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF`)  
**Policy:** Exact original PDF terminology, §3.1–§3.6 structure, and MUST-HAVE vs GOOD-TO-HAVE separation preserved without dilution.

---

## 1. PS3 MUST-HAVE Mapping Against Verified Code & Candidate Evidence

| PDF Section | Exact PDF Requirement | Classification | Current Canonical State (`Case-0..2B`, `p=1.0` active) | `C3_erfc_step_lifted` Candidate Status (Retained in `candidates_task004F6/`) | Engineering Proposal Notes (Separate from PDF) |
|---|---|---|---|---|---|
| **§3.1 Problem Statement** | Physics-Informed Neural Network incorporating heat conduction, material properties, thermal BCs, and energy conservation across space & time | **MUST-HAVE** | Enforced for `Case-0`, `Case-1A`, `Case-1B`, `Case-2A` (`relL2 <= 0.085%`, `epsE <= 0.72%`). Restored `Case-2B` (`p=1.0`) hits `0.811%` relL2 and `1.232%` (`Nt=101`) / `1.686%` (`Nt=401` > `1.5%`). | Solves same 2D heat PDE + Gaussian IC + mixed Dirichlet/Neumann/Robin BCs; closes `Case-2B` to `0.272%` relL2, `0.485%` converged `epsE`, `2.16e-4` PDE MSE. | Uses linear half-space `erfc` singularity subtraction (`StepLiftedHeatPINN`); PDE+IC+BC residual remains 100% physics-only. |
| **§3.2 Problem Focus** | Build a PINN-based software application predicting temperature distribution and visualizing heat propagation | **MUST-HAVE (Core) + GOOD-TO-HAVE (Web UI)** | Core Python CLI (`_cli.py`, `run_validation_suite.py`), `fields.npz`, 1D & 5-snapshot 2D plots verified; Phase 5 interactive UI **NOT STARTED**. | Generates complete `fields.npz` + 5-snapshot 2D `comparison.png` & `heat_propagation_profiles.png`. | Web UI remains explicitly deferred until core scientific/benchmark promotion closes. |
| **§3.3 MUST-HAVE (1–5)** | PINN model, heat conduction equations, material properties & BCs, energy conservation, temperature prediction | **MUST-HAVE** | `Case-0, 1A, 1B, 2A` pass all gates; restored `Case-2B` fails converged `Nt=401` (`1.686% > 1.5%`) & `heldout PDE` (`0.062 > 0.01`). | Passes **every** mathematical & conservation gate (`relL2=0.272%`, `IC Linf=0.87 K`, `Nt=401 epsE=0.485%`, `dU10s=+0.315%` vs CN801, `dU1000s=-0.25%`). | `StepLiftedHeatPINN` integration into `src/thermosim/pinn/` required before canonical swap. |
| **§3.3 MUST-HAVE (6) & §3.4 MUST-HAVE (3–4)** | Parallel programming across CPU/GPU (`multiprocessing`, `multithreading`, `GPU`) for prediction & model training; execution time, speedup & resource benchmarking while maintaining accuracy | **MUST-HAVE** | Prediction parallel suite verified; training benchmarks updated under `ADR-021` interleaved protocol for plain `HeatPINN`. | **Blocked for promotion:** `parallel/prediction.py`, `parallel/training.py`, `_cli.py`, and `benchmark.py` only support `HeatPINN`, not `StepLiftedHeatPINN`. | Must integrate `StepLiftedHeatPINN` into `parallel/` and re-run `Case-2B` benchmarks upon promotion. |
| **§3.4 MUST-HAVE (1–2)** | Temperature distribution prediction & heat propagation visualization | **MUST-HAVE** | Compressed `float64` `fields.npz` + PNGs across all 5 canonical cases (`model.pt` SHA-verified). | Exported `fields.npz` (SHA-256 `ed7744d998c679db` verified) & PNGs; awaits canonical `metrics.json`/`eval_manifest.json` formatting. | None. |
| **§3.5 Dataset / Data Sources** | Identify governing equation, $k/\alpha$, geometry, initial temperature, BCs, units, and generation method | **MUST-HAVE** | All 8 metadata fields exported & asserted across all 6 canonical cases (`Case-0..2B`) in `case_manifest()` & `fields.npz`. | `C3/manifest.json` includes full `case` manifest; omits `used_lbfgs` & `model_type` metadata fields (`train_candidate` gap). | Extend `PINNConfig`/`manifest.json` schema before promotion. |
| **§3.6 References** | Verify all 5 PDF links/references accurately | **Mandatory Reference Baseline** | Verified in `research/REFERENCES_REVIEW.md` (DeepXDE `Case-0` parity; PDEBench `FitzHugh-Nagumo` exclusion; ASME `403` documented). | Unchanged. | None. |

---

## 2. Explicit Scope Boundaries Maintained (GOOD-TO-HAVE / Optional)
All GOOD-TO-HAVE interactive UI / domain-decomposition obligations (`§3.3` XPINN, interactive inputs, animated propagation, 3D/probe UI; `§3.4` software application, interactive controls, animated visuals) remain **NOT STARTED / DEFERRED** outside Task 004F.7.
