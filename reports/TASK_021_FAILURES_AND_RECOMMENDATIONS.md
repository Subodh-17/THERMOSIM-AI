# THERMOSIM AI — TASK 021: Failures, Caveats, Classification & Recommendations

**Scope:** Non-mutating local verification findings across startup, CUDA execution, scientific accuracy, UI/UX workflows, persistence, and automated test suites.

---

## 1. Final Classification Matrix

| Area | Classification | Summary Basis |
|---|---|---|
| Phase 1 — Environment & Preflight | **PASS** | Python `3.11.0`, `torch 2.14.0+cu130`, `RTX 5070 Laptop GPU`, clean tree @ `4ab334a`, `runs/backend/index.db` untouched |
| Phase 2 — Local Startup & Runtime Health | **PASS** | `python -m thermosim.backend` (`8000`) & Vite `6.4.6` (`5173`) healthy, `/api/health` & `/api/system/info` `200 OK` |
| Phase 3 — GPU Execution (`allow_tf32=False`) | **PASS** | CUDA tensor autograd (`2.384e-7` err), `tf32_matmul=False`, `tf32_cudnn=False`, live PINN runs on `cuda:0` (`371.72 MiB` peak) |
| Phase 4 — Scientific Benchmark Verification | **PASS** | All 5 pretrained canonical cases (`Case-0..2B`) pass all Rel L2, PDE residual, and Simpson `eps_E` gates; `Case-1C` Reference-Only enforced |
| Phase 5 — Browser & Workflow QA (1440p & 390p) | **PASS** | 17 screenshots verified; 0 console/page/network errors; 0 px horizontal overflow; Backend Offline error state verified |
| Phase 6 — Reliability, Restart & Test Suites | **PASS (with test-env caveat)** | 6/6 SQLite jobs persisted across restart with exact numerical parity; Pytest `33/33` PASS; `tsc` `0` errors; Vitest `69/70` under full parallel load (`1` 5000ms jsdom timeout in `mobileUxAndBenchmarkSync.test.tsx`, `4/4` PASS standalone) |

**Explicit Coverage Note:** All core required flows were verified (`NOT TESTED` outside automated `pytest`: multi-hour stress/load endurance and live `pinn_ondemand` multi-minute UI training job submission beyond schema/guardrail verification).

---

## 2. Observed Issues, Warnings & Minor Defects (Real Findings Only)

1. **[Test Infrastructure / Medium-Low] Full-Suite Vitest Cold-Load Timeout (`mobileUxAndBenchmarkSync.test.tsx`)**
   - **Observed:** Running `npm test -- --run` across all 12 Vitest files failed `1/70` tests (`src/__tests__/mobileUxAndBenchmarkSync.test.tsx > synchronizes BenchmarkLab submissions, completion, and stop cancellation...` timed out at `5124ms > 5000ms`).
   - **Verification:** Running `npx vitest run --run src/__tests__/mobileUxAndBenchmarkSync.test.tsx` in isolation passed `4/4` (`1815ms` for that test), while logging jsdom `ReferenceError: ResizeObserver is not defined` inside `PlotlyChart.tsx:88` (caught cleanly by `PanelErrorBoundary`).
   - **Recommendation:** Add a global `ResizeObserver` mock/polyfill in Vitest test setup (`frontend/src/test/setup.ts`) and bump the lazy-route test timeout (`{ timeout: 15000 }`) for `mobileUxAndBenchmarkSync.test.tsx`.

2. **[API / UI Metadata Minor] `/api/system/info` Top-Level `gpu_name` vs UI Display**
   - **Observed:** During preflight JSON inspection (`local_e2e_qa_report.json`), `sys_def.get("gpu_name")` was `None` (the GPU name is exposed under another field rendered properly on Overview as `"NVIDIA GeForce RTX 5070 Laptop GPU"`). No user-facing failure, purely schema awareness for automation scripts.

3. **[UI Polish / Low] Plotly Modebar Title Overlap on Benchmark Speedup Chart (`11_desk_benchmarks.png`)**
   - **Observed:** On desktop `1440×900`, the top-right Plotly modebar overlaps the final two characters of `"Measured Inference Compute Speedup (Higher = Faster)"`.
   - **Recommendation:** Slightly shorten the chart title or adjust top/right margin (`margin.t` / `title.x` left-aligned).

4. **[UI Polish / Low] Unrounded Float Display in Case-2B Initial Condition Field (`06_desk_workspace_2d_schematic.png`, `13_m390_schematic.png`)**
   - **Observed:** `Case-2B` manifest probe prints `300.00037266531723` / `99.99962733468277` verbatim in the input & schematic caption.
   - **Recommendation:** Format displayed summary values cleanly (`toFixed(2)` or `3` significant digits) in schematic text while preserving exact numeric values internally.

5. **[UI UX / Low] Out-of-Viewport Inline Validation Alert (`03_desk_case1c_ref_only_and_validation.png`)**
   - **Observed:** Typing even `nx=40` properly disables `Run Simulation` and renders `#workspace-validation-errors`, but the alert box sits at the bottom of the long form below the fold.
   - **Recommendation:** Consider rendering an inline error hint directly beneath `#grid-nx` / `#grid-ny` / `#grid-nt` or beside `Run Simulation` in addition to the summary alert.

6. **[Scientific Disclosed Caveats — Expected Behaviour]**
   - `Case-1A` (`L_inf = 8.4705 K` corner smoothing at `t -> 0` Robin face) and `Case-2B` (`eps_E = 0.4482` full-interval `t^{-1/2}` flux singularity vs `0.004188` post-step `t >= 20s`, plus coarse `51x51x21` vs `101x101x201` CN difference) behave accurately per specification and are transparently disclosed across backend metrics and UI banners.
