# Independent Review Package — THERMOSIM AI final campaign

- **Prepared by:** Claude Code (Opus 5.5), the implementing agent. This package is input for an independent (Antigravity) review. Nothing in it is itself an independent review: every check listed here was run or written by the implementer.
- **Repository:** `Subodh-17/THERMOSIM-AI`, branch `master`.
- **Range under review:** `f6bda94..db30f39` (code). The docs-only commit after `db30f39` adds this package and report updates.

| Commit | State | Content |
|---|---|---|
| `05bf2c6` | pushed, live | feat(pinn): experimental 1D XPINN/cPINN prototype, 3-seed validation, volumetric-source guard |
| `9db35f9` | pushed, live | fix(backend): L1, L2/R2-10, L4 hardening; worker re-requests a fresh presigned URL on upload retry |
| `f9f45d4` | pushed, live | feat(frontend): recorded benchmark evidence, GPU-worker status, UI fixes, CSP `connect-src` restriction |
| `b4c723a` | pushed, live | docs(release): campaign reports, ADR-035, runbook and traceability |
| `df0476c` | pushed, live | docs(release): production verification record |
| `db30f39` | **local, not pushed** | fix(backend,frontend): L3 deletion recovery, local-store path containment, App-level worker-health test |
| (next) | **local, not pushed** | docs(release): this package, audit and release-report updates |

## 1. How to get the exact diff

```powershell
git fetch origin
git diff f6bda94..db30f39 --stat
git diff f6bda94..db30f39 > review.patch
git show db30f39                   # the unpushed pre-push hardening commit only
```

`reports/production/review_package/final_range.patch` and `final_local_commit.patch` hold the same diffs as generated at packaging time, with SHA-256 values in `review_package/MANIFEST.txt`.

## 2. Architecture context (what the reviewer needs)

- **Cloud API** (`src/thermosim/backend`, Render free tier, torch-free). FastAPI + pydantic 2. `hybrid_api.py` → `hybrid_service.py` → `hybrid_repo.py` (PostgreSQL in production, SQLite in tests; both implement one protocol and must behave the same). Users authenticate by OIDC JWT (Supabase JWKS); the worker authenticates by Ed25519-signed requests.
- **Artifacts.** Results go to private Supabase Storage via a single-use presigned S3 PUT. The API never streams worker uploads. Storage quota accounting lives in the `jobs` table (`result_bytes`, `reserved_upload_bytes`) under an advisory lock.
- **Deletion** (`DELETE /api/simulations/{id}`). Three steps: (1) `begin_delete_job`: lock the row, check owner and non-active status, set `deletion_requested_at`; (2) delete the storage object outside the DB lock; (3) `finalize_delete_job`: delete the row, compute freed bytes and write a `simulation_deleted` audit row. If (2) fails, the row stays marked and keeps counting against quota, and a repeat DELETE resumes from (1).
- **Local GPU worker** (`src/thermosim/worker`, RTX 5070 laptop). Outbound only: polls `/claim`, heartbeats every 10 s, 30 s lease, uploads through the presigned URL, then calls `/complete`.
- **Frontend** (`frontend/src`, Vercel). React 19 + Vite. `App.tsx` owns polling and health; hybrid mode polls status every 1 s and refreshes health every 5th poll, plus every 30 s while idle.
- **Science.** Canonical PINN checkpoints are hash-pinned (`experiments/pinn/outputs/*/eval_manifest.json`). XPINN/cPINN (`pinn/domain_decomp.py`) is an experimental 1D prototype, not promoted (ADR-034/035). Gloo DDP in `parallel/` is sample-parallel training, not spatial decomposition.

## 3. Findings register

The full register is `CLAUDE_FINAL_ENGINEERING_AUDIT.md` §2: F-01…F-13, L1, L2, L4, R2-08, R2-10 and the self-review items R-01…R-05. All are fixed, with the regression test named in each row. Added in the local commit:

