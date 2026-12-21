# THERMOSIM AI — Production Deployment Status

**Last Updated:** `2026-12-21T10:29+05:30`  
**Pushed HEAD:** `96f4572e1ced3485b1958c9bb5d677e794b7bb75` (`master`, CI run [`50661616568`](https://github.com/Subodh-17/THERMOSIM-AI/actions/runs/50661616568) **`success`**)

| Phase / Workstream | URL / Resource | Status | Evidence / Notes |
| :---: | :--- | :---: | :--- |
| **GitHub CI (`96f4572`)** | Run `50661616568` | **VERIFIED** | `frontend-build-and-test` `50s`, `cloud-api-torch-free` `36s` |
| **Supabase Free DB & RLS** | `lydjkfrldbqlfccjbjck` (`ap-south-1`, PG `17.12`) | **LIVE & VERIFIED** | `schema_migrations = [2, 3, 4]`, RLS `true`, `0` policies, `0` grants to `anon`/`authenticated`, `plan: "free"` |
| **Supabase Private Storage S3** | `thermosim-artifacts-private` (`ap-south-1`) | **LIVE & VERIFIED** | `public = false`, `32 MiB`/file, `0` objects, rotated keys active |
| **Render Free Backend (`H5.1`)** | **`https://thermosim-cloud-api-4dkc.onrender.com`** (`srv-dckaeotbedkc73a25jfg`) | **LIVE & VERIFIED** | `/api/health/live` `200`, `/api/health/ready` `200` (`database=ok`, `artifact_store=ok`, `worker_status=offline`), `torch_version=null`, `/api/simulations` `401`, strict CORS `200`/`400` |
| **Vercel Hobby Frontend (`H5.2`)** | **`https://thermosim-ai.vercel.app`** (`dpl_8rnzK9usCSUPqnvocYpEbxLcUWoP`) | **LIVE & VERIFIED** | `READY` (`aliasError=null`), `5/5` public prod env vars, public prod + SSO-protected raw URL (`302`), strict CSP/HSTS/headers, SPA fallback `200`, Desktop/Mobile Playwright `0` page errors & `0` overflow |
| **Production GitHub OAuth Login** | `https://thermosim-ai.vercel.app/` → Supabase → GitHub | **PARTIAL (Manual Sign-In Pending)** | PKCE `S256` & exact `redirect_to` verified live; complete 1 real browser GitHub login → sign-out check |
| **RTX 5070 Production Worker (`H5.3`)** | Outbound-only Ed25519 → Render HTTPS | **PENDING** | `worker_status = "offline"`, `active_workers = 0`; next step is worker enrollment + real `Case-0`/`Case-2B` smoke test |
