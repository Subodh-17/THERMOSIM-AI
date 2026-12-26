# THERMOSIM AI: final quality report

**Quality 73.5 → 77 of 100. AI slop 38.5 → 35** (lower is better). 4 findings fixed, 4 left. Critical left: 0. High left: 1.

| Dimension | Points | Before | After | Reason |
|---|---|---|---|---|
| Functional correctness | 20 | 14.5 | 15.5 | Solver and networks agree with exact solutions on four cases. The error of the fifth case is now measured against a finer solution. Each network solves one fixed problem. |
| Security and privacy | 15 | 13 | 13 | Signed worker messages, safe model loading and hidden secrets in logs. No change was needed. |
| Reliability and fault tolerance | 15 | 12 | 12 | Jobs survive restarts and lost workers. New runs on the public site depend on one laptop being on. |
| Architecture and maintainability | 15 | 10 | 10 | Sound science code, but the cloud part is larger than the need and some files are very long. Not changed. |
| Test quality and verification | 15 | 11.5 | 13 | 331 tests, 23 browser and worker tests and 11 GPU tests pass. CI now covers the networks and the PostgreSQL queue, but that new job has not run on GitHub yet. |
| Performance and resources | 10 | 7.5 | 7.5 | Measured on the RTX 5070. The classical solver is more accurate. Which one is faster depends on the case, the precision and the GPU. |
| Simplicity (little AI slop) | 5 | 2.5 | 2.5 | Unused imports removed. 253 process files remain because tests refer to them. |
| Documentation and operation | 5 | 2.5 | 3.5 | Wrong statements and self-awarded marks removed, and the hackathon origin stated. No licence. |
| **Total** | **100** | **73.5** | **77** | |

Both scores use the same scale. Allow about 5 points either way. The same reviewer fixed the code and scored it, so an outside check would add confidence.

## Hosting

**Degraded.** The page and the cloud API work, and recorded results can be viewed. New simulations need the GPU worker on the owner's laptop, which was offline when checked.

## Fixed

### T1. The largest recorded error of Case-2B belonged to the reference, not to the network (Medium, fixed)

- **Files:** experiments/pinn/case2b_reference_error.py, src/thermosim/backend/validation.py
- **Cause:** The reference grid is too coarse just after the wall is heated suddenly.
- **Fix:** Measured on a finer grid. The network is at most 0.71 K off, not 2.00 K; the reference is up to 3.1 K off at the first step. The app and README say so. The recorded evidence is unchanged.
- **Check:** tests/test_recorded_numbers.py

### T2. CI ran only a small part of the tests (Medium, fixed)

- **Files:** .github/workflows/ci.yml
- **Cause:** The networks and the database queue were left out.
- **Fix:** A new job runs 325 of 331 tests with PostgreSQL. It has not run on GitHub yet.
- **Check:** the same tests, run locally

### T3. The architecture page described a download path that does not exist (Medium, fixed)

- **Files:** docs/PROJECT_ARCHITECTURE.md, docs/GETTING_STARTED.md
- **Cause:** Written for a plan, not for the code.
- **Fix:** Download path and limits corrected.
- **Check:** read against the code

### T4. Self-awarded PASS marks, dead commit numbers and unclear origin (Medium, fixed)

- **Files:** README.md
- **Cause:** Old commit numbers were lost when the history was rewritten.
- **Fix:** Removed from the README, and the hackathon origin is stated.
- **Check:** read against the repository

## Not fixed

### T5. About 250 process reports (Medium, open)

- **Files:** reports/
- **Cause:** Written after each task.
- **Status:** A warning page explains what they are. They stay because tests and checksum files refer to them.

### T6. Visitors cannot start a new simulation on the public site (High, blocked)

- **Files:** src/thermosim/worker/
- **Cause:** The GPU worker runs on the owner's laptop, and it was off when checked.
- **Status:** No free host offers a GPU. Recorded results stay viewable.
- **Check:** /api/health reports worker_status offline

### T7. The cloud part is larger than the need (Medium, open)

- **Files:** src/thermosim/backend/hybrid_repo.py (2,028 lines), services.py (2,485)
- **Cause:** The job queue exists twice: for SQLite and for PostgreSQL.
- **Status:** Can shrink once the new CI job has proved the PostgreSQL version.

### T8. No licence (Medium, open)

- **Files:** repository root
- **Cause:** The owner has not chosen one.
- **Status:** Owner's decision.

## Remaining risks

No comparison with measured temperatures exists, so no claim about real objects is possible. The README does not say that AI tools helped to write the code; that is the owner's decision.

## Tests

| Suite | Result |
|---|---|
| Tests without a browser | 331 passed, 1 failed, 5 skipped |
| Browser, worker and GPU prediction | 23 of 23 |
| GPU training and benchmarks | 11 of 11 |
| Front end | 109 of 109, type check and build clean |
| Job queue on PostgreSQL | 5 of 5 |

The one failure, test_dependencies_lock, compares the lock file with this computer and finds another version of the package cryptography. It fails the same way without these changes. The results are compared with exact solutions and a finer numerical solution, not with a physical experiment.

## Commits

- `a017305` fix: measure the Case-2B reference error, test networks and PostgreSQL queue in CI
- `abf3b99` refactor: remove unused imports

18 files changed, 173 insertions(+), 28 deletions(-). The list of files: `git diff --stat c0e28b0..abf3b99`.

See also: [before](ENGINEERING_QUALITY_BASELINE.md), [AI slop](AI_SLOP_AUDIT.md), [security](SECURITY_REVIEW.md), [architecture](ARCHITECTURE_REVIEW.md), [performance](PERFORMANCE_REVIEW.md), [tests](TEST_QUALITY_REPORT.md).

## Evidence and limits

Work of 26 December 2026, on the branch `fix/engineering-excellence`, starting from commit `c0e28b0` and checked at `abf3b99`. Nothing was deployed.
