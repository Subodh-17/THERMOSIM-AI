# TASK 006 — Package 2S Independent Adversarial Review: Evidence

**Companion to:** `reports/TASK_006_PACKAGE_2S_FRESH_INDEPENDENT_REVIEW.md`
**Reviewer:** independent principal reviewer. I did not implement Package 2, 2R or 2S.
**Review date:** 2026-12-15
**Workspace:** `F:\wce 2027 thermosim AI`, branch `master`, HEAD `17f40a498bea2a4e776cf219288caa1631394e9d` (unchanged throughout)
**Baseline for the combined diff:** `17f40a4` (Package 1 commit). Package 2, 2R and 2S are uncommitted working-tree changes.
**Environment:** Windows 11 (10.0.26300), Python 3.11 (`C:\Users\Subodh\AppData\Local\Programs\Python\Python311`), Playwright with Edge channel `msedge` (headless), Node/Vite from `frontend/`. Probes ran with `PYTHONPATH=src` from the repository root.
**Scratch location** (all probes, logs, copies; nothing under the repository was written except these two reports):
`C:\Users\Subodh\AppData\Local\Temp\claude\s\575115057217\scratchpad\review_2s\`

Every probe that mutated evidence used a scratch copy of `experiments/pinn/outputs/<case>/{metrics.json, eval_manifest.json, manifest.json, model.pt}` passed in through `BackendSettings(outputs_dir=...)`. No canonical output file was opened for writing.

---

## 0. Inventory

| Item | Value |
|---|---|
| Tracked files changed vs `17f40a4` | 13 (+2049 / −304) |
| New untracked source | `src/thermosim/backend/validation.py` (1073 lines) |
| New untracked tests | `test_package2_scientific_integrity.py` (5 tests), `test_package2r_remediation.py` (6), `test_package2r_frontend.py` (1), `test_package2s_remediation.py` (6), `test_package2s_frontend.py` (1) |
| Test files changed vs baseline | `tests/test_frontend_e2e.py` (+35/−2; assertions strengthened, none removed or weakened) |
| `tests/_e2e_support.py` (Package 1 infra) | **unchanged** vs `17f40a4` |
| Protected modules (`src/thermosim/{pinn,physics,reference,parallel}`, `experiments/`, `docs/`) | **no diff** vs `17f40a4` |
| PDF `WCE_Hackathon_2027_PS3.pdf` SHA-256 | `7011a8e7fc28b11e97426488b4785c0573d0dce86ccd58a3bd3d43033b7a35cf` (matches value recorded in earlier reports) |
| 2R test modified during 2S | `tests/test_package2r_remediation.py` (mtime 17:02, after 2R review at 16:25). Change: the F-M4 assertion now expects `non_authoritative_high_nt_cn` (line 443). Disclosed in the 2S plan (lines 99 and 139). It is a semantic update, not a weakening. |

File mtimes, which order the work:

```
16:25:29 reports/TASK_006_PACKAGE_2R_FRESH_INDEPENDENT_REVIEW.md   (my 2R review)
16:57:19 reports/TASK_006_PACKAGE_2S_REMEDIATION_PLAN.md
16:59–17:02 schemas.py, core.py, validation.py, services.py, App.tsx, VisualisationSuite.tsx, test_package2r_remediation.py
17:10:48 tests/test_package2s_remediation.py
17:15:40 tests/test_package2s_frontend.py
17:31:06 2S implementation/test/evidence reports
```

---

## A / F. Browser race reproduction (previous High F-H1) and exports

**Probe:** `review_2s/probe_race.py`. It uses async Playwright with an isolated uvicorn backend and a Vite dev server, both through `tests/_e2e_support.ManagedProcess`. The output is `review_2s/race.json`.

Delays are deterministic. `page.route()` holds the first matching request on an `asyncio.Event` until the probe releases it. After each scenario the probe snapshots the badge, the 8-axis panel, the Compare tab, and the downloaded **CSV** (`Export Frame`) and **JSON** (`Export Full JSON`). It parses the contents of both files.

| Scenario | Steps | Displayed sim / badge after release | CSV header | JSON export | Verdict |
|---|---|---|---|---|---|
| A1 cross-case | Run A = Case-1B nt=201 (clean pass, sim `bd564583…`) → compare held → run B = Case-0 default (sim `a419fb66…`) → release A's compare, wait 4 s | `a419fb66…`, "Canonical Gates Passed (With Disclosed Limitations)". Compare tab empty ("Click Run Reference Comparison…"). | `case_id=Case-0, simulation_id=a419fb66…`, `validation_status=pass_with_limitations`, `reference_solver="none"` | `provenance.case_id=Case-0`, `results.simulation_id=a419fb66…`, `validation_assessment=pass_with_limitations`, `comparison=null` | ✔ no contamination |
| A2 same case, two sim IDs | Run A = Case-1B nt=201 (`5f850a4c…`) → compare held → run B = Case-1B nt=21 (`4b41c34d…`) → release | `4b41c34d…`, caveats badge. Compare tab empty. | `case_id=Case-1B, simulation_id=4b41c34d…`, `pass_with_limitations`, `original_grid=101x21` | `results.simulation_id=4b41c34d…`, `comparison=null` | ✔ |
| A3 delayed `/results` | Run A = Case-1B nt=201 with `/results` held → run B = Case-0 (`bedbdfae…`) displays → release A's results | `bedbdfae…` Case-0, caveats badge | `case_id=Case-0, simulation_id=bedbdfae…` | `results.simulation_id=bedbdfae…` | ✔ stale results discarded |
| A4 same run, second compare while first in flight | Case-0 nt=201 → compare held → attempt a second compare | The "Run Reference Comparison" button is replaced by a disabled "Comparing..." (count 0), so a second request cannot be issued. After release: `f746274a…` "Canonical Validated", analytical_exact 0.0476 %. | `validation_status=pass`, `reference_quality_kind=analytical_exact` | `comparison.simulation_id=f746274a…` (same run) | ✔ |

The Recent-runs table after the probe is consistent: each row has its own verdict, and no row took a verdict from another run. One cosmetic quirk: the run whose `/results` was abandoned in A3 (`4aea1ceb…`) shows architecture "reference" and device "auto", because the row is only enriched on a successful results load. See L-3 in the review.

Note: the probe's `A_leaked` field is a defect in the probe, not the product. It searched the snapshot dict after the A id had been stored in it, so it was always `true`. The displayed id, the CSV and the JSON fields above are the authoritative checks, and all of them reference B.

**Code inspection** (`frontend/src/App.tsx`):
- `invalidateComparison` (54–63) bumps `compareGenRef`, clears `compareRunIdRef`, aborts, and clears `comparison`. It is called on every load start and load success (`loadSimulationOutput`, 127–183) and on submit.
- `handleRunComparison` (325–404) captures `simId` and `myCompareGen` and sends `expected_simulation_id`. `isStaleCompare` checks the generation, `compareRunIdRef`, `activeResultSimIdRef` and the response `simulation_id`. Every setter (`setComparison`, `setRecentRuns`, `setResults`) is guarded, and `finally` respects staleness. AbortController is therefore **not** the only protection.
- `VisualisationSuite.tsx:189` sets `activeComparison = comparison.simulation_id === results.simulation_id ? comparison : null`. `buildFrameCsvContent` (80–) re-scopes independently (line 93) and takes `validation_status` and `label` from the **stored** `metadata.validation_assessment`, not from the compare-scope assessment.
- Backend `services.py:1476–1480`: `expected_simulation_id` ≠ path → 409 `simulation_id_mismatch`. Probe `probe_highnt.py` confirmed `409 simulation_id_mismatch`.
- `loadBootstrap` has a generation guard and clears the catalogue on error. The separate `selectedCaseId` effect (`App.tsx:111–124`) uses a `cancelled` flag, but on error it keeps the previous `caseDetail` (see L-2).

---

## B. Evidence and checkpoint cache integrity

**Probe:** `review_2s/probe_cache.py`. Log: `review_2s/probe_cache.log`. Run on a scratch Case-0 copy.

```
baseline (warm cache)                                     list=True /pass                  detail=pass
   same-size? True mtime preserved? True
