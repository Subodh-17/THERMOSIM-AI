# TASK 011 — Frontend Engineering Quality Report

**Scope:** `frontend/src` (React 19, TypeScript 5.8, Vite 6.4.6, Tailwind 4, Plotly.js 3.7.0). Baseline `b069457`; changes in the TASK 011 commits.
**Rule applied:** "Improve only when there is a measurable or clearly demonstrated benefit."

## 1. Review findings (baseline)

| Area | Finding | Evidence | Action |
|---|---|---|---|
| Plotly API usage | **Defect (A-M-1, Medium):** 35 axis and colorbar `title: "…"` strings are ignored by Plotly 3.x, so no plot showed axis or colorbar units | before screenshots; DOM probe | **Fixed**: all converted to `{ text: … }`; regression test `plotlyTitles.test.ts` scans every component (fails on the old code: 3 files) |
| Async and race safety | Generation guards (`compareGenRef`, result/active-sim refs; 30 guard references in `App.tsx`), `AbortController` in `api/client.ts` and `BenchmarkLab`, polling backoff `[250 … 4000 ms]` with an explicit `reconnecting` / `unavailable` state | code review; existing `test_package3_frontend_polling.py`, `historyHydration.test.tsx` | No change: sound, already tested |
| Error isolation | `PanelErrorBoundary` around every Plotly panel, keyed by simulation id and theme | `VisualisationSuite.tsx` | No change |
| Code splitting | `VisualisationSuite` and `BenchmarkLab` are `React.lazy`; Plotly (4.84 MB min, 1.47 MB gzip) is reachable only through them, so it is **not** in the initial load | `dist/index.html` references only `index-*.js` + CSS | No change |
| Binary transport | `binaryTransport.ts` mirrors the server-side TSIM validation (magic, version, dtype, 2–3-D shape, alignment, length, finiteness, `TextDecoder` fatal) | `binaryTransport.test.ts` | No change |
| Export | CSV frame export and full JSON bundle (`csvExport.ts`) | `csvExport.test.ts` | No change |
| Raw enum leakage (A-L-1) | Execution modes and evidence scopes shown as backend identifiers | screenshots | **Fixed**: `executionModeLabel`, `evidenceScopeLabel` (unknown values pass through unchanged); raw value kept in `title`; tests in `formatting.test.ts` |
| Session context (A-L-4) | No global run or validation indicator | screenshots | **Added** `ContextStrip.tsx` (derived only from existing state, no new fetches); `contextStrip.test.tsx` (3 tests incl. the reconnecting state) |
| Regression found by the full gate | The first full pytest run after the UI work (2026-12-16 15:14, **2 failed / 216 passed**) failed `test_frontend_e2e.py` and `test_package5_history_e2e.py`: the new context strip repeated the full simulation ID and the full validation label, so `get_by_text(...)` matched two elements (Playwright strict mode) | `final_pytest.log` excerpt in `TASK_011_FINAL_ACCEPTANCE_REPORT.md` | **Fixed without touching the tests:** the strip shows an 8-character ID (full ID in `title`) and a compact validation label (full label in `title`). `contextStrip.test.tsx` asserts the full strings are *not* duplicated; both E2E tests pass |
| Styling debt | Hard-coded `accent-sky-500`, `accent-amber-500`, `#f59e0b`; `backdrop-blur` | grep | Replaced with tokens |

## 2. Changed files (frontend)

`src/styles/tokens.css`, `src/index.css`, `src/utils/theme.ts`, `src/utils/formatting.ts`, `src/App.tsx`, `src/components/{Navbar, ContextStrip (new), OverviewDashboard, SimulationWorkspace, VisualisationSuite, ComparisonPanel, BenchmarkLab, ValidationAssessmentPanel, SimulationTimelineBar, DomainSchematic}.tsx`; tests: `src/__tests__/{plotlyTitles (new), contextStrip (new), formatting}.test.*`.

No dependency was added. The plotly title guard uses Vite's typed `import.meta.glob(..., { query: "?raw" })` instead of adding `@types/node`.

## 3. Gates (fresh, Node v22.18.0, npm 10.9.3)

| Gate | Command | Result |
|---|---|---|
| Typecheck | `npx tsc --noEmit` (in `frontend/`) | rc 0, 0 errors |
| Unit tests | `npx vitest run` | **9 files, 53 tests passed** (baseline 7 / 33; final count after review fixes) |
| Production build | `npm run build` | rc 0, built in 17.36 s (final build, after all review fixes) |

## 4. Bundle (fresh build vs baseline)

| Chunk | Baseline (TASK 009 record) | TASK 011 | Δ |
|---|---|---|---|
| `index-*.js` (initial) | 331.97 kB / 96.74 kB gzip | 334.64 kB / 97.71 kB gzip | +2.67 kB (+0.97 kB gzip): context strip and label maps |
| `index-*.css` | — | 22.61 kB / 5.63 kB gzip | — |
| `VisualisationSuite` (lazy) | — | 41.48 kB | — |
| `BenchmarkLab` (lazy) | — | 14.20 kB | — |
| `plotly` (lazy) | — | 4,843 kB / 1,468.7 kB gzip | unchanged library |

The Vite "chunk > 500 kB" warning refers to the lazy Plotly chunk. Switching to a partial Plotly bundle (e.g. `plotly.js-basic-dist`) would drop `surface` and 3D, which are used, so it was not done.

## 5. Not changed, deliberately

- No state-management library and no rewrite of `App.tsx` (988 lines): it works, is guarded and tested; a rewrite has no measured benefit.
- No virtualisation for the history table (≤ 100 rows per page by API contract).
