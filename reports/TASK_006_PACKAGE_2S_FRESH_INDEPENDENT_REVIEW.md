# TASK 006 — Package 2S Fresh Independent Adversarial Review

**Reviewer:** independent principal reviewer. I did not implement Package 2, 2R or 2S.
**Date:** 2026-12-15
**Scope:** the complete combined working-tree diff against `17f40a4` (Package 1 commit), covering Package 2 + 2R + 2S. This is not just the latest 2S delta.
**Evidence:** `reports/TASK_006_PACKAGE_2S_INDEPENDENT_EVIDENCE.md`. Probes and logs are in `C:\Users\Subodh\AppData\Local\Temp\claude\s\575115057217\scratchpad\review_2s\`.

## Verdict: **PASS WITH CONDITIONS**

There are no Critical or High findings, so nothing blocks commit on severity. The previous High (F-H1, cross-run comparison contamination) no longer reproduces under deterministic browser delays in any of four scenarios, and the exported CSV and JSON contents are correct.

Two new Medium findings remain, plus Lows.
- **N-M1** is a checkpoint hash-vs-load TOCTOU. It can produce a persistently mislabeled "validated" run.
- **N-M2** is a 401-step energy-refinement gate that checks labels but not the numerical refinement the specification requires.

Both are integrity gaps that need a concurrent writer or malformed evidence to trigger. They do not affect the current canonical artifacts, which I re-checked independently. They should be fixed, or explicitly accepted with a recorded risk, before this package is committed.

| ID | Severity | Title |
|---|---|---|
| N-M1 | Medium | `CheckpointCache.get` hashes `model.pt` bytes but loads a separate disk read (TOCTOU), so a wrong model is cached under the canonical SHA |
| N-M2 | Medium | The 401-step gate does not verify numerical refinement: it trusts `converged`, accepts `[3,401]` and `[400,401]`, and ignores `max_imbalance` disagreement |
| L-1 | Low | `metrics.json` is not bound to the checkpoint or eval manifest by hash |
| L-2 | Low | A case-detail fetch error keeps the previous case's `caseDetail` |
| L-3 | Low | The Recent-runs row of an abandoned results load shows placeholder architecture "reference" / device "auto" |
| L-4 | Low | The F-M4 test's "independent truth" uses the same `solve_reference`; the implementation report's "0 K wall-step distortion" claim is overstated |
| I-1 | Info | Duplicate concurrent high-nt CN solves are possible (computed outside the lock) |
| I-2 | Info | `expected_simulation_id` is optional server-side (backwards compatible); the frontend always sends it |

---

## Findings

### N-M1 (Medium): checkpoint hash-vs-load TOCTOU in `CheckpointCache.get`

**Where:**
- `src/thermosim/backend/core.py`, `CheckpointCache.get`: line 150 hashes `pt_path.read_bytes()`; line 166 calls `load_pinn_checkpoint(cdir, …)`.
- `load_pinn_checkpoint` then re-opens `cdir / "model.pt"` (`src/thermosim/pinn/model.py:300`).

**Defect:** the SHA recorded in `CachedCheckpoint.checkpoint_sha256` belongs to one read of the file, and the weights come from a second, independent read.

If `model.pt` changes between the two reads, the entry pairs the canonical SHA with different weights. If the bytes are later restored (A→B→A, for example a promotion script that writes and then reverts, or a sync tool), every later `get` hashes the canonical bytes, matches the stale entry, and never evicts it. Runs then report the canonical SHA and `pass`/`scientifically_validated=True` while executing other weights, until the process restarts.

**Reproduction:** `probe_cache.py` monkeypatches `core.load_pinn_checkpoint` to simulate an external writer. It writes the ablation `model.pt` before the original loader runs and restores the canonical bytes afterwards.
```
TOCTOU run: completed pass True | claimed sha ad97c249596f | field == canonical: False | max|dT| vs canonical = 1.129e-03
next run, no interference, canonical bytes on disk: pass True | field == canonical: False | equals TOCTOU model: True
```
In the non-ABA case (A→B, left as B) only the single in-flight run is mislabeled, because the next `get` sees a hash mismatch and evicts.

**Why Medium and not High:**
- It needs a write to `model.pt` concurrent with a cache-miss load. The window is milliseconds.
- The canonical outputs are not written by the server.

It does, however, defeat exactly the property that the F-L2 remediation claims ("verifies model.pt SHA under lock"), and the failure is silent and persistent.

**Fix direction:** load from the same bytes that were hashed, e.g. `torch.load(io.BytesIO(pt_bytes))` through a loader that accepts bytes. Alternatively, re-hash after loading and retry or fail if the hash changed. Add a regression test for the swap-during-load case. The existing `test_fm2_fl2_…` test only covers replacement between requests.

### N-M2 (Medium): the 401-step refinement gate checks labels, not refinement

**Where:** `src/thermosim/backend/validation.py`, `build_validation_assessment`, energy branch, lines 615–637:
- `conv_flag`: line 616
- `nt_verified_401`: lines 628–635
- `hist_eps = raw_hist_eps if conv_flag is True`: line 637

**Requirement:**
- `docs/validation/MATHEMATICAL_SPECIFICATION.md:151` (ADR-020): ε_E "is computed at N_t = 201 and N_t = 401 … The N_t = 401 value is the gated value, and it counts only if the two agree within max(10% relative, 0.1 pp)."
- The producer, `audit_pinn_energy_convergence` (`src/thermosim/pinn/evaluate.py`), implements exactly that rule.

**Defect:** the gate accepts any strictly increasing int list that ends at 401, takes the self-reported `converged: true` at face value, and uses `gated_value` without checking it against the data. Specifically it does not:
- require a 201 level;
- recompute agreement from `max_imbalance` using the spec tolerances;
- require `gated_value == max_imbalance[-1]`;
- require `max_imbalance` to be present at all;
- reject a self-declared `rel_tol`.

**Reproduction:** `probe_refine.py` edits only `energy_convergence` in a scratch Case-0. Every one of these variants is `validated=True status=pass energy=pass`:
- `max_imbalance` with 201 vs 401 differing 9× (`converged: true`, `gated 0.009`);
- `gated_value ≠ max_imbalance[-1]`;
- `max_imbalance` absent;
- `nt_levels=[3,401]`;
- `nt_levels=[400,401]`;
- `rel_tol=10.0`.

Missing evidence fails closed correctly: no 401 level, a single level, `converged` absent or a string, a non-finite or null gated value.

**Impact today:** none on the shipped artifacts. I recomputed the spec rule from all five canonical `metrics.json` files: each has `[101,201,401]`, rule satisfied, `gated == max_imbalance[-1]`. The finding means F-M3 is only partly resolved: the check is structural, and inconsistent evidence fails open.

**Fix direction:**
- Require 201 and 401 in `nt_levels`, `max_imbalance` present with matching length, and `gated_value == max_imbalance[idx(401)]`.
- Recompute `|v401 − v201| ≤ max(0.10·v401, 1e-3)` with fixed constants, not the file's `rel_tol`/`abs_tol`. Treat a mismatch with `converged` as `insufficient_evidence` or `fail`.
- Add these variants to `test_fm3_401_step_refinement_enforcement`.

### L-1 (Low): `metrics.json` is not bound to the evaluated checkpoint

`_read_canonical_evidence` (`services.py:208–296`) binds `eval_manifest.checkpoint_sha256` to `model.pt`. However, `metrics.json` carries no checkpoint SHA, and the manifest does not hash it. Any `metrics.json` placed next to a matching model/manifest pair is accepted as that checkpoint's evidence. This is a provenance gap in the threat model "local artifacts are trusted"; it is not exploitable remotely. Consider recording `sha256(metrics.json)` in `eval_manifest.json` at evaluation time.

### L-2 (Low): stale `caseDetail` after a failed case-detail fetch

`frontend/src/App.tsx:111–124`. On error the effect sets only the banner. The previous case's `caseDetail` stays in place, along with its units, `checkpoint_available`, "Use Validated Grid" resolution and description, while `selectedCaseId` names the new case. `SimulationWorkspace` gates part of its UI on `caseDetail.case_id === selectedCaseId` (line 166) but not all of it (lines 171–178, 254, 479–488, 512, 647–660). The backend still validates the submission, so this is display and form-default inconsistency, not a wrong verdict. Fix: `setCaseDetail(null)` on case change or on error.

### L-3 (Low): placeholder Recent-runs row after an abandoned results load

In race scenario A3, run `4aea1ceb…` (a Case-1B `pinn_pretrained` run whose `/results` was superseded) shows architecture "reference" and device "auto" in Recent runs, because the row is only enriched on a successful results load. Its verdict is correct, but the architecture label is misleading. Show "—" until results metadata arrives.

### L-4 (Low): F-M4 test independence and a report wording issue

- `tests/test_package2s_remediation.py:326` compares the high-nt reference against `truth401_sub` computed with the same `solve_reference`. This proves wiring and exact time alignment, not accuracy.
- The 2S implementation report says the new path has "0 K wall-step distortion". The interpolation smear is gone, but CN start-up error next to the wall is ≈2.6 K at the first step (nt=401 vs a CN nt=1201 self-convergence check). It is ≈3.0 K for the *validated* nt=201 benchmark at t=5 s, and both decay to ≤0.07 K by 50 s. The API limitation text is accurate; only the report wording overstates the accuracy.
- Suggest a self-convergence assertion (for example against nt=1201 at t ≥ 10 s) and correcting the wording.

### I-1 (Info): duplicate high-nt solves

`_resolve_validated_case2b_reference` computes `solve_reference` outside `_validated_2b_lock` (`services.py:1364–1374`). Concurrent first requests for the same nt solve twice. The insert is locked and the arrays are read-only, so this costs ≤1.4 s of CPU and has no correctness impact. Memory is bounded: 2 high-nt slots of ≤ ~33 MB each at `max_time_steps=401`, plus the validated entry.

### I-2 (Info): `expected_simulation_id` is optional

`schemas.py:386` and `services.py:1476–1480` return 409 on mismatch. Omitting the field is allowed for backwards compatibility. The frontend always sends it, and the path id remains authoritative, so this is defence in depth only.

---

## Section results

### A. Reproducing the previous High (F-H1)

**Resolved.** I ran four deterministic Playwright scenarios with held routes, each followed by downloading and parsing the CSV and JSON exports (evidence §A/F):
- cross-case: Case-1B clean pass, then Case-0;
- same case with two sim IDs: Case-1B nt=201, then nt=21;
- a delayed `/results` released after the next run is displayed;
- a second compare on the same run while the first is in flight (the UI blocks it).

In every scenario the displayed sim ID, badge, 8-axis panel, Compare tab, CSV header (`case_id`, `simulation_id`, `validation_status`, `reference_solver`, `reference_quality_kind`) and JSON (`provenance.case_id`, `results.simulation_id`, `validation_assessment.overall_status`, `comparison`) all belong to the displayed run. A's late compare is discarded, B's Compare tab stays empty, and `comparison` is `null` in B's export.

### B. Evidence cache integrity

**Resolved for metrics and the eval manifest; N-M1 is open for `model.pt`.**

Correct behaviour in every case tested:
- same-size and different-size replacement with the mtime preserved;
- delete and recreate;
- corrupt→valid and valid→corrupt;
- swapping in foreign metrics;
- replacing the checkpoint with timestamps preserved, for both the catalogue and the run path.

Under concurrent reads while flipping files (4 readers, 1 writer, 4 s, about 11k reads), every read returned the content it hashed and there were no mixed dicts.

The lock boundary is sound: bytes are read once, keyed, and parsed from those same bytes. The cross-file reads are not one snapshot, but a mismatch fails closed. The hashing-vs-load TOCTOU exists in `CheckpointCache` (N-M1), not in the evidence cache.

### C. 401-step refinement

- **Why 401:** ADR-020 and `MATHEMATICAL_SPECIFICATION.md:151` require the gate at N_t=401, valid only if N_t=201 and N_t=401 agree within max(10%, 0.1 pp).
- **Evidence:** `metrics.json → energy_convergence` from `run_validation_suite.py` (`nt_levels=(101,201,401)`). All five canonical cases contain the levels and satisfy the rule; I recomputed it.
- **Numerical refinement check:** **No** (N-M2).
- **Missing refinement:** fails closed.
- **Ambiguity:**
  - The implementation accepts levels that do not include 201, which contradicts the spec.
  - The spec's 0.1 pp floor (`abs_tol=1e-3`) is not enforced by the consumer.

### D. Case-2B high-nt reference

**Resolved, with one wording issue (L-4).**
- For nt>201 the reference is an exact-time CN solve at 101×101×nt with Rannacher start-up.
- The IC slice is identical across nt, and the wall is exactly 350 K from the first step.
- Spatial sub-sampling is exact where aligned.
- I tested nt=201, 203 (dt=4.9505 s), 301 (3.3333 s) and 401 (2.5 s).
- Accuracy matches or beats the validated nt=201 benchmark at every shared time.
- I saw no instability.
- Cost is 0.3–1.4 s per solve, with a bounded cache.
- The non-authoritative results never altered the stored assessment, status or `scientifically_validated`.
- The PINN field is bit-identical (SHA-256) before and after every compare.
- For nt≤201, interpolation is refused when t[1] < 5 s.

### E. Semantics

**Resolved.**
- Coarse caveats persist across repeated compares: Case-2B reference runs keep `lim=1`, and coarse CN compares never touch the stored verdict.
- Non-authoritative compares never upgrade: compare-scope is `warning`, and the stored verdict is unchanged.
- Missing required ΔU gives `insufficient_evidence`, while Case-1B's null ΔU stays `pass`.
- Reference-only runs (Case-1C, Case-2B reference) are never validated, and Case-1C `pinn_pretrained` is rejected with 422.
- Cancelled runs are never validated: R1 and R4 give `fail`, and metadata returns 409.
- Two concurrent compares are monotonic: the final verdict is `fail` in both orders.
- Historical scope is labelled (`historical_vs_live_note`, "Live Pending", "audited at 101x201").
- The API status, metadata and compare `job_*` fields agree.

### F. Frontend races and exports

**Resolved; L-2 and L-3 are open.**
- Every compare and results response is checked against an immutable sim identity: the captured `simId`, the response `simulation_id`, and `activeResultSimIdRef`.
- Generation counters (`compareGenRef`, `loadGenRef`, `pollGenRef`, `bootstrapGenRef`) back up AbortController.
- All state setters, including `setRecentRuns`, `setResults` and `finally`, are guarded.
- The CSV and JSON exports use the displayed run's stored assessment, and re-scope the comparison by sim ID inside `buildFrameCsvContent`.
- Switching runs invalidates comparison state at load start and at load success.
- Errors fail closed: a stale or aborted response is ignored, and a bootstrap failure clears the catalogue.

### G. Regression

**All green.** I ran each group sequentially and independently, then the full suite with no concurrent probes (evidence §G):

| Group | Result |
|---|---|
| Package 2 | 5 passed |
| 2R | 7 passed |
| 2S backend | 6 passed |
| 2S frontend | 1 passed |
| Existing E2E | 1 passed |
| Full suite | **105 passed** in 562.9 s |
| `tsc --noEmit` | rc 0 |
| `vite build` (scratch outDir) | rc 0 |

The tests pass, but they do not cover N-M1 or N-M2 (see L-4 and evidence §G).

### H. Scope and governance

- **Repository state:** no protected module, experiment baseline or doc changed. The PDF SHA is unchanged. HEAD and branch are unchanged, and there are no unexpected files.
- **Test changes:**
  - `tests/test_frontend_e2e.py`: assertions were strengthened, not weakened.
  - `tests/test_package2r_remediation.py:443`: one F-M4 assertion was updated to the new reference kind. This is disclosed in the 2S plan.
- **Prior findings:** status of every Package 2 and 2R finding in the combined diff.

| Finding | Status |
|---|---|
| P2 H-1 missing evidence passes | Resolved (31-variant matrix → insufficient or fail) |
| P2 H-2 incomplete runs validated | Resolved (R1/R4 cancelled → fail, metadata 409) |
| 2R F-H1 cross-run contamination | Resolved (§A) |
| 2R F-M1 coarse caveat erased | Resolved |
| 2R F-M2 mtime-only cache | Resolved (content-addressed) |
| 2R F-M3 401 not enforced | **Partially resolved**: structural only (N-M2) |
| 2R F-M4 upsampled reference authoritative | Resolved |
| 2R F-M5 missing ΔU drops caveats | Resolved |
| 2R F-L1 header/compare verdict conflation | Resolved (stored verdict in header, CSV, JSON; separate "Comparison-Scope Assessment") |
| 2R F-L2 checkpoint cache staleness | **Partially resolved**: between-request replacement fixed; TOCTOU open (N-M1) |
| 2R F-L3 labels | Resolved ("Hist RMSE Available" / "Hist L_inf Available", `validation.py:387–391`) |
| 2R F-L4 per-job reference cache | Resolved (shared, bounded) |
| 2R F-L5 results/bootstrap races | Resolved (§A3) |
| 2R F-L6 tests | Resolved (`test_package2s_*`; see L-4 on independence) |

The three original 2S architecture-challenge blockers are all addressed explicitly:
1. **Axis 7 uses the comparison's reference kind.** `validation.py:787–792` sets `eff_ref_kind = comparison_reference_quality_kind or …`, and the run's own kind still drives the M-3 caveat. Verified in probe_b1: a coarse compare on a pass run gives compare-scope `warning`, and the stored verdict stays `pass`.
2. **The stored panel refreshes after a same-run compare.** `App.tsx:368` uses `cmp.job_validation_assessment`, which `services.py:1806` populates. Verified in browser scenario A4: the panel shows "Reference Comparison Compliant" after the compare.
3. **The non-authoritative warning is mirrored into `CompareResponse.limitations`.** `services.py:1609–1611`. Verified for nt=203, 301 and 401 ("limitation mirrored=True").

---

## Conditions for commit

1. Fix N-M1, or record it as an accepted risk with an operational control ("never replace `model.pt` while the backend is running").
2. Fix N-M2 so the consumer enforces the ADR-020 rule numerically, with regression tests.
3. The Lows may be deferred, but should be logged in `TASK_006_GAP_AND_RISK_REGISTER.md`.

I did not modify any implementation, test, configuration or Git state, and I did not start Package 3.