same-size replacement, mtime unchanged (pde=1.3e6)        list=False/fail                  detail=fail
restored original, mtime unchanged                        list=True /pass                  detail=pass
different-size replacement (pde=1.0), mtime unchanged     list=False/fail                  detail=fail
metrics deleted                                           list=False/insufficient_evidence detail=insufficient_evidence
metrics recreated (valid)                                 list=True /pass                  detail=pass
valid -> corrupt (truncated)                              list=False/insufficient_evidence detail=insufficient_evidence
corrupt -> valid                                          list=True /pass                  detail=pass
metrics.json swapped for ablation Case-0 metrics          list=False/insufficient_evidence detail=insufficient_evidence
fresh baseline                                            list=True /pass                  detail=pass
   run before swap: pass True
model.pt replaced (ablation), mtime preserved             list=False/insufficient_evidence detail=insufficient_evidence
   run after swap: completed insufficient_evidence False | field differs from canonical: True
TOCTOU run: completed pass True | claimed sha ad97c249596f | field == canonical: False | max|dT| vs canonical = 1.129e-03
next run, no interference, canonical bytes on disk: pass True | field == canonical: False | equals TOCTOU model: True
concurrent reads: 11199 values seen: [1.3071132091960812e-06, 1307113.2091960812] (each read returns the content it hashed; no mixed/partial dicts)
```

**Probe:** `review_2s/probe_a.py`, the 2R evidence-mutation matrix rerun on 2S code. Log: `review_2s/probe_a.log`. All 31 malformed/missing/tampered variants give `insufficient_evidence` or `fail`; none pass. The same-mtime content replacement is detected. Case-1B with a legitimately null ΔU stays `pass`. Case-0 with ΔU null or absent gives `insufficient_evidence`.

**TOCTOU construction** (N-M1). `core.load_pinn_checkpoint` is monkeypatched to simulate an external writer:
1. Before the original loader runs, it writes the ablation `model.pt` into the case dir.
2. After loading, it restores the canonical bytes.

This reproduces a writer acting between `CheckpointCache.get` hashing `model.pt` (`core.py:150`) and `load_pinn_checkpoint` re-reading it from disk (`core.py:166` → `pinn/model.py:300`). The cache stores `{checkpoint_sha256 = canonical, model = ablation weights}`. On every later `get`, the on-disk bytes hash to the canonical SHA again, so the entry is never evicted. Runs keep reporting `pass` and `scientifically_validated=True` with the canonical SHA while they execute different weights (max |ΔT| = 1.13e-3 in dimensionless Case-0).

**Lock boundaries** (`services.py:208–296`):
- File bytes are read **outside** `_evidence_lock`. The content key `(len, sha256)` is computed from those exact bytes, and parsing happens under the lock from the same bytes. The returned dict therefore always corresponds to the bytes hashed; the concurrency probe saw no mixed dicts.
- `model.pt`, `metrics.json` and `eval_manifest.json` are three separate reads. They are not a cross-file snapshot, but each is internally consistent, and a mismatch between `eval_manifest.checkpoint_sha256` and the model SHA fails closed.

---

## C. 401-step refinement provenance

**Where 401 comes from:**
- `docs/validation/MATHEMATICAL_SPECIFICATION.md:151`: max_t ε_E "is computed at N_t = 201 and N_t = 401 … The N_t = 401 value is the gated value, and it counts only if the two agree within max(10% relative, 0.1 pp)."
- ADR-020, referenced in `experiments/pinn/run_validation_suite.py:73–74`: `audit_pinn_energy_convergence(model, prob, nt_levels=(101, 201, 401))`.
- Requirements traceability `REQ-3.3-MH-04` (gate "evaluated at converged N_t=401 (ADR-020)").
- `src/thermosim/pinn/evaluate.py` `audit_pinn_energy_convergence`: `rel_tol=0.10`, `abs_tol=1e-3`, `converged = |v[-1]-v[-2]| <= max(rel_tol*v[-1], abs_tol)`, `gated_value = v[-1]`.

**Canonical evidence contains the levels** (recomputed independently from each `metrics.json`):

| Case | nt_levels | max_imbalance | gated | converged | re-check of the spec rule | gated == mi[-1] |
|---|---|---|---|---|---|---|
| Case-0 | [101,201,401] | 0.00015, 0.00017, 0.00017 | 0.000168 | True | True | True |
| Case-1A | [101,201,401] | 0.00697, 0.00697, 0.00719 | 0.007192 | True | True | True |
| Case-1B | [101,201,401] | 0.00002, 0.00002, 0.00002 | 1.8e-05 | True | True | True |
| Case-2A | [101,201,401] | 0.00028, 0.00036, 0.00040 | 0.0004 | True | True | True |
| Case-2B | [101,201,401] | 0.00398, 0.00418, 0.00419 | 0.004188 | True | True | True |

**Does validation check numerical refinement?** Probe: `review_2s/probe_refine.py`, which edits only `energy_convergence` in a scratch Case-0 `metrics.json`.

```
canonical (unchanged)                                 validated=True  status=pass                  energy=pass
201 vs 401 disagree 9x, converged=true, gated=0.009   validated=True  status=pass                  energy=pass
gated_value != max_imbalance[-1]                      validated=True  status=pass                  energy=pass
max_imbalance key absent                              validated=True  status=pass                  energy=pass
nt_levels=[3, 401] (no 201 level)                     validated=True  status=pass                  energy=pass
nt_levels=[400, 401]                                  validated=True  status=pass                  energy=pass
nt_levels=[201, 401.0] (float)                        validated=False status=insufficient_evidence energy=insufficient_evidence
nt_levels=[101, 201] (no 401)                         validated=False status=insufficient_evidence energy=insufficient_evidence
nt_levels=[401] (single)                              validated=False status=insufficient_evidence energy=insufficient_evidence
converged absent                                      validated=False status=insufficient_evidence energy=insufficient_evidence
rel_tol=10.0 (self-declared tolerance)                validated=True  status=pass                  energy=pass
```

Missing refinement fails closed: absent levels, no 401, a single level, `converged` absent or non-bool, or a non-finite gated value. Numerically inconsistent refinement does **not** fail closed. See N-M2 (`validation.py:615–637`).

---

## D. Case-2B high-nt reference

**Probe:** `review_2s/probe_highnt.py`, scratch Case-2B copy, PINN runs at 21×21×nt on CPU. Each row compares with `reference_solver=auto` and `expected_simulation_id`.

```
nt=201: compare 0.4s kind=validated_benchmark_subgrid interp=exact_aligned_subgrid solve_nt=201 dt=5.0000s relL2=0.2886%
   cmp-scope axis=pass | stored before=('pass_with_limitations', True) after=('pass_with_limitations', True) | metadata assessment unchanged=False | PINN field hash before=97f5f5283e807e2e after=97f5f5283e807e2e | limitation mirrored=False
