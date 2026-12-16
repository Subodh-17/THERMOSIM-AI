# TASK 020: Visual QA (after changes)

**Date:** 2026-12-16
**Tooling:**
- Playwright 1.63.0 driving Edge (`msedge` channel), headless;
- real uvicorn backend (local mode, RTX 5070 / CUDA);
- isolated production Vite build;
- axe-core from `frontend/node_modules`.

**Scripts:** `task020_evidence/ui/capture_ui.py`, `csp_probe.py`, `mobile_probe.py`, `r2_mobile_probe.py`.
**Evidence:** `task020_evidence/ui/{before,after}/` plus Round-2 follow-up captures in `task020_evidence/ui/r2_after/` (`m390_*`, `desk_*`, `r2_mobile_probe.json`).

## Automated, identical capture before and after

| Check | Before | After |
|---|---|---|
| Views captured: 7 viewports (1920×1080, 1440×900, 1366×768, 1024×768, 768×1024, 390×844, 360×800) × 2 themes, plus 1440 flows | 34 | 34 |
| Views with horizontal overflow | 0 | 0 |
| axe-core violations (WCAG 2.0 / 2.1 A + AA tags) | 0 | 0 |
| Flow reached Results, Charts, Compare and Metadata for a real Case-2A run | yes | yes |

## Targeted browser checks (after)

| Check | Result |
|---|---|
| Phone 390×844, touch, Case-2B heatmap: mode bar vs title | bar y 348.7–372.7, title y 381.8–398.8: **no overlap** |
| Chart text alternative | `aria-label="Chart: 2D Temperature Heatmap (t = 0.00 s)"` on `role="figure"` |
| Strict CSP, 9-step flow including 3D surface | 0 CSP violations, 0 console errors, 3D surface rendered |
| CSP negative control (hash removed) | 1 violation (`script-src-elem`, inline): proves the probe detects violations |
| Workspace 1440, Case-2A | 3 panels balanced. Schematic labels readable. All inputs present: solver, device, backend, nx/ny/nt, duration, material k/ρ/cₚ/α, Lx/Ly, IC mode/T₀/ΔT, 4 faces |
| Results 1440 (light) | Tabs on one row. Axis tiles neutral with status edges. All 8 axes, scope labels and verdicts present |
| Phone 390×844 Round-2 (`r2_mobile_probe.py`) | Main heatmap plot area expanded to **254 × 191 px** with horizontal colorbar below `x [m]` (`T [K]` cleanly below ticks, `colorbar_overlaps_xtitle=false`, `title_overlaps_modebar=false`, `title_overlaps_plot=false`); domain schematic replaces ~7.5 px SVG text with a legible **12 px** border-coded specification list; 1D comparison legend pinned cleanly at bottom (`legend_overlaps_xtitle=false`); disabled Results tab exposes tooltip `"Run a simulation, or open one from Session History, first"`; all 4 nav targets `h=44 px`; `scrollWidth=390`; `0` console errors |
| Desktop 1440×900 Round-2 regression (`r2_mobile_probe.py`) | Plot `483 × 362 px`, side vertical colorbar, SVG schematic labels visible (`14 px` min), 1D legend zero overlap, benchmark baseline row formatted as `"0 K (baseline)"`, `scrollWidth=1440`, `0` console errors |

## Manual accessibility checks

These were checked by inspecting the after screenshots and the code. They were **not** run with a screen reader.
- **Headings:** Overview, Workspace, Results and Benchmarks each have one `<h1>`.
- **Status not shown by colour alone:**
  - every axis tile states its verdict in text;
  - the speedup cell has a text tooltip;
  - the strip states status in words.
- **Focus:** no focus or keyboard handlers were changed. The TASK 011 keyboard checks still apply and are re-run in the full E2E suite (Phase 4).

## Not covered

- **Screen readers:** no NVDA, JAWS or VoiceOver testing.
- **Browsers:** no Firefox or Safari/WebKit; Edge (Chromium) only.
- **Zoom and reduced motion:** browser zoom at 200 % and `prefers-reduced-motion` not checked.
- **Hybrid sign-in UI:** not exercised against a real provider (none is provisioned). The fake-provider PKCE flow runs in `test_network_separated_pg_e2e.py`.

This is **not** a WCAG 2.2 AA conformance claim. An axe scan with no violations plus the manual checks above is evidence for the views tested, not a certification.
