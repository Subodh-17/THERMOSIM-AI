# TASK 020: UI/UX Audit (before changes)

**Date:** 2026-12-16
**Baseline:** HEAD `753b4b2` plus the uncommitted TASK 017–019 work.
**Method:**
- Real browser: Playwright 1.63 driving Edge (`msedge`) against the real uvicorn backend and a fresh Vite build.
- 34 full-page screenshots: 7 viewports (1920×1080 to 360×800) × dark and light themes, plus 1440×900 flows (Workspace → Run Case-2A → Results tabs → Compare → Benchmarks).
- Each screenshot was checked for horizontal overflow and scanned with axe-core (WCAG 2.0 / 2.1 A + AA tags).
- A manual visual review.
- The fresh-context Round 1 reviewer ran its own browser pass: `TASK_020_CLAUDE_REVIEW_ROUND_1.md`, findings R1-UI-1…8.

**Raw results:** `task020_evidence/ui/before/` (screenshots, `axe.json`, `overflow.json`).

## Automated results (before)

| Check | Result |
|---|---|
| Horizontal overflow, 34 views | 0 views overflow |
| axe-core, 34 views | 0 violations in this capture. The Round 1 run found `page-has-heading-one` on the Workspace view in other states (R1-UI-7). |

An automated scan with no violations does **not** mean the app meets WCAG; see the manual findings below.

## Findings

Severity is for the user's task (reading and trusting scientific results), not for looks.

| ID | Severity | Finding | Where |
|---|---|---|---|
| UX-1 (R1-UI-1) | Medium | The Benchmark Lab default (Case-1A, 10,201 pts, one cold run) shows the GPU at 0.63× and threads at 1.10×, with no explanation. It appears to contradict the README's 84.06× (a separate offline benchmark on 1,000,000 points). | `BenchmarkLab.tsx` |
| UX-2 (R1-UI-2) | Low | Speedup is always coloured "pass" green, even below 1×. | `BenchmarkLab.tsx` |
| UX-3 (R1-UI-3) | Low | Domain-schematic labels render at about 7.5–8.7 px. The SVG is scaled down inside a 1/3-width column. | `DomainSchematic.tsx` |
| UX-4 (R1-UI-4) | Low | On phones, Plotly's always-visible touch mode bar covers the chart title. | `PlotlyChart.tsx` |
| UX-5 (R1-UI-5) | Low | With the backend offline:<br>- "Detecting… / Querying hardware" never resolves;<br>- hard-coded resource limits look like live telemetry;<br>- the banner says only "Request failed with HTTP 500". | `OverviewDashboard.tsx`, `api/client.ts` |
| UX-6 (R1-UI-6) | Low | Overview case cards show Domain ("Lx=0.2") and Duration ("1000") without units. | `OverviewDashboard.tsx` |
| UX-7 (R1-UI-7) | Low | The Workspace view has no `<h1>`. | `SimulationWorkspace.tsx` |
| UX-8 (R1-UI-8) | Low | After a benchmark or a reload, the context strip shows a completed "Active run" while the Results tab stays disabled, with no explanation. | `ContextStrip.tsx` |
| UX-9 | Medium | Workspace layout is unbalanced. Boundary conditions (schematic plus four stacked face cards, about 800 px tall) sit in one third-width column beside two mostly empty columns. | `SimulationWorkspace.tsx` |
| UX-10 | Low | At 1440 px the four result tabs wrap to two rows ("Metadata & Export" alone on row 2). | `VisualisationSuite.tsx` |
| UX-11 | Low | The eight validation-axis tiles are all fully tinted. A wall of amber and green tiles hides the one that matters. | `ValidationAssessmentPanel.tsx` |
| UX-12 | Low | The case-card footer "Modes: …" runs into the Configure button at 1440 px. | `OverviewDashboard.tsx` |
| UX-13 | Low | Plotly charts have no text alternative for assistive technology. | `PlotlyChart.tsx` |
| UX-14 | Low | The history subtitle "(zero fabricated history)" reads oddly. | `OverviewDashboard.tsx` |
| UX-15 | Info | One validation state appears under about five labels:<br>- "Validated, with limitations" (strip);<br>- "Canonical Gates Passed (With Disclosed Limitations)" (results header);<br>- "Canonical Gates Passed (Caveats)" (axis tile);<br>- "Validated (Caveats)" (history);<br>- "HeatPINN (Caveats)" (case badge). | several |
| UX-16 | Info | Symbol typography is mixed: "Prescribed T_b", "Height L_y", "T₀", "ε_E". | several |

## Decisions

These items are recorded and deliberately left unchanged:

- **UX-15 (validation labels).** The long labels are backend `overall_label` strings. They form an API contract and several Playwright E2E tests locate them by exact text. Renaming the short frontend labels would create duplicate visible strings, the same strict-mode locator collision fixed in TASK 011. The strip label is already the deliberate short form of the header label. No change.
- **UX-16 (symbols).** Changing `T_b` and `L_y` to Unicode subscripts touches labels that tests and screen readers rely on, for small gain. No change.
- **Not done: a full visual redesign or a new layout system.** The brief forbids large refactors without a concrete reason. Every change below targets a specific finding.
