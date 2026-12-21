# THERMOSIM AI — Engineering Hardening Release Report

**Date:** 2026-12-21
**Input:** `reports/production/ANTIGRAVITY_INDEPENDENT_ENGINEERING_REVIEW.md` (independent review of `f6bda94..54e130d`, verdict PASS WITH LIMITATIONS: 1 Medium, 6 Low, 5 Informational).
**Baseline:** `54e130d` (production before this release).
**Implementer:** Claude Code. This report is the implementer's own record, not an independent review.
**Test evidence:** [`ENGINEERING_HARDENING_TEST_EVIDENCE.md`](ENGINEERING_HARDENING_TEST_EVIDENCE.md). Raw artifacts: [`hardening_evidence/`](hardening_evidence/).

## 1. Findings and resolution

| ID | Sev | Resolution | Status |
|---|---|---|---|
| IR-MED-01 | Medium | Upload client rewritten: each try gets a **fresh** presigned URL (never reused); a URL within 2 s of its expiry is never sent; idle (not total) timeout 30 s / connect 10 s, so a slow but progressing upload is not cut off; transient failures (network, timeout, 408/429/5xx, expired-URL 400/401/403) retry up to 3 tries with backoff; permanent rejections (bad credentials, signature, checksum, size) fail at once as `artifact_upload_rejected`. Storage errors are reported as 502 so the runner no longer mistakes a storage 403 for the Cloud API revoking the worker: the job is now marked failed instead of being left uploading. SHA-256 (`x-amz-checksum-sha256`) and ownership checks unchanged. | Fixed |
| IR-LOW-01 | Low | `LocalDirectoryArtifactStore._safe_path` rejects a symlink or Windows reparse point (junction) as the last path component (`lstat`, no follow). The parent is still resolved; the Windows delete-pending fix is kept (`PermissionError` on `lstat` = regular delete-pending file). Remaining limit (documented as a `shortcut:` in code): a link created between check and open is not caught; the store is dev/test only with server-generated keys. S3 store unchanged. | Fixed |
| IR-LOW-02 | Low | A storage 401/403 on delete now returns **503 `deletion_blocked_storage_access`** with `retry_safe: false, operator_action_required: true`, logged at ERROR. Transient failures keep `502 deletion_retry_required` (`retry_safe: true`); 404 stays idempotent success. Quota is still released only after the object is gone; owner scoping and idempotency unchanged. The frontend refreshes history for the new code and shows the server message. | Fixed |
| IR-LOW-03 | Low | New forward-only migration `infra/migrations/004_audit_log_deletion_lookup_index.sql`: partial index `idx_audit_log_deleted_target_actor ON audit_log (target_id, actor_id) WHERE action = 'simulation_deleted'` (one row per deleted run). Same index in the SQLite test schema. No data, RLS or grant change. Plan: Seq Scan → Index Only Scan. | Fixed in code; **not applied to production** (see §10) |
| IR-LOW-04 | Low | Scroll arrows now overlay the nav edges (absolute) instead of taking flex space, so showing one no longer narrows the nav; `scroll-padding-inline` keeps focused tabs clear of them. New Playwright test (signed out and signed in, 390–1440 px, plus a 1024–1140 px resize sweep up and down). `capture_ui.py` gains a 1024×768 viewport. | Fixed |
| IR-LOW-05 | Low | 30 s idle health check: skips a tick while a check is unanswered or while a job is being polled (polling already refreshes health); ignores answers after unmount; after 3 consecutive failures (90 s) shows "GPU worker status unknown · the API has not answered recent checks"; any fresh answer clears it. Local mode unchanged (no timer). | Fixed |
| IR-LOW-06 | Low | New Vitest `recordedBenchmarks.test.tsx` checks the rendered page: DDP only in the training table, labelled "sample-parallel (Gloo)", training scope says "sample parallelism … does not split the spatial domain", no DDP/Gloo wording in inference or domain-decomposition sections, XPINN/cPINN heading "experimental, not used in production", every displayed number equals `recordedBenchmarks.ts` row by row, sources and hashes shown. Python test tightened (DDP rows must be training rows). No benchmark value changed. | Fixed |

### Informational findings (inspected, retained)

| ID | Decision | Reason |
|---|---|---|
| IR-INFO-01 | Retained | `alg` echoed in a JSON 401 body; no HTML context, no secret, no correctness impact. |
| IR-INFO-02 | Retained | PEM whitespace change resets a worker to `pending`: fail-closed, operator-only flow. |
| IR-INFO-03 | Retained | `snapIc` only pre-fills the form from canonical case metadata (true values are round, e.g. 300 K + 100 K, sampled inexactly on a grid); it never alters a value the user typed. |
| IR-INFO-04 | Retained | UX trade-off on touch devices; evidence scope still reachable by expanding the card. |
| IR-INFO-05 | Retained | Review-package range pointer predates later commits; this report supersedes it for this release. |

