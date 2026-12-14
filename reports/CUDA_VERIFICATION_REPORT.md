# CUDA Verification & Precision Audit Report — THERMOSIM AI (Task 004)

**Date:** 2026-12-14  
**Device:** `NVIDIA GeForce RTX 5070 Laptop GPU` (Compute Capability `(12, 0)`, Blackwell, `8151 MiB`)  
**Runtime Stack:** Python `3.11.0`, `torch 2.14.0+cu130` (`CUDA 13.0`), `numpy 2.4.6`  
**Modules Audited:** [`config.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/config.py), [`model.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/model.py), [`sampling.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/sampling.py), [`losses.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/losses.py), [`trainer.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/trainer.py), [`evaluate.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/evaluate.py)

---

## 1. Device Selection & TF32 Precision Enforcement

1. **Device Resolution:** [`resolve_device()`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/config.py) resolves `"auto"` $\to$ `cuda` when `torch.cuda.is_available()` is `True`, and raises `RuntimeError` if `"cuda"` is explicitly requested on a non-CUDA host.
2. **TF32 Disabled Everywhere (`MR-05` / `PINN_TRAINING_SPECIFICATION.md` §4.3):**  
   [`enforce_tf32_off()`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/config.py) disables TF32 and enforces `"highest"` FP32 matmul precision with explicit `RuntimeError` guards (retained even under `python -O`) on `torch.backends.cuda.matmul.allow_tf32`, `torch.backends.cudnn.allow_tf32` (when cuDNN is available), and `torch.get_float32_matmul_precision() == "highest"`. It is invoked at entry to both `train_pinn` and `evaluate_pinn_against_reference`, and logged in `manifest.json` (`"allow_tf32": false`, `"cudnn_allow_tf32": false`, `"fp32_matmul_precision": "highest"`).

---

## 2. CUDA Autograd, Residual Precision & CPU/GPU Parity

