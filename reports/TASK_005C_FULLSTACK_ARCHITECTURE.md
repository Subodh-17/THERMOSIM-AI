# TASK 005C — Full-Stack Integration & Verification Architecture

**Date:** 2026-12-15  
**Base Commit:** `ce98ffb` (existing Task 004F.5–005B uncommitted changes preserved untouched; zero git commits/pushes)  
**Primary Specification:** [`WCE_Hackathon_2027_PS3.pdf`](file:///f:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf) (SHA-256 `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF`)

---

## 1. Preflight Inventory & Preserved State

- **Git State:** Branch `master`, `HEAD = ce98ffbcadf2ffb91eb8095bd00d1014a994dcd0`; zero commits/pushes executed.
- **Canonical Checkpoints Verified:**
  - `Case-0`, `Case-1A`, `Case-1B`, `Case-2A`: `HeatPINN` (`mlp`) checkpoints intact.
  - `Case-2B`: `StepLiftedHeatPINN` (`step_lifted`, `67861bf81e55c8f69f6c2508d81eae6c2d40b36b0fe7b156ff33412c7a042cc5`, promoted per ADR-025) verified in `configs.json`, `manifest.json`, and `/api/simulations/cases/Case-2B`.
  - `Case-1C`: Reference-only (`checkpoint_available: false`, analytical + Crank-Nicolson).
  - Historical backups (`Case-2B_p1_previous_canonical`, `Case-2B_p15`, `candidates_task004F6/C1..C3`, `outputs_legacy_mlp_backup/`) & Task 005A/005B deliverables preserved completely.
- **Baseline Test Suite:** `71 passed in 134.74s` prior to Task 005C full-stack verification.

---

## 2. Integrated End-to-End Execution Path

```text
React Workspace UI (SimulationWorkspace / OverviewDashboard)
   │  Typed REST Request (src/api/client.ts, Zod-free strict TS + validation)
   ▼
FastAPI Router (src/thermosim/backend/api.py)
   │  Pre-allocation validation (odd nx/ny/nt >= 3, k/rho/cp/Lx/Ly > 0, grid budget <= 250k)
   ▼
SimulationManager (src/thermosim/backend/services.py)
   ├─ Canonical Pretrained: CheckpointCache -> load_pinn_checkpoint (HeatPINN / StepLiftedHeatPINN)
   ├─ Bounded On-Demand Train: train_pinn (gpu_lock if CUDA) -> scientifically_validated = false
   └─ Reference Solver: evaluate_analytical / solve_reference (1D/2D Crank-Nicolson)
   │  First-Law Simpson Energy Audit (audit_energy_conservation + boundary_flux_mismatch)
   ▼
Stored Job Results -> GET /results & POST /compare (metrics + error fields + null-safe ΔU)
   │
   ▼
React VisualisationSuite (Plotly 2D/3D/1D, Animation over real [nt] slices, Charts, Compare, Export)
```

---

## 3. Full-Stack Verification Plan (Workflows A–E + Concurrency + Performance + Browser QA)

1. **Full-Stack Scientific & Workflow Integration Suite (`tests/test_fullstack_integration.py`):**
   - **Workflow A:** End-to-end execution of ALL 5 PINN canonical cases (`Case-0`, `Case-1A`, `Case-1B`, `Case-2A` `HeatPINN`; `Case-2B` `StepLiftedHeatPINN`), verifying exact coordinates/units/checkpoints/SHA-256 and cross-checking returned values against canonical `results_summary.json` / `evaluate_pinn_against_reference` without loosening any gate.
   - **Workflow B:** Analytical (`Case-0`, `Case-1A`, `Case-1B`, `Case-1C`, `Case-2A`) and Crank-Nicolson (`Case-2B` & custom) reference execution + clean rejection of unsupported combinations (`Case-2B` + `analytical` -> `422`, `Case-1C` + `pinn_pretrained` -> `422`).
   - **Workflow C:** End-to-end PINN vs Reference comparison across canonical cases (`relL2 <= acceptance gate`, exact `L_inf`, `RMSE`, `MAE`, energy comparison, `delta_u_rel_diff_at_final === None` on `Case-1B`).
   - **Workflow D:** Explicit custom Copper/Gaussian setup (`scientifically_validated: false`, custom override + `pinn_pretrained` blocked `422`).
   - **Workflow E + Section 5 Concurrency & Resource Limits:** Simultaneous HTTP requests, GPU mutex safety (`CUDA` + `CPU` concurrent runs), queue capacity `429`, oversized pre-allocation `422`, mid-run cancellation (`/cancel`), thread cleanup verification (`threading.active_count()` return / zero leaked pools), plus Section 7 repeatable latency/memory benchmarks!
2. **Real-Browser Full-Stack Playwright QA (`tests/test_frontend_e2e.py` expanded for Task 005C):**
   - Tests Desktop (`1440x900`), Tablet (`768x1024`), and Mobile (`390x844`) viewports with zero horizontal overflow.
   - Tests full Workflow A (`Case-2B`), Workflow C (Crank-Nicolson compare), Workflow D (`Custom Overrides`), AND Workflow E (disconnection/recovery + refresh health + terminal cancellation UI state), recording performance measurements (initial load time, health latency, submission/execution/retrieval/render timing) and saving screenshots to `reports/qa_screenshots_task005C/`!
   - Includes a subtle cancellation fix discovered in Task 005C pre-audit: `App.tsx` `handleCancelSimulation` now continues polling until backend reports terminal `"cancelled"` status when a running job is cancelled mid-flight, and `loadBootstrap` refreshes `caseDetail` upon backend reconnection.
