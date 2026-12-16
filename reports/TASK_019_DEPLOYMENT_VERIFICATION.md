# TASK 019 — Phase 5 Deployment Preparation & Readiness Report

**Live Public Cloud Status:** **`BLOCKED BY EXTERNAL PREREQUISITE`** (Render, Supabase, Cloudflare R2, and Cloudflare Pages credentials/accounts are not provisioned in this workspace; external deployment authorization required).  
**Local Deployment Prep & Torch-Free Verification Status:** **`PASS`** (with local Docker Engine build caveat noted below).

---

## 1. Deployment Artifacts & Readiness Checks Verified

| Artifact / Check | Purpose | Verification Evidence |
| :--- | :--- | :--- |
| [infra/Dockerfile.api](file:///F:/wce%202027%20thermosim%20AI/infra/Dockerfile.api) + [.dockerignore](file:///F:/wce%202027%20thermosim%20AI/.dockerignore) | Unprivileged non-root (`thermosim`, UID `10001`) Python 3.11-slim CPU Cloud API image (`port ${PORT:-8000}`), copying JSON manifests only | Static audit verified copied canonical JSON manifests total **`43,095` B (`~42 KB`)**; `.pt`/`.npz`/`frontend/`/`tests/` excluded cleanly. **Live `docker build` blocked locally** because `com.docker.service` daemon is stopped (`open //./pipe/dockerDesktopLinuxEngine` unavailable). |
| [infra/requirements-cloud.txt](file:///F:/wce%202027%20thermosim%20AI/infra/requirements-cloud.txt) + [tests/test_dependencies_lock.py](file:///F:/wce%202027%20thermosim%20AI/tests/test_dependencies_lock.py) | Cloud API torch-free dependency lock (`fastapi`, `uvicorn`, `psycopg`, `PyJWT`, `cryptography`, `httpx`, `numpy`, `scipy`, `pydantic`, `psutil`) | Verified `TORCH_IN_CLOUD_REQ: False` and `test_dependencies_lock.py`: **`3 passed in 3.76s`**. |
| Torch-Free Uvicorn Live Process | Live `uvicorn thermosim.backend.app:app` booted under `sys.modules['torch'] = None` connected to real PostgreSQL 18.6 | Verified in `test_network_separated_pg_e2e.py`: `/api/health/live` -> `200`, `/api/health/ready` -> `200`, `torch_version: null`. |
| [infra/render.yaml](file:///F:/wce%202027%20thermosim%20AI/infra/render.yaml), [infra/.env.cloud.example](file:///F:/wce%202027%20thermosim%20AI/infra/.env.cloud.example), [infra/.env.worker.example](file:///F:/wce%202027%20thermosim%20AI/infra/.env.worker.example) | Cloud API & outbound worker configuration templates | Checked port binding (`0.0.0.0` behind Render TLS proxy), `healthCheckPath: /api/health/ready`, fail-closed missing env `ValueError`, migration ordering, and rollback steps in [DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md](../infra/DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md). |
| [frontend/.env.example](file:///F:/wce%202027%20thermosim%20AI/frontend/.env.example) + [frontend/public/_headers](file:///F:/wce%202027%20thermosim%20AI/frontend/public/_headers) + `vite build` | Cloudflare Pages SPA + Supabase/OIDC PKCE build configuration & HSTS/security headers | Verified clean `tsc --noEmit` (`0`) + `vite build` (`46.09s`) and end-to-end Vite preview + Playwright PKCE OAuth login flow (`test_network_separated_pg_e2e.py`). |

---

## 2. Exact Remaining Provider Prerequisites to Cut Over Live

1. **GitHub Remote:** Create/authorize GitHub repository (`gh auth` currently active for `Subodh-17`, `git remote -v` empty) and push verified release commit.
2. **Supabase Project (PostgreSQL 16 + Auth):** Provision Supabase project, apply [001_hybrid_schema_v2.sql](../infra/migrations/001_hybrid_schema_v2.sql) via SQL Editor/`psql`, enable GitHub/Google OAuth provider with Cloudflare Pages callback redirect URL, and copy Session Pooler DSN (`port 5432`, `sslmode=require`) + JWKS/Issuer URLs.
3. **Cloudflare R2 & Pages:** Create private R2 bucket (`thermosim-artifacts-private`, zero public access, scoped API token) and connect Cloudflare Pages (`frontend`, `npm run build`, `dist`) setting `VITE_API_BASE_URL`, `VITE_SUPABASE_URL`, and `VITE_SUPABASE_ANON_KEY`.
4. **Render Cloud API:** Deploy Docker Web Service (`infra/Dockerfile.api`) with Render secrets matching [`.env.cloud.example`](../infra/.env.cloud.example) and strict `THERMOSIM_CORS_ORIGINS=https://<pages-domain>`.
5. **Local RTX 5070 Worker Enrollment:** Run `python -m thermosim.worker keygen`, register public key as `active` in `workers`, and start `python -m thermosim.worker run` pointing at the live Render HTTPS URL.
