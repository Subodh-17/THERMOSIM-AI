# TASK 011 — Accessibility and Responsive QA

**Date:** 2026-12-16 · Fresh runs on the TASK 011 working tree.

## 1. Method

- **Automated:** axe-core (the repo's `frontend/node_modules/axe-core/axe.min.js`), injected into every captured view, `runOnly` tags `wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa`.
- **Views (× 2 themes):** overview 1440; workspace; workspace with Case-2A; running; results heatmap; scientific charts; PINN vs reference (after a live compare); metadata and export; benchmarks; overview at 1920×1080, 1440×900, 1024×768, 768×1024 and 390×844; workspace at 390×844. That is 15 views per theme, 30 in total.
- **Environment:** Microsoft Edge (Playwright, headless), real uvicorn backend, Vite production preview, RTX 5070 GPU.
- **Harness:** `reports/task011_evidence/capture_ui.py <out_dir>`.
- **Token contrast:** `reports/task011_evidence/contrast_check.py frontend/src/styles/tokens.css`, a WCAG relative-luminance script over every text/surface and status fg/bg pair in `tokens.css`, compositing alpha backgrounds over the surface.
- **Keyboard:** a dedicated TASK 011 keyboard probe, Tab / Shift+Tab / Enter only (§2b). The existing `tests/test_package4_frontend_qa.py` covers axe (critical/serious) and responsive layout, but no keyboard behaviour.

## 2. Results

| Check | Before (b069457) | After (TASK 011) |
|---|---|---|
| axe-core violations (30 views) | not captured in the before run; Package 4 recorded 0 on 10 views | **0 on 30 views** |
| Token contrast pairs ≥ 4.5:1 (text) / ≥ 3:1 (chart lines) | not audited | **94 / 94 pass** (lowest text 5.62:1, lowest line 4.82:1) |
| Primary button text contrast | accent outline on tinted bg | white on accent: 4.84:1 (dark), 6.59:1 (light) |
| Horizontal overflow, 5 viewports × 2 themes | 0 | **0** |
| Header rows at 390 px | 3 (brand, status, wrapped nav) | 2 (brand + status, scrollable tab strip) |
| History table on mobile | columns squeezed | horizontal scroll region, `tabIndex=0`, `role=region`, `aria-label` |
| Locked inputs distinguishable | no | dashed border + muted surface + `not-allowed` cursor (still `disabled`, so announced as unavailable) |
| Reduced motion | not handled | `prefers-reduced-motion` honoured |
| Session state announced | in-panel only | context strip as `section aria-label="Current session"` |

## 2b. Keyboard-only probe (fresh)

Script `reports/task011_evidence/keyboard_probe.py`; output `reports/task011_evidence/ui_screenshots/20261216_after_final/keyboard_probe.json`. Edge at 1440×900, both themes, real backend. Run on the build captured as `20261216_after_final` (after the E2E fix). The two later text changes (context-strip "status unavailable" wording, TF32 tooltip) add no focusable element and do not change the tab order.

| Check | Dark | Light |
|---|---|---|
| Every focused element in the first 40 Tab stops shows a visible outline (≥ 1 px) | pass | pass |
| No focus on zero-size or hidden elements | pass | pass |
| Main navigation reachable (Overview, Simulation Workspace, Benchmarks; Results is correctly disabled until a run exists) | pass | pass |
| Shift+Tab then Tab returns to the same element | pass | pass |
| Enter on "Simulation Workspace" opens the workspace | pass | — |
| "Run Simulation" reachable by Tab; Enter starts a run, and the context strip shows the active run | pass | — |

Tab order (dark, first stops): Overview → Simulation Workspace → Benchmarks → theme toggle → API status → Open Simulation Workspace → Parallel Benchmark Lab → Configure Case-0 … Case-2B → history.

## 3. Limits of this QA

- axe-core finds about a third to a half of WCAG issues. Screen-reader behaviour (NVDA, Narrator) was **not** tested manually.
- Plotly canvas/SVG charts are not fully screen-reader accessible. Hover values and the CSV/JSON export are the accessible alternatives.
- Touch-target sizes were not measured; mobile is a supported view, not the primary target.
- Tested in Edge (Chromium) only.
