# TASK 006 — Package 2R: Fresh Independent Adversarial Review

**Reviewer:** Claude, acting as an independent principal reviewer. I did not implement Package 2 or 2R. I relied on no implementation report, earlier review or test summary without checking it against the code or reproducing it.
**Date:** 2026-12-15 · **Baseline:** `17f40a498bea2a4e776cf219288caa1631394e9d` · **Scope:** the uncommitted Package 2 + 2R working tree
**Evidence:** `reports/TASK_006_PACKAGE_2R_INDEPENDENT_EVIDENCE.md` (sections cited as E§n)

## Executive verdict: **FAIL**

There is one **High** finding, so the brief's stop condition applies.

- **F-H1. A comparison result can land on the wrong run in the UI.** The comparison is shown under whichever run is on screen when its response arrives. Reproduced in Edge (E§5):
  - Run A (Case-1B, clean pass) starts a comparison.
  - Run B (Case-0, `pass_with_limitations`) is started and loads while A's comparison is still pending.
  - When A's comparison returns, run B's Results page shows a **green "Canonical Validated — All Gates & Diagnostics Clean"** badge, A's validation axes, A's grid note and A's Case-1B reference and baseline.
  - The CSV and JSON exports read the same state.

**Package 2 + 2R is not safe to commit.**

What the remediation gets right, all verified independently:
- **H-1 is fixed for every malformed-evidence case I tried.** That covers missing, corrupt, non-dict, SHA-mismatched, null, NaN, Inf, boolean, string and list values in metrics, manifest and checkpoint (E§2).
- **H-2 is fixed in the backend.** Validation is never granted before a successful run. The late-cancel guard holds when cancellation races the commit. Concurrent comparisons are monotonic and order-independent (E§3).
- **Recent Runs badges fail closed.**
- **M-1 and M-2 are fixed.**
- **M-4 is fixed.** CSV values match the backend arrays exactly, with no difference (E§6).
- **Canonical results are unchanged and the scope is clean.**
  - The six canonical cases are consistent.
  - The science code is unchanged, and so is the PDF SHA-256.
  - The tests and build pass (E§1, E§7).

The new defects are in state propagation (frontend comparison binding, comparison write-back) and in edge-case evidence semantics. None is in the canonical numerics.

## Findings

