# THERMOSIM AI — Production Deployment Status

**Last Updated:** `2026-12-21T15:30+05:30`  
**Pushed HEAD:** `f6bda9440b097d695e5c0915894045c738f7397f` (`master`, CI run [`50753413020`](https://github.com/Subodh-17/THERMOSIM-AI/actions/runs/50753413020) **`success`**; H5.5 hardening commit `09acfb9496d390ceb1af953bfc16c65683c34f64` live on Render `8720453645` & Vercel `5gZe2TYZ2qQdPanoQnhGeH3p4sWc`)

| Phase / Workstream | URL / Resource | Status | Evidence / Notes |
| :---: | :--- | :---: | :--- |
| **GitHub CI (`f6bda94`)** | Run `50753413020` | **VERIFIED** | `cloud-api-torch-free` `30s`, `frontend-build-and-test` `39s` *(prior `5ad66d2` `50740966059` & `96f4572` `50661616568` preserved)* |
| **Supabase Free DB & RLS** | `lydjkfrldbqlfccjbjck` (`ap-south-1`, PG `17.12`) | **LIVE & VERIFIED** | `schema_migrations = [2, 3, 4]`, RLS `true`, `0` policies, PostgREST anon `401`, `plan: "free"`, `11.58 MiB`, `4` jobs, `17` audit rows |
| **Supabase Private Storage S3** | `thermosim-artifacts-private` (`ap-south-1`) | **LIVE & VERIFIED** | `public = false`, `4` objects (`915,204` B / `0.10%` of `850 MiB`), SHA-256/NPZ read-back match, anon `400`/`403`, deleted `7a747a57293c470b` `404` |
| **Render Free Backend (`H5.6/H5.7`)** | **`https://thermosim-cloud-api-4dkc.onrender.com`** (`srv-dckaeotbedkc73a25jfg`, deploy `8720453645`) | **LIVE & VERIFIED** | `/api/health/live` `200`, `/api/health/ready` `200` (`worker_status=online`, `active_workers=1`), `torch_version=null`, CORS `OPTIONS DELETE` `200`/`400` |
| **Vercel Hobby Frontend (`H5.6/H5.7`)** | **`https://thermosim-ai.vercel.app`** (`5gZe2TYZ2qQdPanoQnhGeH3p4sWc`) | **LIVE & VERIFIED** | `success` / `200`, CSP/HSTS/headers, SPA fallback `200`, Desktop/Mobile Playwright passed |
| **Production GitHub OAuth Login (`H5.3`)** | `https://thermosim-ai.vercel.app/` → Supabase → GitHub | **VERIFIED (PASS)** | Fixed Supabase Auth URL config (removed `localhost:3000` fallback); `/token` `200`, `?code=` scrubbed, `GET /api/simulations` `200`, `/logout` `204`, post-logout `401` |
| **RTX 5070 Worker & GPU E2E (`H5.7`)** | `rtx5070-laptop-01` → Render HTTPS (Ed25519) | **VERIFIED (PASS w/ Documented Limitations)** | Outbound-only (`21 → 21` listen ports), `5/5` checkpoints valid, `4` jobs verified (`d1db3b0146454726`, `a969fae22fda4e6a`, `85bdefab35094432`, `731744a7261f46f8`), `task-11163.log` `TOTAL_FLAGGED_CHECKS=0`, owner delete `7a747a57293c470b` verified. Cross-owner `404`, live dup `DELETE`, Render HTTP logs, & live worker revocation remain **`NOT VERIFIED`**. |
