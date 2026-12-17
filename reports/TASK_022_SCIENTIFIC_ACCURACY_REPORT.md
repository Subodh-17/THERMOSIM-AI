# TASK 022 — Scientific Accuracy & Physics Re-Verification Report

**Evidence Source:** [`reports/task022_evidence/scientific_and_parallel_verification.json`](file:///f:/wce%202027%20thermosim%20AI/reports/task022_evidence/scientific_and_parallel_verification.json)  
**Hardware / Precision:** `NVIDIA GeForce RTX 5070 Laptop GPU` (`cuda:0`), `torch.backends.cuda.matmul.allow_tf32 = False`, `cudnn.allow_tf32 = False`.

---

## 1. Re-Evaluated Canonical Benchmark Cases (`Case-0` .. `Case-2B`)

All five trained PINN checkpoints were re-evaluated live in TASK 022 without modifying validated physics equations, thresholds, or checkpoints. Note the strict scientific scope: these checkpoints represent **fitted physics-informed solvers evaluated across dense coordinate grids (`101×101` / `101×101×101`) and grid-refined energy audits (`101..401`) for their respective fixed physical boundary/initial problem definitions** — they are NOT claimed to generalize zero-shot to arbitrary unseen geometries or material/BC parameters without on-demand retraining (`Case-1C` stays `Reference Only`).

| Case | Architecture | Dtype | Rel $L_2$ | MAE | RMSE | Max Abs Error $L_\infty$ | Mean PDE Residual | $\varepsilon_E$ (`101`) | $\varepsilon_E$ (`401`) | PINN Range | Reference Range & Method | Gate Status |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Case-0** | `HeatPINN` | `float64` | `0.0004717` (`0.047%`) | `9.446e-5` | `0.0001198` | `0.0004803` | `1.307e-6` | `0.0001463` | `0.0001678` | `[-0.0004016, 0.999956]` | `[0.0, 1.0]` Closed-form analytical | `converged=true` |
| **Case-1A** | `HeatPINN` | `float32` | `0.002067` (`0.207%`) | `0.04478 K` | `0.1686 K` | `8.4705 K` | `0.0002288` | `0.006972` | `0.007196` | `[337.613, 402.326] K` | `[337.606, 400.000] K` Closed-form analytical | `converged=true` (**Caveats**) |
| **Case-1B** | `HeatPINN` | `float64` | `0.0002950` (`0.030%`) | `0.01158 K` | `0.01620 K` | `0.09507 K` | `8.158e-6` | `1.751e-5` | `1.751e-5` | `[300.093, 400.011] K` | `[300.0, 400.0] K` Closed-form cosine | `converged=true` |
| **Case-2A** | `HeatPINN` | `float64` | `0.0008521` (`0.085%`) | `0.01324 K` | `0.01942 K` | `0.2343 K` | `3.066e-6` | `0.0002803` | `0.0004000` | `[299.834, 399.966] K` | `[300.0, 400.0] K` Analytical 2D | `converged=true` |
| **Case-2B** | `StepLiftedHeatPINN` | `float64` | `0.003052` (`0.305%`) | `0.05019 K` | `0.07811 K` | `2.0013 K` | `0.0002172` | `0.003984` | `0.004188` | `[299.795, 400.181] K` | `[300.0004, 400.0] K` 2D Sparse Crank-Nicolson (`splu`) | `converged=true` (**Caveats**) |

### Model Provenance SHA-256 Checkpoints (Verified on Disk)
- `Case-0`: `ad97c249596f...` (`eval=0.3754 s` on `101×101`)
- `Case-1A`: `19023c61bb93...` (`eval=0.1536 s` on `101×101`)
- `Case-1B`: `281d1f6f46f0...` (`eval=0.0576 s` on `101×101`)
- `Case-2A`: `4f3faa2575fb...` (`eval=3.4788 s` on `101×101×101`)
- `Case-2B`: `67861bf81e55...` (`eval=3.8391 s` on `101×101×101`)

---

## 2. Disclosed Scientific Limitations & Caveats

1. **`Case-1A` (Mixed Neumann/Robin + Step Discontinuity at $x=0.2\,\text{m}, t=0$):** Shows localized $L_\infty = 8.4705\,\text{K}$ boundary smoothing near the startup singularity despite low global error (`Rel L2 = 0.002067`). Surfaced explicitly in UI badges (`HeatPINN (Caveats)`).
2. **`Case-2B` (2D Step-Discontinuous Wall + Robin Cooling):** Startup smoothing produces $L_\infty = 2.0013\,\text{K}$ near the step corner; full-interval Simpson quadrature over $[0, T]$ exhibits `full_interval_max_imbalance = 0.4482` due to the $t^{-1/2}$ startup heat-flux singularity, whereas the post-step physical gate ($t \ge 20.00\,\text{s}$, odd `Nt = 99`) passes cleanly at `epsE = 0.003984` (`0.398%`) on `101×101×101` (`0.004188` at `401`). Surfaced transparently via `Energy Gate Passed (Delta U Caveat)`.
3. **`Case-1C` (`Reference Only`):** Solved strictly by analytical series or Crank-Nicolson FDM (`target_device="cpu"`); never presented as a pretrained PINN prediction.
4. **Generalization vs Coordinate Evaluation Scope:** Dense `101×101` / `101×101×101` metrics measure continuous spatiotemporal interpolation/collocation fidelity on unseen query coordinates within each case's fixed geometry/BC setup, alongside grid-refinement stability out to `401`.
