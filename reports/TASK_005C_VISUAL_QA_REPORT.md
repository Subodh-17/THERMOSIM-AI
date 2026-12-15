# TASK 005C — Multi-Viewport Browser Visual & Accessibility QA Report

**Date:** 2026-12-15  
**Browser Engine:** Microsoft Edge (Chromium headless via Playwright sync API)  
**Frontend Target:** Production Vite build served via `vite preview` proxied to live `uvicorn` backend (`API v0.2.0`)  
**Screenshot Directory:** `reports/qa_screenshots_task005C/` (with Task 005B artifacts preserved untouched at `reports/qa_screenshots_task005B/`)  
**Status:** PASS

---

## 1. Visual & Layout Audit Across Viewports

All 11 captured screenshots were individually inspected (`0` console errors outside simulated disconnect, `0` uncaught `pageerror` exceptions):

| Screenshot File | Viewport | Tested Flow / State | Visual & Overflow Findings |
| --- | --- | --- | --- |
| `01_overview_desktop.png` | `1440 x 900` | Portal Overview + 6 canonical case cards (`Case-0..2B`) + `API v0.2.0` / `Connected` | Clean grid alignment, zero overlapping text, clear `StepLiftedHeatPINN` (`Case-2B`), `HeatPINN` (`0/1A/1B/2A`), & `Reference Only` (`1C`) badges. |
| `02_workspace_case2b_desktop.png` | `1440 x 900` | `Case-2B` Workspace + validation rejection/restore (`nt=20` rejected -> `nt=21`) | 3-column workbench crisp; canonical lock toggle, SI units (`K`, `m`, `s`), and `step_lifted` provenance banner clearly legible. |
| `03_results_heatmap_case2b_desktop.png` | `1440 x 900` | Live CUDA `Case-2B` execution -> `2D Temperature Heatmap (t = 0.00 s)` | Gaussian hotspot (`299.80 K .. 400.18 K`), fixed global colorbar, `Canonical Validated` badge, and timeline scrubber aligned cleanly. |
| `04_scientific_charts_desktop.png` | `1440 x 900` | `Scientific Charts` (`t = 150.00 s`, post step animation) | All 4 scientific charts render cleanly: `T(t)`, interactive `x`/`y` line-cut slices, post-step `First-Law Energy Balance`, and face flux RMSE. |
| `05_pinn_vs_reference_desktop.png` | `1440 x 900` | `PINN vs Reference` (`2D Sparse Crank-Nicolson (splu)`) | Synchronized `Primary`, `Reference`, and `Absolute Error |dT| [K]` heatmaps (`Rel L2 1.3423%`, `RMSE 0.3453 K`, `eps_E 0.760% / 0.851%`, ADR-020 limitation banner). |
| `06_overview_tablet.png` | `768 x 1024` | Tablet responsive grid + Session Simulation History | **`scrollWidth - innerWidth <= 2` (`0` overflow)**; 2-column case grid + cleanly scrollable session table showing all 3 executed runs. |
| `07_custom_results_desktop.png` | `1440 x 900` | Workflow D: Custom Copper (`k=400`, Gaussian, `31x31x11`) `reference` solver | Displays `Reference Solver (2D Sparse Crank-Nicolson (splu))`, amber **`Unvalidated Custom / On-Demand`** warning, and accurate field plot. |
| `08_cancelled_job_desktop.png` | `1440 x 900` | Workflow E1: Live UI cancellation of CPU `pinn_train` | Displays amber `[data-testid="workspace-terminal-status"]` badge (`Job <id>: cancelled`) cleanly beside `Run Simulation`. |
| `09_overview_mobile.png` | `390 x 844` | Mobile responsive stacked layout | **`scrollWidth - innerWidth <= 2` (`0` overflow)**; single-column responsive stacking without clipped controls or overlapping badges. |
| `10_backend_offline_desktop.png` | `1440 x 900` | Workflow E2: Live backend kill (`be_proc.terminate()`) | Navbar status updates cleanly to **`Backend Offline`**, card displays `Unavailable`, dismissible top alert surfaces cleanly without React crash. |
| `11_backend_reconnected_desktop.png` | `1440 x 900` | Workflow E2: Backend restart + recovery click | Recovers automatically to **`API v0.2.0`** and **`Connected`** with all 6 canonical cards and history intact. |

---

## 2. Accessibility & Keyboard Checks Verified
- `Tab` keyboard navigation shifts focus cleanly into interactive header controls (`document.activeElement.tagName in ('BUTTON', 'A', 'INPUT', 'SELECT')`).
- Error alerts use semantic `role="alert"`; job terminal status uses `role="status"`; navigation uses `<nav aria-label="Main navigation">` with `aria-current="page"`.
