# TASK 006 — Package 2T Final Independent Verification: Evidence

**Companion to:** `reports/TASK_006_PACKAGE_2T_FINAL_INDEPENDENT_REVIEW.md`
**Reviewer:** independent adversarial reviewer. I did not implement Package 2, 2R, 2S or 2T.
**Date:** 2026-12-15
**Workspace:** `F:\wce 2027 thermosim AI`, branch `master`, HEAD `17f40a498bea2a4e776cf219288caa1631394e9d` (unchanged)
**Environment:** Windows 11 (10.0.26300), Python 3.11, PyTorch with CUDA available (`cuda:0`), Playwright with Edge `msedge` (headless), Vite from `frontend/`. Every command ran from the repository root with `PYTHONPATH=src`.
**Scratch (all probes, copies and logs):** `C:\Users\Subodh\AppData\Local\Temp\claude\s\575115057217\scratchpad\review_2t\`

All mutation probes ran on scratch copies of `experiments/pinn/outputs/<case>/{metrics.json, eval_manifest.json, manifest.json, model.pt}`. Canonical outputs were only read.

## 0. What 2T changed (relative to the state I reviewed in 2S)

`git status` was compared with my 2S snapshot (`review_2s/git_status_before.txt` vs `git_status_2t_before.txt`). New untracked files:
- the 2S review reports (mine);
- `reports/TASK_006_PACKAGE_2T_{EVIDENCE,IMPLEMENTATION_REPORT,TEST_REPORT}.md`;
- `tests/test_package2t_remediation.py` (2 tests, 326 lines).

Modified since 2S:
- `src/thermosim/backend/core.py` (18:04)
- `src/thermosim/backend/validation.py` (18:05)
- `PROGRESS.md`
- `reports/TASK_006_GAP_AND_RISK_REGISTER.md`

No protected-module, `experiments/`, `docs/` or `DECISIONS.md` diff exists vs `17f40a4`.

---

## 1. N-M1: checkpoint integrity

### 1.1 Code

`src/thermosim/backend/core.py`, `CheckpointCache`:
- `get()` reads `model.pt` and `manifest.json` **once each** under `self._lock` (`pt_bytes`, `man_bytes`).
- It hashes those exact buffers (`ckpt_sha`, `man_sha`) and deserializes the **same buffers** through `_load_snapshot(pt_bytes, man_bytes, …)`, which calls `torch.load(io.BytesIO(pt_bytes), map_location="cpu", weights_only=True)`.
- The file is not reopened. `core.py` no longer imports or calls `load_pinn_checkpoint`.
- If an existing CPU entry differs in either SHA, `_evict_case_locked` removes the CPU, `(case,"cpu")` and `(case,"cuda")` entries together. The CUDA entry is always cloned from the CPU entry and copies its SHAs.
- Fail-closed paths:
  - `OSError` on read → evict and re-raise;
  - any exception during deserialization → evict and re-raise;
  - missing file → evict and `FileNotFoundError`.
- `weights_only=True` plus the "tensor state_dict only" check rejects pickle payloads.
- No other backend path loads weights. `services._case_checkpoint_info` hashes `model.pt` only for the catalogue display. `parallel/_cli.py` and `benchmark.py` are CLI tools, not backend paths.

`_load_snapshot` is a line-by-line re-implementation of `thermosim.pinn.model.load_pinn_checkpoint` for bytes. It uses `math.isclose` where the original uses `np.isclose`, a semantically slightly different but equivalent-for-purpose tolerance check. See L-T1.

### 1.2 Probe `review_2t/probe_nm1.py` (log `probe_nm1.log`)

**(a) Loader parity, all five canonical checkpoints.** `_load_snapshot(bytes)` vs `pinn.load_pinn_checkpoint(dir)`, comparing state_dict tensors bitwise, dtypes, config, and the forward pass on 4096 random points:
```
Case-0:  HeatPINN==HeatPINN cfg_equal=True state_bitwise=True forward_bitwise=True
Case-1A: HeatPINN==HeatPINN cfg_equal=True state_bitwise=True forward_bitwise=True
Case-1B: HeatPINN==HeatPINN cfg_equal=True state_bitwise=True forward_bitwise=True
Case-2A: HeatPINN==HeatPINN cfg_equal=True state_bitwise=True forward_bitwise=True
Case-2B: StepLiftedHeatPINN==StepLiftedHeatPINN cfg_equal=True state_bitwise=True forward_bitwise=True
```

**(b) Real concurrent replacement, no loader mocks.** One writer flips Case-0 `model.pt` between A (canonical) and B (canonical + 0.05·N(0,1) noise on every float tensor) for 8 s. There are three CPU readers plus one CUDA reader, each randomly calling `clear()` and then `get()`. For every successful `get`, the probe recomputes a fingerprint of the in-memory weights and checks it against the fingerprint known for the claimed SHA.
```
atomic_os_replace:    successful gets=285 sha/weight mismatches=0 failed gets=19  ['PermissionError']           shas seen=[B, A]
in_place_write_bytes: successful gets=171 sha/weight mismatches=0 failed gets=189 ['EOFError', 'RuntimeError'] shas seen=[B, A]
```
Torn, partially written files raise (fail closed) and are never cached.

**(c) CUDA/CPU invalidation.**
```
cuda A: ad97c249 weights==A on cuda:0
cuda after B (mtime kept): 09f38944 weights==B True
cpu after B:               09f38944 weights==B True
cpu after restore A:       ad97c249 weights==A True | stale cuda entry still present: False
cuda after restore A:      ad97c249 weights==A True
manifest-only change -> new entry object: True, manifest sha changed: True
```

**(d) Fail-closed through the API.** `eval_manifest` still names A.
```
baseline                              -> completed pass sv=True
truncated model.pt                    -> HTTP 202 failed fail sv=False | entry cached=False
pickle payload (non-tensor) model.pt  -> HTTP 202 failed fail sv=False | entry cached=False
manifest corrupt json                 -> HTTP 202 failed fail sv=False | entry cached=False
manifest wrong model_type             -> HTTP 202 failed fail sv=False | entry cached=False
valid B weights (unsigned)            -> HTTP 202 completed fail sv=False | entry cached=True (keyed by B's SHA)
restored                              -> completed pass sv=True
```

**(e) End to end.** Three concurrent API runners ran Case-0 101×201 for 15 s while `model.pt` flipped A↔B (atomic) with periodic `clear()`. Each completed run's field was compared bitwise with the A field.
```
Counter({('completed','fail',False,False): 151, ('completed','pass',True,True): 107, ('failed','fail',False,None): 5})
validated runs NOT using A weights: 0 of 107 validated runs
```

### 1.3 Earlier cache probe rerun (`probe_cache.log`)

This is the 2S matrix, with the old monkeypatch-based TOCTOU section removed because `load_pinn_checkpoint` is no longer used by core. Results are identical to 2S: same-size and different-size replacement with the mtime kept, delete/recreate, corrupt↔valid, foreign metrics, and checkpoint replacement with the mtime kept are all handled correctly. Concurrent reads gave no mixed dicts.

### 1.4 2T test review (`tests/test_package2t_remediation.py::test_nm1_…`)

- **Deterministic case.** Wraps the real `_load_snapshot` so that disk becomes B *during* deserialization and is restored to A afterwards (A→B→A). It asserts:
  - `model.pt` was read exactly once;
  - the run is validated with the canonical SHA;
  - the field equals the untampered canonical field bitwise, both for that run and for the next run.

  Disk really is mutated while the real deserializer runs; only the timing is forced. This genuinely exercises replacement during loading.
- **Concurrent case.** 4 readers and an `os.replace` swapper. It checks that the weights match the claimed SHA, using the first parameter only. Weaknesses:
  - it catches *all* `OSError`, which is acceptable because those fail closed;
  - it does not prove that a swap actually overlapped a load.

  My probe (b)/(e) covers both points.

---

## 2. N-M2: numerical refinement

### 2.1 Independent derivation of the rule

- **`DECISIONS.md` ADR-020 (Accepted):** "Gate = value at N_t=401, accepted only if within max(10%, 0.1pp) of N_t=201 … Tolerances unchanged (Math Spec §5.3 amendment)."
- **`docs/validation/MATHEMATICAL_SPECIFICATION.md:150–151`:** "PINN max_t ε_E … is computed at N_t = 201 and N_t = 401 on the same N_x / N_y. The N_t = 401 value is the gated value, and it counts only if the two agree within max(10% relative, 0.1 pp). Coarse-grid (N_t = 101) values are reported, not gated."
- **Units:**
  - ε_E is a dimensionless ratio (§5.3, lines 139–143). `metrics.json` stores it as a ratio: Case-2B `0.004188` is reported as `0.419%` in `REQ-3.3-MH-04`.
  - One percentage point of a ratio expressed in percent is 0.01, so **0.1 pp = 0.001**.
  - "10% relative" is a multiplicative factor 0.10.
- **Derived rule:** `accept ⇔ |v401 − v201| ≤ max(0.10 · v_ref, 0.001)`, with gated value `= v401`. The relative base `v_ref` is not pinned down by either text. "Within 10% … of N_t=201" (ADR-020) reads as v_ref = v201, while "the two agree within 10% relative" (spec) is symmetric. The producer `audit_pinn_energy_convergence` uses `rel_tol * values[-1]`, i.e. v401. See L-T2.

**Canonical evidence against the derived rule** (`probe_nm2.log`):

| Case | levels | v201 | v401 | \|Δ\| (pp) | limit (pp) | rule | gated == v401 |
|---|---|---|---|---|---|---|---|
| Case-0 | [101,201,401] | 0.000168 | 0.000168 | 0.0000 | 0.1000 | ✔ | ✔ |
| Case-1A | [101,201,401] | 0.006969 | 0.007192 | 0.0223 | 0.1000 | ✔ | ✔ |
| Case-1B | [101,201,401] | 0.000018 | 0.000018 | 0.0000 | 0.1000 | ✔ | ✔ |
| Case-2A | [101,201,401] | 0.000357 | 0.000400 | 0.0042 | 0.1000 | ✔ | ✔ |
| Case-2B | [101,201,401] | 0.004175 | 0.004188 | 0.0012 | 0.1000 | ✔ | ✔ |

Every case satisfies the rule whichever relative base is used: all v < 1%, so the 0.1 pp floor dominates. Case-1C is reference-only and has no PINN energy gate.

### 2.2 Code (`src/thermosim/backend/validation.py`)

- **Constants:** `ENERGY_REFINEMENT_REL_TOL = 0.10` and `ENERGY_REFINEMENT_ABS_TOL = 1e-3` (lines 87–88).
- **`_verify_energy_refinement`** (lines 159–254), in order:
  1. Rejects a non-dict.
  2. `converged is False` → `fail`; a non-bool or absent `converged` → `insufficient_evidence`.
  3. A self-declared `rel_tol`/`abs_tol` looser than the caps → `insufficient_evidence`.
  4. `nt_levels` must be a strictly increasing list of positive non-bool ints containing 201, with `[-1] == 401`.
  5. `max_imbalance` must have the same length and be finite and non-negative.
  6. `gated_value` must `isclose(v401, rel 1e-12)`.
  7. `|v401 − v201| > max(0.10·v401, 1e-3)` → `fail`.
- Wired at lines 715–724. The gated value used downstream is `ref_val = v401`, so the file's `gated_value` is only trusted after it matches. A `gated_value` above the case gate still fails through `hist_fail`.

### 2.3 Probe `review_2t/probe_nm2.py`

This probe goes through the catalogue API on scratch copies. Each expectation was derived independently, before running:
```
OK  Case-0 canonical                                                      pass
OK  Case-0 fabricated converged=true, 201 vs 401 differ 9x (0.001 vs 0.009) fail
OK  Case-0 converged=false with agreeing numbers                          fail
OK  Case-0 converged absent                                               insufficient_evidence
OK  Case-0 gated_value != v401                                            insufficient_evidence
OK  Case-0 gated_value == v201 (not v401)                                 insufficient_evidence
OK  Case-0 max_imbalance absent / length mismatch / NaN / bool / string / negative   insufficient_evidence (x6)
OK  Case-0 nt_levels [3,401] / [400,401] / [201,201,401] / [401,201] / [..,401.0] / ['201','401'] / [201,401,801]   insufficient_evidence (x7)
OK  Case-0 minimal [201,401] agreeing                                     pass
OK  Case-0 [201,301,401]: rule must use 201 vs 401 (0.0001 vs 0.0020)     fail
OK  Case-0 pp floor: |d|=0.0009 < 0.001                                   pass
OK  Case-0 pp floor: |d|=0.00101 > 0.001                                  fail
OK  Case-0 exact boundary |d| = 0.001                                     pass
OK  Case-0 self-declared rel_tol=10                                       insufficient_evidence
OK  Case-0 self-declared abs_tol=0.01 (1 pp, percent mis-read)            insufficient_evidence
OK  Case-0 self-declared stricter rel_tol=0.05                            pass
OK  Case-0 agreeing levels but v401 above 1% gate                         fail
OK  Case-2B canonical                                                     pass_with_limitations
OK  Case-2B rel branch: 0.012 vs 0.013 (|d|=0.001 <= 0.0013)              pass_with_limitations
OK  Case-2B rel branch: 0.0115 vs 0.013 (|d|=0.0015 > 0.0013)             fail
mismatches vs independent expectation: 0
```

The previous 2S probe (`probe_refine.log`) was also rerun. All six variants that passed in 2S now fail closed:
- 9× disagreement → `fail`;
- `gated≠mi[-1]` → `insufficient_evidence`;
- `max_imbalance` absent → `insufficient_evidence`;
- `[3,401]` → `insufficient_evidence`;
- `[400,401]` → `insufficient_evidence`;
- `rel_tol=10` → `insufficient_evidence`.

### 2.4 2T test review (`test_nm2_…`)

- All five canonical files pass.
- The 9× case uses `gated 0.009` below the 1% gate, so the `fail` can only come from the refinement check. This means the test would catch a "trust `converged`" regression, and would also catch an `abs_tol` misread as 1 pp, since |Δ| = 0.008 < 0.01 would then pass.
- There are 11 structural rejections, one floor-pass and one rel-pass case, plus an end-to-end catalogue, detail and run check.
- Gaps, all covered by my probe:
  - no just-over/just-under pair at the boundary;
  - no `[201,301,401]` case to show that 201 is used rather than the adjacent level;
  - no case that discriminates the v201 vs v401 relative base.

---

## 3. Regression

The script is `review_2t/run_groups.sh`. Groups ran sequentially and independently with `PYTHONPATH=src` from the repository root. No probe ran at the same time; the full suite started at 2026-12-15T18:29:47+05:30, after all probes had finished. Logs are `review_2t/pytest_*.log`, `full_junit.xml`, `tsc.log` and `build.log`.

| Group | Command | Result | Wall |
|---|---|---|---|
| Package 2 | `python -m pytest -q -p no:cacheprovider tests/test_package2_scientific_integrity.py` | 5 passed | 10.1 s |
| Package 2R | `… tests/test_package2r_remediation.py tests/test_package2r_frontend.py` | 7 passed | 56.3 s |
| Package 2S backend | `… tests/test_package2s_remediation.py` | 6 passed | 12.6 s |
| Package 2S frontend | `… tests/test_package2s_frontend.py` | 1 passed | 38.4 s |
| Package 2T | `… tests/test_package2t_remediation.py` | 2 passed | 8.5 s |
| Existing E2E | `… tests/test_frontend_e2e.py` | 1 passed | 48.4 s |
| **Full suite** (sequential) | `python -m pytest -q -p no:cacheprovider --durations=15 --junitxml=…` | **107 passed, 0 failed, 0 skipped** | 282.9 s (pytest 276.3 s) |
| TypeScript | `npx tsc --noEmit` | rc 0 | 4.8 s |
| Production build | `npx vite build --outDir <scratch>/dist_build --emptyOutDir` | rc 0, built in 23.2 s | 25.3 s |

Wall times are lower than in the 2S run (562.9 s) because the machine was otherwise idle and caches were warm. The test count went up by exactly the 2 new 2T tests (105 → 107).

### 3.1 Earlier findings: probes rerun on 2T code

| Probe | Covers | Result vs 2S |
|---|---|---|
| `probe_a.log` | P2 H-1, 2R F-M2/F-M5: 31 evidence mutations, same-mtime replacement, Case-1B null ΔU, Case-0 missing ΔU | **Identical** to 2S, ignoring sim IDs |
| `probe_b1.log` | Six-case semantics × compare(auto/CN/analytical), F-M1, reference-only | **Identical** to 2S, ignoring sim IDs |
| `probe_b2.log` | P2 H-2 races R1–R4 | Identical: cancelled → fail, metadata 409; concurrent compares monotonic → fail |
| `probe_cache.log` | 2R F-M2, 2S F-L2 | Identical (§1.3) |
| `probe_highnt.log` | 2R F-M4: Case-2B nt=201/203/301/401 | Identical kinds, metrics and statuses. Stored verdict is never changed by non-authoritative compares. PINN field SHA-256 is identical before and after every compare. `expected_simulation_id` mismatch → 409. |
| `race.json` (Playwright, held routes) | 2R F-H1, F-L1, F-L5 | Clean in all four scenarios. Displayed sim, CSV header and JSON (`provenance.case_id`, `results.simulation_id`, assessment, `comparison`) all belong to the displayed run. A second compare is blocked while one is in flight. |

### 3.2 Six-case parity (`probe_b1.log`, `probe_a.log`)

| Case | Mode / grid | Stored status | Notes |
|---|---|---|---|
| Case-0 | PINN 101×201 | `pass` | Coarse CN compare → compare-scope `warning`; stored stays `pass` |
| Case-1A | PINN 101×201 | `pass_with_limitations`, 2 limitations | Caveats persist across all compares |
| Case-1B | PINN 101×201 | `pass` | `delta_u_vs_ref_max_rel = null` accepted (legitimate); Case-0 with null or absent ΔU → `insufficient_evidence` |
| Case-1C | reference 101×201 | `reference_only`, sv=False | Axis 7 `not_applicable`; `pinn_pretrained` → 422 `checkpoint_unavailable` |
| Case-2A | PINN 31³ | `pass_with_limitations` | |
| Case-2B | PINN 31³ / 51×51×21 | `pass_with_limitations`, 3 limitations | Validated-reference subgrid and interpolated paths |
| Case-2B | reference 21³ / 9³ | `reference_only`, coarse caveat kept | |

---

## 4. Governance

- **HEAD and branch:** HEAD `17f40a4…` and branch `master` both before and after. No commit, push, stash, branch or tag change by this review.
- **PDF:** SHA-256 `7011a8e7fc28b11e97426488b4785c0573d0dce86ccd58a3bd3d43033b7a35cf`, unchanged.
- **Protected and scientific modules:**
  - `git diff --stat 17f40a4 -- src/thermosim/{pinn,physics,reference,parallel} experiments docs` is empty.
  - `DECISIONS.md` is unchanged.
- **Deferred Lows from 2S:** documented in `reports/TASK_006_GAP_AND_RISK_REGISTER.md` rows L-1 to L-4 (lines 58–61), each with a deferral target.
- **This review's only writes:** the two report files. After the review, `git status --short` differs from `git_status_2t_before.txt` only by those two untracked files.
