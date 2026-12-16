# TASK 011 — UI/UX Design Audit and Design System v2

**Date:** 2026-12-16 · **Baseline:** `b069457` · **Evidence:** `reports/task011_evidence/ui_screenshots/` (curated). The full 30 + 30 sets are in the PPT kit under `G_screenshots/`. Capture harness: `reports/task011_evidence/capture_ui.py` (real uvicorn + isolated Vite production build + Microsoft Edge via Playwright; one canonical Case-2A run and one reference comparison per theme).

## 1. Before: what the real screenshots showed (baseline `b069457`)

| ID | Observation | Evidence (before) | Severity |
|---|---|---|---|
| A-M-1 | **No axis titles or colorbar units on any Plotly chart.** Plotly.js 3.7 ignores string-form `title`; only chart titles in object form rendered | `dark_results_1440.png`, `light_results_compare_1440.png` | Medium (scientific readability) |
| A-L-1 | Raw backend enums shown to users: `HISTORICAL_CANONICAL`, `CURRENT_RUN`, `HYBRID`, `pinn_pretrained, pinn_train, reference` | results and overview shots | Low |
| A-L-2 | Locked canonical inputs looked identical to editable ones | `light_workspace_case2a_1440.png` | Low |
| A-L-3 | Two-row header (~150 px) at 1440; three-row wrapped nav at 390 px | `dark_overview_390x844.png` | Low |
| A-L-4 | No persistent indicator of active case, run state or validation outside Workspace/Results | all | Low |
| A-L-5 | Stock Tailwind slate/sky palette; monospace for prose (materials, labels); four equal-weight accent outline buttons; unloaded "Inter" font fallback | all | Low (identity) |
| — | Mobile history table squeezed columns ("ARCHI…") | `dark_overview_390x844.png` | Low |

Positive findings kept: zero horizontal overflow at all 5 viewports; honest empty states (no fake data in Benchmarks); validation badges were already semantically coloured.

## 2. Design system v2 (implemented)

| Element | Rule | Where |
|---|---|---|
| Colour | Graphite surfaces (dark `#0d0f12` → `#1a1f26`; light `#f3f4f6` / `#ffffff`), one steel-blue accent (`#7aaae0` dark / `#1f5f9e` light), semantic pass/warn/fail/info only for status. Thermal colour (Inferno) is reserved for data, plus one 2 px "thermal rule" under the header as the product signature | `frontend/src/styles/tokens.css` |
| Contrast | All 94 text and status token pairs ≥ 4.5:1 (lowest text pair 5.62:1); chart lines ≥ 3:1 (lowest 4.82:1); primary button white on accent 4.84:1 dark, 6.59:1 light | script in §4 |
| Typography | Single family, Segoe UI Variable → system UI (no web-font download). Numbers use tabular figures (`.mono-num`). Monospace (`.mono-id`) only for identifiers such as simulation IDs and SHA-256 | `index.css` |
| Geometry | Radii reduced to 4–5 px (`--radius-md`, `--radius-lg`); borders, not shadows; no gradients, glow or glassmorphism (`backdrop-blur` removed from the header) | `index.css`, `Navbar.tsx` |
| Buttons | One solid primary action per view (`.btn-primary`: Run Simulation, Run Reference Comparison, Run Live Benchmark, Open Workspace); everything else is outline or text | `index.css` + 4 components |
| Inputs | Disabled (locked) fields get a subtle surface, a **dashed border** and a `not-allowed` cursor | `index.css` |
| Focus | 2 px accent outline with 2 px offset on all interactive elements | `index.css` |
| Motion | `prefers-reduced-motion` disables transitions and animations | `index.css` |
| Charts | Plotly palette synchronised with tokens; hover labels in the UI face; every axis and colorbar titled with units; equal-aspect 2D maps capped at 780 px so the colorbar sits beside the field | `theme.ts`, `VisualisationSuite.tsx`, `ComparisonPanel.tsx`, `BenchmarkLab.tsx` |
| Navigation | Single 56 px header row at ≥ 1024 px, underline tabs; below 1024 px a second row with a horizontally scrollable tab strip (header 103 px) | `Navbar.tsx` |
| Information architecture | New **context strip**: selected case · short run id (full id in tooltip) · case · readable mode · status/stage (flags "last confirmed, reconnecting") · compact validation badge (full label in tooltip) | `ContextStrip.tsx`, `App.tsx` |
| Labels | Readable labels for execution modes and evidence scope; raw value kept in `title` tooltips and in exports | `utils/formatting.ts` |
| Tables | History table scrolls horizontally inside a focusable, labelled region (`min-width` 860 px) instead of squeezing columns | `OverviewDashboard.tsx` |

Anti-slop check: no hero gradients, blobs, emoji, neon or glow. Cards remain where they group real data (KPI readouts, case catalogue), and the page-level hierarchy is flatter. One deliberate signature (the thermal rule) instead of decoration.

## 3. After: verification

| Check | Result | Evidence |
|---|---|---|
| Axis and colorbar titles render | `x [m]`, `y [m]`, `T [K]`, `t [s]`, `Temperature [K]`, `Energy [J]`, `Flux RMSE [W/m²]`, `\|ΔT\| [K]` present in the rendered DOM (`.g-xtitle`, `.g-ytitle`, `.cbtitle`) | `ui_screenshots/20261216_after_final/layout_probe.json` (`plot_titles`) |
| Horizontal overflow at 1920/1440/1024/768/390 | 0 in both themes | `layout_probe.json` |
| Header height | 59 px (≥ 1024), 103 px (768, 390); was ~150 px / 3 rows | `layout_probe.json` (`header_h`) |
| axe-core 4.x, tags wcag2a/aa + wcag21a/aa | **0 violations on all 30 views** (after) | `axe_wcag21aa.json` |
| Existing browser E2E suites (selectors and text contracts) | Unchanged contracts; full suite in `TASK_011_FINAL_ACCEPTANCE_REPORT.md` | — |

## 4. Not done (scope or evidence reasons)

- No web font was added: it would need a network or package dependency for marginal gain, so the system UI face is used.
- Benchmark Lab empty state left as is: it is honest, and filling it with historical numbers in the live UI would blur fresh and historical data.
- No change to the 8-axis validation semantics or any label that encodes a scientific status.
- `DomainSchematic` initial-condition gradient kept: it encodes the IC shape, it is not decoration. Its hard-coded amber stroke now uses the reference-line token.

Self-assessment: a clear improvement in readability, hierarchy and identity, with no measured accessibility regressions. It is not a full visual re-layout of every panel. Score 8/10 (see the final acceptance report).
