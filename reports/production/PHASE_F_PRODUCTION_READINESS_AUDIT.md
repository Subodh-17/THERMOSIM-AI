# THERMOSIM AI — Phase F Production Readiness Audit

**Audit Timestamp:** `2026-12-20T22:33+05:30`  
**Repository:** `https://github.com/Subodh-17/THERMOSIM-AI`  
**Branch / Local HEAD / Remote `master`:** `1b83dfd044ec92f062beec9eddc2d8a02802132a`  
**Latest Release:** `v1.0.1` (`2026-12-17T19:23:20Z`, `v1.0.0` preserved)  
**Latest GitHub Actions CI:** Run [`50634638686`](https://github.com/Subodh-17/THERMOSIM-AI/actions/runs/50634638686) — **`completed` / `success`** (`frontend-build-and-test` `29s`, `cloud-api-torch-free` `34s`)  
**Mode:** Read-only audit (zero source code, migration, DB, Git, or cloud resource changes)

## Final Verdict

### **CONDITIONALLY READY — BLOCKERS REMAIN**

Core architecture, security controls, Docker image, live Supabase PostgreSQL `17.12` + RLS/PostgREST lockout, live Supabase private Storage S3, live GitHub OAuth enablement + **local browser GitHub login** (`alg: ES256`, `kid: 2d97d27a-a1ad-4270-8f17-281bfb9d1b0b`, `typ: JWT`, `?code=` scrubbed, `GET /api/simulations` → `200 []`), `ES256` JWKS verification, local RTX 5070 CUDA, and all `271/271` scientific/backend/hybrid/CSP unit & integration tests are **verified working**. *(Phase G update: storage quota + deletion, test-environment isolation, and full regressions are now remediated; see `PHASE_G_FINAL_READINESS_REPORT.md`.)* Production domain auth, migration `003` live rollout, Render/Vercel provisioning, and RTX 5070 production enrollment remain pending.

---

## Status Classification Key
- **Already implemented:** Code/config exists on `master` or live Supabase.
- **Tested locally:** Verified against local processes, mocks, or local PostgreSQL.
- **Verified against live Supabase:** Executed live against `lydjkfrldbqlfccjbjck` (`ap-south-1`).
- **Documented but not implemented:** Written in design/report docs, absent from `src/`.
- **Not tested:** Not yet executed end-to-end.
- **Production deployment pending:** External service/domain does not exist yet.

---

## 1. Phase A — Repository & Release Integrity

| Check | Status | Severity | Evidence & State | Action Required / Approval |
| :--- | :---: | :---: | :--- | :--- |
| Branch, HEAD vs `origin/master` | **PASS** | — | Both `1b83dfd044ec92f062beec9eddc2d8a02802132a` (`master`); **Already implemented** | None |
| Latest CI & Releases | **PASS** | — | CI `50634638686` `success`; releases `v1.0.1` (Latest) & `v1.0.0` intact | None |
| `.gitignore` & Tracked Secret Scan | **PASS** | — | `frontend/.env.local` & `infra/.env.cloud.local` ignored (`.gitignore:47:.env.*`). Tracked scan returned only `.env.*.example` templates and canonical `experiments/pinn/outputs/**/fields.npz` | None |
| Uncommitted Report Updates | **PASS (Info)** | Low | Only `reports/production/DEPLOYMENT_{AUDIT,PLAN,STATUS}.md` modified (+ pre-existing untracked `reports/TASK_026/`, `TASK_027/`, `runs_live/`, `bench_tmp/`) | Commit docs when approved |

---

## 2. Phase B — Frontend Production Readiness

| Check | Status | Severity | Evidence & State | Action Required / Approval |
| :--- | :---: | :---: | :--- | :--- |
| TypeScript (`npx tsc --noEmit`) | **PASS** | — | `TSC=0`; **Tested locally** | None |
| Vite production build & bundle secret scan | **PASS** | — | Prior build `BUILD=0` (`17.59s`), `DIST_FILE_COUNT=7`; zero hits for DB URIs, `service_role`, `sb_secret_`, private keys, R2/GitHub secrets, or `localhost:8000` | None |
| Vitest suite (`npm test -- --run`) | **FAIL (Test Isolation)** | **Medium** | `69/70` passed; `pkceAuth.test.tsx:247` (`auth-unconfigured-badge`) failed because Vitest auto-loads `frontend/.env.local` created in Phase E.3 (passes on clean CI) | Clear/stub `import.meta.env` in `pkceAuth.test.tsx` (approval required for code edit) |
| Playwright E2E suites (8 tests) | **FAIL (Test Isolation)** | **Medium** | `test_frontend_e2e.py`, `package2r`, `package2s`, `package3`, `package4`, `package5`, `package6`, `task013_mobile_ux_e2e.py` all timed out waiting for `API v0.2.0` because `build_frontend_isolated()` ran `vite build`, which auto-loaded `frontend/.env.local` (`VITE_API_BASE_URL=http://127.0.0.1:8000`) instead of using relative `/api` proxy | Run isolated builds with `--mode test` or blank `VITE_*` env vars (approval required) |
| `frontend/vercel.json` CSP & SPA rewrites | **PASS** | — | Verified in `tests/test_frontend_csp.py` (`3/3` pass); CSP SHA-256 matches built `dist/index.html`; rewrite excludes `/api`, `/assets/`, `favicon.svg`, `robots.txt`, `_headers`. Verify parser acceptance on first Vercel preview deploy | Confirm on Vercel preview |
| `VITE_OAUTH_REDIRECT_URI` portability | **PASS** | — | `pkceAuth.ts:48-50` reads `VITE_OAUTH_REDIRECT_URI` per environment (local `.env.local` uses `http://127.0.0.1:5173/`; Vercel env uses exact `https://<project>.vercel.app/`) | Set after Vercel creates real domain |
| `401` single-flight refresh & error handling | **PASS** | — | `frontend/src/api/client.ts:74-79` retries once after `_authUnauthorizedHandler()`; `pkceAuth.ts:370-421` deduplicates concurrent refreshes | None |
| Accessibility & responsive UI | **PASS (CI / Baseline)** | Low | Covered in CI / TASK 022 baseline; local Playwright rerun blocked by `.env.local` leak | Re-verify after test-harness isolation fix |
| Vercel production project | **BLOCKED** | **High** | **Production deployment pending** — no Vercel project created yet | User creates Vercel Hobby project |

---

## 3. Phase C — Backend & Docker Readiness

| Check | Status | Severity | Evidence & State | Action Required / Approval |
| :--- | :---: | :---: | :--- | :--- |
| FastAPI `hybrid_api` torch-free boundary | **PASS** | — | Verified both locally and inside Docker image `thermosim-cloud-api:phase-b` (`TORCH_SPEC=None`, `TORCH_LOADED=False`, `PT_FILES=0`, `JSON_FILES=15`) | None |
| Docker image build, non-root, dynamic `PORT` | **PASS** | — | Docker `29.8.2` (`linux/x86_64`), ID `sha256:6369fca9...`, `UID=10001`, bound `PORT=10000`, Docker `HEALTHCHECK=healthy`, `/api/health/live` `200` | None |
| Ephemeral FS / Free-tier sleep resilience | **PASS** | — | Zero SQLite/local disk usage in `hybrid_api`; all state lives in Supabase PG + Storage S3. `THERMOSIM_MAX_CONCURRENT_COMPARES=1` fits 512 MB RAM | Document 15-min cold start (~30–60 s) |
| Live DB TLS & `PostgresHybridRepository` | **PASS** | — | `pgconn_ssl_in_use=True` via Supavisor port `5432`; `sslmode=require` now set in `infra/.env.cloud.local`; `ping()`, nonce replay, idempotency, owner isolation, worker/checkpoint checks all passed live | Set `?sslmode=require` in Render `THERMOSIM_DATABASE_URL` |
| Live zero-stub `/api/health/live` & `/api/health/ready` | **PASS** | — | Live `200`; Ready `200` (`database="ok"`, `artifact_store="ok"`) against real Supabase PG + real Storage S3 | None |
| Sanitized logs & secret hygiene | **PASS** | — | `secrets_leaked=False`, `sig_or_auth_leaked=False` across Docker, S3, and PG live tests | None |
| Render Free service (`singapore`) | **BLOCKED** | **High** | **Production deployment pending** — no Render service created yet | User creates Render Free service from `infra/render.yaml` |

---

## 4. Phase D — Database & Auth Security

*(See full matrix in [`PHASE_F_SECURITY_AUDIT.md`](file:///f:/wce%202027%20thermosim%20AI/reports/production/PHASE_F_SECURITY_AUDIT.md).)*

- **Migrations `001` & `002`:** **PASS (Verified live)** — `schema_migrations = [2, 3]`, 5 tables, 12 indexes, 11 constraints, `postgres` owner, RLS `true`, `0` policies, `anon`/`authenticated` revoked (`ROLE_DENIAL_10_OF_10_OK`, `12/12` PostgREST HTTP `401 / 42501`).
- **GitHub OAuth & JWKS:** **PASS (Local Browser Auth + Live JWKS Verified) / Production Domain Pending** — `external.github = true`, `JWKS` publishes `ES256` (`kid: 2d97d27a-a1ad-4270-8f17-281bfb9d1b0b`), `HS256`/malformed/missing/forged `ES256` all rejected `401`. **Local browser GitHub login succeeded** (`?code=` removed from URL, real Supabase JWT header `alg: ES256`, `kid: 2d97d27a-a1ad-4270-8f17-281bfb9d1b0b`, `typ: JWT`, `GET /api/simulations` → HTTP `200 []` against live Supabase DB & private Storage S3). **Production domain authentication** remains untested until Vercel/Render are deployed.

---

## 5. Phase E — Storage, Quotas & Retention

| Check | Status | Severity | Evidence & State | Action Required / Approval |
| :--- | :---: | :---: | :--- | :--- |
| Private bucket (`thermosim-artifacts-private`) | **PASS** | — | `public=false`, `file_size_limit=33554432` (`32 MiB`), `allowed_mime_types=['application/octet-stream']`, `0` RLS policies, `remaining_objects=0` | None |
| SigV4 + `x-amz-checksum-sha256` + rotated keys | **PASS** | — | Live `HeadBucket`, presigned `PUT 200`, `HeadObject`, `GetObject` SHA-256, `DeleteObject` (`404`), old key revoked (`403 forbidden`), anon access denied (`400`/`400`/`403`) | None |
| Orphan / failed upload cleanup | **PASS** | — | **Already implemented** (`app.py:177`, `hybrid_service.py:968`) | None |
| **No silent auto-deletion of completed artifacts** | **PASS** | — | `lifecycle_configuration=null`; no pruning job exists in `hybrid_api` | None |
| **`850 MiB` application storage soft cap / `85%` admission stop / HTTP `507`** | **FAIL (Not Implemented)** | **High** | **Documented but not implemented** — `git grep` found zero matches for `850`, `MAX_STORAGE`, `storage_quota`, or `InsufficientStorage` in `src/` | Implement `SUM(result_bytes)` pre-check + `507 storage_quota_exceeded` before public multi-user rollout (approval required) |
| **Explicit user-owned `DELETE /api/simulations/{id}`** | **FAIL (Not Implemented)** | **High** | **Documented but not implemented** — zero `@hybrid_router.delete` routes in `src/` | Implement owner-scoped delete removing DB row + private S3 object so users can free space within 1 GB Free cap (approval required) |
| Egress accounting (`5 GB/mo` org-wide) | **NOT TESTED** | Medium | No automated app-level egress tracker; monitor Supabase Dashboard usage | Add operational check pre-demo |

---

## 6. Phase F — GPU Worker Readiness

| Check | Status | Severity | Evidence & State | Action Required / Approval |
| :--- | :---: | :---: | :--- | :--- |
| Local RTX 5070 CUDA | **PASS** | — | **Tested locally:** `torch 2.14.0+cu130`, `CUDA_AVAILABLE=True`, `NVIDIA GeForce RTX 5070 Laptop GPU` (`VRAM_MB=8150`) | None |
| Outbound-only, Ed25519, nonce replay, revocation, lease/claim, upload integrity | **PASS (Local E2E)** | — | **Tested locally:** `test_hybrid_worker_e2e.py` (`2/2`), `test_hybrid_cloud_control_plane.py` (`9/9`), plus Phase B.1 `test_network_separated_pg_e2e.py` (`1/1`) | Not yet tested against live Render/Vercel |
| Live worker enrollment against production Render API | **NOT TESTED** | **High** | **Production deployment pending** — real Ed25519 keypair must be generated locally (`runs/worker/worker_ed25519.pem`, never committed) and registered after Render deploys | Execute in Phase G |

---

## 7. Phase H — Scientific & Functional Regression

- **Full read-only Python regression run (`--ignore=tests/test_hybrid/test_network_separated_pg_e2e.py`):**
  - **`271 passed, 8 failed`** in `565.14s`.
  - **All `271` scientific, physics, analytical/Crank-Nicolson, energy conservation, MMS/convergence, PINN autograd/losses/validation, step-lifted integration, parallel prediction/DDP-sample-parallel training, bind security, backend reliability, binary transport, hybrid control-plane, live local PG, R2/S3 storage, and CSP tests PASSED.**
  - **All `8` failures** are Playwright frontend E2E tests caused by `frontend/.env.local` leaking into `vite build`.
- **Canonical integrity verified live:**
  - `WCE_Hackathon_2027_PS3.pdf`: `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF` (**MATCH**).
  - 5 trained canonical checkpoints (`Case-0`, `Case-1A`, `Case-1B`, `Case-2A`, `Case-2B`): all SHA-256 **MATCH** `eval_manifest.json`.
  - `Case-1C`: **`CASE_1C_CHECKPOINT_EXISTS=False`** (`Reference Only`, properly preserved).
- **Clarification:** Sample-parallel Gloo DDP is **never** represented as spatial domain-decomposition XPINN/cPINN.

---

## 8. Phase I — Verified End-to-End Production Dependency Map

```text
Browser (HTTPS)
  |
  +--> Vercel Hobby SPA (frontend/dist, vercel.json CSP + HSTS + rewrites)
          |  [Auth: PKCE S256 -> Supabase Auth; API: Bearer ES256 JWT + CORS]
          |  [Env: VITE_API_BASE_URL, VITE_SUPABASE_URL, VITE_SUPABASE_ANON_KEY, VITE_SUPABASE_OAUTH_PROVIDER, VITE_OAUTH_REDIRECT_URI]
          |  [Failure: 401 single-flight refresh; CORS block on origin mismatch; 100 GB/mo hard cap]
          v
          Render Free Web Service (singapore, Docker, UID 10001, torch-free, PORT)
          |  [Auth: OIDCVerifier (ES256/RS256/EdDSA via JWKS); Worker: Ed25519 + nonce ±30s]
          |  [Failure: 15-min idle sleep (~30-60 s wake); 512 MB RAM; /api/health/ready -> 503 if DB/S3 down]
          |
          +--> Supabase PostgreSQL 17.12 (ap-south-1, Supavisor port 5432, ?sslmode=require)
          |      [Auth: postgres owner role; RLS enabled + anon/authenticated revoked]
          |      [Failure: 500 MB DB cap; 7-day inactivity pause; statement_timeout=15s]
          |
          +--> Supabase Private Storage S3 (ap-south-1, thermosim-artifacts-private, public=false)
          |      [Auth: AWS SigV4 + x-amz-checksum-sha256; presigned PUT 120s]
          |      [Failure: 1 GB storage cap; 50 MB/file cap; 5 GB/mo org-wide egress; no versioning]
          |
          +<-- Outbound-Only Local RTX 5070 Worker (Windows 11, 0 inbound ports)
                 [Auth: Ed25519 signed POST + atomic nonce; presigned PUT <= 32 MiB]
                 [Failure: offline -> 503 worker_unavailable; disconnect -> lease expires + reaper cleans up]
```

*(Operational note: Phase E.4 local dev servers on `127.0.0.1:8000` and `127.0.0.1:5173` remain running from the previous step pending your manual browser login test.)*

---

## 9. Prioritized Blockers

1. **HIGH — Storage Quota Enforcement & Deletion Missing:** Implement `850 MiB` soft cap (`507 storage_quota_exceeded`), S3 `507`/`413` mapping, and owner-scoped `DELETE /api/simulations/{id}` before exposing multi-user production runs on the `1 GB` Free tier.
2. **RECONCILED (Local Verified) / MEDIUM (Production Domain Pending) — Real Browser-Issued JWT Check:** Local browser GitHub OAuth login **succeeded** (`?code=` scrubbed, `alg: ES256`, `kid: 2d97d27a-a1ad-4270-8f17-281bfb9d1b0b`, `typ: JWT`, `GET /api/simulations` → `200 []` against live Supabase DB & Storage S3). Production HTTPS domain auth remains pending Vercel/Render deployment.
3. **HIGH — Render Free & Vercel Hobby Not Yet Provisioned:** External services and exact production env vars / redirect URLs do not exist yet.
4. **HIGH — Production RTX 5070 Worker Not Enrolled:** Must enroll local Ed25519 public key against live Render API once deployed.
5. **MEDIUM — Local `.env.local` Leaks Into Vitest & Playwright E2E:** Isolate test harnesses (`pkceAuth.test.tsx:247` + `build_frontend_isolated()`) from developer `.env.local`.
6. **MEDIUM — Minor `DEPLOYMENT_STATUS` / `README` Refresh:** Sync `reports/production/DEPLOYMENT_AUDIT.md` & `DEPLOYMENT_STATUS.md` after Phase F.
