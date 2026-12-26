# THERMOSIM AI: tests

| Suite | Result |
|---|---|
| Tests without a browser | 331 passed, 1 failed, 5 skipped |
| Browser, worker and GPU prediction | 23 of 23 |
| GPU training and benchmarks | 11 of 11 |
| Front end | 109 of 109, type check and build clean |
| Job queue on PostgreSQL | 5 of 5 |

The one failure, test_dependencies_lock, compares the lock file with this computer and finds another version of the package cryptography. It fails the same way without these changes. The results are compared with exact solutions and a finer numerical solution, not with a physical experiment.

## Tests added or changed for each fix

| No. | Fault | Check |
|---|---|---|
| T1 | The largest recorded error of Case-2B belonged to the reference, not to the network | tests/test_recorded_numbers.py |
| T2 | CI ran only a small part of the tests | the same tests, run locally |
| T3 | The architecture page described a download path that does not exist | read against the code |
| T4 | Self-awarded PASS marks, dead commit numbers and unclear origin | read against the repository |

## Findings

### T2. CI ran only a small part of the tests (Medium, fixed)

- **Files:** .github/workflows/ci.yml
- **Cause:** The networks and the database queue were left out.
- **Fix:** A new job runs 325 of 331 tests with PostgreSQL. It has not run on GitHub yet.
- **Check:** the same tests, run locally

## Evidence and limits

Work of 26 December 2026, on the branch `fix/engineering-excellence`, starting from commit `c0e28b0` and checked at `abf3b99`. Nothing was deployed.