| ID | Severity | Location | Finding | Status |
|---|---|---|---|---|
| **F-H1** | **High** | `frontend/src/App.tsx:265-312` (`handleRunComparison`, `setComparison(cmp)` at `:278`); `frontend/src/components/VisualisationSuite.tsx:92` (`buildFrameCsvContent`), `:454` (`activeAssessment`, header, axes, `handleExportJson`) | A `/compare` response is stored even when a different run's results are on screen, and `VisualisationSuite` trusts `comparison.validation_assessment` over the run's own metadata without checking `comparison.simulation_id === results.simulation_id`. Run B (`pass_with_limitations`) was shown as green "Canonical Validated — All Gates & Diagnostics Clean", with run A's axes, grid note, comparison metrics and Case-1B baseline. Recent Runs still showed B correctly, so the screen contradicted itself. The same path puts the wrong `validation_status` into the CSV header and the wrong `validation_assessment` and `comparison` into the JSON bundle. If A passed and B was `fail`, `insufficient_evidence` or `unvalidated`, B would show green. **This fails open, against Review E items 1, 5 and 7 and Review B item 9.** The 2R tests do not cover it. They guard stale *polling*, not a stale *comparison*. The Run Simulation button is not disabled while a comparison is in flight. | **Confirmed in the browser** (E§5) |
| F-M1 | Medium | `services.py:1550-1568` (compare passes `reference_quality_kind=ref_quality_kind`); `validation.py:266`, `:915` | A comparison erases the M-3 coarse-grid caveat from a canonical **reference** run. The assessment rebuilt during the comparison uses the comparison's reference kind (for example `validated_benchmark_subgrid`), not the run's own (`coarse_on_grid_cn`). Case-2B CN at 21³ (1.32% from the validated benchmark) and at 9³ (3.49%) lose the caveat "Coarse/on-grid Crank-Nicolson discretization…" and the "(Coarse Grid)" label once a comparison is run. Recent Runs then switches from amber "Reference (Coarse Grid)" to cyan "Reference Solver", because `OverviewDashboard.tsx:115` matches on the label. | Confirmed (E§4a) |
| F-M2 | Medium | `services.py:205-273` (`_read_canonical_evidence`) | The evidence cache is keyed only on `(metrics, eval_manifest, model.pt)` `mtime_ns`, and the JSON contents are not bound to any hash. I warmed the cache, wrote a gate-failing `metrics.json` (`heldout_residuals.pde = 1.0`) and restored its mtime: the catalogue and case detail kept reporting **validated / clean pass**. Bumping the mtime gives `fail`. A content change that keeps the mtime (restore from backup, `copy2`, `robocopy`, `rsync -t`, or an editor that preserves timestamps) is served stale. The brief told reviewers not to assume mtime invalidation is enough. The cache dict is also shared across threads without a lock. That is safe under the GIL (stale at worst, never partial), but it is undocumented. | Confirmed (E§2) |
| F-M3 | Medium | `validation.py:611`, `:686`, `:703` | The implementation report says `nt_levels[-1] == 401` is checked. In the code, `nt_verified_401` only changes a **label**. Evidence whose energy convergence stops at `nt_levels=[101]` (`converged: true`) still gives `pass` / validated. The gate value is meant to be the converged Nt=401 imbalance. | Confirmed (E§2) |
| F-M4 | Medium | `services.py:1349-1354` (`validated_benchmark_upsampled`), `validation.py:77-85` (`AUTHORITATIVE_REFERENCE_KINDS`), `:813` | For nt > 201 the Case-2B "validated benchmark" is the dt = 5 s CN interpolated linearly in time, and it is classed as authoritative. Near the t = 0 wall step that interpolation is off by **25 K**. Against a CN nt = 401 solve (same spatial handling), the reference's own error is 1.61%, about 4× the PINN's real error of 0.42%. The reported PINN error (1.09% at 21×21×401) is mostly reference error, yet it is written back to the job as authoritative, and a `fail` would be permanent. It stays under the 3% gate today, so no wrong verdict was observed. The 2R test (`test_l1…`) checks only the label and kind of the upsampled path, never its accuracy. | Confirmed (E§4b) |
| F-M5 | Medium | `validation.py` energy branch (`hist_du_max`, `effective_du`, around `:617-680`) | A missing ΔU baseline can't be told apart from Case-1B's legitimate null (Review A item 8), and losing it silently removes a required caveat. Deleting `delta_u_vs_ref_max_rel` from Case-2B removes the **3.11%** ΔU caveat; the catalogue shows `disclosed_limitations=[]` with the energy axis `pass`. For Case-1A the **5.92%** caveat disappears. In Case-0 a null ΔU passes silently. Cases with a `du_rel_diag_warn` gate should require the key. | Confirmed (E§2) |
| F-L1 | Low | `VisualisationSuite.tsx:92`, `:454`; `services.py:1673-1688` | The Results header and the exports show the *comparison-scope* assessment, not the stored job verdict. After a non-authoritative (coarse CN) comparison, a Case-0 or Case-1B run that is stored as `pass` (green in Recent Runs) shows amber `pass_with_limitations` in the header and exports it. This is the conservative direction, but the two views disagree. It is also the design that makes F-H1 possible. | Confirmed (E§4a) |
| F-L2 | Low | `core.py` `CheckpointCache.get` | The checkpoint cache is never invalidated. After an on-disk checkpoint replacement, runs keep the old in-memory model, and their evidence check reports `insufficient_evidence`, which is fail-closed. The catalogue meanwhile reports the new artifact's status until restart. The catalogue checks hashes only, not whether the checkpoint loads. | By code reading |
| F-L3 | Low | `validation.py:134-155`, `:385-399` | IC labelling. (a) When `ic_linf_K` exists, the label still says "(Hist RMSE Available)". No current metrics contain that key, so this is latent. (b) A t = 0 **RMSE** `measured_value` is shown beside an **L∞** `threshold`. The status is `not_run`, so no verdict follows, but it invites a misreading. (c) The Case-1A label hard-codes "8.47 K" whatever the value is. | Confirmed (E§1, catalogue output) |
| F-L4 | Low | `services.py:152`, `:1318-1321` | Each Case-2B job that is compared keeps the whole validated reference: 201×101×101 float64, about 16.4 MB. It is never released and not counted by `estimate_job_memory_mb`. With `max_stored_jobs=64`, that could reach about 1 GB. | By code reading |
| F-L5 | Low | `App.tsx:96-123` (`loadSimulationOutput`), `:55-74` (`loadBootstrap`) | `loadSimulationOutput` has no generation guard, so a slow `/results` for an older run can replace a newer run's view. The data shown is the older run's own, so this is not a validation contradiction. A failed `loadBootstrap` leaves the earlier (possibly green) catalogue badges on screen with only a banner. | By code reading |
| F-L6 | Low | `tests/test_package2r_remediation.py:416-460`, `tests/test_package2r_frontend.py` | Some tests encode implementation assumptions rather than independent expectations. The upsampling test asserts only strings, which is how F-M4 got through. No test covers comparison and run binding (F-H1), a comparison on a coarse reference run (F-M1), a same-mtime evidence replacement (F-M2), `nt_levels` (F-M3), or a missing ΔU baseline for a gated case (F-M5). | Confirmed |
| I-2 | Info | `tests/_e2e_support.py`, `test_api_routes_and_validation.py`, `test_parallel_training_and_benchmarks.py` | Tests that start subprocesses need `thermosim` importable through `PYTHONPATH` or an install. pytest's `pythonpath` setting doesn't reach child processes, so a plain `python -m pytest` fails 4 tests. This predates 2R. | Confirmed (E§7) |
| I-1 | Info | `services.py:740-745` | Still open from Package 2: a `wait_for_completion` timeout sets `cancel_event`, so it is reported as `cancelled`, not `simulation_timeout`. It is disclosed in the 2R implementation report. | Confirmed |

