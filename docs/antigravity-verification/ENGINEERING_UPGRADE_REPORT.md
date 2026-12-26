# Engineering Upgrade Report (`audit/antigravity-excellence`)

**Branch:** `audit/antigravity-excellence` (created locally off `9a0deb7`; Claude's `fix/engineering-excellence` @ `9a0deb7` untouched; **not pushed or merged**).

---

## Summary of Changes

Minimal, surgical upgrades addressing only confirmed defects uncovered during independent verification (zero speculative refactoring, zero bloat):

### 1. `Case-2B` Complete Time-Domain Error Disclosure (`SCI-01`)
- **Problem:** `experiments/pinn/case2b_reference_error.py` computed `"max_K": round(float(e[1:].max()), 2)`, excluding `t = 0`. Both `README.md` and `src/thermosim/backend/validation.py` cited `0.71 K` (or `0.7 K`) as *"the network's largest error"*, omitting that the network's `t = 0` IC error near the Gaussian hotspot is **`0.86 K`** on `ny = 21` and **`0.91 K`** across the full `101×101` grid. Likewise, the `t ≥ 50 s` CN difference `0.08 K` applies to the `ny = 21` subgrid check (`0.10 K` on full `ny = 101`).
- **Files changed:**
  - `experiments/pinn/case2b_reference_error.py`: added `max_t0_K` and `max_all_t_K` to `errors()` while keeping `max_K` (`t ≥ 5 s`) explicitly commented.
  - `experiments/pinn/case2b_reference_error.json`: regenerated directly by running `case2b_reference_error.py` (reference `max_t0_K=0.0`, `max_all_t_K=3.12`; network `max_t0_K=0.86`, `max_all_t_K=0.86`).
  - `README.md`: updated summary table (`2.00 K (0.71 K for t ≥ 5 s; 0.91 K at t = 0)`) and explanatory bullet with explicit `t ≥ 5 s`, `t = 0`, and `ny = 21` vs `101×101` scope.
  - `src/thermosim/backend/validation.py`: updated `build_compare_limitations()` to match (`0.7 K for t >= 5 s (0.86 K at t = 0 on the checked y lines; 0.91 K across all 101x101 points at t = 0)`).
  - `tests/test_recorded_numbers.py`: added assertions checking `max_t0_K`, `max_all_t_K`, and `t = 0` / `0.91 K` disclosure in both `README.md` and `build_compare_limitations()`.

### 2. Restore Portable Environment & Spec Tests to CI (`CI-01`)
- **Problem:** `.github/workflows/ci.yml` ignored the entire `tests/test_environment_and_specs.py` file inside `networks-and-backend`, even though only `test_cuda_rtx_5070_hardware` requires a GPU (already marked `@pytest.mark.hardware`).
- **File changed:** `.github/workflows/ci.yml` — removed `--ignore=tests/test_environment_and_specs.py`, restoring 4 portable CPU tests (`test_python_311_and_tf32_policy`, `test_material_and_bc_validation`, `test_compute_scaling_captures_time_varying_source`, `test_canonical_cases_manifests_and_scaling`) to CI (`329/331` non-hardware/non-parallel/non-lock/non-e2e tests).

---

## Verification After Edits

| Command | Result |
|---|---|
| `experiments/pinn/case2b_reference_error.py` | EXIT `0` — JSON regenerated cleanly (`max_t0_K: 0.86`, `max_all_t_K: 0.86`, `max_K: 0.71`) |
| `pytest -v -m "not hardware" tests/test_recorded_numbers.py tests/test_environment_and_specs.py tests/test_package2s_remediation.py tests/test_package2r_remediation.py` | EXIT `0` — **22 passed, 1 deselected in `24.05s`** |
| `sys.modules['torch'] = None` + `pytest -v tests/test_recorded_numbers.py` | EXIT `0` — **6 passed in `3.25s`** |

---

## Deferred / Out-of-Scope Recommendations

1. **Immediate Operational Fix:** Investigate Render dashboard for `x-render-routing: no-deploy` (`HTTP 502`) on `thermosim-cloud-api-4dkc.onrender.com` and trigger a healthy redeploy.
2. **Confirm GitHub Actions CI:** Verify the `networks-and-backend` job (including `test_environment_and_specs.py` and `postgres:17`) passes on GitHub's Ubuntu runners.
3. **Architecture Simplification (Future):** Consolidate duplicated SQLite/PostgreSQL repository logic in `src/thermosim/backend/hybrid_repo.py` (`2,027` lines) and split `services.py` (`2,483` lines) and `frontend/src/App.tsx` (`1,358` lines).
4. **Add `LICENSE`:** Owner decision on open-source licence.
5. **Reconcile `reports/`:** Consider archiving historical AI task logs outside the primary repo root once checksum tests no longer pin them (`405` tracked files, `316` `.md`).
