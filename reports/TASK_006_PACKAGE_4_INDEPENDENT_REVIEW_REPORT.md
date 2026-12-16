# TASK 006 — Package 4 Independent Review Report

**Date:** 2026-12-16  
**Scope:** Independent pre-design architecture critique (`egm-design`) and post-implementation read-only codebase, scientific accuracy, and UI/QA verification (`self` fresh-context reviewer + `egm-codebase-details` math/code auditor).

---

## 1. Tooling Disclosure (Claude Code CLI Host Status)

- Attempted to invoke `claude.ps1 --version` on the Windows host (`C:\Users\Subodh\AppData\Roaming\npm\claude.ps1`). Execution failed with `CommandNotFoundException` because `C:\Users\Subodh\AppData\Roaming\npm\node_modules\@anthropic-ai\claude-code\bin\` lacks `claude.exe` (only a partial host rename `claude.exe.old.1797168997135` dated `2026-07-01` / modified `2026-12-13` exists on disk). Per workspace access rules, system binaries were not modified.
- Independent verification was conducted across **three** read-only independent agent perspectives:
  1. `egm-design` (`f673cc8e`): Pre-implementation Architecture & Security/UX Design Critique.
  2. `egm-codebase-details` (`307be393`): Pedantic Technical Quality, Math, and Backend-Contract Parity Audit.
  3. `self` (`dfe181cf`): Fresh-Context Senior Engineer & Scientific QA Review.

---

## 2. Consolidated Findings & Remediations Applied

| Source | Severity | Finding Summary | Disposition & Verification |
|---|---|---|---|
| `307be393` #1 | **Major** | `VisualisationSuite.tsx` sliced `coordinates.t.slice(coordinates.t.length - delta_U_J.length)` — truncating/time-shifting un-strided `energy_metrics` curves when `temperature_field.downsampled === true`. | **FIXED.** Added pure `buildEnergyTimeAxis(tMin, tMax, ntFull, nEnergy)` in `fieldAnalytics.ts` + Vitest test (`expect(times).toHaveLength(91)`, `[100..1000]`); wired into `energy-conservation-chart` & `energy-imbalance-chart`. |
| `307be393` #2 | **Major** | `App.tsx` `loadBootstrap` listed `selectedCaseId` in deps; switching presets aborted running simulation polling via `useEffect` cleanup and duplicated `getCaseDetail` calls. | **FIXED.** Removed `selectedCaseId` & duplicate `getCaseDetail` from `loadBootstrap` (`App.tsx`). Switching presets leaves active polling uninterrupted and relies cleanly on the dedicated `[selectedCaseId]` effect. |
| `307be393` #3 + `dfe181cf` Med #1 | **Major / Medium** | `Case-0` dimensionless unit leaks: `[J]` / `W/m or K/m` / `± 2` K hardcoded in `VisualisationSuite`; `s` & `.toFixed(1)` hardcoded in `ComparisonPanel`; `SimulationWorkspace` allowed dimensionless custom inputs while `case_id: null` forced SI units on the backend. | **FIXED.** `VisualisationSuite` derives `energyUnit`, `fluxUnit = "W/m²"` (correct for both 1D/2D `k*dT/dn`), and proportional y-padding; `ComparisonPanel` uses `coordinates.units.time` + adaptive precision + `compareSolver` reset; `SimulationWorkspace` enforces `isDimless = !customMode && ...` so Custom Overrides cleanly enforce SI & reset `"analytical"` solver. |
| `307be393` #4 + `dfe181cf` Med #2 + Low #5 | **Major / Medium** | `BenchmarkLab`: (a) abort/unmount during `runSimulation` POST could orphan backend jobs if `activeSimRef` wasn't yet assigned; (b) changing `#bench-case`/`#bench-grid` after completion relabeled stale measurements; (c) cross-tab `health` check could be stale. | **FIXED.** `apiClient.runSimulation` accepts `{ signal }`; `BenchmarkLab` checks abort post-POST and calls `cancelSimulation`, stores immutable `BenchRunSnapshot` (cleared cleanly on dropdown change), and queries fresh `getHealth()` before starting. |
| `307be393` #5 | **Major** | `simulationRequest.ts` omitted per-axis `nx/ny/nt <= 101` canonical 2D budget cap (`51x51x201` rejected only on backend) and skipped validation on custom `bcs`, `cxStr`/`cyStr`, and blank numeric strings. | **FIXED.** Aligned `computeAllowedGridBudget` with `services.py` (`nx <= 101 && ny <= 101 && nt <= 101`) and added finite numeric + SI BC (`h >= 0`, Dirichlet/Robin `> 0 K`) validation with Vitest assertions. |
| `dfe181cf` Low #3–4 & `307be393` #6 | **Low / Nit** | `SimulationWorkspace` submit enabled while `isLoadingCaseDetail`; `PlotlyChart` unhandled async rejection; unmemoized palette in `VisualisationSuite`; dead `prefersDark` ternary in `index.html`; `fieldAnalytics.scanFieldMinMax` empty slice guard; `test_package4_frontend_qa.py` mobile check missing Results/Benchmarks tabs. | **FIXED.** Disabled submit while `isLoadingCaseDetail`, added `.catch` on `Plotly.react`, memoized `palette`, simplified `index.html`, added empty-slice guard, and expanded `test_package4_frontend_qa.py` 390px overflow assertions across all 4 top tabs. |

---

## 3. Recorded Tooling & Testing Limitations (`L-P4-03`)

- **Claude CLI Unavailable (`claude.exe` Missing):** Claude Code did **not** review Package 4 because `@anthropic-ai/claude-code/bin/claude.exe` is missing on this Windows host (only `claude.exe.old.1797168997135` exists on disk). Independent verification was performed strictly through multi-perspective read-only agent reviews (`egm-design`, `egm-codebase-details`, fresh-context `self` reviewer, and the adversarial final release-gate review + live browser probe), preserving the independent **`PASS`** verdict with explicit disclosure of this tooling gap.
- **Component E2E vs Mocked DOM Unit Coverage:** Core UI modules (`PanelErrorBoundary`, `Navbar`, `OverviewDashboard`, `DomainSchematic`, `ValidationAssessmentPanel`, `SimulationWorkspace`, and `ProvenancePanel`) and pure helpers (`formatting`, `fieldAnalytics`, `csvExport`, `simulationRequest`) have dedicated Vitest unit/component specs (`25` total after `L-P4-01`), whereas `BenchmarkLab`, `ComparisonPanel`, `VisualisationSuite`, and live `PlotlyChart` rendering are covered end-to-end against real FastAPI + Edge/Chromium + `axe-core` WCAG 2.1 AA audits (`test_package4_frontend_qa.py`) rather than isolated mocked Vitest DOM specs.
- **Canonical Float Fidelity:** High-precision float strings (e.g., `300.00037266531723` on Case-2B manifest Gaussian baseline) are intentionally preserved unrounded in workspace preset inputs to guarantee exact numerical fidelity when unlocked for edits.

**Post-Remediation & Closure Verdict:** Release Gate **`PASS`** (zero Critical, High, or Medium findings; `L-P4-01` & `L-P4-02` closed; `L-P4-03` explicitly recorded).