The earlier review's L-2 (far wall dropped on non-divisible grids) can't be reached through the API, because grid dimensions must be odd. It is now disclosed in the CSV (`far_boundary_dropped_*`). L-3 (interpolated IC/BC values ≤ 0.15 K) remains deferred, as disclosed.

## Assessment by review area

### A — evidence integrity: **mostly fixed; F-M2, F-M3, F-M5 remain**

| Item | Verdict |
|---|---|
| 1–6 Missing / malformed / mismatched / non-finite / mistyped evidence | **Pass.** Every case fails closed to `insufficient_evidence` (or `fail` for a real gate failure). No 0-substitution remains |
| 7 Cache invalidation | **Fail** (F-M2). Deletion and an mtime change invalidate; a content change with the same mtime does not |
| 8 Case-1B null vs missing ΔU | **Fail** (F-M5). The legitimate null is preserved, but a missing baseline in gated cases is not detected and their caveat disappears |
| 9–10 Axes fail closed; unavailable axis can't give a clean PASS | **Pass** for the required axes (BC, PDE, energy, comparison, IC after completion). One exception: the Nt=401 provenance claim isn't enforced (F-M3) |

### B — lifecycle and concurrency: **backend pass; frontend comparison binding fails (F-H1)**

| Item | Verdict |
|---|---|
| 1. No validation before success | Pass. The pre-execution flag is removed, and the job starts as `pending` |
| 2. Read-time derivation matches stored state | Pass (`services.py:1158-1194`) |
| 3. Cancellation vs final write-back | Pass. R1: a cancel arriving before the commit ends as `cancelled`, not validated |
| 4. A late worker can't overwrite a terminal state | Pass. `_check_abort` runs inside `_jobs_lock` before the commit. A queued cancel is final |
| 5. `_jobs_lock` covers compound transitions | Pass for status, commit, cancel and comparison write-back. Note: `job.status = "running"` at worker start (`services.py:758`) is set outside the lock. It is benign, because `future.cancel()` can't succeed once the worker has started |
| 6. No contradictory list/detail/status combinations | Pass on the API |
| 7. `/compare` can't overwrite newer state with stale data | Pass on the backend. Write-back is monotonic, and `fail` is sticky |
| 8. Concurrent comparisons | Pass. R3 gives the same final state in both orders |
| 9. Frontend generation guards | **Fail** (F-H1). Polling is guarded, `setComparison` is not. `loadSimulationOutput` is unguarded (F-L5) |
| 10. Recent Runs shows the authoritative status | Pass. It is refreshed from status, metadata and the comparison's `job_validation_*`. Exception: the coarse label is lost after a comparison (F-M1) |

