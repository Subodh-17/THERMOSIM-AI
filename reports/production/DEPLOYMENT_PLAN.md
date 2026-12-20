# THERMOSIM AI — Production Deployment Plan

**Status:** **Phase B Local Preparation Complete — Ready for Review, Commit/Push Approval & External Account Provisioning**  
**Target Stack:** Vercel (Frontend) + Render Free (FastAPI `hybrid_api`, `singapore`) + Supabase Free (`lydjkfrldbqlfccjbjck`, `ap-south-1`, PostgreSQL `17.12`, `ES256` JWKS) + Cloudflare R2 (private artifact storage, `region=auto`) + Local Windows RTX 5070 Outbound-Only Worker.

---

## Sequenced Phase Gates

| Phase | Scope | Prerequisite / Approval Gate | Verification Criteria |
| :---: | :--- | :--- | :--- |
| **Phase A** | Read-only repo, infra, DB SQL, storage, auth, and Vercel-mismatch audit | Completed | Initial 4 reports in `reports/production/` |
| **Phase B** | **Local implementation & audit** (`vercel.json`, R2 `ping()` + `THERMOSIM_R2_REGION`, Render/Dockerfile updates, Supabase `ES256`/PG `17.12` read-only audit, regression tests, updated reports) | **Completed locally (uncommitted diff awaiting review)** | `32/32` hybrid pytest, `18/18` CSP/R2/regression pytest, `70/70` Vitest, `tsc=0`, `vite build=0`, PDF/checkpoint hashes verified |
| **Phase B-Commit** | Review diff, commit & push Phase B prep changes to `origin/master` | **Explicit owner approval to commit & push** | Clean `master` pushed; GitHub Actions CI green |
| **Phase C** | Start Docker Desktop to test `docker build -f infra/Dockerfile.api .` locally (optional pre-Render check); **create private Cloudflare R2 bucket** (`thermosim-artifacts-private`, zero public access, scoped R/W/D token, `abort incomplete multipart uploads = 1 day`) | **Docker Desktop running** + **Cloudflare account & R2 API token** | Local image builds without Torch; signed R2 `HeadBucket` probe succeeds (`ok`) |
| **Phase D** | Configure **GitHub OAuth** in Supabase `lydjkfrldbqlfccjbjck` Auth, **apply migrations `001` then `002`** as `postgres` owner role, verify `schema_migrations = [2, 3]` and PostgREST `anon`/`authenticated` lockout | **Owner approval to apply migrations & configure GitHub OAuth app** | Real issued JWT header shows `alg: ES256`; `curl /rest/v1/workers` with anon key refused (`401`/`403`) |
| **Phase E** | Deploy **Render Free** Web Service from `infra/render.yaml` (`region: singapore`, `plan: free`, `/api/health/ready`) and inject secrets | **Render account + Supabase DB URL + R2 credentials + planned Vercel origin** | `/api/health/live` `200`, `/api/health/ready` `200` (`database=ok`, `artifact_store=ok`, `worker_status=offline`) |
| **Phase F** | Deploy **Vercel** (`frontend/` root, `npm run build` -> `dist/`), set public `VITE_*` vars, update Render `THERMOSIM_CORS_ORIGINS` & Supabase Redirect URLs to exact Vercel HTTPS URL | **Vercel account + Phase E live API URL** | HTTPS live, strict CSP/HSTS headers served, SPA deep links work, PKCE login/refresh/logout works, zero secrets in JS bundle |
| **Phase G** | Enroll **local RTX 5070 worker** (`rtx5070-laptop-01`, Ed25519 private key stays local) + run full live end-to-end verification (Vercel -> Supabase -> Render -> Worker -> R2 -> Visualize/Compare -> cross-user isolation) | **Phases C–F complete + admin JWT** | Worker online with zero listening ports; all live E2E checks pass |

---

## Key Operational Constraints on Free Tiers

- **Render Free (`plan: free`):** Sleeps after 15 minutes of inactivity (~30–60 s cold start) and enforces 512 MB RAM (`THERMOSIM_MAX_CONCURRENT_COMPARES=1` kept intentionally).
- **Supabase Free (`lydjkfrldbqlfccjbjck`):** Pauses after 7 days of inactivity; keep-alive or manual resume required before demos.
- **Cloudflare R2:** Private bucket only (zero public access, zero `x-amz-acl` headers). Add lifecycle rule `abort incomplete multipart uploads = 1 day`; do **not** add an age-based delete rule on `results/`.
- **Local Fallback (`ADR-026`):** `THERMOSIM_DEPLOYMENT_MODE=local` remains completely unchanged and functional on the Windows workstation without any cloud dependency.
