# TASK 015 — Final Acceptance Report (`ProblemResolver` Extraction)

**Phase Scope:** TASK 014 Roadmap Phase 2 (`src/thermosim/backend/problem_resolver.py`) + Deferred `P3-L-2` Fix  
**Baseline:** `master @ 3b5bd13` (with prepared uncommitted TASK 014 audit reports and untracked `deliverables/` preserved)  
**Overall Verdict:** **`PASS — ALL ACCEPTANCE CRITERIA SATISFIED`**

---

## 1. Acceptance Criteria Check

| Criterion | Status | Verified Evidence |
|---|---|---|
| **1. `ProblemResolver` is a genuine independent responsibility** | **PASS** | [`src/thermosim/backend/problem_resolver.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/problem_resolver.py) (`390` lines) cleanly splits `build_problem_spec(req)` (physics/IC/BC/t0-mismatch construction) from `resolve(req)` (grid/device/checkpoint/training/memory/solver admission), shrinking [`services.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py) from `2,816` to `2,456` lines (`-360` net) with `BackendError` moved to [`core.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/core.py#L69-L77) (`0` circular imports). |
| **2. Existing callers & compatibility hooks continue working** | **PASS** | `services.py` preserves `BackendError`, `_ResolvedProblem`, `_bc_to_domain`, `_build_ic_callable`, `_has_t0_dirichlet_ic_mismatch`, and `SimulationManager._resolve_problem_and_validate(req)` delegation; all API, Case-1C Reference-Only, Case-2B, and monkeypatch tests pass untouched. |
| **3. `P3-L-2` resolved cleanly with regression tests** | **PASS** | `_open_completed_snapshot(..., need_problem=True)` (`services.py:1604-1606`) calls `self.problem_resolver.build_problem_spec(req_orig)`. Persisted canonical (`device='cuda'`) and custom jobs reload and `/compare` (`200`) across tightened caps (`11×11`, `50` pts, `1.0 MB` RAM), unavailable CUDA, and unavailable checkpoints while still failing closed (`409` / `410`) on tampered/expired `.npz` ([`test_task015_problem_resolver.py`](file:///F:/wce%202027%20thermosim%20AI/tests/test_backend/test_task015_problem_resolver.py)). |
| **4. Targeted & backend regression suites pass** | **PASS** | `test_task015_problem_resolver.py` (**`3 passed in 15.84s`**); full backend + remediation suite (**`152 passed in 88.81s`**, `0` failed, `0` skipped; see [`TASK_015_REGRESSION_EVIDENCE.md`](TASK_015_REGRESSION_EVIDENCE.md)). |
| **5. Scientific verification & PPT kit unchanged** | **PASS** | [`reverify.py`](file:///F:/wce%202027%20thermosim%20AI/reports/task015_evidence/reverify_task015.json) -> **`ALL PASS` (`5/5`)**, max `rel_l2_abs_diff = 7.1578e-9`, all checkpoint SHA-256 hashes unchanged; `experiments/` untouched (`0` diffs); `deliverables/` untouched and unstaged. |
| **6. No architecture expansion beyond Phase 2** | **PASS** | Zero Phase 3, Phase 3.5, Phase 4, or Phase 5 code touched; zero new dependencies added. |
| **7. Independent review reaches `PASS`** | **PASS** | Fresh-context read-only reviewer [`0aad5459-59d6-40f1-905a-f17ef3ef9f54`](file:///C:/Users/Subodh/.gemini/antigravity/brain/0aad5459-59d6-40f1-905a-f17ef3ef9f54/.system_generated/logs/transcript.jsonl) returned **`PASS`** (`26 passed in 28.24s` independently executed; 1 minor report line-ref typo fixed in [`TASK_015_PROBLEM_RESOLVER_EXTRACTION.md`](TASK_015_PROBLEM_RESOLVER_EXTRACTION.md)). External `claude.exe` CLI confirmed absent and disclosed in [`TASK_015_INDEPENDENT_REVIEW.md`](TASK_015_INDEPENDENT_REVIEW.md). |