### C — validation semantics: **pass with gaps**

- `scientifically_validated` has one meaning: true only for a completed or catalogued canonical PINN whose required evidence is all verified. Reference runs and Case-1C are always false.
- PINN thresholds are not applied to reference discretization error. Reference comparisons are `not_applicable`, and the "did not complete" text is gone.
- Case-1A and Case-2B keep their caveats with intact evidence; they lose them when the ΔU key is deleted (F-M5).
- Case-1B's null ΔU is preserved.
- Missing or non-finite values never pass.
- Precedence: `fail` outranks everything. Missing required axes give `insufficient_evidence`. Limitations give `pass_with_limitations`, never a clean `pass`. A failed axis can't be hidden.
- IC RMSE vs L∞ is labelled with some ambiguity (F-L3).
- Execution success, evidence completeness, validation, validation with limitations and reference quality are reported separately: the execution axis, `insufficient_evidence`, `pass`, `pass_with_limitations`, and `reference_quality_kind`.

### D — reference comparison and caching: **pass with F-M4, F-L4**

| Item | Verdict |
|---|---|
| Exact / subgrid / interpolated / coarse / analytical distinguished, with resolution and dt disclosed | Pass (`reference_config`: `ref_solve_nx`, `ref_solve_ny`, `ref_solve_nt`, `ref_solve_dt`, `interpolation_method`, `reference_kind`) |
| All 201 CN steps cached and mapped to the requested times | Pass. 51×51×21 is an aligned subgrid; nt = 9 is aligned; 31³ is interpolated. Exception: upsampling for nt > 201 (F-M4) |
| Cache identity, invalidation, partial results | Pass. The cache is per job and immutable once set, assigned atomically. Two concurrent first comparisons may both solve; the cost is duplicated work, not corrupt data |
| PINN field unmodified; metrics on consistent domains | Pass |
| Comparison quality doesn't affect execution success | Pass |

Reproduced values: 0.3163% (31³ interpolated) and 0.3405% (51×51×21 subgrid). The implementation report's figure of 0.3052% at 101³ is asserted to 1e-12 in the 2R test, which passes in the full suite.

### E — frontend fails closed: **fail** (F-H1)

- `catalogBadgeMeta`, `recentRunBadgeMeta`, `axisBadgeStyle` and `overallBadgeStyle` are exhaustive switches whose default is rose or neutral.
- Unknown, queued, running, cancelled and failed statuses never show green.
- A `pass` in Recent Runs also requires `completed && scientifically_validated`.
- Reference-only runs are labelled correctly, with the exception of F-M1.
- **However**, the Results header, axes and exports can show another run's green verdict (F-H1), so items 1, 5 and 7 fail in practice.

### F — CSV/JSON provenance: **pass** (inherits F-H1)

In both test runs (2D downsampled and 1D), every exported value, coordinate, stride, shape, frame index and time label matches the backend arrays exactly (E§6). Notes:
- Far-boundary flags are correct.
- Units are present.
- The JSON bundle carries `results`, which include `downsampled`, `original_shape` and the strides.
- No export claims to be full resolution.

The validation status written into exports comes from the comparison scope (F-L1), and it can be another run's (F-H1).

### G — regression and scope: **pass**

Full suite: **98 passed** in 230.3 s with `PYTHONPATH=src`. A first run without it failed 4 subprocess-based tests with `ModuleNotFoundError: thermosim`; that is environmental and predates 2R. Package 2 tests: 5/5. 2R remediation: 6/6. 2R frontend: 1/1. Existing E2E: 1/1. `tsc` clean; production build passes. See E§7. The six canonical cases are consistent. Physics, PINN, reference, parallel and experiments code is not modified. The PDF SHA-256 is unchanged. No git mutation was made (no commits, stashes or branch changes). Test quality gaps are in F-L6.

## Concurrency and scientific-integrity risks (summary)

