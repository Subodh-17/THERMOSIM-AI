# THERMOSIM AI — Phase F Safe Deployment Checklist

**Target Verdict:** `CONDITIONALLY READY — BLOCKERS REMAIN` (strict `$0/month`, no credit card)

## Safe Deployment Sequence

1. **Resolve Critical / High Blockers (Code + Auth Verification):**
   - [x] Complete Phase E.4 manual browser GitHub login at `http://127.0.0.1:5173/`; verified `?code=` scrubbed, JWT header `alg: ES256`, `kid: 2d97d27a-a1ad-4270-8f17-281bfb9d1b0b`, `typ: JWT`, `GET /api/simulations` returned `200 []` against live Supabase DB & private Storage S3. *(Production domain auth still pending Vercel/Render deployment.)*
   - [ ] Stop local Phase E.4 dev daemons once verified (`127.0.0.1:8000` and `127.0.0.1:5173`).
   - [ ] *(Recommended before public multi-user rollout)* Implement `850 MiB` storage soft cap (`507 storage_quota_exceeded`), S3 `507`/`413` mapping, and owner-scoped `DELETE /api/simulations/{id}`.
   - [ ] *(Recommended)* Fix `.env.local` test-isolation leak in `frontend/src/__tests__/pkceAuth.test.tsx:247` and Playwright `build_frontend_isolated()` helper so local suites pass even when `frontend/.env.local` exists.
   - [ ] Visually confirm Supabase Auth **URL Configuration** contains exact redirect URLs only (zero wildcards).
   - [ ] Commit & push approved updates (including refreshed `reports/production/*.md`) to `origin/master`; confirm GitHub Actions CI green.

2. **Final Local Regression:**
   - [ ] `.\.venv\Scripts\python.exe -m pytest` (with test-isolation fix) → all green.
   - [ ] `cd frontend; npx tsc --noEmit && npm test -- --run && npm run build` → all green.
   - [ ] Confirm `docker build -f infra/Dockerfile.api -t thermosim-cloud-api:phase-b .` remains green if any backend/Dockerfile file changed.

3. **Create Vercel Hobby Project (`$0/mo`, No Card, Non-Commercial):**
   - [ ] Import `Subodh-17/THERMOSIM-AI`, set **Root Directory** = `frontend`, Framework = `Vite`, Build = `npm run build`, Output = `dist`.
   - [ ] Confirm `frontend/vercel.json` is applied (verify rewrite regex accepted in Vercel build log).
   - [ ] Record the actual assigned production/preview HTTPS URL (do **not** invent it).

4. **Create Render Free Web Service (`$0/mo`, No Card, `singapore`):**
   - [ ] Deploy from `infra/render.yaml` (`runtime: docker`, `dockerfilePath: ./infra/Dockerfile.api`, `dockerContext: .`, `plan: free`, `region: singapore`, `healthCheckPath: /api/health/ready`).
   - [ ] Record the actual assigned Render HTTPS URL.

5. **Configure Production Environment Variables Securely (No Secrets in Git / Chat / Frontend):**
   - [ ] **Render:**
     - `THERMOSIM_DEPLOYMENT_MODE=hybrid_api`
     - `THERMOSIM_HOST=0.0.0.0`
     - `THERMOSIM_MAX_CONCURRENT_COMPARES=1`
     - `THERMOSIM_RATE_LIMIT_PER_MIN=60`
     - `THERMOSIM_CORS_ORIGINS=https://<exact-vercel-domain>` (no trailing slash, no wildcard)
     - `THERMOSIM_DATABASE_URL=<session-pooler-5432-uri>?sslmode=require`
     - `THERMOSIM_OIDC_ISSUER=https://lydjkfrldbqlfccjbjck.supabase.co/auth/v1`
     - `THERMOSIM_OIDC_AUDIENCE=authenticated`
     - `THERMOSIM_OIDC_JWKS_URL=https://lydjkfrldbqlfccjbjck.supabase.co/auth/v1/.well-known/jwks.json`
     - `THERMOSIM_OIDC_DEFAULT_ROLE=viewer`
     - `THERMOSIM_R2_ENDPOINT_URL=https://lydjkfrldbqlfccjbjck.storage.supabase.co/storage/v1/s3`
     - `THERMOSIM_R2_BUCKET=thermosim-artifacts-private`
     - `THERMOSIM_R2_REGION=ap-south-1`
     - `THERMOSIM_R2_ACCESS_KEY_ID=<rotated thermosim-ai-backend key>`
     - `THERMOSIM_R2_SECRET_ACCESS_KEY=<rotated thermosim-ai-backend secret>`
   - [ ] **Vercel (public values only):**
     - `VITE_API_BASE_URL=https://<exact-render-domain>`
     - `VITE_SUPABASE_URL=https://lydjkfrldbqlfccjbjck.supabase.co`
     - `VITE_SUPABASE_ANON_KEY=<publishable sb_publishable_... key>`
     - `VITE_SUPABASE_OAUTH_PROVIDER=github`
     - `VITE_OAUTH_REDIRECT_URI=https://<exact-vercel-domain>/`

6. **Update Exact Production OAuth Redirects:**
   - [ ] Supabase Auth → **URL Configuration**: set Site URL = `https://<exact-vercel-domain>`, add exact `https://<exact-vercel-domain>/` to Redirect URLs (no wildcards).
   - [ ] GitHub OAuth App: update Homepage URL to `https://<exact-vercel-domain>` (keep callback URL `https://lydjkfrldbqlfccjbjck.supabase.co/auth/v1/callback`).

7. **Deploy Preview & Verify:**
   - [ ] Verify Vercel preview serves strict CSP, HSTS, `X-Frame-Options: DENY`, `nosniff`, and SPA deep links (`/simulate`, `/history`).
   - [ ] Verify Render `/api/health/live` → `200`, `/api/health/ready` → `200` (`database="ok"`, `artifact_store="ok"`).

8. **Promote Production & Enroll RTX 5070 Worker:**
   - [ ] Promote Vercel production only after preview checks pass.
   - [ ] Generate local Ed25519 keypair (`runs/worker/worker_ed25519.pem`, never commit/transmit), register public key as `active` in `workers`, assign `app_metadata.thermosim_role = "runner"` to authorized demo user(s) in Supabase.
   - [ ] Start outbound-only worker pointing at `https://<exact-render-domain>` and verify online status + zero inbound listening ports.

9. **Live Production End-to-End Verification:**
   - [ ] GitHub login → `GET /api/simulations` → submit `Case-0` & `Case-2B` → RTX 5070 executes → private Storage S3 upload + SHA-256 commit → visualize & compare → cross-user `403`/`404` isolation → sign out.

10. **Record Production Evidence:**
    - [ ] Record exact production URLs, commit SHA, Vercel/Render deployment IDs, smoke-test timestamps, and `storage.objects` / DB usage snapshot.
