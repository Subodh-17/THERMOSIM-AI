# THERMOSIM AI: quality before the work

**73.5 of 100.** This is the newest code at the start (`c0e28b0`), including open pull requests. The public main branch is older and has more faults.

| Dimension | Points | Score |
|---|---|---|
| Functional correctness | 20 | 14.5 |
| Security and privacy | 15 | 13 |
| Reliability and fault tolerance | 15 | 12 |
| Architecture and maintainability | 15 | 10 |
| Test quality and verification | 15 | 11.5 |
| Performance and resources | 10 | 7.5 |
| Simplicity (little AI slop) | 5 | 2.5 |
| Documentation and operation | 5 | 2.5 |

Points are given for behaviour that was seen to work, not because a test, document or library exists. Allow about 5 points either way.

## What was wrong

| No. | Severity | Finding | Files |
|---|---|---|---|
| T1 | Medium | The largest recorded error of Case-2B belonged to the reference, not to the network | experiments/pinn/case2b_reference_error.py, src/thermosim/backend/validation.py |
| T2 | Medium | CI ran only a small part of the tests | .github/workflows/ci.yml |
| T3 | Medium | The architecture page described a download path that does not exist | docs/PROJECT_ARCHITECTURE.md, docs/GETTING_STARTED.md |
| T4 | Medium | Self-awarded PASS marks, dead commit numbers and unclear origin | README.md |
| T5 | Medium | About 250 process reports | reports/ |
| T6 | High | Visitors cannot start a new simulation on the public site | src/thermosim/worker/ |
| T7 | Medium | The cloud part is larger than the need | src/thermosim/backend/hybrid_repo.py (2,028 lines), services.py (2,485) |
| T8 | Medium | No licence | repository root |

Causes and results are in the [final report](ENGINEERING_QUALITY_FINAL_REPORT.md).

## Evidence and limits

Work of 26 December 2026, on the branch `fix/engineering-excellence`, starting from commit `c0e28b0` and checked at `abf3b99`. Nothing was deployed.