- **Highest risk:** the asynchronous comparison response in the browser (F-H1). This is where a validation verdict can be attributed to the wrong run.
- **Backend concurrency:** sound under every race I forced.
- **Evidence caching:** fails closed on structural damage, but not on a same-mtime content swap (F-M2).
- **Numerics:** the upsampled reference (F-M4) is the one place where a reference labelled authoritative is less accurate than the model it judges.

## Claims not independently verified

- CUDA execution paths. Backend probes ran on CPU. The browser runs used the UI default device (`auto` → CUDA) without checking parity.
- Whether a JSON download made in the F-H1 race state contains the wrong assessment. I confirmed this by reading the code (`VisualisationSuite.tsx:454-476`), not by downloading one.
- Memory growth (F-L4), estimated rather than measured.
- The 2R report's "≤ 0.025% at 31³ vs 301³" figure. It is asserted in the 2R test, which passed in the full suite, and it matches my earlier Package 2 measurement of 0.0236%. I did not recompute it here.
- Clean-machine reproducibility. Not tested.

## Remediation plan for the implementation agent

1. **F-H1 (blocking).**
   - In `handleRunComparison`, take the run's id at request time and apply `setComparison` only if `results?.simulation_id` still equals it, using a functional update or a request-generation ref like `pollGenRef`.
   - Clear the comparison whenever `results` changes; `loadSimulationOutput` already does `setComparison(null)`. Ignore late comparisons.
   - In `VisualisationSuite`, drop the comparison when `comparison.simulation_id !== results.simulation_id`.
   - Take the header, CSV and JSON validation status from the **stored job verdict** (`metadata.validation_assessment`, updated from `job_validation_*`). Show the comparison-scope assessment separately and label it as such; this also fixes F-L1.
   - Add a Playwright regression test: hold `/compare` for run A, load run B, release, and assert B's badge, axes and the CSV/JSON status are B's.
2. **F-M1.** In `compare_with_reference`, pass the run's own reference kind (`job.reference_quality_kind`) to `build_validation_assessment` for reference-mode runs. Pass the comparison's kind through a separate parameter used only by the comparison axis. Test: run Case-2B CN at 21³, compare, and check the stored label still contains "Coarse Grid" and the caveat is still present.
3. **F-M2.**
   - Bind the evidence to its content. Re-read and hash `metrics.json` and `eval_manifest.json` on every call (about 2 KB each), or key the cache on `(size, mtime_ns, sha256)`.
   - Keep only the `model.pt` hash cached, keyed on `(size, mtime_ns, ctime_ns)`.
   - Put a lock around the cache.
   - Test: change the content, restore the mtime, and expect a re-evaluation.
4. **F-M3.** Require `nt_levels[-1] == 401` (or the case's configured refinement target) for a canonical energy pass. Otherwise return `insufficient_evidence`. Add a test.
5. **F-M4.** For nt > 201, either solve CN at the requested nt (cache it per job), or classify upsampled references as non-authoritative. If non-authoritative: no write-back, and a disclosed caveat giving the measured temporal-interpolation error. Add an accuracy test against CN nt = 401.
6. **F-M5.** For cases whose `du_rel_diag_warn` is set (all except Case-1B), require a finite `delta_u_vs_ref_max_rel`. Otherwise return `insufficient_evidence`, or add an explicit "ΔU baseline unavailable" limitation. Keep Case-1B's legitimate null. Add tests for both.
7. **Low findings (optional in this pass).**
   - F-L2: invalidate `CheckpointCache` on SHA or mtime change.
   - F-L3: label RMSE as RMSE and drop the L∞ threshold from that axis; derive the Case-1A label from the value.
   - F-L4: drop `validated_2b_ref_cache` on eviction, or share one cache per process.
   - F-L5: guard `loadSimulationOutput` with the generation ref.
   - F-L6: add the tests named above.
8. Re-run this review's probes (E§2–E§6) and the full suite.

## Commit-safety decision

**FAIL. Package 2 + 2R is not safe to commit.** F-H1 must be fixed and re-reviewed. F-M1 to F-M5 should be fixed in the same pass, because they touch the same validation-state code. The Low findings do not block committing. I made no commits, did not start Package 3, and modified no implementation, test, configuration or report files other than the two deliverables.