| ID | Sev | Defect | Fix | Tests |
|---|---|---|---|---|
| L3 | LOW | A storage failure during DELETE left the run marked `deletion_requested_at` with no visible state: history showed it as merely "unavailable", the error was a raw storage code, and nothing told the owner a retry was safe. | DELETE now maps a storage failure to `502 deletion_retry_required` with `details={deletion_pending, retry_safe, cause}`. History items carry `deletion_pending`. The UI shows **Retry delete** (two-step confirm) on such rows and refreshes history after that error. The retry path is the existing idempotent DELETE; no new endpoint, background reaper or schema change. | `tests/test_hybrid/test_l3_deletion_recovery.py`: 3 tests × {SQLite, disposable local PostgreSQL}. Covers repeated failure, cross-owner 404, unrelated owner's artifact and quota untouched, object already gone, 4 concurrent retries (one deletion, one audit row, bytes freed once). Vitest: `quotaAndDelete.test.tsx` (+2). |
| F-14 | LOW (test store only) | The concurrent-retry test exposed that the **local** artifact store resolved the full file path. On Windows, a file another thread is deleting can resolve to `C:\$Extend\$Deleted\…`, so the containment check returned 400 `invalid_object_key`. Reproduced in isolation: 1 such resolution in 3 000 rounds, plus 246 `\\?\` forms. | Resolve only the parent directory and append the final name; reject `.`/`..`/empty names. A `PermissionError` on a delete-pending file is treated as success once the file is gone. The production S3 store is unaffected (it never touches the filesystem). | `test_low_findings.py::test_local_store_never_resolves_the_file_itself` (traversal keys still rejected). |
| W-01 | — | Worker-health refresh lacked an App-level test. | `frontend/src/__tests__/workerHealthRefresh.test.tsx`: online → offline → online, failed refresh, no duplicate timers, cleanup on unmount, nothing registered in local mode. Mutation check: removing the cleanup makes the test fail. | 2 tests |

## 4. Test evidence

All results are from 2026-12-21 on the implementer's workstation (Windows 11, RTX 5070 Laptop GPU, Python 3.11.0, torch 2.14.0+cu130), at `db30f39` content.

| Check | Result |
|---|---|
| Full pytest (`--ignore=tests/test_hybrid/test_network_separated_pg_e2e.py`, which rewrites protected evidence) | **315 passed**, 0 failed, 0 skipped, 648.7 s |
| `tests/test_hybrid` alone | 61 passed |
| L3 tests, repeated 3× (flakiness check) | 3 × all passed, on SQLite and on a disposable local PostgreSQL |
| Vitest | 14 files, **78 passed** |
| `tsc --noEmit` | clean |
| `npm run build` | OK (existing chunk-size warning only) |
| Mutation check, worker-health test | Removing the interval cleanup makes the App-level test fail |
| Canonical checkpoints | 5/5 `model.pt` SHA-256 equal to `eval_manifest.json`; `experiments/pinn/outputs` unchanged in git. Full numeric re-evaluation: `final_campaign_evidence/reverify_checkpoints.json` (5/5 pass, \|Δ rel-L2\| ≤ 7.2e-9) |
| GPU | CUDA available, RTX 5070 Laptop GPU; GPU PINN and parallel suites are part of the 315 |
| Protected evidence | Specification PDF `7011a8e7…` (both copies) and `pg_rtx5070_e2e.json` `2526cd6e…` unchanged |
| Secret scan (pushed range and working tree) | no private keys, JWTs, signed URLs, service keys, DB passwords or email |
| `npm audit --omit=dev` | 0 vulnerabilities (`pip-audit` not installed; not run) |
| CI on pushed `df0476c` | GitHub Actions run `50793296393`: success. `db30f39` has not been through CI (not pushed). |

## 5. Specific questions for the reviewer

1. **L3 concurrency.** Is `begin_delete_job` → storage delete → `finalize_delete_job` safe when two DELETEs interleave across Render instances? (Production runs one instance; the PostgreSQL row lock plus `finalize`'s "row gone → `already_deleted`" path is the claimed guarantee.)
2. **L3 semantics.** Is a 502 with `code=deletion_retry_required` the right contract, or should the API return 202 "pending" and let a reaper finish? A reaper was rejected as new background behaviour against production storage.
3. **Local-store containment** (`artifacts.py::_safe_path`). Resolving only the parent: can a symlinked final component escape the root? (Object keys are server-generated: `results/<owner-hash>/<sim>/attempt_<n>.npz`.)
4. **CSP.** `connect-src` is pinned to two origins and mirrored in `frontend/public/_headers`; a test enforces equality. Is anything else in the bundle (Plotly, fonts) blocked?
5. **Scientific honesty.** Recorded benchmark copy (`RecordedBenchmarks.tsx`): does it overstate anything? DDP must read as sample-parallel; XPINN as experimental.

## 6. Known limitations (not claimed fixed)

- WCAG: automated axe checks only; no screen-reader audit.
- XPINN/cPINN: 1D experimental prototype (REQ-3.3-GH-01 `PARTIAL`).
- The production signed-in GPU flow was last exercised end to end in H5.7; this campaign verified production only with signed-out and health checks.
- Older pushed evidence logs contain local Windows paths (`C:\Users\<name>\…`). This is a privacy nit; the name already appears as the commit author. Not rewritten, because history rewriting is forbidden.
- All reviews so far were done by the implementing agent.
