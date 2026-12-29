# TASK 022 — Product & UX Audit Report

## 1. Executive Summary

This audit evaluates the THERMOSIM AI web application as an engineering simulation product across branding, visual hierarchy, scientific communication, interaction feedback, and cross-viewport responsiveness. Several presentation and clarity issues carried over from project scaffolding were identified and resolved in TASK 022:

- Persistent project branding (`project specification`) and section-number jargon (`§3.5`) were removed from customer-facing headers, metadata headings, and export banners.
- Hardware telemetry (`NVIDIA GeForce RTX 5070 Laptop GPU · TF32: OFF`) was removed from the persistent top navigation bar and consolidated into an Overview `System & Compute Details` side panel.
- Scientific labels in comparative plots and provenance views were tightened so `PINN Prediction`, `Primary Solver`, and `Reference Solution` are explicitly distinguished, while `Case-1C` stays `Reference Only` and `Case-1A`/`Case-2B` numerical caveats remain prominent.
- Immediate UX defects—unrounded raw floats in 2D initial-condition schematics, overlapping Plotly titles and modebars on the Benchmarks speedup chart, confusing enabled device selectors under Reference mode, and delayed odd-grid validation—were resolved.

---

## 2. Audit Findings Matrix

| Area | Before TASK 022 (Audited State) | Defect / Friction | TASK 022 Resolution | Status |
| :--- | :--- | :--- | :--- | :--- |
| Top Navigation Bar (`Navbar.tsx`) | Displayed `project specification` badge and `NVIDIA GeForce RTX 5070 Laptop GPU · TF32: OFF` chip persistently across all tabs | Internal project/GPU clutter in global chrome; consumes horizontal bar space | Removed `project specification`, removed GPU/TF32 chip from top bar, simplified subtitle to `Physics-Informed Heat Transfer Simulation` | Fixed |
| Overview Hero & System Panel (`OverviewDashboard.tsx`) | `THERMOSIM AI Scientific Simulation Portal` hero mixed with project copy and split system metrics | Needed concise product identity, clear CTAs, and grouped diagnostics | Updated hero to `THERMOSIM AI` + `Physics-informed temperature prediction and heat-transfer simulation.`; primary `New Simulation`, secondary `Performance Benchmarks`; added `System & Compute Details` aside | Fixed |
| Metadata & Provenance Jargon (`ProvenancePanel.tsx`, `App.tsx`) | Referenced `project specification §3.5` in export prompts and headings | Specification section numbers feel like internal audit scaffolding in a user product | Renamed heading to `Physical Configuration & Dataset Metadata` and cleaned export/prompt copy | Fixed |
| Typography (`frontend/index.html`, `frontend/src/index.css`) | Generic system fallback stack without explicit `Inter` first preference or tuned heading rhythm | Inconsistent body/heading rhythm across platforms | Added `"Inter"` first in local `--font-sans` fallback stack (zero external network font requests, CSP-clean) and refined line-height (`1.55`) & heading scale | Fixed |
| 2D Domain Schematic (`DomainSchematic.tsx`) | Initial-condition max displayed raw unrounded float (`300.00037266531723`) | Unformatted floating-point noise undermines perceived numerical polish | Added `fmtBound()` formatting bounds cleanly in SI/dimensionless units | Fixed |
| Benchmarks Speedup Chart (`BenchmarkLab.tsx`) | Center-aligned chart title collided with Plotly floating modebar on narrower panels | Visual overlap between title text and modebar icons | Left-aligned title (`Measured Inference Speedup (Higher = Faster)`) and set explicit `margin: { t: 48, r: 20, b: 56, l: 56 }` | Fixed |
| Reference Mode Device Selector (`SimulationWorkspace.tsx`) | Compute Device dropdown remained interactive even though reference solvers execute on CPU | Misled users into thinking reference FDM/analytical runs execute on CUDA GPU | Disabled `#compute-device` when `executionMode === "reference"` showing `CPU (Reference Solvers)` (backed by backend `422` enforcement) | Fixed |
| Odd-Grid Validation Feedback (`SimulationWorkspace.tsx`) | Invalid `nx` / `ny` / `nt` errors only became clear near submission or budget summary | Delayed corrective feedback on even/out-of-range grid inputs | Added immediate inline validation hints below `#grid-nx`, `#grid-ny`, `#grid-nt` (`Enter an odd integer in [3, ...]`) | Fixed |
| Model vs Reference Provenance (`ComparisonPanel.tsx`) | Traces used generic `Primary` / `Reference` phrasing | Obscured whether the active curve came from a PINN surrogate or numerical reference run | Rendered `PINN Prediction` when `prediction_provenance.is_prediction` is true, else `Primary Solver`, contrasted against `Reference Solution` | Fixed |

---

## 3. Accessibility & Viewport Verification

- **Desktop (`1440×900`, Dark & Light):** Verified via Playwright production build preview; `scrollWidth == clientWidth` (`1440 / 1440`), `axe-core` WCAG 2/2.1 AA reported **0 violations** (`overview_dark`: 23 passes, `overview_light`: 23 passes, `workspace_1c`: 25 passes, `results_2d`: 26 passes).
- **Tablet (`1024×768`):** Overview and Workspace verified at `1024 / 1024` horizontal width with clean card reflow and readable system diagnostics.
- **Mobile (`390×844`):** Overview and 2D Results verified at `390 / 390` horizontal width with single-column card stacking, accessible tab scrolling, and non-clipped 2D heatmaps/KPI tiles.
- **Runtime Hygiene:** `console_errors: []`, `page_errors: []`, `failed_requests: []` across all inspected production views.
