# THERMOSIM AI — Phase G Final Readiness Report

**Timestamp:** `2026-12-20T23:24+05:30`  
**Base Pushed Commit:** `1b83dfd044ec92f062beec9eddc2d8a02802132a` (`master`, CI `50634638686` `success`)  
**Budget Compliance:** Strict **`$0/month`**, zero credit cards, zero paid trials, Cloudflare R2 **not activated**.

---

## Final Readiness Decision

# **CONDITIONALLY READY — EXTERNAL BLOCKERS REMAIN**

All **code-level and test-isolation blockers** from Phase F have been **implemented, fixed at root cause, and verified green** across the full stack (`287/287` Python tests incl. all `8/8` previously failing Playwright E2E tests + `7/7` quota/deletion + `5/5` live local PostgreSQL migration `003` + `1/1` network-separated PG/RTX 5070 E2E, `72/72` Vitest tests, `tsc --noEmit`, Vite production build, Docker `phase-g` non-root torch-free build, CSP SHA-256 hash, all `5/5` canonical checkpoint hashes + PDF hash).

Production deployment has **not** started — remaining blockers are strictly **external rollout actions** awaiting separate Phase H approval.

---

## Prioritized Remaining Blockers (External — Phase H)

1. **HIGH — Apply Migration `003_storage_quota_and_deletion.sql` to Live Supabase:** Live project `lydjkfrldbqlfccjbjck` is currently at `schema_migrations = [2, 3]` (verified read-only). Migration `003` MUST be applied before deploying the Phase G Cloud API image.
2. **HIGH — Commit & Push Approved Phase G Changes:** All Phase G edits are currently uncommitted locally; GitHub Actions CI should verify the pushed commit prior to cloud deployment.
3. **HIGH — Provision Render Free Web Service (`singapore`, `$0/mo`):** Not yet created. Configure `THERMOSIM_DATABASE_URL` with `?sslmode=require`, rotated S3 keys, `THERMOSIM_MAX_STORAGE_BYTES=891289600`, `THERMOSIM_MAX_CONCURRENT_COMPARES=1`, and exact Vercel CORS origin.
4. **HIGH — Provision Vercel Hobby Project (`$0/mo`, non-commercial):** Not yet created. Set public `VITE_*` variables and confirm `frontend/vercel.json` headers/rewrites on preview deploy.
5. **HIGH — Production Domain OAuth Verification & Redirect Allowlist:** Local browser GitHub OAuth login is **verified** (`alg: ES256`, `kid: 2d97d27a-a1ad-4270-8f17-281bfb9d1b0b`, `typ: JWT`, `?code=` scrubbed, `GET /api/simulations` → `200 []`). After Vercel assigns a real HTTPS URL, configure exact redirect URLs (zero wildcards) in Supabase & GitHub and re-verify login on production HTTPS.
6. **HIGH — Enroll Production RTX 5070 Worker:** Generate local Ed25519 keypair, register public key as `active` against the live Render API, grant `runner` role to authorized user(s), and execute the live end-to-end smoke test (submit → execute → upload → visualize → delete → cross-owner `404`).

---

## Phase G Stop-Condition Compliance
- Committed? **No.**
- Pushed? **No.**
- Released or deployed? **No.**
- Live Supabase migrations applied? **No** (verified `[2, 3]`, `0` rows, `0` objects).
- Render / Vercel provisioned or billing changed? **No** (`plan: "free"`, `tier: "tier_free"`).
- Local dev servers left running? **Yes** (`127.0.0.1:8000` and `127.0.0.1:5173`).
- Scientific checkpoints modified? **No** (`5/5` + PDF exact SHA-256 match).
- Secrets exposed? **No.**

*Ready for separate approval to proceed to Phase H (commit/push → live migration `003` → Render Free → Vercel Hobby → production OAuth & RTX 5070 worker enrollment).*
