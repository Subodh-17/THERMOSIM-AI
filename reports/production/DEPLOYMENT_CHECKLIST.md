# THERMOSIM AI — Production Deployment Checklist

**Last Updated:** `2026-12-20T23:19+05:30`  
**Current Readiness Verdict:** `CONDITIONALLY READY — EXTERNAL BLOCKERS REMAIN` (strict `$0/month`, no credit card)

*See [`PHASE_F_DEPLOYMENT_CHECKLIST.md`](PHASE_F_DEPLOYMENT_CHECKLIST.md) for historical Phase F baseline.*

## Completed (Pre-Deployment Gates Passed)
- [x] **Supabase Free Project (`lydjkfrldbqlfccjbjck`, `ap-south-1`):** `plan: "free"`, `tier: "tier_free"`, PG `17.12`, migrations `001` & `002` applied, RLS enabled + `0` policies + `anon`/`authenticated` revoked (`12/12` PostgREST `401`).
- [x] **Supabase Private Storage S3:** `thermosim-artifacts-private` (`public=false`, `32 MiB`/file, `0` objects), SigV4 + `x-amz-checksum-sha256` verified live, rotated keypair `thermosim-ai-backend` active, old key rejected `403`.
- [x] **Auth (Local Browser + Live JWKS):** GitHub OAuth enabled, `ES256` JWKS live (`kid: 2d97d27a-a1ad-4270-8f17-281bfb9d1b0b`), `HS256`/forged/missing rejected `401`, **local browser GitHub login succeeded** (`?code=` scrubbed, `GET /api/simulations` → `200 []`).
- [x] **Phase G Storage Quota & Deletion (Local):** `850 MiB` DB-backed soft cap (`507 storage_quota_exceeded`), S3 `413`/`507` mapping, owner-scoped `DELETE /api/simulations/{id}`, migration `003_storage_quota_and_deletion.sql` verified on disposable local PG 18.6 (`7/7` quota tests + `5/5` PG live tests).
- [x] **Frontend Test Isolation (Local):** `vitest.config.ts` (`envDir: "./src/__tests__"`) + `tests/_e2e_support.py` (`build_frontend_isolated()`), `frontend/.env.local` untouched.
- [x] **Docker & Full Regressions:** `thermosim-cloud-api:phase-g` (`UID=10001`, torch-free, `PT_FILES=0`, fail-closed), `286/286` Python pytest (incl. all 8 Playwright E2E), `72/72` Vitest, `tsc --noEmit`, Vite prod build, CSP SHA-256 match, all 5 checkpoint SHA-256 + `WCE_Hackathon_2027_PS3.pdf` match.

- [x] **Phase H3 Config Fixes & Clean Build Audit:** `infra/render.yaml` (`THERMOSIM_R2_REGION=ap-south-1`, `THERMOSIM_MAX_STORAGE_BYTES=891289600`), `.github/workflows/ci.yml`, `infra/DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md`, `22/22` CI torch-free cloud API suite, `npm audit --omit=dev` (`0` vulnerabilities), clean Vercel-equivalent build (`CLEAN_PROD_BUILD_HITS=[]`, CSP SHA-256 match).

## Remaining External Steps (Manual Dashboard Import / Auth Required)
1. [x] **Verify & push Phase G+H3 commit** — pushed `96f4572e1ced3485b1958c9bb5d677e794b7bb75` to `origin/master`; GitHub Actions CI run [`50661616568`](https://github.com/Subodh-17/THERMOSIM-AI/actions/runs/50661616568) **`success`** (`frontend-build-and-test` `50s`, `cloud-api-torch-free` `36s`). See [`PHASE_H4_PUSH_AND_CI_REPORT.md`](PHASE_H4_PUSH_AND_CI_REPORT.md).
2. [x] **Apply `infra/migrations/003_storage_quota_and_deletion.sql` to live Supabase** (`lydjkfrldbqlfccjbjck`) — applied `2026-12-20T17:59:41Z`, verified `schema_migrations = [2, 3, 4]`, `idx_jobs_storage_*` & `jobs_reserved_upload_bytes_check` valid, RLS enabled with `0` policies and `0` grants to `anon`/`authenticated`. See [`PHASE_H2_PRODUCTION_MIGRATION_REPORT.md`](PHASE_H2_PRODUCTION_MIGRATION_REPORT.md).
3. [x] **Render Free live (`srv-dckaeotbedkc73a25jfg`, `https://thermosim-cloud-api-4dkc.onrender.com`):** `/api/health/live` `200`, `/api/health/ready` `200` (`database="ok"`, `artifact_store="ok"`, `worker_status="offline"`), `torch_version=null`, `/api/simulations` `401`, strict CORS (`https://thermosim-ai.vercel.app` `200`, untrusted `400`).
4. [x] **Vercel Hobby live (`dpl_8rnzK9usCSUPqnvocYpEbxLcUWoP`, `https://thermosim-ai.vercel.app`):** `READY`, `5/5` public prod env vars, public prod + SSO-protected raw deploy URL (`302`), CSP/HSTS/headers/SPA fallback verified, Desktop & Mobile Playwright passed (`0` page errors, `0` horizontal overflow). See [`PHASE_H5_2_VERCEL_DEPLOYMENT_REPORT.md`](PHASE_H5_2_VERCEL_DEPLOYMENT_REPORT.md).
5. [~] **Production OAuth Redirects & Live Login:** PKCE `S256` authorize URL + `redirect_to=https://thermosim-ai.vercel.app/` verified live (`302` → `github.com`). Remaining: visually confirm Supabase/GitHub exact allowlist (zero wildcards) and perform 1 interactive GitHub login → `?code=` scrub → `GET /api/simulations` `200` → sign-out check.
6. [ ] **Enroll Local RTX 5070 Outbound-Only Worker:** Generate local Ed25519 keypair (`runs/worker/worker_ed25519.pem`, never commit), register public key as `active`, grant `runner` role to authorized demo user(s), confirm online status + zero inbound listening ports.
7. [ ] **Live Production Smoke Test:** GitHub login on Vercel HTTPS → `GET /api/simulations` → submit `Case-0` & `Case-2B` → RTX 5070 executes & uploads → visualize/compare → owner `DELETE` frees quota → cross-owner `404` → sign out.
8. [ ] **Record Production Evidence & Stop Local Dev Daemons** if no longer needed.
