# TASK 013 — Package A: Fix `F-UI-01` (Empty Scientific Energy Chart)

**Finding Addressed:** `F-UI-01` (Medium, from `reports/CLAUDE_TASK_012_INDEPENDENT_REVIEW.md`)  
**Scope:** `frontend/src/utils/fieldAnalytics.ts`, `frontend/src/components/VisualisationSuite.tsx`, `frontend/src/__tests__/fieldAnalytics.test.ts`, `frontend/src/__tests__/visualisationCharts.test.tsx`  
**Baseline:** `master` @ `f57faf2`

---

## Root Cause Analysis

`compute_boundary_flux_mismatch` (`src/thermosim/physics/conservation.py:196`) skips Dirichlet boundaries (`if bc.kind == "dirichlet": continue`) and returns `{}` (an empty dict) when all domain faces use Dirichlet BCs (`Case-0`, `Case-2A`, or custom all-Dirichlet PINN runs).

Previously, `VisualisationSuite.tsx:632` branched on `{energy_metrics.boundary_flux_mismatch ? (...) : (...)}`. Because `Boolean({}) === true` in JavaScript, the UI entered the bar-chart branch with `x: []`, `y: []`, rendering a blank Plotly frame (`x: -1..6`, `y: -1..4`) titled `"Boundary Flux Residual RMSE by Face"` instead of falling back to the `ε_E(t)` energy-imbalance curve.

---

## Semantic Solution

Added `classifyBoundaryFluxMismatch(raw)` in `frontend/src/utils/fieldAnalytics.ts` returning a discriminated state:

- **`"available"`**: plain non-null object with `>= 1` face entries whose values are all finite numbers `>= 0` (including genuine `0` measurements, flagged via `hasZeroOnly`). Renders `boundary-flux-chart` with `rangemode: "nonnegative"` (and `range: [0, 1]` when `hasZeroOnly === true` so zero bars sit cleanly along the baseline without negative auto-ranges).
- **`"empty"`**: `null`, `undefined`, or `{}` (zero non-Dirichlet faces). Falls back cleanly to `energy-imbalance-chart` (`Imbalance Ratio ε_E(t) [%]`) with an accurate provenance-aware title:
  - `"Energy Imbalance ε_E(t) [%] (No Neumann/Robin Flux Faces)"` when `prediction_provenance.is_prediction === true` (e.g., `Case-0`, `Case-2A`)
  - `"Energy Imbalance ε_E(t) [%] (Autograd Flux N/A for Reference)"` when `prediction_provenance.is_prediction === false`
- **`"invalid"`**: non-object/array payloads, or any entry that is non-finite (`NaN`, `Infinity`) or negative. Falls back safely to `energy-imbalance-chart` titled `"Energy Imbalance ε_E(t) [%] (Boundary Flux Residual Non-Finite/Invalid)"` so invalid numbers never render partial/broken plots.

No case-ID hardcoding was introduced; behavior derives solely from data availability and prediction provenance.

---

## Verification & Real Browser Evidence

1. **Unit & Component Tests:**
   - `frontend/src/__tests__/fieldAnalytics.test.ts`: Added `classifyBoundaryFluxMismatch` assertions covering `null`, `undefined`, `{}`, `{ left: 0.42, right: 1.85 }`, genuine zero `{ left: 0, right: 0 }`, `NaN`, `Infinity`, negative values, and array inputs.
   - `frontend/src/__tests__/visualisationCharts.test.tsx` (6 tests): Covers `Case-0`, `Case-2A`, missing/null reference solver (`Case-1C`), valid non-empty (`Case-1B`), genuine zero-valued (`{ left: 0, right: 0 }`), and invalid `NaN` payloads.
   - Executed `cd frontend && npx tsc --noEmit && npx vitest run`: **10 files, 60 tests passed**, `0` TypeScript errors.
2. **Real Browser Capture & Visual Inspection** (`reports/task013_evidence/pkg_a_charts/`):
   - Real Uvicorn backend + isolated Vite production preview + headless Microsoft Edge (`1440×900`):
     - `case2a_charts_dark.png`: `has_boundary_flux_chart=false`, `has_energy_imbalance_chart=true`, title `"Energy Imbalance ε_E(t) [%] (No Neumann/Robin Flux Faces)"`, `0` axe-core violations.
     - `case2a_charts_light.png`: `has_boundary_flux_chart=false`, `has_energy_imbalance_chart=true`, `0` axe-core violations.
     - `case0_charts_dark.png`: `has_boundary_flux_chart=false`, `has_energy_imbalance_chart=true`, `0` axe-core violations.
     - `case1a_charts_dark.png`: `has_boundary_flux_chart=true`, `has_energy_imbalance_chart=false`, preserves `"Boundary Flux Residual RMSE by Face"` bar chart (`left`, `right`, `Flux RMSE [W/m²]`), `0` axe-core violations.