nt=401: compare 0.7s kind=non_authoritative_high_nt_cn interp=exact_time_spatial_subgrid_high_nt_cn solve_nt=401 dt=2.5000s relL2=0.2748%
   cmp-scope axis=warning | stored before=('pass_with_limitations', True) after=('pass_with_limitations', True) | metadata assessment unchanged=True | PINN field hash before=fe44f6debc54fb34 after=fe44f6debc54fb34 | limitation mirrored=True
nt=301: compare 0.5s kind=non_authoritative_high_nt_cn interp=exact_time_spatial_subgrid_high_nt_cn solve_nt=301 dt=3.3333s relL2=0.2784%
   cmp-scope axis=warning | stored ... unchanged | metadata assessment unchanged=True | PINN field hash before=2b4c07636ac72698 after=2b4c07636ac72698 | limitation mirrored=True
nt=203: compare 0.4s kind=non_authoritative_high_nt_cn interp=exact_time_spatial_subgrid_high_nt_cn solve_nt=203 dt=4.9505s relL2=0.2882%
   cmp-scope axis=warning | stored ... unchanged | metadata assessment unchanged=True | PINN field hash before=542b4ea70b54c80b after=542b4ea70b54c80b | limitation mirrored=True
mismatched expected_simulation_id -> 409 simulation_id_mismatch
cache sizes: validated True | high-nt entries [203, 301] | MB 57.5
```

- The nt=201 authoritative subgrid compare writes the live comparison axis back into the stored assessment. The overall status is unchanged; this is intended.
- The non-authoritative compares (nt=203, 301 and 401, including the non-integer `dt=4.9505 s` and `3.3333 s` alignments) never change the stored assessment, status or `scientifically_validated`.
- The PINN field SHA-256 is bit-identical before and after every compare.

**Reference accuracy around the wall step:** CN at 101×101 self-convergence against a fine CN with nt=1201 (dt = 0.833 s) at shared times. "x1 col" is the first interior column next to the 350 K wall.

```
CN nt=201 (dt=5.0000s) vs nt=1201: t=0 0.000K; t=5s 3.016K (x1 2.651); t=10s 1.639K; t=50s 0.066K; t=1000s 0.000K
CN nt=301 (dt=3.3333s) vs nt=1201: t=0 0.000K; t=3.33s 2.759K; t=6.67s 1.605K; t=10s 0.568K; t=50s 0.028K; t=1000s 0.000K
CN nt=401 (dt=2.5000s) vs nt=1201: t=0 0.000K; t=2.5s 2.620K; t=5s 1.536K; t=10s 0.266K; t=50s 0.015K; t=1000s 0.000K
t=0 slice identical across nt (201/401/1201): True | wall node T(0,y,t=0) = 300.0004–300.0335 K (IC) | T(0,y,t=dt) = 350.000 K
CN 101x101x1201 solve 1.4 s
```

- **IC/BC handling.** The t=0 slice is the IC. The wall Dirichlet value of 350 K applies from the first step. The step is not smeared across t∈(0, dt) because sampling is at exact solver times.
- **Accuracy pattern.** The first-step error near the wall (≈2.6–3.0 K) is CN start-up discretization error. It is present equally in the *validated* nt=201 benchmark and decays with time (≤0.07 K by t=50 s). The high-nt reference is not less accurate than the validated one at any shared time; at t=5 s and t=10 s it is more accurate.
- **Stability.** No growth was seen over 1000 s.
- **Cost.** One solve takes 0.3–1.4 s. The cache holds at most 2 high-nt entries plus 1 validated entry. Since `max_time_steps=401`, it uses ≤ ~33 MB per high-nt entry (57.5 MB observed for 203+301 plus the 201 entry).
- **Concurrency.** The solve runs outside `_validated_2b_lock`, so duplicate concurrent solves are possible. The insert is under the lock and the arrays are `setflags(write=False)`. Correctness is not affected.

---

## E. Semantics (API)

**Probe:** `review_2s/probe_b1.py`, the 2R probe rerun. Log: `review_2s/probe_b1.log`. Real runs on scratch copies, each followed by compare(auto), compare(crank_nicolson) and compare(analytical). Excerpt:

- **Case-0 101×201.** Stored `pass`. The coarse CN compare returns compare-scope `warning (Coarse On-Grid CN Parity)` and `job_validation_status=pass`. Stored metadata stays `pass`: no upgrade, no downgrade, no leak.
- **Case-0 21×21.** Stored `pass_with_limitations`, 1 limitation, kept after all three compares.
- **Case-1B 101×201.** `pass`. ΔU null preserved, and Case-1B stays `pass` (probe_a confirms).
- **Case-1C reference.** `reference_only`, `sv=False` after all compares. Axis 7 is `not_applicable (Reference Discretization Parity)`.
- **Case-1C `pinn_pretrained`.** Rejected 422 `checkpoint_unavailable`.
- **Case-2B reference 21³ and 9³.** `reference_only`, `sv=False`, coarse caveat (`lim=1`) kept after an authoritative-reference compare.
- **Case-2B PINN 31³.** Interpolated validated reference (t[1] = 33.3 s ≥ 5 s) with `pass_with_limitations`.

**Probe:** `review_2s/probe_b2.py`, backend races with monkeypatched barriers. Log: `review_2s/probe_b2.log`.

```
R1 completion-vs-cancel: ... final ('cancelled', False, 'fail', 'Not Validated (Execution Cancelled)') | metadata HTTP 409
R2 compare-vs-cancel: cancel-resp ('completed', 'pass') | compare HTTP 200 | final ('completed', True, 'pass')
R3 two compares (fail_first): final=fail sv=False
R3 two compares (pass_first): final=fail sv=False
R4 queued-cancel: ('queued','pending') -> ('cancelled', False, 'fail') -> later ('cancelled','fail')
```

Historical vs current-run scope:
- JSON exports carry `historical_vs_live_note`, for example "Combines canonical benchmark artifact gates with live metrics measured on this 101x21 run."
- Axis labels distinguish "Canonical Baseline Verified (Live Pending)" from "Reference Comparison Compliant".
- The preview-grid panel says "historical canonical gates were audited at 101x201."

---

## G. Regression

All groups ran sequentially from one script (`review_2s/run_groups.sh`) with `PYTHONPATH=src` from the repository root. No probe ran at the same time; the full suite started at 2026-12-15T17:50:16+05:30 after all probes had finished. Logs are `review_2s/pytest_*.log`, `full_junit.xml`, `tsc.log` and `build.log`.

| Group | Command | Result | Wall |
|---|---|---|---|
| Package 2 | `python -m pytest -q -p no:cacheprovider tests/test_package2_scientific_integrity.py` | 5 passed | 31.1 s |
| Package 2R | `… tests/test_package2r_remediation.py tests/test_package2r_frontend.py` | 7 passed | 179.8 s |
| 2S backend | `… tests/test_package2s_remediation.py` | 6 passed | 49.6 s |
| 2S frontend | `… tests/test_package2s_frontend.py` | 1 passed | 107.6 s |
| Existing E2E | `… tests/test_frontend_e2e.py` | 1 passed | 142.4 s |
| **Full suite** | `python -m pytest -q -p no:cacheprovider --durations=15 --junitxml=…/full_junit.xml` | **105 passed, 0 failed, 0 skipped** | 571.5 s (pytest 562.9 s) |
| TypeScript | `npx tsc --noEmit` (in `frontend/`) | rc 0 | 27.2 s |
| Build | `npx vite build --outDir <scratch>/dist_build --emptyOutDir` | rc 0, built in 23.4 s. One pre-existing chunk-size advisory. | 25.4 s |

The slowest tests were `test_frontend_e2e` (116.0 s), `test_package2r_frontend` (110.7 s), `test_package2s_frontend` (85.2 s) and `test_l1_case2b_full_201_step_cache_accuracy_and_upsampling` (31.9 s).

Test independence review:
- The 2S frontend test uses an in-page fetch hold (`window.__holdNext`), so its delays are deterministic, and it inspects the exported CSV and JSON contents. This is adequate.
- `test_fm2_fl2_…` covers replacement between requests but not the swap-during-load case (N-M1).
- `test_fm3_…` covers structural cases only (N-M2).
- `test_fm4_…` truth comes from the same `solve_reference` (L-4).
- The earlier environmental issue is unchanged: without `PYTHONPATH=src`, the subprocess tests cannot import `thermosim`. That run is not repeated here.

---

## H. Scope and governance

- `git rev-parse HEAD` = `17f40a4…` before and after the review. The branch is `master`. No stash, commit or branch switch was made.
- `git status --short` before the review is saved at `review_2s/git_status_before.txt`. A diff after the review shows exactly two new entries, both untracked: `reports/TASK_006_PACKAGE_2S_FRESH_INDEPENDENT_REVIEW.md` and `reports/TASK_006_PACKAGE_2S_INDEPENDENT_EVIDENCE.md`.
- Protected modules (`src/thermosim/{pinn,physics,reference,parallel}`), `experiments/` and `docs/` have no diff vs `17f40a4`. Canonical outputs were only read.
- The PDF SHA-256 is unchanged (see §0).
