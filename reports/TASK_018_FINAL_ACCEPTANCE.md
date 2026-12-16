# TASK 018 — Hybrid Infrastructure Foundation & First Vertical Slice Final Acceptance

**Status:** **ACCEPTED (Local / Controlled Hybrid Vertical Slice Verified; Phase 7 Round 2 `PASS`)**  
**Git State:** `master @ 753b4b2` (local changes uncommitted pending review/approval; `0` remotes; no push/merge/deployment)  
**Controlling Scientific Standard:** `WCE_Hackathon_2027_PS3.pdf` preserved unchanged (`5/5 ALL PASS` on `reverify.py`)

---

## 1. Deliverables Summary

1. [TASK_018_ARCHITECTURE_DECISIONS.md](./TASK_018_ARCHITECTURE_DECISIONS.md) — Closed `UD-1`..`UD-6` cleanly as `ADR-027`..`ADR-032` inside [DECISIONS.md](../DECISIONS.md) with Render/Supabase/R2 compatibility and free-tier checks.
2. [TASK_018_CLOUD_API_IMPLEMENTATION.md](./TASK_018_CLOUD_API_IMPLEMENTATION.md) — Torch-free `hybrid_api` Cloud API boundary (`step_specs.py`, `CapabilityProvider`, `auth.py`, `artifacts.py`, `hybrid_repo.py`, `hybrid_service.py`, `hybrid_api.py`, fail-closed `core.py`/`app.py`, `001_hybrid_schema_v2.sql`).
3. [TASK_018_WORKER_IMPLEMENTATION.md](./TASK_018_WORKER_IMPLEMENTATION.md) — Outbound-only local GPU worker (`src/thermosim/worker/{__init__,__main__,crypto,client,runner}.py`, `thermosim-worker` CLI, `max_concurrent_jobs=1`, Ed25519 + nonce signing, RTX 5070 CUDA execution reusing verified `SimulationManager`).
4. [TASK_018_SECURITY_VERIFICATION.md](./TASK_018_SECURITY_VERIFICATION.md) — Fail-closed env/JWT/RBAC/worker-signature/anti-IDOR/anti-zip-bomb/CORS/413 verification matrix.
5. [TASK_018_REGRESSION_EVIDENCE.md](./TASK_018_REGRESSION_EVIDENCE.md) — `246 passed` pytest (`0` failed, `0` skipped; `525.70s`), `7 passed` torch-free CI simulation (`sys.modules['torch'] = None`), `11/64` Vitest, `tsc` `0`, `vite build` (`17.67s`), `reverify.py` (`5/5 ALL PASS`), backend AST `MODULES: 17 CYCLES: []`.
6. [TASK_018_INDEPENDENT_REVIEW.md](./TASK_018_INDEPENDENT_REVIEW.md) — Phase 7 fresh-context audit log (Round 1 `c50051b9-e751-4e07-8b9c-f10c5de8669e` `NEEDS_REVISION` -> all 10 findings resolved; Round 2 `118f16a4-d347-4a15-b48f-a37c98685353` **`PASS`**; external `claude.exe` CLI unavailability disclosed).
7. [TASK_018_FINAL_ACCEPTANCE.md](./TASK_018_FINAL_ACCEPTANCE.md) — Consolidated status, deployment readiness assets (`infra/`), and remaining external blockers.

---

## 2. Controlled Vertical Slice & Remaining Provider Blockers

- **Verified Working Locally:** Full authenticated vertical slice (`OIDC RS256 JWT -> FastAPI hybrid_api -> SQLiteHybridRepository -> outbound Ed25519 WorkerRunner -> real RTX 5070 CUDA Case-0 execution -> uncompressed ZIP_STORED .npz SHA-256 upload -> Cloud API verification -> JSON & TSIM v1 results + CPU /compare`), matching local `SimulationManager` output with `0.0` max discrepancy while keeping all `238` local regression tests passing.
- **External Prerequisites Blocking Live Public Deployment (Not Invented or Bypassed):**
  1. Git remote repository (`git remote -v` is currently empty).
  2. Supabase project (PostgreSQL 16 DSN with [001_hybrid_schema_v2.sql](../infra/migrations/001_hybrid_schema_v2.sql) applied + Supabase Auth OIDC OAuth redirect config).
  3. Cloudflare R2 private bucket & SigV4 API keys + Cloudflare Pages project.
  4. Render Web Service deploying [Dockerfile.api](../infra/Dockerfile.api) (`plan: free` for smoke or `>=1 GB` Starter for zero cold-start demos).
  5. Live execution against real PostgreSQL 16 once DSN is provisioned (`PostgresHybridRepository` SQL verified by inspection; local machine lacked active Postgres/Docker daemon).
