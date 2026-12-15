# TASK 005B — Visual & Browser QA Report

**Tool:** Playwright Chromium (`channel="msedge"`, headless) running against live `uvicorn thermosim.backend.app:app` + built Vite production bundle (`vite preview`).

---

## 1. Visual Inspection Findings & Polish Applied

1. **Overview Dashboard ([01_overview_desktop.png](file:///f:/wce%202027%20thermosim%20AI/reports/qa_screenshots_task005B/01_overview_desktop.png)):**
   - Dark charcoal/navy layout (`#080d17` / `#0f1726`) with cyan accents (`#38bdf8`) renders with crisp hierarchy, tabular numerals, and live GPU/TF32 status.
   - All 6 canonical cases (`Case-0`, `Case-1A`, `Case-1B`, `Case-1C`, `Case-2A`, `Case-2B`) display exact material units and accurate `HeatPINN` / `StepLiftedHeatPINN` / `Reference Only` badges.
2. **Simulation Workspace ([02_workspace_case2b_desktop.png](file:///f:/wce%202027%20thermosim%20AI/reports/qa_screenshots_task005B/02_workspace_case2b_desktop.png)):**
   - Locked canonical mode prevents silent modification; computed thermal diffusivity $\alpha = 1.3847 \times 10^{-5}\,\text{m}^2/\text{s}$ and grid evaluation counter (`54,621 / 250,000 pts`) align clearly with unit labels beside every field.
3. **Temperature Heatmap & 2D Aspect Ratio ([03_results_heatmap_case2b_desktop.png](file:///f:/wce%202027%20thermosim%20AI/reports/qa_screenshots_task005B/03_results_heatmap_case2b_desktop.png)):**
   - `transpose2D` renders true $(x, y)$ orientation (`0.4 m x 0.3 m`, Gaussian hotspot centered at `(0.2, 0.15) m`, `400.18 K` peak).
   - **Polish fix applied:** Added `constrain: "domain"` and explicit `[0, Lx]`/`[0, Ly]` axis ranges on the primary 2D heatmap so Plotly does not pad blank negative coordinate space around `scaleanchor: "x"`.
4. **Scientific Charts ([04_scientific_charts_desktop.png](file:///f:/wce%202027%20thermosim%20AI/reports/qa_screenshots_task005B/04_scientific_charts_desktop.png)):**
   - Verified 4-panel grid: `Temperature Evolution T(t)` with dashed timeline cursor, `2D Line-Cut Profiles` (`x` and `y` interactive slice sliders), `First-Law Energy Balance` ($\Delta U$ vs $Q_{\text{bdry}}$ over post-step window), and `Boundary Flux Residual RMSE by Face`.
5. **PINN vs Reference Comparison ([05_pinn_vs_reference_desktop.png](file:///f:/wce%202027%20thermosim%20AI/reports/qa_screenshots_task005B/05_pinn_vs_reference_desktop.png)):**
   - Verified 6 metric cards (`1.3423%` Rel $L_2$, `0.3453 K` RMSE, `0.1483 K` MAE, `3.722 K` $L_\infty$, `0.760% / 0.851%` Energy Imbalance, `0.214%` Final $\Delta U$ Diff on `51x51x21`), ADR-020 disclosure bullet, and synchronized Primary / Reference / $|\Delta T|$ heatmaps.
6. **Responsive Tablet Viewport `768x1024` ([06_overview_tablet.png](file:///f:/wce%202027%20thermosim%20AI/reports/qa_screenshots_task005B/06_overview_tablet.png)) & Zero Console Errors:**
   - Page horizontal overflow `<= 2 px` on `768x1024`; added `whitespace-nowrap` on history status pill and added `frontend/public/favicon.svg` to eliminate the initial `/favicon.ico` 404 console warning.
