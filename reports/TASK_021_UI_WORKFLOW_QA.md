# THERMOSIM AI — TASK 021: UI & Workflow QA Report

**Browser Engine:** Playwright (`chromium` / `msedge` channel, dark theme)  
**Target URL:** `http://127.0.0.1:5173/` (Vite `6.4.6` proxying `/api` to FastAPI `127.0.0.1:8000`)  
**Evidence:** [`reports/task021_evidence/local_e2e_qa_report.json`](reports/task021_evidence/local_e2e_qa_report.json) & `reports/task021_evidence/screenshots/`

---

## 1. Viewport Coverage & Telemetry Summary

| Viewport | Overflow (`scrollWidth / innerWidth`) | Console Errors | Page Errors | Failed Network Requests (Normal Flows) | Result |
|---|---|---|---|---|---|
| Desktop `1440×900` | `1440 / 1440` (`0 px`) | `0` | `0` | `0` | **PASS** |
| Mobile `390×844` | `390 / 390` (`0 px`) | `0` | `0` | `0` | **PASS** |

---

## 2. Workflow Verification Checklist

| Workflow / State Checked | Observed Behaviour | Screenshot | Status |
|---|---|---|---|
| Overview & System Cards | `Connected active 0 / queued 0 store: ok`, `NVIDIA GeForce RTX 5070 Laptop GPU`, `PyTorch 2.14.0+cu130 · 24P / 32T`, `TF32 strictly disabled (allow_tf32=false)`, all 6 benchmark cards visible | `01_desk_overview.png` | PASS |
| Disabled Results Nav Guard | `Results & Visualisation` button disabled initially with tooltip `"Run a simulation, or open one from Session History, first"` | Checked via Playwright | PASS |
| `Case-1C` Reference-Only & Odd Grid Validation | `Canonical Pretrained PINN` option disabled on `Case-1C`; entering even `nx=40` triggers `#workspace-validation-errors` (`"nx must be an odd integer in [3, 401]."`) and disables `Run Simulation` | `03_desk_case1c_ref_only_and_validation.png` | PASS |
| 1D Execution + Results (`Case-1A`) | Completed on `cuda` (`0.269 s`); renders 8-Axis Diagnostics, frame slider, 1D Spatial Profile, and Spatiotemporal Heatmap | `04_desk_results_1d.png` | PASS |
| 1D `PINN vs Reference` Comparison | `Relative L2 = 0.4212%`, `RMSE = 0.3442 K`, `L_inf = 8.470 K`, `Primary vs Reference` & `Pointwise Absolute Error` interactive Plotly plots | `05_desk_compare_1d.png` | PASS |
| 2D Workspace & Schematic (`Case-2B`) | 2D schematic renders `Lx=0.4 × Ly=0.3 m`, Left `T = 350 K`, Top/Bottom `q'' = 0`, Right Robin `h=250, T∞=300 K` | `06_desk_workspace_2d_schematic.png` | PASS |
| 2D Heatmap & 3D Surface Toggle | Heatmap (`299.80..400.18 K`, Inferno) and 3D Plotly surface toggle cleanly without WebGL crashes | `07_desk_results_2d.png`, `08_desk_results_3d.png` | PASS |
| 2D `PINN vs Reference` Comparison | 3-panel side-by-side (`Primary`, `Reference`, `|ΔT|`), `Relative L2 = 0.3405%`, plus coarse CN discretization & `ADR-020` notices | `09_desk_compare_2d.png` | PASS |
| Metadata & Export Tab | Shows `Simulation ID`, exact `SHA-256`, `cuda / allow_tf32=false`, `Export Frame 1 CSV`, `Export Full JSON` | `10_desk_metadata.png` | PASS |
| Live Parallel Benchmarks (`Benchmarks`) | Executes `seq_cpu`, `thread_cpu`, `cuda_gpu` sequentially and displays timing bars, speedup chart, parity table, and timing log | `11_desk_benchmarks.png` | PASS |
| Mobile `390×844` Responsive Check | Overview, 2D schematic, stacked BC cards, 2x2 KPI cards, and bottom-colorbar 2D heatmap fit with `0 px` horizontal overflow | `12_m390_overview.png`, `13_m390_schematic.png`, `14_m390_heatmap.png` | PASS |
| Post-Restart History & Reopen | After backend restart, all 6 jobs reload into `Session Simulation History`; clicking `Inspect` on `46b0633aed784b82` opens exact 2D heatmap | `15_desk_session_history_after_restart.png`, `16_desk_reopened_persisted_case2b.png` | PASS |
| Error State (`Backend Offline`) | Stopping backend cleanly triggers `Backend Offline` header pill, red alert banner, `Canonical presets unavailable while backend is offline.`, and `Retry History` button | `17_desk_backend_offline_error_state.png` | PASS |

---

## 3. Minor Visual Polish Observations (Non-Blocking)
1. **Plotly modebar vs chart title (`11_desk_benchmarks.png`):** On desktop `1440×900`, Plotly's top-right toolbar icons slightly overlap the trailing `"er)"` characters of `"Measured Inference Compute Speedup (Higher = Faster)"`.
2. **Unrounded float string (`06_desk_workspace_2d_schematic.png`, `13_m390_schematic.png`):** `Baseline T_0` / schematic summary prints full IEEE float precision `300.00037266531723` instead of formatting cleanly.
3. **Validation alert placement (`03_desk_case1c_ref_only_and_validation.png`):** When entering an invalid `nx=40` in Section 1, the `#workspace-validation-errors` summary alert renders at the bottom of the form below the fold (though `Run Simulation` immediately disables).
