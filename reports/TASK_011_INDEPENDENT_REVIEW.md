# TASK 011 — Independent Review (Phase H)

Reviewer: fresh-context subagent (general-purpose), no edit rights used, told not to run the full suite, servers or Playwright while the full gate ran. The verdicts below are the reviewer's own words; nothing is upgraded here.

## Round 1 — verdict: **FAIL**

The reviewer predicted from code that two existing Playwright suites would break, and said the verdict would fall to PASS WITH CONDITIONS if they passed. They did **not** pass: the implementer's own first full gate run (2026-12-16 15:14, `2 failed, 216 passed in 492.77s`) failed exactly those two tests for exactly the predicted reason. The FAIL verdict was therefore correct.

| # | Severity | Finding (reviewer) | Disposition | Regression evidence |
|---|---|---|---|---|
| 1 | High | `ContextStrip` repeats the full simulation id → `get_by_text(sim_id)` strict-mode violation in `test_package5_history_e2e.py:144` | **Fixed in the component, tests untouched.** Strip shows the 8-character id prefix; the full id is in `title` only | `contextStrip.test.tsx` asserts the full id is *not* visible text; `test_package5_history_e2e.py` passes |
| 2 | High | Strip repeats the full validation label → `get_by_text("Unvalidated Custom / On-Demand")` strict-mode violation in `test_frontend_e2e.py:251` | **Fixed** the same way: compact label map, full label in `title` | `contextStrip.test.tsx` asserts the full label is not visible; `test_frontend_e2e.py` passes |
| 3 | Medium | "< 1e-12" MMS claim for the FDM solver is wrong (tests assert rel L2 < 1e-4 / 5e-4 and orders 1.90–2.10; 1e-12 is the PINN-loss sign-parity test) | **Fixed** in 4 kit documents and the scientific integrity report | Text matches `tests/test_mms_and_convergence.py` |
| 4 | Medium | Kit unfinished: `GATES_PLACEHOLDER` in `RESULTS_AND_BENCHMARKS.md` §5; acceptance report referenced but missing; "218 tests" stated before the run finished | Filled from the final gate run; acceptance report written | See round 2 and `TASK_011_FINAL_ACCEPTANCE_REPORT.md` |
| 5 | Low | "within 7×10⁻⁹" too broad (RMSE differs by up to 1.18e-7) | **Fixed:** "rel L2 within 7.2×10⁻⁹; all metrics within 1.2×10⁻⁷" in 4 places | `reverify.json` |
| 6 | Low | `canonical_accuracy.csv` lost the Case-2B energy-window caveat | **Fixed:** new `energy_window` column | CSV |
| 7 | Low | "Canonical record" label drops the word *historical* | **Fixed:** "Historical canonical record" | `formatting.test.ts` |
| 8 | Low | Navbar TF32 tooltip says "enabled (exact float32 arithmetic)" when TF32 is on | **Fixed:** separate text per state | — (trivial string) |
| 9 | Low | L-4 test could pass on old code if a GC collected the leaked store | **Fixed:** spies `JobStore.close` and runs with GC disabled | Re-run against `b069457` `app.py`/`store.py`: fails with "the lifespan must close the store…" |
| 10 | Info | Post-commit unlink in `evict` can raise on Windows (file held open by a reader) and skip the rest | **Fixed:** best-effort `except OSError: pass`, as in `recover()` | New `test_l5_evict_post_commit_unlink_failure_is_best_effort` (fails on old code with `PermissionError`) |
| 11 | Info | Frontend otherwise correct (a11y names kept, 35 titles converted, contrast) | — | — |

Reviewer-confirmed facts (round 1): all canonical metrics, gates, checkpoint SHA-256 prefixes, case definitions, materials, every historical prediction/training number and CI, the fresh performance numbers, bundle sizes, custom-run bounds, `THERMOSIM_ALLOW_REMOTE` wording, 0 axe violations, and an empty diff over the scientific paths.

## Round 2 — re-review of the fixes

Reviewer: a second fresh-context subagent, read-only. It re-ran `tsc` (0), Vitest (52/52 at that time) and the targeted backend tests three times (9 passed each). It also ran the new backend test file against an extracted `b069457` copy of `src/thermosim`: all 3 tests failed there, as intended.

**Verdict (reviewer's words): PASS WITH CONDITIONS.**

| Item | Reviewer status | Action after round 2 |
|---|---|---|
| 1+2 E2E strict-mode duplicates | FIXED (checked every `get_by_text`/`has_text` in 8 Playwright files against the strip text; no collisions; ids are 16 hex chars, so an 8-char prefix never matches) | — |
| 3 "< 1e-12" | PARTIALLY FIXED → **C1 (Medium):** the new wording credited the MMS thresholds (1e-4 / 5e-4) to the analytical comparison; analytical tests assert < 1e-3 (< 2e-3 Case-1C) | **Fixed** in 4 kit documents and the scientific report, with test-file references |
| 4 placeholders | STILL OPEN AS EXPECTED (C2) | **Filled:** `RESULTS_AND_BENCHMARKS.md` §5, this section, `TASK_011_FINAL_ACCEPTANCE_REPORT.md` |
| C3 (Low) "218 tests" stale | — | **Fixed:** 219 pytest / 53 Vitest from the final gate |
| C4 (Low) "MMS < 1e-12" left in the verbatim TASK 009 matrix copy | — | **Fixed:** the verbatim copy is untouched; `ORGANIZER_REQUIREMENTS.md` explains what the figure refers to |
| 5, 6, 7, 8, 9, 10 | FIXED (computed the max differences from `reverify.json`; parsed the CSV; checked that `JobStore` has no finalizer, so the L-4 test is deterministic; checked that `recover()` removes the leftover file) | — |
| Info: strip said "reconnecting" after polling gave up (`phase: "unavailable"`) | new | **Fixed:** "(last confirmed; status unavailable)"; new Vitest case fails on the previous code and passes now. The text is chosen so the page-level locator `get_by_text("running (unavailable)")` still matches only the history table |
| Nit: TF32 tooltip "exact" | new | **Fixed:** "full-precision float32 matmul" |

Scope checks confirmed by the reviewer: `git diff b069457` over the physics, PINN, reference, parallel, experiments and validation-doc paths is empty, and no existing test was modified.

**After round 2:** the round-2 fixes are documentation, two UI strings and one new unit test. The full gate was re-run on the final code: **219 passed in 503.80 s**, Vitest 53/53, `tsc` 0, build OK. No third review was run. The round-2 conditions were specific, and each fix is listed above with its evidence. The final verdict therefore rests on the round-2 reviewer's PASS WITH CONDITIONS, with those conditions closed by the implementer. It is **not** a reviewer-issued PASS.
