# THERMOSIM AI Hybrid Deployment, Secrets & Rollback Runbook

**Scope:** Phase 6 deployment preparation (no live cloud services provisioned yet).

---

## 1. Secrets Inventory (Zero Secrets in Git / Container Images)

| Secret / Parameter | Owner Tier | Storage Location | Rotation Strategy |
| :--- | :--- | :--- | :--- |
| `THERMOSIM_DATABASE_URL` | Render Cloud API | Render Secret Environment (`port 5432` Session Pooler, `sslmode=require`) | Rotate Supabase DB password quarterly; redeploy Render env. |
| `THERMOSIM_OIDC_ISSUER`, `THERMOSIM_OIDC_AUDIENCE`, `THERMOSIM_OIDC_JWKS_URL` | Render Cloud API | Render Env Config (JWKS public keys) | Automatic via Supabase Auth JWKS rotation. |
| `THERMOSIM_R2_ENDPOINT_URL`, `THERMOSIM_R2_BUCKET`, `THERMOSIM_R2_REGION`, `THERMOSIM_R2_ACCESS_KEY_ID`, `THERMOSIM_R2_SECRET_ACCESS_KEY` | Render Cloud API | Render Secret Environment | Supabase Storage S3 (`ap-south-1`, Free tier); rotate project S3 keypair quarterly (Cloudflare R2 not activated under `$0/mo` constraint). |
| `VITE_API_BASE_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY` | Vercel SPA | Vercel project environment variables (public client values only) | Regenerate anon key via Supabase Auth if exposed/compromised. |
| `THERMOSIM_WORKER_PRIVATE_KEY_FILE` (Ed25519 PEM) | Local Windows 11 RTX 5070 Host | Local host filesystem (`0o600` ACL, excluded from git via `runs/` ignore) | Run `python -m thermosim.worker keygen` -> register (Ed25519 only; re-registering an existing `worker_id` with a new key resets it to `pending`) -> activate -> revoke old `worker_id`. |

---

## 2. Database Migration, Backup & Enrollment Order

1. **Apply the schema migrations in order:** run [001_hybrid_schema_v2.sql](./migrations/001_hybrid_schema_v2.sql), [002_lock_down_data_api.sql](./migrations/002_lock_down_data_api.sql), [003_storage_quota_and_deletion.sql](./migrations/003_storage_quota_and_deletion.sql), then [004_audit_log_deletion_lookup_index.sql](./migrations/004_audit_log_deletion_lookup_index.sql), in the Supabase SQL Editor or with `psql` / migration runner, before starting the Render Cloud API. Check that `SELECT version FROM schema_migrations ORDER BY version;` returns `2, 3, 4, 5`. (004 only adds an index; the API runs correctly without it, just with a slower repeat-DELETE lookup.)
   - Migration 002 enables row-level security, with no policies, on every table and revokes the Supabase `anon` and `authenticated` roles. Without it, anyone holding the public anon key could read and write jobs and workers through `https://<ref>.supabase.co/rest/v1/`.
   - The Cloud API's `DATABASE_URL` must connect as the role that ran the migrations (the table owner), because an owner bypasses RLS. Do not use a role that only has granted privileges.
   - Smoke check: `curl -H "apikey: <anon key>" https://<ref>.supabase.co/rest/v1/workers` must be refused (HTTP 401 or 403, or a permission-denied error), never a JSON row list.
2. **Backups:** The Supabase free plan has no automatic backups. Before every migration, and once a week otherwise, copy the database with `pg_dump -Fc --no-owner --no-acl --schema=public` through the session pooler, then restore the copy into an empty local database and compare the rows. Daily backups and Point-in-Time Recovery need a paid plan. Enable Cloudflare R2 bucket versioning and one lifecycle rule, `abort incomplete multipart uploads = 1 day`; keep zero public bucket access.
   - Do **not** add an age-based delete rule on `results/`. R2 cannot tell an orphaned object from a live result, so such a rule would delete completed results that the database still lists.
   - Orphaned objects (corrupt, expired or failed uploads) are deleted by the Cloud API's reaper.
   - Phase G implements an `850 MiB` (`891,289,600` B) DB-backed soft quota (`507 storage_quota_exceeded`) and explicit owner-scoped `DELETE /api/simulations/{id}`; completed artifacts are never silently deleted.
3. **Provision Render Cloud API:** Connect Git remote -> deploy Web Service using [render.yaml](./render.yaml) & [Dockerfile.api](./Dockerfile.api), injecting [`.env.cloud.example`](./.env.cloud.example) values cleanly. Verify `GET /api/health/live` -> `200` and `GET /api/health/ready` -> `200` (`database="ok"`, `artifact_store="ok"`, `worker_status="offline"`).
4. **Frontend SPA Preparation (Vercel):** [frontend/.env.example](../frontend/.env.example) documents `VITE_API_BASE_URL`, Supabase Auth, and OIDC PKCE variables, [frontend/vercel.json](../frontend/vercel.json) supplies HSTS/CSP/security/cache headers and SPA deep-link rewrites (mirrored in [frontend/public/_headers](../frontend/public/_headers) for portability). **The CSP `connect-src` names the Render API and Supabase origins explicitly: if `VITE_API_BASE_URL` or the Supabase project changes, update `connect-src` in both files (`tests/test_frontend_csp.py` pins them) or every API call is blocked by the browser.**, [client.ts](../frontend/src/api/client.ts) injects Bearer tokens + single-flight `401` refresh retry, and [pkceAuth.ts](../frontend/src/auth/pkceAuth.ts) implements full WebCrypto OAuth2 PKCE `S256` login/logout UI.
5. **Enroll Local RTX 5070 Worker:**
   - On Windows workstation: `python -m thermosim.worker keygen --worker-id rtx5070-laptop-01 --key-out runs/worker/worker_ed25519.pem`.
   - Admin inserts row into `workers` (`status='pending'`) and promotes `status='active'` (or invokes `POST /api/admin/workers/register` & `/active`).
   - Launch outbound worker: `python -m thermosim.worker run --worker-id rtx5070-laptop-01 --cloud-url https://<render-host> --key-file runs/worker/worker_ed25519.pem`.

---

## 3. Rollback Procedures

`.github/workflows/uptime.yml` checks the website and the API four times a day. `API ASLEEP` means not confirmed: the host does not start a sleeping server for GitHub. The check fails when nothing healthy was seen for seven days; open the website, then run it again.

- **Worker Compromise / Rogue Behavior:** `UPDATE workers SET status = 'revoked' WHERE worker_id = '<id>';` (or `POST /api/admin/workers/<id>/revoked`). Takes effect immediately across all Cloud API instances.
- **Cloud API Regression:** Roll back Render deployment to previous immutable image/commit tag (expand-only `001_hybrid_schema_v2.sql` stays backwards-compatible).
- **Frontend Auth/UI Issue:** Instant Vercel rollback to previous deployment (`< 60s`).
- **Live Demo Workstation Fallback (`ADR-026`):** Stop `thermosim.worker` and run existing single-process local stack (`THERMOSIM_DEPLOYMENT_MODE=local`, `start_app.ps1`) on the Windows 11 laptop cleanly with zero dependency on external cloud outages.
