# TASK 011 — Final Acceptance Report

Date 2026-12-16 · branch `master` · start commit `b069457` (`b0694570cb754d2346298de41768694ac6379ba0`). Nothing was pushed, merged or deployed, and no branch was changed.

## 1. Verdict

**PASS WITH LIMITATIONS.** All release gates pass on the final code. The independent review's last verdict was **PASS WITH CONDITIONS**, and every condition was closed with evidence (`TASK_011_INDEPENDENT_REVIEW.md`). No reviewer issued a plain PASS. The limitations in §6 are real and stated in the handoff kit.

## 2. What changed

| Area | Change | Report |
|---|---|---|
| Plots (A-M-1, Medium) | Plotly 3 silently dropped all 35 string-form axis and colorbar titles, so no chart showed units. All 35 are converted; a guard test fails on any string title | `TASK_011_FORENSIC_AUDIT.md`, `TASK_011_FRONTEND_QUALITY_REPORT.md` |
| UI/UX (A-L-1..5) | Design system v2: graphite and steel-blue tokens in both themes; readable labels instead of raw enums; dashed locked inputs; underline-tab header that fits 390 px; session context strip (case, run, status, reconnecting/unavailable, validation); one primary-button style | `TASK_011_UI_UX_DESIGN_AUDIT.md` |
| Backend (P3 L-4 part 1, L-5) | Store lock released when startup fails after the store opens; evict unlinks files only after the SQLite commit, best-effort | `TASK_011_BACKEND_QUALITY_REPORT.md` |
| Science | No change. Re-verified fresh | `TASK_011_SCIENTIFIC_INTEGRITY_REPORT.md` |
| Handoff | PPT preparation kit and ZIP | `TASK_011_PPT_HANDOFF_VERIFICATION.md` |

Changed tracked files: 15 frontend source files, `src/thermosim/backend/app.py`, `src/thermosim/backend/store.py`, and 2 risk registers. New files: `ContextStrip.tsx`, 2 Vitest files, 1 pytest file, 10 TASK 011 reports and `reports/task011_evidence/`. Totals over tracked files: 19 files, +387 / −258 lines.

Each code fix has a regression test that was shown to fail on the previous code:
- `plotlyTitles.test.ts` (3 files failing on `b069457`);
- `test_task011_store_lifecycle.py` (3/3 failing on `b069457`, reproduced independently by the round-2 reviewer);
- `contextStrip.test.tsx`: the "unavailable" case failed on the code before the fix.

## 3. Release gates (fresh, final code)

| Gate | Command | Result | Duration |
|---|---|---|---|
| pytest (sequential, includes 7 Playwright E2E files) | `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --durations=15` | **219 passed**, rc 0 | 503.80 s (15:40:18 → 15:48:45 +05:30) |
| TypeScript | `npx tsc --noEmit` | rc 0 | ~4 s |
| Vitest | `npx vitest run` | **9 files / 53 tests passed** | 2.97 s |
| Build | `npm run build` | rc 0; initial JS 334.64 kB (97.71 kB gzip); Plotly is a lazy chunk, not in `index.html` | 17.36 s |
| axe-core WCAG 2.0/2.1 A+AA | 30 views × both themes × 5 viewports, real backend, Edge | **0 violations**, 0 horizontal overflow | — |
| Keyboard probe | Tab/Shift+Tab/Enter, both themes | 11/11 checks pass | — |
| Scientific re-evaluation | `reverify.py` | 5/5 SHA-256 match; rel L2 within 7.2e-9, all metrics within 1.2e-7; all gates pass | 12.6 s |
| Scientific scope | `git diff b069457 -- src/thermosim/{physics,pinn,reference,parallel} experiments docs/validation` | empty | — |

Environment: Windows 11, Python 3.11.0 `.venv`, torch 2.14.0+cu130 (RTX 5070 Laptop GPU, TF32 off), Node v22.18.0 / npm 10.9.3 (the brief names 24.14.0 / 11.9.0, recorded as A-INFO-1), Playwright 1.63.0 with Edge.

Gate history, reported in full:

| Run | Code state | Result |
|---|---|---|
| Baseline | `b069457` | 216 passed, 1476.54 s |
| Run 1 | after the redesign | **2 failed** / 216 passed, 492.77 s. The context strip duplicated text that two E2E tests locate uniquely. Fixed in the component; tests untouched |
| Run 2 | — | stopped by me when the review's fixes started, so that no result was recorded against a half-edited tree |
| Run 3 | before the two final UI strings | 219 passed, 517.37 s |
| Run 4 | final code | 219 passed, 503.80 s |

Logs are in `reports/task011_evidence/gates/`, with user paths redacted.

## 4. Performance (fresh, not comparable to the historical benchmarks)

Case-2A on a 101³ grid, backend job time (median of 3 warm runs): CPU 0.822 s, CUDA 0.487 s. Results payload: JSON 2,455,255 B against binary float32 544,084 B (−77.8 %). Historical benchmarks (84.06× CUDA prediction, 19.61× CUDA training; commit `a181693`) are quoted as historical only. Source: `TASK_011_PERFORMANCE_REPORT.md`.

## 5. Category scores (self-assessed; not 10/10 anywhere)

| Category | Score | Why not higher |
|---|---|---|
| Scientific integrity | 9/10 | Nothing changed; fresh re-verification. Case-1C stays Reference-Only; Case-2B's full-interval ε_E (44.82 %) is explained, not hidden |
| Backend reliability | 8/10 | L-2, L-3, L-4(2), R-12 and D-10 remain deferred or accepted |
| Frontend code quality | 8/10 | Bundle +0.97 kB gzip; `services.py` and large components not split (no measured benefit) |
| UI/UX | 8/10 | Restrained, consistent, readable; no user testing was done, and the design was judged by the implementer and a reviewer only |
| Accessibility | 8/10 | Automated axe and a keyboard probe only; no screen-reader or manual zoom test |
| Test and release gates | 9/10 | Every gate fresh; one machine, not a clean-machine run |
| Handoff kit | 8/10 | Verified ZIP; the deck itself still has to be built; Mermaid sources not rendered |

## 6. Limitations (carried into `LIMITATIONS_AND_FUTURE_WORK.md`)

- specification domain decomposition (`SPEC-3.3-GH-01`) is not demonstrated.
- Case-1C has no PINN checkpoint (Reference-Only).
- Custom and on-demand runs are bounded and unvalidated.
- `THERMOSIM_ALLOW_REMOTE=1` provides no authentication or TLS; the API is for local use only.
- Parallel benchmark numbers are historical (2026-12-15) and were not re-run under TASK 011.
- Not a clean-machine reproduction; Node version differs from the brief.
- Tools not used: the graphify MCP server and the Figma/Notion design connectors (both need authorization); the frontend-design skill. Graphify ran through its CLI.

## 7. Repository state

- Local commits only; see `PROGRESS.md` for the TASK 011 row.
- `deliverables/` (kit folder and ZIP, about 29 MB together, including checkpoint copies) is deliberately **not committed** and left untracked for the owner to decide.
