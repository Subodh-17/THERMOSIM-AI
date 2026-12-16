# TASK 013 — Package E: Mobile Navigation Affordance & `BenchmarkLab` -> `ContextStrip` Sync (`F-UX-01`)

**Finding Addressed:** `F-UX-01` (Medium, from `reports/CLAUDE_TASK_012_INDEPENDENT_REVIEW.md`)  
**Scope:** `frontend/src/components/Navbar.tsx`, `frontend/src/components/BenchmarkLab.tsx`, `frontend/src/App.tsx`, `frontend/src/__tests__/mobileUxAndBenchmarkSync.test.tsx`, `tests/test_task013_mobile_ux_e2e.py`  
**Baseline:** `master` @ `a85ab48`

---

## Root Causes & Fixes

### 1. Mobile Tab Strip Overflow Affordance & Keyboard Navigation (`Navbar.tsx`)
- **Problem:** At `390px` viewport width, the `<nav aria-label="Main navigation">` tab strip overflowed horizontally (`594px` content inside `350px` viewport) with `.scrollbar-none` hiding scrollbars, offering no visual cue or clickable control that off-screen tabs (`Results & Visualisation`, `Benchmarks`) existed. Mobile header utility buttons (`theme-toggle-button` and API connectivity pill) were also `32px` tall (`h-8`).
- **Fix (`frontend/src/components/Navbar.tsx`):**
  - Added reactive overflow measurement (`ResizeObserver`, `window` `resize`, and `onScroll`) tracking `canScrollLeft` and `canScrollRight` (`scrollWidth - clientWidth > 2`).
  - Rendered conditional mobile scroll buttons (`data-testid="nav-scroll-left"` and `data-testid="nav-scroll-right"`, `aria-label="Scroll navigation tabs left/right"`, `h-11 w-11`, automatically hidden at `lg:` / when all tabs fit) with subtle edge shadow cues so off-screen tabs are immediately discoverable and reachable via click/tap (`44×44px` touch target).
  - Added roving keyboard navigation (`ArrowRight`, `ArrowLeft`, `Home`, `End` skipping disabled tabs) and automatic `scrollIntoView({ behavior: "smooth", block: "nearest", inline: "center" })` whenever `activeTab` or keyboard focus changes (plus `scrollTimerRef` cleanup on unmount).
  - Raised mobile touch target heights on header buttons (`theme-toggle-button` and API pill) to `h-11` (`44px`) below `sm:` while keeping `h-8` on desktop (`>= sm`).

### 2. `BenchmarkLab` Execution State & `ContextStrip` / `recentRuns` Sync (`BenchmarkLab.tsx`, `App.tsx`)
- **Problem:** `BenchmarkLab` submitted `seq_cpu`, `thread_cpu`, and `cuda_gpu` jobs directly via `apiClient.runSimulation(...)` without updating `App.tsx`'s `activeJob` or `recentRuns`. As a result, `ContextStrip` stayed stale (`No active run` or displaying an older run) and `Overview` -> Recent Runs missed completed benchmark runs until a manual reload.
- **Fix (`frontend/src/components/BenchmarkLab.tsx`, `frontend/src/App.tsx`):**
  - Added typed lifecycle callbacks on `BenchmarkLabProps` (`BenchmarkJobContext`, `onBenchmarkStart`, `onBenchmarkJobUpdate`, `onBenchmarkJobResult`, `onBenchmarkSuiteDone`) firing on submission, every status poll (with an abort-aware `150ms` sleep timer), full-grid result completion, explicit `Stop Benchmark` cancellation, and unmount cleanup cancellation (`onSuiteDoneRef` invoked cleanly after cancellation settles).
  - Guarded `finally` resets (`activeSimRef.current = null`, `activeContextRef.current = null`, `setIsRunning(false)`, `onBenchmarkSuiteDone?.()`) by `if (genRef.current === myGen)` so rapid Stop -> Re-run cannot wipe a newly started benchmark's active cancellation refs.
  - Extracted shared pure helpers `upsertRecentRunFromStatus` and `applyResultTimingsToRecentRuns` in `frontend/src/App.tsx` (reused by both `handleSubmitSimulation`/`loadSimulationOutput` and `LazyBenchmarkLab` wiring) so `ContextStrip`, `activeJob`, and `recentRuns` remain synchronized live without duplicate code.

---

## Verification & Evidence

- **Typecheck, Unit Tests & Production Build (`cd frontend`):**
  - `npx tsc --noEmit`: **0 errors**.
  - `npx vitest run`: **11 test files, 64 tests passed** (includes **4 new tests** in `frontend/src/__tests__/mobileUxAndBenchmarkSync.test.tsx` verifying scroll affordances, keyboard `ArrowRight`/`ArrowLeft`/`Home`/`End`, live `BenchmarkLab` -> `ContextStrip` + `recentRuns` completion sync, `Stop Benchmark` cancellation sync, unmount cancellation, and rapid Stop -> Re-run `[M-1]` isolation).
  - `npm run build`: **0 errors** (Vite production bundle built cleanly).
- **Playwright Real Browser E2E (`tests/test_task013_mobile_ux_e2e.py`):** **1 passed in 29.31s** (headless Chromium/`msedge` against live FastAPI + isolated Vite preview with explicit `color_scheme="dark"` and verified `document.documentElement.dataset.theme`):
  - Verified `390x844` Dark & Light themes, `768x1024` Dark tablet, and `1280x800` Dark desktop: zero page horizontal overflow (`scrollWidth - clientWidth <= 0`), `44px` mobile touch heights across all nav tabs and `44x44` theme toggle + `nav-scroll-left`/`right` chevrons, clickable scroll affordances on `390px` (hidden on `1280px`), keyboard navigation to `Benchmarks`, live `Case-1A` benchmark suite execution updating `ContextStrip` (`Case-1A · Pretrained PINN · completed · Validated, with limitations`) and `Overview` Recent Runs, `0` console/page errors, and `0` `axe-core` WCAG 2.1 AA violations across **both Dark and Light** themes (`mobile_390_dark`, `mobile_390_light_benchmarks`, `desktop_1280_dark_benchmarks`).
- **Visual Screenshots Inspected (`reports/task013_evidence/pkg_e_mobile/`):**
  - `mobile_390_dark_overview.png` (`390x844` Dark theme initial load showing `nav-scroll-right` `>` chevron & `44px` header buttons)
  - `mobile_390_light_benchmarks.png` (`390x844` Light theme after keyboard `ArrowRight` navigation showing `<` `nav-scroll-left` and centered `Benchmarks` active tab)
  - `mobile_390_light_bench_synced.png` (`390x844` Light theme post-run showing `ContextStrip` synchronized with `Case-1A · Pretrained PINN · completed`)
  - `tablet_768_dark_benchmarks.png` (`768x1024` Dark tablet showing all 4 tabs fitting without overflow chevrons)
  - `desktop_1280_dark_benchmarks.png` (`1280x800` Dark desktop showing single-row header, synchronized `ContextStrip`, and side-by-side benchmark plots)