## 2. Changed files

| File | Why |
|---|---|
| `src/thermosim/worker/client.py` | IR-MED-01 single-PUT upload, expiry check, error classes, idle timeout |
| `src/thermosim/worker/runner.py` | IR-MED-01 `upload_with_fresh_urls` (fresh URL per try, 3 tries) |
| `src/thermosim/backend/artifacts.py` | IR-LOW-01 link rejection |
| `src/thermosim/backend/hybrid_service.py` | IR-LOW-02 storage-auth delete error |
| `src/thermosim/backend/hybrid_repo.py` | IR-LOW-03 index in SQLite schema |
| `infra/migrations/004_audit_log_deletion_lookup_index.sql` | IR-LOW-03 migration (new) |
| `infra/DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md` | Migration order now includes 004, expected versions `2,3,4,5` |
| `frontend/src/components/Navbar.tsx` | IR-LOW-04 overlay arrows |
| `frontend/src/App.tsx`, `frontend/src/components/ContextStrip.tsx` | IR-LOW-05 polling; IR-LOW-02 history refresh |
| `.github/workflows/ci.yml` | Runs the torch-free link tests on Linux (real file symlinks) |
| `tests/_e2e_support.py` | `build_frontend_isolated(env_overrides=…)` for the nav test |
| `reports/production/ui_evidence/capture_ui.py` | 1024×768 viewport |
| Tests (new) | `tests/test_hybrid/test_worker_upload_retry.py`, `test_local_artifact_store_links.py`, `test_migration_004_audit_index.py`, `tests/test_nav_overflow_e2e.py`, `frontend/src/__tests__/recordedBenchmarks.test.tsx` |
| Tests (extended) | `test_hybrid_worker_e2e.py`, `test_l3_deletion_recovery.py`, `test_recorded_benchmarks_export.py`, `quotaAndDelete.test.tsx`, `workerHealthRefresh.test.tsx`; `test_postgres_live.py` expects migration versions `[2,3,4,5]` |

## 3. Migrations

`004_audit_log_deletion_lookup_index.sql` (schema version 5). Verified on a disposable PostgreSQL 18.6: applying all migrations twice is harmless; RLS on, zero policies, `anon`/`authenticated` have no access; the planner uses the index (`hardening_evidence/ir_low_03_query_plans.txt`). Already-applied migrations 001–003 are untouched.

## 4–7. Tests, regression, audits, scientific evidence

See [`ENGINEERING_HARDENING_TEST_EVIDENCE.md`](ENGINEERING_HARDENING_TEST_EVIDENCE.md).

## 8–9. CI, deployment and live production verification

Release commit `ae69c44`. CI run `50823896697` success (both jobs). Render `dep-dckjimvf3r2c739sf87g` live on `ae69c44`; Vercel `dpl_CeTSZREy1BkjFiG3pQincrWom1zG` READY on `ae69c44`, serving the new bundle. Live readiness, auth, CSP, nav at 1024 px and retained data (4 jobs, 915,204 B) verified; details in the evidence file §6–§7.

## 10. Remaining limitations and blocked checks

- **Migration 004 is not applied to the production database.** Production migrations are applied by hand in the Supabase SQL editor; this changes the production schema and needs the owner's explicit approval. The API is correct without it (the repeat-DELETE lookup is just a sequential scan on a small table).
- **The running RTX 5070 worker still runs the pre-release upload client** until it is restarted; the Cloud API side is deployed by Render. Restarting the worker stops a long-running process and was not done without approval.
- File-symlink test skipped on this Windows machine (needs Developer Mode); it runs on Linux CI. Directory links (junctions) are tested here.
- Signed-in GPU submit, real upload retry against Supabase S3, real storage-credential failure and live L3 retry were **not** exercised in production (no production jobs or fault injection, by rule).
- The nav test renders the signed-in header from a seeded placeholder session against a local backend whose `deployment_mode` is rewritten to `hybrid_api`; it tests layout, not authentication.
- `pip-audit` flags 16 packages in the local `.venv` (52 advisories) that belong to other tooling and are in neither the project's dependencies, its extras, `requirements.lock.txt` nor `infra/requirements-cloud.txt`; not upgraded. `torch`/`torchvision` `+cu130` wheels cannot be audited from PyPI.
- No screen-reader audit; WCAG checks are automated (axe) only. XPINN/cPINN remains experimental.

## 11. Verdict

**PASS WITH LIMITATIONS** — all seven findings resolved in code and tested; deployed and verified in production except that migration 004 is not applied and the worker still runs the previous upload client (both await the owner's approval). See evidence §8.