All GPU numerical checks in [`test_pinn_autograd_and_losses.py`](file:///F:/wce%202027%20thermosim%20AI/tests/test_pinn/test_pinn_autograd_and_losses.py) passed cleanly:

1. **First- & Second-Order Autograd Derivatives (`cpu` and `cuda`):**
   - Verified [`compute_spatial_grad_and_laplacian`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/losses.py) on exact analytical 1D (`float64`, `atol=1e-12`) and 2D (`float32`, `atol=1e-5` on both $\partial_{\tilde{t}}\theta$ and 2D spatial gradients $\nabla_{\tilde{\mathbf{x}}}\theta$, `atol=1e-4` on Laplacian) fields across both CPU and RTX 5070 CUDA.
   - **Resolved Autograd Bug During Implementation:** Initial `compute_spatial_grad_and_laplacian` forwarded `create_graph=False` into the *first* `torch.autograd.grad(theta.sum(), z_tilde, ...)` call, dropping the graph required for $\partial^2\theta/\partial x^2$. Fixed by unconditionally keeping `create_graph=True, retain_graph=True` on first-order differentiation while reserving `create_graph` for second-order terms (`laplacian`).
2. **Dimensionless CPU vs CUDA MLP Matmul Parity (`MR-15`):**
   - `test_cpu_gpu_dimensionless_inference_parity` initialized a `[3, 128, 128, 128, 128, 1]` `HeatPINN` on CPU (`seed=42`), cloned identical `state_dict()` weights onto CUDA, and evaluated $10{,}000$ 2D space-time points in `float32` (`inference_mode`), passing $\max_i |\theta_{\text{cpu}, i} - \theta_{\text{gpu}, i}| \le 10^{-5}$. Because a 128-wide MLP exercises genuine matrix multiplications, this verifies linear matmul precision consistency across CPU and CUDA with TF32 disabled.
3. **`float32` vs `float64` Elementwise Autograd Residual Floor (`MR-05`):**
   - `test_cuda_fp32_vs_fp64_pde_residual_floor` evaluated $\partial_t u - 0.4\,\partial_{xx} u$ on $256$ random points of $u(x,t)=\sin(\pi x)e^{-0.4\pi^2 t}$ cleanly isolating floating-point autograd precision (without matmul layers):
     - CPU `float64`: RMS residual `< 1e-13`
     - CUDA `float64`: RMS residual `< 1e-13`
     - CUDA `float32` (TF32 off): RMS residual `< 1e-5`
   - Plus `test_compute_pinn_losses_mms_signs_and_mixed_bcs` verified exact `< 1e-12` MMS residuals through `sample_collocation_batch` + `compute_pinn_losses` covering nonzero `q_tilde_src`, `bc_ic`, nonzero `bc_neu`, and `bc_rob`.

---

## 3. RTX 5070 CUDA Memory & Stage 1 (`float32`) vs Stage 2 (`float64`) Timing Observations

Every training run calls `torch.cuda.reset_peak_memory_stats(device)` prior to timing and brackets both Adam and L-BFGS with `torch.cuda.synchronize(device)`:

| Benchmark Run | Dimension & Net | Precision Schedule | Peak VRAM (`MB`) | Adam Time (`s`) | L-BFGS Time (`s`) | Total Time (`s`) |
|---|---|---|---:|---:|---:|---:|
| `Case-0` (Adam-only ablation) | 1D `[64]*4`, $N_r=4096$ | `float32` (5,000 steps) | `103.406` | `92.0727` | `0.0000` | `92.0727` |
| **`Case-1A` (Canonical Adam-only)** | 1D `[64]*4`, $N_r=4096$ | `float32` (5,000 steps) | `103.417` | `135.1416` | `0.0000` | `135.1416` |
| `Case-1A` (Earlier Adam ablation) | 1D `[64]*4`, $N_r=4096$ | `float32` (5,000 steps) | `103.518` | `293.2063` *(bg load)* | `0.0000` | `293.2063` |
| `Case-0` (Canonical Full) | 1D `[64]*4`, $N_r=4096$ | `float32` + `float64` (410 evals) | `153.651` | `103.3536` | `15.8754` | `119.2290` |
| `Case-1A` (L-BFGS ablation) | 1D `[64]*4`, $N_r=4096$ | `float32` + `float64` (517 evals) | `153.488` | `87.0244` | `22.2166` | `109.2410` |
| `Case-1B` (Canonical Full) | 1D `[64]*4`, $N_r=4096$ | `float32` + `float64` (3 evals) | `143.765` | `69.2304` | `0.0833` | `69.3137` |
| `Case-2A` (Canonical Full) | 2D `[128]*4`, $N_r=16384$ | `float32` + `float64` (532 evals) | `1101.817` | `234.5829` | `130.7486` | `365.3315` |
| `Case-2B` (Canonical Full) | 2D `[128]*4`, $N_r=16384$ | `float32` + `float64` (526 evals) | `1101.983` | `327.7871` | `95.3933` | `423.1805` |

### Key Hardware & Engineering Findings on RTX 5070 Laptop GPU
1. **Low VRAM Footprint (`13.5%` Max Occupancy):** Peak allocated VRAM is `~103–154 MB` in 1D and `~1.10 GB` in 2D (even during Stage 2 `float64` L-BFGS), leaving large headroom within `8,151 MiB`.
2. **FP64 Stage-2 Cost vs Budget (`1:64` Consumer Blackwell FP64 Ratio):** On 2D problems, L-BFGS (`526–532` evaluations vs PyTorch default `max_eval = 625`) consumed `95.39s–130.75s` (`~0.18–0.25s/eval`), likely terminating on the `max_iter=500` iteration cap (`Case-2A`/`2B`) rather than gradient tolerance, whereas `Case-1B` converged in `3` evaluations (`0.083s`).
3. **Windows Power / WDDM Variance Note:** On identical 1D `Case-1A` (`5,000` Adam steps), runtime varied from `87.02s` to `135.14s` (`293.21s` under heavy concurrent background thermal/desktop load), underscoring why Phase F parallel benchmarks isolate runs in fresh subprocesses on AC High Performance power with cooldowns and multi-trial medians.
