# TASK 005B — Backend Integration Report

**Date:** 2026-12-15  
**Contract Source:** [`TASK_005A_API_CONTRACT.md`](file:///f:/wce%202027%20thermosim%20AI/reports/TASK_005A_API_CONTRACT.md)

---

## 1. Endpoint Integration Verification

Every required endpoint from `TASK 005A` is consumed strictly through [`frontend/src/api/client.ts`](file:///f:/wce%202027%20thermosim%20AI/frontend/src/api/client.ts) and tested end-to-end against live `uvicorn thermosim.backend.app:app`:

| Endpoint | Frontend Caller | Verified Behavior |
|---|---|---|
| `GET /api/health` | `apiClient.getHealth()` | Drives Navbar connectivity pill (`API v0.2.0` / `Backend Offline`) and active/queued counts cleanly. |
| `GET /api/system/info` | `apiClient.getSystemInfo()` | Displays host GPU (`NVIDIA GeForce RTX 5070 Laptop GPU`), PyTorch `2.14.0+cu130`, P/E core counts, `allow_tf32=false`, and dynamic resource limits (`max_total_grid_points`, `max_train_adam_steps`). |
| `GET /api/simulations/cases` | `apiClient.listCases()` | Renders all 6 canonical case cards cleanly with model type (`HeatPINN` / `StepLiftedHeatPINN` / `Reference Only`) & supported modes. |
| `GET /api/simulations/cases/{case_id}` | `apiClient.getCaseDetail(caseId)` | Populates material, geometry, duration, IC, and boundary condition defaults dynamically without hardcoding numbers in UI state. |
| `POST /api/simulations/run` | `apiClient.runSimulation(payload)` | Submits async (`wait_for_completion: false`) PINN or Reference runs; blocks invalid combinations client-side (`customMode` + `pinn_pretrained`) AND surfaces server `ErrorResponse` envelopes cleanly. |
| `GET /api/simulations/{id}/status` | `apiClient.getSimulationStatus(id)` | Polls responsibly at `180 ms` intervals while `queued`/`running` and stops immediately upon terminal state (`completed` / `failed` / `cancelled`) or unmount. |
| `POST /api/simulations/{id}/cancel` | `apiClient.cancelSimulation(id)` | Aborts pending simulation and stops client poll timer immediately. |
| `GET /api/simulations/{id}/results` | `apiClient.getSimulationResults(id)` | Hydrates coordinates, temperature matrix, energy balance series, provenance, and timing metrics directly into Plotly visualisations and JSON/CSV export. |
| `GET /api/simulations/{id}/metadata` | Embedded in `/results` & supported via `apiClient.getSimulationMetadata(id)` | Preserves full provenance (`checkpoint_sha256`, `model_type`, `scientifically_validated`, units). |
| `POST /api/simulations/{id}/compare` | `apiClient.compareWithReference(id, { reference_solver, include_fields: true })` | Computes exact analytical or Crank-Nicolson comparison on demand, showing `Relative L2`, `RMSE`, `MAE`, `L_inf`, synchronized comparison heatmaps, and `limitations`. |
