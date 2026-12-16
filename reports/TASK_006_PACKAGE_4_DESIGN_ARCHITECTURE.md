# TASK 006 — Package 4: Design System & Frontend Architecture Specification

**Date:** 2026-12-16  
**Baseline Commit:** `83331e26663882a623eb292201c674762bcf3af5` (`83331e2`, Package 3 + 3R complete)  
**Scope:** Scientific workbench frontend transformation covering [WCE_Hackathon_2027_PS3.pdf](file:///F:/wce%202027%20thermosim%20AI/WCE_Hackathon_2027_PS3.pdf) MUST-HAVE & GOOD-TO-HAVE workflows while closing gaps `G-04`, `G-12` (UI/test portion), `G-13`, `G-14`, `G-15`, `G-16`, `G-27`, `G-31`, `L-2`, and `L-3`.

---

## 1. Visual Audit Findings ("Before" State)

1. **Inconsistent Numbering & ASCII Units (`G-27`):** `OverviewDashboard` and `SimulationWorkspace` displayed mixed locales (`"2,50,000 pts max"`, `"54,621 / 10,30,301 pts"`) and raw ASCII units (`W/(m*K)`, `m^2/s`, `t^{-1/2}`).
2. **Dark-Only Hardcoded Styling & WCAG Contrast Gaps (`G-14`):** `#080d17`, `#0f1726`, and `#0b1220` were hardcoded across 5 components; muted labels (`text-slate-500`) fell below `4.5:1` contrast; no Light/Dark theme support existed.
3. **Broken Plotly `"Inferno"` String & Comparison Range Clipping (`G-31`):** `plotly.js-dist-min` v3 fell back to beige-red defaults instead of perceptually uniform Inferno; 2D comparison clipped Reference heatmaps to Primary min/max; small margins clipped `x`/`y` axis labels on side-by-side heatmaps.
4. **Monolithic Components & 5.2 MB Entry Chunk (`G-15`, `G-16`):** `SimulationWorkspace.tsx` (1,113 lines) and `VisualisationSuite.tsx` (1,300 lines) mixed state, physics validation, CSV export, and Plotly rendering, bundling `plotly.js-dist-min` upfront (`5,195.80 kB`).
5. **Missing Structural Safeguards & Test Layer (`G-04`, `G-13`):** No React Error Boundaries; no Vitest/RTL component unit tests; no automated `axe-core` WCAG sweep; duplicate `"Configure"` button names without case disambiguation; mouse-only tooltip spans.
6. **Missing Live Parallel Benchmark Workflow (`PS3 §3.3 / §3.4`):** Backend supported `seq_cpu`, `thread_cpu`, and `cuda_gpu`, but frontend lacked a live Sequential vs Parallel Benchmark & Parity comparison workflow.

---

## 2. Design System ("Precision Thermal Metrology Lab")

- **Themes (`src/styles/tokens.css`, `src/utils/theme.ts`):** Dual semantic CSS-variable token themes (`dark` high-contrast slate-indigo `#080d16`/`#0f1623` and `light` clean laboratory paper `#f4f6fa`/`#ffffff`), initialized from `localStorage("thermosim-theme")` or `prefers-color-scheme`, toggleable live from `Navbar`, synced to `[data-theme]` + Plotly chart layouts. All text tokens maintain `>= 4.5:1` contrast on their surface tokens.
- **Typography & Units (`src/utils/formatting.ts`):** Crisp UI sans-serif paired with `tabular-nums` monospace (`mono-num`) for all physical parameters, timestamps, hashes, and error norms; strict `en-US` grouping; typographic SI symbols (`W/(m·K)`, `kg/m³`, `J/(kg·K)`, `m²/s`, `W/m²`, `ΔT`, `ε_E`, `L₂`, `L∞`).
- **Colorscales (`src/utils/fieldAnalytics.ts`):** Explicit 11-stop LUTs for **Inferno** (perceptually uniform thermal), **Cividis** (color-vision-deficiency safe), and **Viridis** (error fields), selectable in Results & Comparison views, with union `[min, max]` range on Primary/Reference heatmaps (`G-31`).
- **Honest Scientific Restraint:** No decorative gradients, neon glow, glassmorphism, emoji, or fabricated data; validation badges and caveats remain prominently surfaceable and never softened.

---

## 3. Target Modular Architecture

```text
frontend/src/
├── styles/tokens.css                  # Light + dark CSS custom properties & base focus/scrollbar rules
├── types/api.ts                       # Backend API contracts + PollingStatusState + ThemeMode
├── api/client.ts                      # Typed fetch client preserving exact backend endpoints
├── utils/
│   ├── theme.ts                       # System/stored theme initialization & Plotly theme helper
│   ├── formatting.ts                  # en-US formatting, SI units, diffusivity math
│   ├── validationStyles.ts            # Central fail-closed badge & axis status helpers
│   ├── simulationRequest.ts           # Pure request builder & odd-grid / budget validation
│   ├── fieldAnalytics.ts              # 2D transpose, frame stats, union range (G-31), parity L2/L_inf, LUTs
│   └── csvExport.ts                   # Provenance-rich CSV & JSON bundle builders
├── components/
│   ├── PanelErrorBoundary.tsx         # Panel-level React ErrorBoundary with retry recovery (G-13)
│   ├── Navbar.tsx                     # App header, 4 tabs, hardware pill, theme switch, API health pill
│   ├── OverviewDashboard.tsx          # Workbench overview, hardware telemetry, PS3 case grid, session history
│   ├── DomainSchematic.tsx            # Live interactive 1D/2D SVG schematic of material, IC & BCs
│   ├── SimulationWorkspace.tsx        # Guided case/custom physics setup, parallel backend & run status
│   ├── PlotlyChart.tsx                # Lazy-compatible theme-aware Plotly wrapper
│   ├── ValidationAssessmentPanel.tsx  # Full 8-axis diagnostic breakdown & disclosed limitations
│   ├── SimulationTimelineBar.tsx      # Play/pause/step/speed/colormap/3D timeline bar
│   ├── ComparisonPanel.tsx            # Analytical/CN comparison, coarse/baseline disclosures & error maps
│   ├── ProvenancePanel.tsx            # Physical/compute metadata, §3.5 fields, CSV/JSON export
│   ├── VisualisationSuite.tsx         # Lazy-loaded results workbench orchestrating sub-tabs
│   └── BenchmarkLab.tsx               # Lazy-loaded live Sequential vs Parallel (seq_cpu/thread_cpu/cuda_gpu) lab
└── __tests__/                         # Vitest + Testing Library unit & component test suite
```

---

## 4. Compatibility, Bundle & Verification Plan

- **Preserved API & Test Compatibility:** Zero changes to backend endpoints or validated calculation semantics; all existing Playwright `data-testid` attributes, input `#id`s, button/tab labels, badge titles, and CSV comment headers preserved so existing E2E suites (`test_frontend_e2e.py`, `test_package2r_frontend.py`, `test_package2s_frontend.py`, `test_package3_frontend_polling.py`) pass unmodified.
- **Code Splitting (`G-16`):** `VisualisationSuite`, `BenchmarkLab`, and `PlotlyChart` loaded dynamically via `React.lazy` + `Suspense` wrapped inside `PanelErrorBoundary`, keeping initial entry JS chunk well below `500 kB` gzip.
- **Quality Gates:** `npm --prefix frontend run typecheck`, `npm --prefix frontend test` (Vitest + RTL), `npm --prefix frontend run build`, Playwright `axe-core` audit (`0` critical/serious across Dark & Light views), responsive layout checks (`1440×900`, `768×1024`, `390×844`), before/after visual QA screenshots, full `pytest` regression suite, fresh-context independent review, and Claude Code review.

---

## 5. Protected Contracts & Architecture Critique Resolutions (`egm-design`)

1. **Sequential `BenchmarkLab` Isolation & Scientific Honesty (`Blocker 1`):** Because `BackendRuntime` executes in-process with global `torch.set_num_threads` and CPU affinity inside parallel prediction, `BenchmarkLab` executes `seq_cpu -> thread_cpu -> cuda_gpu` **strictly one job at a time**, isolates its own queue/polling state from `SimulationWorkspace`, cancels in-flight runs on unmount/abort, discloses cold vs warm cache effects + `inference_compute_s = max(0, inference_or_solve_elapsed_s - model_load_elapsed_s)`, verifies parity (`Rel L2`, `L∞`) strictly at un-downsampled resolution (`<= max_response_points`), and explicitly attributes DDP training & CPU%/GPU% utilization telemetry to `thermosim.parallel` CLI (no fabricated metrics).
2. **Protected E2E Selector & Format Contract (`Blocker 2`):** Preserves `<button>` role & exact labels in `Navbar` (`"Overview"`, `"Simulation Workspace"`, `"Results & Visualisation"`, `"API v0.2.0"`, `"Backend Offline"`), `"Configure"` substring inside `<article>` (`aria-label="Configure Case-2B"`), `<p>` containing `Sim ID:` and ASCII `nx x nt`, ungrouped `/ {t_max} {timeU}` (`1000 s`), `"Relative L2 (Delta T)"`, ASCII `csvExport.ts` headers, and zero `"emerald"` class on non-pass badges.
3. **Theme Contrast, Deep-Merged Plotly & `uirevision` (`Major 3`, `Major 5`):** Pre-paint theme script in `index.html`; verified `>= 4.5:1` Light & Dark semantic token pairs in `src/styles/tokens.css`; explicit 11-stop normalized `[0..1]` LUTs for Inferno / Cividis / Viridis; deep-merged theme styles + `uirevision` camera lock in `PlotlyChart.tsx`; iterative all-frame union `[min, max]` in `fieldAnalytics.ts`.
4. **Scientific Truthfulness & Schema Parity (`Major 4`, `Major 7`, `Nit 8`, `Nit 9`):** `DomainSchematic.tsx` reads `caseDetail.manifest.initial_temperature` when `!customMode` so `Case-1B` displays its true `[300, 400] K` cosine profile; `simulationRequest.ts` enforces all backend schema constraints (`cuda + seq_cpu/thread_cpu`, SI `T <= 0`, `sigma_m <= 0`, `n_interior`, `seed`); `ProvenancePanel.tsx` displays α, `boundary_conditions`, and `source_label` (`§3.5`); tooltip `<button>` triggers sit outside `<label>`; `formatting.ts` guards `isDimensionless` (`Case-0`).
