# TASK 024 — Scientific Integrity & PS3 PDF Re-Validation Report

**Organizer PDF:** [`WCE_Hackathon_2027_PS3.pdf`](file:///f:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf)  
**Verified SHA-256:** `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF` (**byte-for-byte unchanged**)

---

## 1. Checkpoint Provenance & Integrity Verification (`model.pt` on Disk vs Live Eval)

Verified byte-for-byte match between `experiments/pinn/outputs/<case>/model.pt` SHA-256 digests and live CUDA (`allow_tf32=False`) re-evaluation records in [`reports/task022_evidence/scientific_and_parallel_verification.json`](file:///f:/wce%202027%20thermosim%20AI/reports/task022_evidence/scientific_and_parallel_verification.json):

| Case | Checkpoint `model.pt` Disk SHA-256 Match | Dtype | Rel $L_2$ ($\Delta T$) | MAE | RMSE | $L_\infty$ | Mean PDE Residual | $\varepsilon_E$ (`101` / `401`) | Status / Caveat |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **`Case-0`** | `ad97c249596f...` (**Match**) | `float64` | `0.0004717` | `9.446e-5` | `0.0001198` | `0.0004803` | `1.307e-6` | `0.0001463` / `0.0001678` | `PASS` (Dimensionless DeepXDE parity) |
| **`Case-1A`** | `19023c61bb93...` (**Match**) | `float32` | `0.002067` | `0.04478 K` | `0.1686 K` | `8.4705 K` | `0.0002288` | `0.006972` / `0.007196` | `PASS` (Disclosed $L_\infty$ Robin startup smoothing) |
| **`Case-1B`** | `281d1f6f46f0...` (**Match**) | `float64` | `0.0002950` | `0.01158 K` | `0.01620 K` | `0.09507 K` | `8.158e-6` | `1.751e-5` / `1.751e-5` | `PASS` (Adiabatic $\Delta U = 0$) |
| **`Case-2A`** | `4f3faa2575fb...` (**Match**) | `float64` | `0.0008521` | `0.01324 K` | `0.01942 K` | `0.2343 K` | `3.066e-6` | `0.0002803` / `0.0004000` | `PASS` (2D Dirichlet analytical) |
| **`Case-2B`** | `67861bf81e55...` (**Match**) | `float64` | `0.003052` | `0.05019 K` | `0.07811 K` | `2.0013 K` | `0.0002172` | `0.003984` / `0.004188` | `PASS` (`StepLiftedHeatPINN`; post-step $t \ge 20\,\text{s}$ gate; full-interval imbalance `0.4482`) |
| **`Case-1C`** | N/A (`Reference Only`) | — | — | — | — | — | — | — | Always solved analytically / Crank-Nicolson (`target_device="cpu"`) |

---

## 2. Parallel Inference Reproducibility & GPU/CPU Parity

- **1,030,301-point `Case-2A` (`float32`, `repeats=3`, `Balanced`, AC power):**
  - `seq_cpu` (`1` thread, core `[2]`): median `2.4702 s` (`cv=1.09%`, `Rel L2 = 0.0008521`)
  - `thread_cpu_w8_pcore` (`8` P-cores): median `0.3839 s` (`cv=0.85%`, **`6.43×` speedup** `[6.32, 6.57]`, `80.44%` efficiency, `max |Δθ| = 1.639e-7`)
  - `cuda_gpu` (`RTX 5070 Laptop GPU`): compute median `0.02765 s` (`cv=0.32%`), e2e `0.03126 s`, **`89.32×` compute** (`[88.14, 90.65]`) / **`79.02×` E2E**, peak VRAM `560.12 MiB` alloc / `578.00 MiB` res, `max |Δθ| = 9.835e-7`
- **No threshold relaxation, no regression-as-classification conflation, and no synthetic external dataset claims exist anywhere.**
