# THERMOSIM AI — Production Deployment Plan

**Status:** **Phase B Pushed (`1b83dfd`, CI Green) — Phase C Blocked on Cloudflare Dashboard R2 Opt-In**  
**Target Stack:** Vercel (Frontend) + Render Free (FastAPI `hybrid_api`, `singapore`) + Supabase Free (`lydjkfrldbqlfccjbjck`, `ap-south-1`, PostgreSQL `17.12`, `ES256` JWKS) + Cloudflare R2 (private artifact storage, `region=auto`, `apac`) + Local Windows RTX 5070 Outbound-Only Worker.

---

## Sequenced Phase Gates

| Phase | Scope | Prerequisite / Approval Gate | Verification Criteria |
| :---: | :--- | :--- | :--- |
| **Phase A** | Read-only repo, infra, DB SQL, storage, auth, and Vercel-mismatch audit | Completed | Initial 4 reports in `reports/production/` |
| **Phase B / B.1 / B.2** | Local implementation (`vercel.json`, R2 `ping()` + `THERMOSIM_R2_REGION`, Render/Dockerfile updates), review, evidence restore, Docker build & smoke test | Completed | `35/35` CSP+hybrid pytest, `70/70` Vitest, `tsc=0`, `vite build=0`, Docker `thermosim-cloud-api:phase-b` smoke-tested |
| **Phase B-Commit** | Committed & pushed `1b83dfd044ec92f062beec9eddc2d8a02802132a` to `origin/master` | Completed | GitHub Actions CI run `50634638686` `success` |
| **Phase C** | Enable R2 in Cloudflare Dashboard (payment method + terms), create private `thermosim-artifacts-private` (`apac`, lifecycle `abort incomplete multipart uploads = 1 day`) + bucket-scoped `Object Read & Write` API token, run live R2 smoke tests & backend regressions | **BLOCKED — Owner must enable R2 in Cloudflare Dashboard & confirm pay-as-you-go overage billing** | Live SigV4 `HeadBucket`, upload/download/SHA-256/delete under `deployment-smoke-tests/`, invalid-cred/wrong-bucket checks, secret-free logs, `/api/health/ready` `artifact_store=ok` |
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
