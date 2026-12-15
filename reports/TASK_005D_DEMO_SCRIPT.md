# TASK 005D — Judge-Facing Hackathon Demonstration Script

**Time Budget:** ~5–6 minutes  
**Core Story:** Moving beyond black-box surrogates to a **scientifically honest, energy-conserving, hardware-accelerated PINN engineering workbench** validated against closed-form mathematics and `float64` numerical solvers.

---

### 1. Opening & Problem Statement (`0:00 – 0:45`)
> "Transient heat conduction governs thermal management from power electronics to metallurgy. While traditional finite-difference/FEM solvers re-mesh and time-step per query, our **THERMOSIM AI** application trains Physics-Informed Neural Networks directly on the transient heat equation, material properties ($k, \rho, c_p$), Dirichlet/Neumann/Robin boundary conditions, and First-Law energy conservation—without relying on any external training dataset."

*(Visual: Overview Dashboard showing `API v0.2.0`, `RTX 5070 Laptop GPU | TF32: OFF`, and all 6 canonical configurations.)*

### 2. Why Canonical Integrity & Step-Singularity Handling Matter (`0:45 – 1:45`)
> "Notice our catalog distinguishes validated `HeatPINN` cases (`Case-0`, `1A`, `1B`, `2A`), an explicitly `Reference Only` case (`Case-1C` Copper step Dirichlet without a promoted PINN checkpoint), and our signature 2D mixed-boundary **`Case-2B`**: a Carbon Steel plate starting with a `400 K` Gaussian hotspot, suddenly subjected to a `350 K` step boundary on the left wall and `Bi = 2.0` convective cooling on the right."
>
> "**Key physics insight:** A sudden wall temperature step creates a mathematical $t^{-1/2}$ flux singularity at $t=0$. Standard MLPs struggle to represent that singularity cleanly. In production `Case-2B`, we promoted **`StepLiftedHeatPINN`**, which embeds the exact analytical similarity term `erfc(x / 2*sqrt(alpha*t))` into the architecture, dropping our relative $L_2(\Delta T)$ error against sparse Crank–Nicolson to **`0.305%`** (`0.078 K` RMSE) and converged First-Law energy imbalance to **`0.419%`**." *(Point out `StepLiftedHeatPINN` & SHA-256 `67861bf81e55`.)*

### 3. Live Simulation, Animation & First-Law Conservation Audit (`1:45 – 3:00`)
> "Running `Case-2B` on CUDA takes fractions of a second (`51x51x21` grid = `54,621` spatiotemporal points). We can animate the thermal wave moving over `0 -> 1000 s`, toggle to an interactive 3D temperature surface, and open **Scientific Charts** to inspect `x`/`y` centerline slices and our **First-Law Energy Balance**."
>
> "**Honest engineering note:** Notice the post-step window banner (`t > 0`, `ADR-020`). Near $t=0$, quadrature across an infinite boundary flux $t^{-1/2}$ spike is non-convergent by numerical rule; our backend transparently reports both the converged post-step conservation imbalance (`0.419%` on `Nt=401`) and informational full-interval metrics, while checking stored internal energy $\Delta U$ directly against `Nt=801` Crank–Nicolson (`+0.11%` at `10s`, `-0.22%` at `1000s`)."

### 4. Side-by-Side Reference Comparison (`3:00 – 3:45`)
> "Opening **PINN vs Reference** runs a live sparse Crank–Nicolson solver with Rannacher startup smoothing on the exact same spatial/temporal grid—zero hardcoded metrics. You see both solutions side-by-side plus the spatial `|dT|` error heatmap and `L2 / RMSE / MAE / L_inf` readouts."

### 5. Mandatory Parallel Computing & Verified Benchmarks (`3:45 – 4:45`)
> "Parallelism is a core PS3 requirement for both prediction and training:
> - **Prediction (`1,000,000` pts on `Case-2B`):** Compared against P-core pinned sequential CPU (`2.336 s`), our multi-threaded worker pool reaches **`7.38x`**, shared-memory multiprocessing reaches **`5.52x`**, and CUDA GPU batching reaches **`84.06x`** (`0.028 s`) while maintaining `<= 1.01e-6` dimensionless parity.
> - **Training (`StepLiftedHeatPINN`, `ADR-021` rotated subprocess protocol):** PyTorch Gloo **DistributedDataParallel (DDP)** with sample-weighted rank losses achieves **`3.43x`** on `4` CPU ranks and **`5.18x`** on `8` CPU ranks, while CUDA training reaches **`19.61x`** (`2.06 s` vs `40.32 s` sequential CPU) with `<= 1.07e-6` parameter parity.
> - **Transparent trade-offs:** On smaller 1D workloads (`Case-1A`, `4,864` pts), Gloo communication overhead caps DDP at `2.28x` (4 ranks) / `1.98x` (8 ranks)—demonstrating real Amdahl scaling behavior."

### 6. Custom Materials, Honest Validation Guardrails & Reliability (`4:45 – 5:30`)
> "Finally, unlocking **Custom Overrides** lets engineers test Copper (`k=400 W/(m*K)`), custom geometries, or on-demand bounded training—while strictly blocking misuse of canonical Steel checkpoints (`HTTP 422`) and stamping every custom run **`Unvalidated Custom / On-Demand`**. Even mid-training jobs support cooperative millisecond-level cancellation (`Cancel`) and backend reconnect recovery."

---

### Measured Results vs Theoretical Physics Summary (Keep Distinct During Q&A)
- **Theoretical Formulation:** Dimensionless heat equation scaling, `erfc` boundary-layer step lifting, Rannacher Crank–Nicolson damping, composite Simpson energy integral.
- **Measured Numbers:** Every error metric (`0.305%`, `0.419%`), speedup (`84.06x`, `19.61x`, `5.18x`), latency (`0.0404 s` backend solve), and test count (`79 passed`) comes directly from reproduced experiments and automated suites.
