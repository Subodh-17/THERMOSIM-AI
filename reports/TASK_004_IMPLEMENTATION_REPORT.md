# TASK 004 — Core PyTorch PINN Scientific Engine Report

**Project:** THERMOSIM AI (WCE Hackathon 2027 — Problem Statement 3)  
**Workspace:** `F:\wce 2027 thermosim AI\`  
**Date:** 2026-12-14  
**Status:** Complete (PINN Core Engine Implemented, Verified on CUDA/CPU, Phase F Parallel Blueprint Prepared, Phase G Independent Audits Completed & Remediated; Parallel Benchmarking & Web UI Deferred to Next Milestones)

---

## 1. Implemented PINN Modules (`src/thermosim/pinn/`)

Following [PINN_TRAINING_SPECIFICATION.md](file:///F:/wce%202027%20thermosim%20AI/docs/validation/PINN_TRAINING_SPECIFICATION.md) (Rev 2) without rewriting Task 003 physics/reference modules:
- [`config.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/config.py): `PINNConfig`, `PINNConfig.for_problem(problem)`, `enforce_tf32_off()` (runtime `RuntimeError` guards on `matmul.allow_tf32`, `cudnn.allow_tf32`, and `"highest"` precision), deterministic `set_seed()`, and strict `resolve_device()`.
- [`model.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/model.py): `HeatPINN` (`tanh`/`silu`, Xavier normal init, zero biases) mapping dimensionless $\tilde{\mathbf{z}} \to \theta_{\mathbf{w}}$.
- [`sampling.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/sampling.py): Scrambled `float64` Sobol sampler clipped to $[10^{-6}, 1-10^{-6}]$ (`seed * 100 + offset`) producing `CollocationBatch` tensors for interior (`q_tilde_src`), IC (`theta_0`), Dirichlet, Neumann (`n_neu`, `q_tilde_in`), and Robin (`n_rob`, `bi_rob`, `theta_inf`).
- [`losses.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/losses.py): Exact autograd derivatives via `compute_spatial_grad_and_laplacian` (preserving first-order graph for $\nabla_{\tilde{\mathbf{x}}}^2\theta$), missing-BC-kind zero guards, and high-$\text{Bi}$ normalized Robin residual ($s_{\text{Bi}} = \max(1, \text{Bi})$).
- [`trainer.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/trainer.py): `train_pinn` with CPU-seeded `state_dict` initialization (`init_weights_sha256` logged), `torch.cuda.synchronize()` + `reset_peak_memory_stats()`, Stage 1 `float32` Adam (cosine LR + grad clip `5.0`), Stage 2 optional `float64` L-BFGS (grad clip disabled, exact post-step loss re-eval), saving `model.pt`, `history.json`, and `manifest.json`.
- [`evaluate.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/evaluate.py): `evaluate_pinn_against_reference` (TF32-off enforcement, odd-grid validation, chunked `inference_mode` evaluation, autograd boundary normal derivatives $\partial T/\partial n$, post-hoc Simpson energy audit + `boundary_flux_rmse` + full-interval balance, disjoint `seed + 10_000` held-out residual evaluation) and `plot_pinn_diagnostics`.

---

## 2. Scientific & Hardware Verification Summary

- **Full Pytest Verification (After Final Edits):** `.venv\Scripts\python.exe -m pytest` — **`33 passed in 61.03s (0:01:01)`**, zero warnings, zero skipped tests.
- **Canonical 1D & 2D Validation (`NVIDIA GeForce RTX 5070 Laptop GPU`, `torch 2.14.0+cu130`):**
  - `Case-0` (1D Analytical): $e_{L_2,\Delta T} = 0.0468\%$ ($\le 1\%$), $\max \varepsilon_E = 0.0146\%$ ($\le 1\%$), peak VRAM `153.65 MB`, `119.23 s`.
  - `Case-1A` (1D Robin $\text{Bi}=2.0$, Adam canonical): $e_{L_2,\Delta T} = 0.1998\%$ ($\le 2\%$), $\max \varepsilon_E = 0.6970\%$ ($\le 1\%$), peak VRAM `103.42 MB`, `135.14 s`. *(L-BFGS ablation preserved in `ablation_case1a_lbfgs/` reached $0.0892\%$ $e_{L_2,\Delta T}$ and $5.89\times 10^{-5}$ final $\varepsilon_E$ with a $1.51\%$ peak across the $0.01 E_{\text{scale}}$ active-switchover discontinuity at $t=20\,\text{s}$.)*
  - `Case-1B` (1D Adiabatic): $e_{L_2,\Delta T} = 0.0294\%$ ($\le 2\%$), $\max \varepsilon_E = 0.0018\%$ ($\le 0.5\%$), boundary-flux RMSE `3.76 / 6.68 W/m^2`, peak VRAM `143.77 MB`, `69.31 s`.
  - `Case-2A` (2D Dirichlet Plate): $e_{L_2,\Delta T} = 0.0852\%$ ($\le 2\%$), $\max \varepsilon_E = 0.0280\%$ ($\le 1\%$), peak VRAM `1101.82 MB`, `365.33 s`.
  - `Case-2B` (2D Mixed Gaussian + Dirichlet + Neumann + Robin vs 2D Sparse CN): $e_{L_2,\Delta T} = 0.8108\%$ ($\le 3\%$), $\max \varepsilon_E = 1.2319\%$ ($\le 1.5\%$ post-step $t \ge 20\,\text{s}$), peak VRAM `1101.98 MB`, `423.18 s`.
- **Detailed Reports:** [CUDA_VERIFICATION_REPORT.md](file:///F:/wce%202027%20thermosim%20AI/reports/CUDA_VERIFICATION_REPORT.md), [PINN_TRAINING_AND_COMPARISON_REPORT.md](file:///F:/wce%202027%20thermosim%20AI/reports/PINN_TRAINING_AND_COMPARISON_REPORT.md).

---

## 3. Phase G Independent Reviews, Findings & Disagreement Resolution

All four available independent reviewers audited `src/thermosim/pinn/`, `tests/test_pinn/`, `experiments/pinn/`, and Task 004 reports strictly read-only:

| Reviewer | Verdict & Key Findings | Resolution in Task 004 |
|---|---|---|
| **EGM Codebase Auditor (`egm-codebase-details`)** | Flagged `"auto"` L-BFGS fallback mismatch vs report prose (`trainer.py`), missing 2D `gx2` numerical assertion, unnecessary 2nd-order graph on held-out eval, missing `enforce_tf32_off()` in `evaluate.py`, negative seed / `nt=3` guards, and citation nits. | **Fixed:** Replaced `lbfgs_auto_l2_threshold` with physics-only `lbfgs_residual_threshold=0.015`, added 2D `gx2` `allclose` check, added `create_graph=False` eval option, invoked `enforce_tf32_off()` in `evaluate.py`, constrained `seed >= 0`, clamped post-step indices, and corrected report claims. |
| **EGM Design Critic (`egm-design`)** | Flagged `Case-1A` L-BFGS vs Adam-only conservation discontinuity, L-BFGS closure recording rejected line-search trial losses, hardcoded `case_id` post-step dispatch, dead helpers / `matplotlib` import side effect / broad `except`, plus Phase F Windows affinity/`share_memory_()`/`nvidia-smi` polling/`Case-2B` hotspot-split flaws. | **Fixed & Incorporated:** Canonical `Case-1A` set to `"lbfgs_mode": "never"` (`0.697% <= 1.0%`), re-eval loss post-L-BFGS, switched to `problem.is_step_discontinuous`, removed dead `HeatPINN` helpers & global `matplotlib.use("Agg")`, narrowed exceptions, and upgraded Phase F blueprint (`psutil.cpu_affinity`, pre-allocated output shared tensors, `pynvml`, hotspot-avoiding strips). |
| **Gemini Fresh-Context (`self`)** | Flagged even-grid/`searchsorted` crashes in `evaluate.py`, L-BFGS probe logging, lack of MMS nonzero source/Neumann/Robin loss sign tests, `resolve_device` gap in test reloader, `Case-1A` relaxed test gate, and seed spacing. | **Fixed:** Added odd-grid validation & clamping, added `test_compute_pinn_losses_mms_signs_and_mixed_bcs` (`< 1e-12`), used `resolve_device` + added `float64` L-BFGS reload test, restored strict `max_imbalance <= threshold` gate across all 5 cases, spaced Sobol seeds (`seed * 100 + offset`). |
| **Claude Code Pro (`claude 2.1.346`)** | Confirmed all PDE residual signs, outward normals, Neumann/Robin scaling, `float64` batch fidelity, and odd-window slicing pass mathematically. Raised Blocker `B1` (`Case-1A` `1.51%` + weakened test gate), `M1–M6` (`auto` L-BFGS, matmul vs elementwise TF32 proof scope, boundary-flux gating, full-interval reporting, Phase F relative parity, Jacobi subdomain sync), and `m1–m9`. Recorded explicit disagreement **`D1`** recommending continuous `max(|dU|, |Q|, 0.01*E_scale)` denominator in `conservation.py`. | **Fixed / Reconciled:** Canonical `Case-1A` Adam-only resolves `B1` strictly without loosening pytest gates; `enforce_tf32_off` now raises `RuntimeError` under `-O` checking `matmul` + `cudnn`; `Case-1B` boundary flux gated (`<= 15 W/m^2`); `full_interval_max_energy_imbalance` persisted; `init_weights_sha256` logged; CUDA & Training report prose corrected. **Disagreement `D1` Preserved Transparently:** Task 004 leaves `src/thermosim/physics/conservation.py` untouched per scope boundaries and documents the `0.01*E_scale` active-switchover cliff openly for future Task 004.5/Phase F. |
| **ChatGPT CLI (`codex`/`chatgpt`/`openai`)** | **Unavailable / Blocked Locally** (`NOT FOUND` in local PATH). | Documented explicitly without fabrication. |

---

## 4. Explicit Scope Boundaries & Next Milestone

- **Completed in Task 004:** Core PyTorch dimensionless PINN (`src/thermosim/pinn/`), GPU/CPU verification, scientific validation across `Case-0`, `Case-1A`, `Case-1B`, `Case-2A`, and `Case-2B`, Phase G independent audits, and Phase F concrete parallelization blueprint.
- **Not Yet Completed (Deferred to Next Milestones):** Sequential vs multi-thread/multi-process/CUDA speedup benchmarking (`src/thermosim/parallel/`, `REQ-3.3-MH-06`, `REQ-3.4-MH-03/04`, `Case-1C` PINN & `Case-2B` Adam-only baseline) and optional FastAPI + React web UI (`Phase 5`).
- **Organizer PDF Integrity:** [WCE_Hackathon_2027_PS3.pdf](file:///F:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf) (`69,179` bytes) verified unmodified.
