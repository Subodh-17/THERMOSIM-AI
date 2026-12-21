# Final UI/UX Quality Report — THERMOSIM AI

- **Date:** 2026-12-21
- **Scope:** all five screens of the React workbench: Overview, Simulation Workspace, Results (heatmap and charts), PINN vs Reference, and Benchmarks.
- **Evidence:** `reports/production/ui_evidence/`. Captured by `capture_ui.py` from a fresh production build and a fresh local backend, in headless Edge.
  - `before/`: git `f6bda94` (the live production commit).
  - `after/`: this campaign's working tree.

## 1. How it was checked

| Check | Tool | Coverage |
|---|---|---|
| Visual review | Built-in browser and full-page screenshots | Every screen, dark and light themes |
| Responsiveness | Playwright viewports | Desktop 1440×900, laptop 1280×800, tablet 768×1024 (touch), mobile 390×844 (touch) |
| Accessibility | axe-core, tags `wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa` | Every screen × every viewport; "after" adds light theme at desktop and mobile |
| Horizontal overflow | `scrollWidth − innerWidth` | Every screen × every viewport |
| Runtime errors | Console `error` and `pageerror` | Whole journey, per viewport |
| Mobile and keyboard E2E | `tests/test_task013_mobile_ux_e2e.py` | Nav overflow affordances, keyboard nav, both themes, benchmark sync |

The journey on each viewport: Overview → configure Case-2B → run the pretrained PINN → results heatmap → run the reference comparison → Benchmarks.

## 2. Results

| Run | Viewport/theme combos × screens | axe WCAG A/AA violation nodes | Max horizontal overflow | Console errors |
|---|---|---|---|---|
| Before (`f6bda94`) | 4 × 5 | 0 | 0 px | 0 |
| After | 6 × 5 | 0 | 0 px | 0 |

One accessibility regression was introduced and then fixed within this campaign. On mobile in the light theme, the new benchmark tables' horizontal scroll wrappers could not be reached with the keyboard (axe `scrollable-region-focusable`, WCAG 2.1.1). The mobile E2E test caught it. The wrappers now follow the house pattern (`tabIndex=0`, `role="region"`, a labelled "(scrolls horizontally)"). Because of this, the capture script now also scans the light theme at mobile size.

Automated axe checks cover only part of WCAG 2.1 AA. **This report does not claim full WCAG conformance.** Not checked: screen-reader reading order with NVDA or VoiceOver, contrast of the Plotly canvas colour scales, and focus order inside Plotly mode bars.

## 3. Changes (before → after)

| Screen | Change | Why | Evidence |
|---|---|---|---|
| Benchmarks | New **Recorded Benchmark Evidence** section. It covers the hardware and methodology, the inference parallelism table, the training table (sample-parallel Gloo DDP, explicitly *not* spatial decomposition), and the experimental XPINN/cPINN vs single-domain table (mean ± std, 3 seeds) with an honest conclusion. Sources are shown with their SHA-256. | The REQ-3.4-MH-04 evidence existed only in JSON. The page showed a small-grid live run where fixed overheads dominate. | `desktop_5_benchmarks.jpg`: 900 → 1754 px tall |
| Benchmarks | Live section renamed **"Live Inference Benchmark (this session)"**. | Separates in-browser measurements from controlled offline evidence. | same |
| Status strip (hybrid) | Shows "GPU worker offline · this run continues when it reconnects", "… new runs unavailable", or "GPU worker heartbeat delayed". | A queued job used to sit silently while the RTX 5070 worker was offline. | `contextStrip.test.tsx` |
| Workspace | Loading the Case-2B preset fills in `300` / `100`, not `300.00037266531723` / `99.99962733468277`. | The grid-sampled min/max leaked into the form; the canonical IC is 300 + 100·gauss. | browser check across all 6 presets |
| Workspace | The domain schematic no longer prints the IC range twice. | Duplicate text. | browser check |
| Results | Validation-axis scope tags are shown when the cards are expanded and in each tile's tooltip; limitations stay visible. | On a phone the wrapped tags pushed the field down. | mobile results page 1911 → 1826 px; desktop unchanged (1165 px) |
| PINN vs Reference | The 2D comparison axes keep a 1:1 aspect by shrinking the plot box (`constrain: "domain"`), not by padding x to −0.25…0.65 m. | Padding made a 0.4 m plate look smaller. | browser check: the axis spans 0–0.4 m |
| Polling (hybrid) | Status poll every 1 s instead of 180 ms; health is refreshed while a job waits and every 30 s otherwise. | Free-tier load; worker state is kept current. | Vitest App flows |

## 4. Rules from the brief: compliance

- **Colour scales are not distorted.** The heatmap range is the global field min/max over all frames, and the error map runs from 0 to the true L∞ (Case-2B: 0.906 K). Unchanged and re-verified.
- **No fake progress.** Job states shown are those the API reports: queued, running·stage, completed, failed, cancelled, "last confirmed, reconnecting", "status unavailable", worker offline/stale. No progress bar is synthesised.
- **DDP vs spatial decomposition.** Kept apart in the labels and the scope text, and enforced by `test_recorded_benchmarks_keep_ddp_and_domain_decomposition_apart`.
- **XPINN/cPINN stays experimental.** Labelled "experimental, not used in production". The table shows the single-domain model ahead on error and speed.

## 5. Known UI limitations

- On mobile the top navigation scrolls horizontally, by design, with arrow affordances and keyboard support (TASK 013).
- The energy-balance chart lines overlap when the balance is good, and the flux-RMSE bar has no reference scale; the tooltips give exact values.
- The Case-1C step boundary is drawn as a ramp between time samples in the 1D view.
- Screenshots come from local mode. The hybrid sign-in screens were last captured in H5.3 (`PHASE_H5_3_FINAL_VERIFICATION_REPORT.md`).
