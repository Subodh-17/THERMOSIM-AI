# TASK 005D — Live Hackathon Demonstration Runbook

**Recommended Primary Scenario:** **`Case-2B`** (`2D Carbon Steel plate with Gaussian hotspot IC, left Dirichlet 350 K step, insulated top/bottom, right Robin convection Bi=2.0`) using production **`StepLiftedHeatPINN`** (`67861bf81e55...`) compared against **2D Sparse Crank–Nicolson (`splu`)**, followed by **`thread_cpu` vs `cuda_gpu`** parallel check and a **Custom Copper Gaussian** run.  
**Estimated Live Duration:** `5–7 minutes` (sub-second UI execution on local workstation)  
**Pre-Demo Health Checklist:** `RTX 5070` CUDA active (`allow_tf32=False`), Node.js v20+ (`frontend/dist/` or dev server), Python 3.11 `.venv` verified.

---

## 1. Exact Startup Commands (2 Terminals)

Run from `F:\wce 2027 thermosim AI\`:

### Terminal 1 — FastAPI Scientific Backend
```powershell
.\.venv\Scripts\python.exe -m uvicorn thermosim.backend.app:app --host 127.0.0.1 --port 8000
```

### Terminal 2 — React + Vite Web Workbench
```powershell
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```
*(Fallback production preview: `npm run preview -- --host 127.0.0.1 --port 4173 --strictPort`.)*

Open **`http://127.0.0.1:5173`** in Edge/Chrome.

---

## 2. Step-by-Step Live Execution Sequence

| Step | Action in Application / CLI | Expected Verified Outcome | Fallback / Guard |
|---|---|---|---|
| **1. Health & System Spec** | Verify top navbar shows green **`API v0.2.0`** & **`NVIDIA GeForce RTX 5070 Laptop GPU \| TF32: OFF`** (`Overview` cards show `Connected`, `24P / 32T`, `mlp, step_lifted`, `2,50,000 pts max`). | Real telemetry from `/api/health` & `/api/system/info`. | Click status pill if offline after backend start. |
| **2. Canonical Catalog Inspection** | Point out all `6` cards (`Case-0` dimensionless 1D, `Case-1A/1B` 1D Steel, `Case-1C` Copper **`Reference Only`**, `Case-2A/2B` 2D Steel). Click **`Configure`** on **`Case-2B`**. | Opens `Simulation Workspace` locked (`Canonical Configuration (Locked)`). | — |
| **3. Inspect Physics & Run PINN** | Review Steel properties (`k=50 W/(m*K)`, `rho=7850 kg/m^3`, `cp=460 J/(kg*K)`, `alpha=1.3847e-5 m^2/s`), `Gaussian Hotspot` (`300 K .. 400 K`), left `Dirichlet 350 K`, right `Robin h=250 W/(m^2*K)`, top/bottom insulated. Click **`Run Simulation`**. | Completes in `< 1 s`; opens `Results & Visualisation` with green **`Canonical Validated`** & **`PINN Prediction (StepLiftedHeatPINN)`**. | If switching `Compute Device` to `CPU`, works cleanly in `~0.25 s` as fallback. |
| **4. Propagate Heat & Charts** | Click **`Play`** on the timeline (`0 -> 1000 s`), toggle **`Switch to 3D Surface`**, switch back, then open **`Scientific Charts`**. Move `x`/`y` slice sliders and inspect `First-Law Energy Balance` (`Delta U` vs `Q_bdry`). | Real `[nt=21]` evolution without colorscale flicker; post-step imbalance `eps_E = 0.760%` (`Nt=21`) / `0.419%` (converged `Nt=401`). | Adjust speed `2x` for fast walkthrough. |
| **5. PINN vs Crank–Nicolson** | Open **`PINN vs Reference`** tab, leave solver on `Auto`, click **`Run Reference Comparison`**. | Displays synchronized Primary, Crank–Nicolson (`splu`), and `\|dT\|` heatmaps (`Rel L2 = 1.342%` on `51x51x21` / `0.305%` on `101x101x101`; ADR-020 notice visible). | Can also show **`Metadata & Export`** SHA-256 `67861bf81e55` & JSON/CSV export. |
| **6. Parallel Acceleration Demo** | Return to **`Simulation Workspace`**, run `Case-2B` once with `Parallel Backend = Multi-Threaded CPU (thread_cpu)` + `Device = CPU` vs `cuda_gpu`, then cite verified `1,000,000`-pt benchmark CSV (`84.06x` GPU prediction, `7.38x` 16-thread CPU, `19.61x` CUDA / `5.18x` 8-rank Gloo DDP training). | Shows live parallel inference latency difference + reproducible CSV telemetry. | Reference `experiments/benchmarks/outputs/*.csv`. |
| **7. Custom Unvalidated Config** | Click **`Canonical Configuration (Locked)`** to unlock custom mode -> set `Copper` (`k=400`, `rho=8960`, `cp=385`), `Gaussian Hotspot`, `Reference Solver`, `31x31x11` -> **`Run Simulation`**. | Displays amber **`Unvalidated Custom / On-Demand`** warning badge & faster Copper thermal diffusion. | Shows why canonical checkpoints refuse invalid custom inputs (`422`). |
| **8. Cancel Demo (Optional)** | Switch to `On-Demand PINN Training`, `CPU`, `350` steps -> click **`Run Simulation`** -> immediately click **`Cancel (training_pinn)`**. | Aborts inside Adam loop cleanly and renders amber `Job <id>: cancelled` status badge. | Complete! |
