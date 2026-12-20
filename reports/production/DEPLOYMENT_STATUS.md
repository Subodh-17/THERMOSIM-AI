# THERMOSIM AI — Production Deployment Status

**Last Updated:** `2026-12-20T23:37+05:30`  
**Base Pushed HEAD:** `1b83dfd044ec92f062beec9eddc2d8a02802132a` (`master`, CI `50634638686` `success`) — *Phase G + H1–H3 commit prepared locally; push pending explicit verification*

| Phase / Workstream | Description | Status | Notes |
| :---: | :--- | :---: | :--- |
| **Phase A–B.2** | Repo/infra audit, `vercel.json`, `render.yaml`, `Dockerfile.api`, pushed `1b83dfd` | **Completed (Pushed + CI Green)** | CI `50634638686` `success` |
| **Phase C (Cloudflare R2)** | Account `59fa2a65c841281be4fa008969a914d5` | **Superseded (Card Required)** | Excluded by `$0/mo` no-card rule |
| **Phase C.2 (Supabase Storage S3)** | Private `thermosim-artifacts-private` (`ap-south-1`, Free) | **Verified against live cloud** | `public=false`, `32 MiB`, `0` objects, rotated keys active |
| **Phase D (Supabase DB & RLS)** | `001` + `002`, RLS, PostgREST `401`, TLS | **Verified against live cloud** | `0` grants to `anon`/`authenticated`, `sslmode=require` |
| **Phase E (GitHub OAuth & Local Auth)** | Provider + `ES256` JWKS + local browser login | **Verified locally / Prod domain blocked** | `alg: ES256`, `200 []`; prod redirect waits for Vercel URL |
| **Phase G (Quota, Delete, Isolation, Regressions)** | `850 MiB` cap (`507`), `DELETE /api/simulations/{id}`, `.env.local` isolation | **Tested locally** | `287/287` Python, `72/72` Vitest, `tsc` `0`, Docker `phase-g` |
| **Phase H1 / H2 (Live Migration `003`)** | `infra/migrations/003_storage_quota_and_deletion.sql` | **Verified against live cloud** | `schema_migrations = [2, 3, 4]`, `v4_count = 1`, RO check `OK`, `0` rows |
| **Phase H3 (Final Prep & Config Fixes)** | `render.yaml` (`ap-south-1`, `891289600`), `ci.yml`, runbook, clean build, `npm audit 0` | **Completed (Local)** | `22/22` CI torch-free suite, `CLEAN_PROD_BUILD_HITS=[]`, CSP match |
| **Render Free Deployment** | `thermosim-cloud-api` (`singapore`, `free`) | **Blocked (External)** | No Render MCP/CLI in session; deploy manually from `infra/render.yaml` |
| **Vercel Hobby Deployment** | `frontend/` SPA (`dist/`) | **Blocked (External)** | Vercel MCP `Unauthorized`, no `vercel` CLI; import manually |
| **RTX 5070 Worker & Prod E2E** | Outbound-only Ed25519 worker | **Blocked (External)** | Awaits Render HTTPS URL + enrollment |
