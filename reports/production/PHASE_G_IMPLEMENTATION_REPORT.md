# THERMOSIM AI — Phase G Implementation Report

**Timestamp:** `2026-12-20T23:19+05:30`  
**Branch / Base HEAD:** `master` @ `1b83dfd044ec92f062beec9eddc2d8a02802132a` (uncommitted local remediation; **no commit, push, deploy, or live Supabase migration applied**)  
**Constraint Check:** `$0/month`, zero credit cards, zero Cloudflare R2 activation, zero secrets printed or committed, scientific checkpoints untouched.

---

## 1. Summary of Implemented Remediations

| Priority | Blocker Remediated | Implementation | Status |
| :---: | :--- | :--- | :---: |
| **1** | Missing `850 MiB` storage soft cap & owner deletion | DB-backed atomic quota reservations (`reserved_upload_bytes`), `deletion_requested_at`, advisory lock `thermosim_storage_quota`, HTTP `507 storage_quota_exceeded`, S3 HTTP `413`/`507` mapping, owner-scoped `DELETE /api/simulations/{id}` preserving `audit_log`, forward-only migration `003_storage_quota_and_deletion.sql` (local test DB only), frontend API client + `507` error messaging + two-step inline Delete confirmation | **DONE & TESTED** |
| **2** | `frontend/.env.local` leaking into Vitest & Playwright E2E | `envDir: "./src/__tests__"` in `frontend/vitest.config.ts`; stripped `VITE_*` + explicit empty `VITE_*` overrides in `build_frontend_isolated()` (`tests/_e2e_support.py`). User's `frontend/.env.local` untouched; production Vite build behavior preserved | **DONE & TESTED** |
| **3** | 8 Phase F Python Playwright E2E failures | Root cause verified directly in leftover Phase F E2E JS bundles (`VITE_API_BASE_URL:"http://127.0.0.1:8000"` baked in). All 8 E2E tests now pass without skips or weakened assertions | **DONE & TESTED** |
| **4** | Stale auth status in Phase F reports | Reconciled all 4 `PHASE_F_*.md` reports to record succeeded local browser GitHub login (`alg: ES256`, `kid: 2d97d27a-a1ad-4270-8f17-281bfb9d1b0b`, `typ: JWT`, `?code=` scrubbed, `GET /api/simulations` → `200 []`) while keeping production domain auth clearly marked pending | **DONE** |

---

## 2. Exact Files Changed / Added

### Created
- `infra/migrations/003_storage_quota_and_deletion.sql` (forward-only, idempotent `schema_migrations.version = 4`; **NOT** applied to live Supabase)
- `tests/test_hybrid/test_storage_quota_and_deletion.py` (7 test functions covering all 14 required quota & deletion scenarios across SQLite and disposable local PostgreSQL 18.6)
- `frontend/src/__tests__/quotaAndDelete.test.tsx` (2 unit tests: `deleteSimulation` + `507 storage_quota_exceeded` envelope preservation + two-step inline delete confirmation)
- `reports/production/PHASE_G_*.md` (5 reports) and `reports/production/DEPLOYMENT_CHECKLIST.md`

### Modified
- `src/thermosim/backend/core.py` — `DEFAULT_MAX_STORAGE_BYTES = 850 * 1024 * 1024` (`891_289_600` B), `max_storage_bytes` & optional `max_user_storage_bytes` settings, env parsing & `__post_init__` validation
- `src/thermosim/backend/artifacts.py` — `map_storage_http_error()` mapping HTTP `413`/`EntityTooLarge` → `413 artifact_too_large` and HTTP `507`/`InsufficientStorage` → `507 storage_quota_exceeded`; fail-closed `delete_object()` treating only `404` as idempotent success
- `src/thermosim/backend/schemas.py` — `ResourceLimitsInfo.max_storage_bytes` and `SimulationDeleteResponse`
- `src/thermosim/backend/hybrid_repo.py` — `HybridJobRepository` Protocol, `PostgresHybridRepository`, and `SQLiteHybridRepository` (safe `ALTER TABLE` migration for existing SQLite DBs): `get_storage_usage()`, advisory-locked quota checks in `enqueue_job()`, `mark_uploading()`, and `complete_job()`, `release_upload_reservation()`, reservation clearing in `complete_job()`/`fail_job()`/cancel/`reap_expired()`, `begin_delete_job()`, `finalize_delete_job()`, duplicate-completion no-double-count, `deletion_requested_at` guards, preserved `audit_log`
- `src/thermosim/backend/hybrid_service.py` — wired quota caps into `submit_simulation()`, `worker_upload_url()` (with `try/except` reservation release), `worker_complete_job()`, `system_info()`, `list_simulations()`, `get_metadata()`, `_load_completed_arrays()`, and `delete_simulation()`
- `src/thermosim/backend/hybrid_api.py` — added `DELETE /api/simulations/{simulation_id}` (`SimulationDeleteResponse`)
- `frontend/src/types/api.ts` — `ResourceLimitsInfo.max_storage_bytes?` and `SimulationDeleteResponse`
- `frontend/src/api/client.ts` — `apiClient.deleteSimulation(simulationId)`
- `frontend/src/App.tsx` — friendly `507 storage_quota_exceeded` message stating completed results are preserved; `handleDeleteSimulation()` passed to `OverviewDashboard` in `hybrid_api` mode
- `frontend/src/components/OverviewDashboard.tsx` — optional `onDeleteSimulation` prop with explicit two-step inline `Delete` → `Confirm` / `Cancel` controls on terminal runs (zero native dialogs)
- `frontend/vitest.config.ts` — added `envDir: "./src/__tests__"`
- `tests/_e2e_support.py` — isolated `build_frontend_isolated()` env from developer `frontend/.env.local`
- `tests/test_hybrid/test_network_separated_pg_e2e.py` — isolated `build_env` from `frontend/.env.local` (`VITE_SUPABASE_*` cleared so Playwright signs in against the local mock OIDC server instead of live Supabase)
- `tests/test_hybrid/test_postgres_live.py` — expects `schema_migrations == [2, 3, 4]`, asserts `reserved_upload_bytes`, `deletion_requested_at`, `idx_jobs_storage_committed`, and `idx_jobs_storage_reserved`

### Backups
Pre-edit backups were saved inside `runs/phase_g_backup/` (git-ignored by `runs/`).

---

## 3. Remaining External Dependencies / Required Future Migrations
1. **Apply `infra/migrations/003_storage_quota_and_deletion.sql` to live Supabase (`lydjkfrldbqlfccjbjck`)** before deploying the Phase G Cloud API image (confirmed live DB currently remains at `schema_migrations = [2, 3]`).
2. **Provision Render Free (`singapore`) & Vercel Hobby** with production environment variables (`?sslmode=require` on `THERMOSIM_DATABASE_URL`, exact HTTPS origins).
3. **Configure exact production OAuth redirect URLs** (Supabase Auth & GitHub OAuth app) and re-test login on the assigned Vercel domain.
4. **Enroll local RTX 5070 worker** (Ed25519 keypair, `active` registration) against the live Render API URL.
