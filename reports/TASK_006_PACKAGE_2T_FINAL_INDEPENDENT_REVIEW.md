# TASK 006 — Package 2T Final Independent Verification

**Reviewer:** independent adversarial reviewer. I did not implement Package 2, 2R, 2S or 2T, and I did not fix anything.
**Date:** 2026-12-15
**Scope:**
- `src/thermosim/backend/core.py` and `src/thermosim/backend/validation.py`;
- `tests/test_package2t_remediation.py`;
- the Package 2, 2R, 2S and 2T reports;
- `docs/validation/MATHEMATICAL_SPECIFICATION.md`, ADR-020 (`DECISIONS.md`), and the PS3 traceability;
- the complete combined diff against `17f40a4`.

**Evidence:** `reports/TASK_006_PACKAGE_2T_FINAL_INDEPENDENT_EVIDENCE.md`. Probes are in `C:\Users\Subodh\AppData\Local\Temp\claude\s\575115057217\scratchpad\review_2t\`.

## Verdict: **PASS**

Both 2S Medium findings are fixed, and I verified the fixes independently rather than through the implementation's own tests:
- **N-M1:** the checkpoint is now hashed and deserialized from one immutable in-memory snapshot.
- **N-M2:** the 201-vs-401 refinement rule is now recomputed from the per-level numerical evidence, with fixed ADR-020 constants.

All earlier Package 2, 2R and 2S findings remain fixed, and the regression run is green (§3). There are no Critical, High or Medium findings. The remaining items are Low or Info: two new ones are listed below, and the four 2S Lows stay deferred and documented in the gap register.

| ID | Severity | Title |
|---|---|---|
| L-T1 | Low | `_load_snapshot` duplicates `pinn.load_pinn_checkpoint`, so the two can drift (currently bit-identical) |
| L-T2 | Low | ADR-020's relative base is ambiguous (v201 vs v401); the implementation uses v401, matching the producer. No current verdict depends on it. |
| I-T1 | Info | The 0.1 pp floor dominates for every case below 1%, so refinement agreement is loose relative to small gated values (by spec, not a defect) |
| I-T2 | Info | Evidence with levels finer than 401 (for example `[201,401,801]`) is rejected as `insufficient_evidence` (conservative) |
| L-1…L-4 | Low (deferred from 2S) | Documented in `TASK_006_GAP_AND_RISK_REGISTER.md` lines 58–61 |

---

## 1. N-M1: checkpoint integrity. **Resolved.**

| Requirement | Result | Evidence |
|---|---|---|
| Hash and deserialization use exactly the same immutable bytes | ✔ | `CheckpointCache.get` reads each file once under the lock, hashes the buffers, and calls `_load_snapshot(pt_bytes, man_bytes)`, which uses `torch.load(io.BytesIO(pt_bytes), weights_only=True)`. Nothing reopens the file, and `core.py` no longer references `load_pinn_checkpoint`. |
| Cache key and provenance correspond to the loaded weights | ✔ | Probe (b): 456 successful `get`s under concurrent atomic and torn replacement, with **0** SHA/weight mismatches, checked by recomputing a fingerprint of the in-memory weights. |
| No concurrent replacement can publish the wrong model under a canonical SHA | ✔ | Probe (e): 263 end-to-end API runs while `model.pt` flipped A↔B. **0 of 107** validated runs used non-canonical weights. Every run on B weights was `fail`/not validated. |
| CPU/CUDA entries cannot survive invalidation | ✔ | Probe (c): a CUDA A entry is replaced by B after a byte change with the mtime kept. A CPU `get` evicts the CUDA entry too. A manifest-only change produces a new entry. |
| Failed reads and deserialization fail closed | ✔ | Probe (d): truncated `model.pt`, a non-tensor pickle payload, corrupt manifest JSON and a wrong `model_type` all give a `failed` job, sv=False, and no cache entry. Torn in-place writes raise `EOFError`/`RuntimeError` and are never cached. |
| Tests genuinely exercise replacement during loading | ✔ (with a caveat) | The 2T test mutates disk A→B→A while the real deserializer runs, then asserts one read and a bitwise canonical field. The concurrent part does not prove that a swap overlapped a load; my probe covers that. |

I also checked that the new loader preserves the scientific behaviour. For all five canonical checkpoints, `_load_snapshot` and the original `load_pinn_checkpoint` produce bit-identical state_dicts, dtypes and configs, and bit-identical forward passes on 4096 points.

**L-T1 (Low):** `_load_snapshot` (`core.py`, about 120 lines) is a byte-buffer copy of `thermosim.pinn.model.load_pinn_checkpoint`, using `math.isclose` instead of `np.isclose`. A future change to the protected loader would not reach the backend. Recommendation (deferred, because the protected modules were rightly left untouched): give `load_pinn_checkpoint` a bytes entry point in a governed change, or add a parity test that compares the two loaders on all canonical checkpoints.

## 2. N-M2: numerical refinement. **Resolved.**

**Independently derived rule:**
- Sources: ADR-020 says "Gate = value at N_t=401, accepted only if within max(10%, 0.1pp) of N_t=201". The Math Spec (line 151) says "the two agree within max(10% relative, 0.1 pp)".
- ε_E is stored as a ratio, so **0.1 pp = 0.001** and 10% is a factor of 0.10. The rule is therefore `|v401 − v201| ≤ max(0.10·v_ref, 0.001)`, with gated value `v401`.

| Requirement | Result |
|---|---|
| Uses genuine numerical evidence | ✔ Recomputes from `max_imbalance[idx(201)]` and `[idx(401)]` with the fixed constants `0.10` / `1e-3` (`validation.py:87–88, 231–254`). The file's own `rel_tol`/`abs_tol` are only allowed to be stricter. |
| Percent vs percentage-point units | ✔ `abs_tol = 1e-3` is 0.1 pp in ratio units. A file declaring `abs_tol=0.01` (the 1 pp misread) is rejected. Boundary probes: \|Δ\| = 0.0009 passes, 0.00101 fails, exactly 0.001 passes. |
| Missing, duplicated, malformed or inconsistent levels fail closed | ✔ 13 malformed-level and malformed-imbalance variants → `insufficient_evidence` (evidence §2.3). |
| Gated value checked against the actual 401-step value | ✔ `gated_value` must equal `v401`; `gated == v201` is rejected. Downstream uses the verified `v401`. |
| Fabricated `converged: true` cannot bypass the check | ✔ A 9× disagreement with `converged: true` and a gated value under the 1% gate → `fail`. `[201,301,401]` correctly compares 201 with 401, not the adjacent level. |
| All five relevant canonical cases satisfy the derived rule | ✔ Largest \|Δ\| is 0.0223 pp (Case-1A), against a 0.1 pp limit. All gated values equal v401. Case-1C is reference-only with no energy gate. |

**L-T2 (Low): ambiguous relative base.** ADR-020's wording ("within 10% … of N_t=201") suggests v201 as the base. The implementation, like the canonical producer `audit_pinn_energy_convergence`, uses v401. The two readings only differ when v > 1% and v401 > v201: then the v401 base is slightly more lenient, by at most 10% of the change. No canonical case comes near this, because every value is below 1% and the floor governs. Recommendation: record the chosen base in the Math Spec. Alternatively, use the stricter `0.10·min(v201, v401)`; that would be a scientific-governance decision and is not required for closure.

**Test quality.** The 2T N-M2 test would fail on the 2S implementation, because the 9× case passed there. It would also catch a 1 pp misread. It does not pin down the boundary, the non-adjacent level, or the relative base; my probe covered all three.

## 3. Regression. **Green.**

Each group ran sequentially and independently, then the full suite with no concurrent probes:

| Group | Result |
|---|---|
| Package 2 | 5 passed |
| 2R | 7 passed |
| 2S backend | 6 passed |
| 2S frontend | 1 passed |
| 2T | 2 passed |
| Existing E2E | 1 passed |
| Full suite | **107 passed** (276.3 s) |
| `tsc --noEmit` | rc 0 |
| Production build (scratch outDir) | rc 0 |

All earlier findings remain fixed. I reran every 2S probe on the 2T code (evidence §3.1):
- the evidence-mutation matrix, six-case semantics and backend races give output identical to 2S;
- the high-nt Case-2B references give identical kinds and metrics, never write back, and leave the PINN field bit-identical;
- the Playwright held-route cross-run race and exports are clean in all four scenarios.

## 4. Scientific parity and governance

- **Six canonical cases** (evidence §3.2):
  - Case-0 and Case-1B are `pass`.
  - Case-1A, Case-2A and Case-2B are `pass_with_limitations`, and their caveats persist across compares.
  - Case-1B's legitimate null ΔU is accepted, while a missing ΔU elsewhere → `insufficient_evidence`.
  - Case-1C is `reference_only`, never validated, and `pinn_pretrained` → 422.
- **Repository state:** the PDF SHA-256 is unchanged (`7011a8e7…a35cf`). Protected modules, `experiments/`, `docs/` and `DECISIONS.md` have no diff vs `17f40a4`. HEAD `17f40a4` and branch `master` are unchanged.
- **Deferred Lows:** L-1 to L-4 are documented in the gap register with deferral targets.
- **No commit, push, deployment or Package 3 work** happened, either by me or visibly in the tree.

## Closure

No Critical, High or Medium findings remain, so **Package 2 (with 2R/2S/2T) is cleared for commit** at the project owner's discretion. L-T1 and L-T2 should be added to the gap register as deferred Lows. I have not modified any implementation, test, configuration or Git state.
