# TASK 020: UI/UX Implementation

Each change maps to a finding in `TASK_020_UI_UX_AUDIT.md`.
- **No scientific value, threshold, input or unit was removed or altered.**
- No backend label string changed.

| Finding | Change | Files | Test |
|---|---|---|---|
| UX-1 / R1-UI-1 | Explanatory note under the Benchmark parity table:<br>- it is one cold run per backend;<br>- on small grids, fixed CUDA and thread costs can outweigh the parallel gain;<br>- the README's 84.06× is a separate 1,000,000-point offline benchmark and is not comparable.<br>Measured numbers are unchanged. | `BenchmarkLab.tsx` | visual (after capture) |
| UX-2 / R1-UI-2 | Speedup colour follows the value: below 1× → warn, 1× or above → pass, baseline → neutral. A tooltip states which. | `BenchmarkLab.tsx` | visual; E2E parity table unchanged |
| UX-3 / R1-UI-3 | Schematic geometry changes:<br>- plate 220 → 180 units wide;<br>- side boundary labels split onto two lines;<br>- fonts raised from 9.5–11 to 12.5–13 units.<br>At the new full-width row the SVG renders at about 1:1, so labels are about 12–13 px. The aria-label is unchanged. | `DomainSchematic.tsx` | after capture; Case-1B IC E2E text unchanged |
| UX-4 / R1-UI-4 | On containers under 640 px wide, the chart title moves below the mode bar (top margin 84, title pinned under the bar). The mode bar stays, so PNG download still works on phones. | `PlotlyChart.tsx` | `mobile_probe.py`: mode bar bottom 372.7 px < title top 381.8 px at 390 px |
| UX-5 / R1-UI-5 | Offline state:<br>- Compute and Guardrails tiles show "—" / "Not reported (backend unavailable)" instead of "Detecting…" or hard-coded limits;<br>- non-API 5xx errors read "Backend unreachable or not responding (HTTP n without an API error body)". | `OverviewDashboard.tsx`, `api/client.ts` | `components.test.tsx` (assertion replaced to match the honest offline display: no limits, no "Detecting") |
| UX-6 / R1-UI-6 | Case cards show "0.2 m", "0.4 m × 0.3 m" and "1000 s". The dimensionless Case-0 shows no unit. | `OverviewDashboard.tsx` | `components.test.tsx` ("1 m", "2000 s") |
| UX-7 / R1-UI-7 | Visible `<h1>Configure Simulation</h1>` on the Workspace. | `SimulationWorkspace.tsx` | after axe: 0 violations |
| UX-8 / R1-UI-8 | When a completed run's results are not loaded, the strip adds "Results not loaded · open this run from Session History". The "Active run" label is kept, because the TASK 013 E2E test asserts it. | `ContextStrip.tsx`, `App.tsx` | `contextStrip.test.tsx` (new) |
| UX-9 | Workspace layout:<br>- Solver and Material are side by side (6 + 6 columns);<br>- Boundary Conditions take a full-width row, with the schematic (5 columns) beside the four face cards in a 2×2 grid (7 columns).<br>Only grid classes changed; every input, label and id is unchanged. | `SimulationWorkspace.tsx` | after capture; all E2E label/role locators unchanged |
| UX-10 | The results header puts the tabs beside the title only from 2xl (1536 px). At 1440 the tabs sit on one row under the title. | `VisualisationSuite.tsx` | after capture `light_results_1440` |
| UX-11 | Axis tiles have a neutral surface with a 3 px status-coloured left edge and a status-coloured verdict. Tile text is 11–12 px (was 10–11), and `data-validation-tone` is exposed. | `ValidationAssessmentPanel.tsx` | after axe: 0 colour-contrast violations |
| UX-12 | Card footer gets a `gap-3` and a shrinkable mode list, so it no longer collides with the button. | `OverviewDashboard.tsx` | after capture |
| UX-13 | Chart wrapper gets `role="figure"` and `aria-label="Chart: <title>"`. `figure` rather than `img`, so the mode-bar buttons stay reachable. | `PlotlyChart.tsx` | `mobile_probe.py` label check |
| UX-14 | History subtitle rewritten:<br>- persisted mode: "Every run recorded and persisted by the backend. Nothing here is sample data.";<br>- session-only mode: "Runs from this session only, held in memory". | `OverviewDashboard.tsx` | — |

## Related security change visible in the UI build (R1-SEC-4)

`frontend/public/_headers` now sends a strict Content-Security-Policy (CSP):
- `script-src 'self'` plus the SHA-256 hash of the inline theme script;
- no `unsafe-inline` or `unsafe-eval` for scripts;
- `object-src 'none'` and `frame-ancestors 'none'`.

`tests/test_frontend_csp.py` fails if the inline script changes without its hash.

The policy was checked in a real browser with `csp_probe.py`:
- **Strict policy:** 9 steps (Overview, Workspace, Run, heatmap, **3D surface**, charts, compare, metadata, benchmarks), 0 violations, 0 console errors.
- **Negative control (same policy without the hash):** 1 `script-src-elem` violation, as expected.

**Limits:**
- `connect-src` allows any `https:` origin, because the API and Supabase origins are build-time settings. A deployer can narrow it to those two origins.
- `_headers` applies only on Cloudflare Pages.

## Not changed

- Validation label vocabulary (UX-15) and symbol typography (UX-16): see the audit's Decisions section.
- The deck: Phase 9 decides on that.
