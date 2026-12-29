# TASK 006 — Package 4 Final Release Evidence

**Date:** 2026-12-16  
**Baseline `HEAD`:** `83331e26663882a623eb292201c674762bcf3af5` (`master`)  
**Verdict:** **`PASS`**

---

## 1. Repository State & Protected Boundary Verification

| Check | Command | Observed Result |
|---|---|---|
| **Git HEAD & Commit History** | `git log -n 2 --oneline` | `83331e2 fix(backend): complete package 3 reliability and durability` (parent `cd6a676`) |
| **Diff Scope** | `git diff --stat 83331e26663882a623eb292201c674762bcf3af5` | `15 files changed, 2799 insertions(+), 2006 deletions(-)` (only `frontend/`, `PROGRESS.md`, `reports/TASK_006_GAP_AND_RISK_REGISTER.md`, plus untracked Package 4 frontend/test/report/screenshot artifacts) |
| **Protected Paths Diff** | `git diff --name-only 83331e26663882a623eb292201c674762bcf3af5 -- src/ experiments/ docs/ the project specification PDF | Empty (exit `0`, zero modifications to scientific core, checkpoints, docs, or specification PDF) |
| **specification PDF SHA-256** | `(Get-FileHash "the project specification PDF" -Algorithm SHA256).Hash` | `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF` |
| **Working-Tree `runs/` Leak** | `Test-Path runs` | `False` |

---

## 2. Independent Build, Test & Release-Gate Browser Evidence

| Verification Gate | Command & Scope | Exact Observed Output |
|---|---|---|
| **TypeScript Static Check (Post-Closure)** | `npm --prefix frontend run typecheck` | Exit `0` (`0` errors) |
| **Frontend Vitest Suite (Post-Closure)** | `npm --prefix frontend test` | Exit `0`; **`5` test files passed, `25 passed`** (`csvExport.test.ts` 2, `fieldAnalytics.test.ts` 7, `formatting.test.ts` 4, `simulationRequest.test.ts` 5, `components.test.tsx` 7 incl. `ProvenancePanel` `L-P4-01`) |
| **Production Bundle (Post-Closure)** | `npm --prefix frontend run build` | Exit `0`; `index-DcWekhpu.js`: **`316.06 kB` (`91.84 kB` gzip)**; `VisualisationSuite`: `40.52 kB` (`9.13 kB` gzip); `BenchmarkLab`: `14.22 kB` (`4.22 kB` gzip); `csvExport`: `6.78 kB` (`3.06 kB` gzip); `plotly`: `4,843.01 kB` (`1,468.70 kB` gzip) |
| **Full Sequential Pytest Suite (Pre-Closure Gate)** | `.venv\Scripts\python.exe -m pytest -v --durations=15` | Exit `0`; **`158 passed in 437.73s` (`0` failures, `0` skipped)** prior to the 1-line `ProvenancePanel.tsx` (`L-P4-01`) presentation change |
| **Focused Post-Closure Playwright Regression** | `.venv\Scripts\python.exe -m pytest -v tests/test_package4_frontend_qa.py tests/test_frontend_e2e.py` + `tests/test_package2r_frontend.py` | Exit `0`; **`2 passed in 197.00s`** + `test_package2r_frontend.py` passed (`0` `axe-core` violations across 10 screens in `20261216T042916Z-000000c710a8037c`, `leaked_pids: []`, verified `Lx=0.2 m`, `Time Horizon & Unit Metadata`, and `Case-1B` live manifest IC) |
| **Live Release-Gate Adversarial Probe** | `release_gate_probe.py` against `%TEMP%\p4_gate_dist` + isolated temp uvicorn (`Case-0`, `Case-2B` `101×101×101`, `Case-1B`, `BenchmarkLab`) | Exit `0`; `case0_y_range: [-0.0804, 1.0800]`; `case0_charts_units: {"yTitle": "Energy [dimensionless]", "fluxTitle": "Flux RMSE [dimensionless]"}`; `case0_compare_ok: true`; `case2b_downsampled_energy: {"xLen": 99, "yLen": 99, "x0": 20, "xLast": 1000}`; `case1b_cosine_ic_truthful: true`; `bench_all_three_backends: true`; `bench_clears_on_switch: true`; `console_errors: []`; `page_errors: []`; `leaked_be_pids: []`; `leaked_fe_pids: []` |

---

## 3. Before / After Visual QA Inspection Record

Direct visual inspection completed across all `7` before captures (`reports/qa_screenshots_package4_before/01..07`) and all `9` after captures (`reports/qa_screenshots_package4_after/01, 01b, 02..08`):

- **Overview (`before/01` vs `after/01`, `after/01b`, `after/08`):** Fixed `"2,50,000 pts max"` Indian grouping to `"250,000 pts max"` / `"2D canonical 1,030,301"`; added crisp Dark & Light themes with clear WCAG contrast and `390px` mobile stacking (`08`).
- **Workspace (`before/02` vs `after/02`):** Added live SVG `DomainSchematic` showing `Case-2B` Gaussian hotspot glow, dotted `σ` contour, boundary edge stroke colors (`LEFT`, `RIGHT`, `TOP`, `BOTTOM`), live diffusivity `α = 1.385e-5 m²/s`, and typographic SI units (`W/(m·K)`, `kg/m³`, `J/(kg·K)`).
- **Heatmaps & Comparisons (`before/03, 05` vs `after/03, 05`):** Replaced broken named `"Inferno"` fallback (beige/red in `before/03, 05`) with explicit 11-stop normalized Inferno colormap (`[300..400 K]`), shared union color range across Primary & Reference heatmaps paired with Viridis `|ΔT|`, clean left-margin ticks, and expandable 8-axis `ValidationAssessmentPanel` cards.
- **Charts, Provenance & Benchmarks (`before/04, 06` vs `after/04, 06, 07`):** Verified clean 2×2 scientific plots, project specification §3.5 metadata provenance + JSON/CSV exports, and new live `BenchmarkLab` measuring `seq_cpu`, `thread_cpu`, and `cuda_gpu` inference times, speedup, and numerical parity (`Rel L2 = 4.54e-8`, `Max |ΔT| = 6.56e-5 K` on `Case-1A`).
