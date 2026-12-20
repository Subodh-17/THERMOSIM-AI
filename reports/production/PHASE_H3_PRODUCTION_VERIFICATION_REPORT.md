# THERMOSIM AI — Phase H3: Production Verification Report

**Timestamp:** `2026-12-20T23:37+05:30`  
**Status:** **`LOCAL & SUPABASE VERIFIED — LIVE VERCEL/RENDER/WORKER VERIFICATION BLOCKED PENDING DEPLOYMENT`**

## 1. Verification Status by Layer

| Layer | Check | Status | Evidence |
| :--- | :--- | :---: | :--- |
| **Supabase DB (`lydjkfrldbqlfccjbjck`)** | Live `schema_migrations = [2, 3, 4]`, TLS, RLS, `0` grants, `get_storage_usage()` | **Verified against live cloud** | Phase H2 report (`PING=True`, `SSL_IN_USE=True`, `STORAGE_USAGE={0,0,0}`, `0` rows) |
| **Supabase Storage S3** | Private bucket, `32 MiB` cap, SigV4 + checksum, anon denial, rotated keys | **Verified against live cloud** | Phases C.2 & H3 (`public=false`, `0` objects, old key `403`) |
| **Supabase Auth (Local Browser)** | GitHub OAuth PKCE `S256`, `ES256` JWT, `GET /api/simulations` → `200 []` | **Verified against live cloud (local origin)** | `alg: ES256`, `kid: 2d97d27a-a1ad-4270-8f17-281bfb9d1b0b`, `?code=` scrubbed |
| **Vercel Production Frontend** | HTTPS, assets, console, responsive, OAuth on prod domain | **Blocked (not deployed)** | Awaits Vercel Hobby deployment |
| **Render Production Backend** | Live `/api/health/live`, `/api/health/ready`, prod CORS, prod quota/delete | **Blocked (not deployed)** | Awaits Render Free deployment |
| **Production RTX 5070 Worker E2E** | Enrollment, job dispatch, RTX 5070 execution, S3 upload, prod UI | **Blocked (not deployed)** | Awaits Render URL + enrollment; **NOT claimed as passed** |

## 2. Controlled Smoke-Test Checklist (Execute Immediately After Vercel + Render Deploy)
1. `GET https://<render-url>/api/health/live` → `200 {"status":"ok"}`.
2. `GET https://<render-url>/api/health/ready` → `200` (`database="ok"`, `artifact_store="ok"`).
3. Open `https://<vercel-url>/` in browser → inspect DevTools (zero console errors, strict CSP header present, zero failed assets, responsive desktop & mobile).
4. Sign in with GitHub OAuth → verify `?code=` removed from URL, `GET /api/simulations` returns `200 []`, sign out cleanly.
5. Enroll local RTX 5070 worker (Ed25519 public key `active`, `runner` role on demo user), confirm `worker_status = "online"` and `0` inbound listening ports.
6. Run controlled `Case-0` (then `Case-2B`) simulation → confirm execution on RTX 5070, private Storage S3 upload + SHA-256 verification, visualization & comparison in UI.
7. Verify cross-owner `DELETE /api/simulations/{id}` returns `404` and owner `DELETE` frees quota cleanly while preserving `audit_log`.
8. Clean up only the smoke-test simulation(s) and confirm `storage.objects` & DB state.
