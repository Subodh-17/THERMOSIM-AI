# TASK 017 — Hybrid Cloud + Local GPU Architecture Final Acceptance Report

**Status:** Design Accepted (`PASS` — Independent Round-1 & Round-2 Fresh-Context Audits Verified; Ready for Owner Decision Sign-Off on `UD-1`..`UD-6`)  
**Repository Baseline:** `master @ 753b4b273f6a87893f6e9a40e360317cea4a8747`  
**Governing Scientific Standard:** `WCE_Hackathon_2027_PS3.pdf` (SHA-256 `7011a8e7fc28b11e97426488b4785c0573d0dce86ccd58a3bd3d43033b7a35cf`)

---

## 1. Scope & Non-Implementation Compliance

- **Design-Only Boundary Enforced:** Zero cloud infrastructure, Terraform, Dockerfiles, Postgres migrations, OIDC middleware, or worker daemons were written or modified in `src/` or `frontend/` during TASK 017.
- **Preserved Artifacts:** Tracked source code, canonical checkpoints (`experiments/pinn/outputs/Case-{0,1A,1B,2A,2B}/model.pt`, `1,077,536 B` / `< 1.1 MB` total), `deliverables/`, `reports/TASK_014_*.md`, and `experiments/` remain completely untouched (`master @ 753b4b2`).

---

## 2. Deliverable Inventory (TASK 017)

| Report | Scope Covered |
| :--- | :--- |
| [TASK_017_HYBRID_ARCHITECTURE.md](./TASK_017_HYBRID_ARCHITECTURE.md) | Zone 0–3 topology, Cloud API vs RTX 5070 Local Worker responsibilities, SQLite vs Postgres 16 justification, `torch` + `thermosim.pinn` import boundary (`Phase A` vs `Phase B`), API `claimed`/`uploading -> running` projection, worker offline (`503`) & `wait_for_completion` policy. |
| [TASK_017_SECURITY_THREAT_MODEL.md](./TASK_017_SECURITY_THREAT_MODEL.md) | Trust boundaries, fail-closed OIDC+PKCE JWT AuthN & `owner_sub` tenant isolation, Postgres-authoritative Ed25519 worker auth (`±30s` timestamp + mandatory `worker_nonces` replay check), CORS hardening (`app.py:189`), attempt-scoped S3 keys + `head_object` + `ZIP_STORED` zip-bomb OOM guard, 7-vector STRIDE Threat Matrix (`T-1`..`T-7`). |
| [TASK_017_JOB_PROTOCOL.md](./TASK_017_JOB_PROTOCOL.md) | Postgres `SCHEMA_VERSION = 2` DDL (`workers`, `jobs`, `worker_nonces`, `audit_log`), complete state machine (`queued/claimed/running/uploading/completed/failed/cancelled`), `checkpoints_valid`-filtered `FOR UPDATE SKIP LOCKED` claim, guarded heartbeat, full `/fail` contract, cooperative cancel, and `10s` lease/nonce reaper. |
| [TASK_017_DEPLOYMENT_PLAN.md](./TASK_017_DEPLOYMENT_PLAN.md) | Verified workspace baseline (`git remote -v` empty, `.venv` `P-ENV-01`), hosting matrix, CPU-only vs `torch`-free packaging (`BackendSettings`, `SystemInfoResponse.torch_version`), secrets matrix, `/api/health/{live,ready}` & `/metrics`, `>= 1 GB` Phase B RAM floor, CI/CD guardrails. |
| [TASK_017_MIGRATION_AND_ROLLBACK.md](./TASK_017_MIGRATION_AND_ROLLBACK.md) | Stepwise migration anchored on [TASK_014_SIMULATION_MANAGER_EXTRACTION_ROADMAP.md](./TASK_014_SIMULATION_MANAGER_EXTRACTION_ROADMAP.md) (Phases 3 -> 3.5 -> 4 -> 5 + NumPy helper decoupling), `CapabilityProvider` & `JobRepository` abstractions preserving `local` mode (`ADR-026`), rollback playbook, and Unresolved Decisions Ledger (`UD-1`..`UD-6`). |
| [TASK_017_INDEPENDENT_REVIEW.md](./TASK_017_INDEPENDENT_REVIEW.md) | Fresh-context challenge review record and Round-1/Round-2 resolution ledger. |
| [TASK_017_FINAL_ACCEPTANCE.md](./TASK_017_FINAL_ACCEPTANCE.md) | Consolidated architecture summary, mandatory pre-rollout acceptance gates, and open decisions. |

---

## 3. Target Hybrid Component Matrix

| Component | Zone | Runtime / Stack | Exposed Endpoints / Access | Secret Posture |
| :--- | :--- | :--- | :--- | :--- |
| **React + Vite SPA** | Zone 1 (CDN Edge) | Static bundle (`frontend/dist/`, Vite 6.3.5 + React 19.1 + Plotly 3.0.1) behind TLS 1.3 | Public HTTPS GET (`index.html`, `/assets/*`); calls Cloud API via `VITE_API_BASE_URL` + Bearer JWT | Public OIDC client ID/issuer only; **zero** API/DB/storage secrets |
| **Cloud FastAPI API** | Zone 2 (CPU-Only Container) | Python 3.11, FastAPI + Pydantic v2 + NumPy/SciPy (`Phase A`: CPU `torch`; `Phase B`: `torch`-free post-Phase 5 + `pinn` NumPy decouple; `>= 1 GB` RAM recommended) | User plane (`/api/simulations/*`, `/api/system/info`, `/api/health*`); Worker plane (`/api/internal/workers/*`) strictly isolated | Holds `DATABASE_URL`, S3 presign/read keys, OIDC JWKS verification (`workers` table holds authoritative worker keys) |
| **Managed Postgres 16** | Zone 2 (Private State) | Postgres 16 (`SCHEMA_VERSION = 2`: `workers`, `jobs`, `worker_nonces`, `audit_log`), TLS `sslmode=require`, PITR backups | Private TLS from Zone 2 Cloud API only | Least-privilege API DB role; **unreachable** from Zone 0/1/3 |
| **Private Object Storage** | Zone 2 (Private Artifacts) | S3/R2 compatible bucket (`BlockAllPublicAccess = true`, versioning + SSE + lifecycle rules) | Worker single-use presigned `PUT` (`<= 32 MB`, `<= 120s` TTL) to `results/<owner_key>/<simulation_id>/attempt_<attempt>.npz`; Cloud API server-side `GET` | Presigned URLs only for worker; Cloud API holds bucket read/presign IAM |
| **RTX 5070 Laptop Worker** | Zone 3 (Developer Host) | Windows 11, clean isolated Python 3.11 venv, `torch 2.14.0+cu130`, RTX 5070 (`7.96 GB` VRAM), TF32 off | **Outbound HTTPS only** (`0` open inbound ports, `0` tunnels, `THERMOSIM_ALLOW_REMOTE=1` unused) | Holds only `THERMOSIM_WORKER_PRIVATE_KEY` (Ed25519) + verified canonical `.pt` checkpoints |

---

## 4. Mandatory Acceptance Gates Before Any Future Hybrid Rollout

Implementation PRs must pass **all** of the following automated tests before Cloud production cutover:

1. **Local Regression Preservation (`local` mode):** Existing `238` pytest tests, frontend `tsc` + Vitest + `vite build`, and `reverify.py` (`5/5 ALL PASS`) pass unchanged.
2. **Authentication & Tenant Isolation (`T-1`, `T-2`):** Unauthenticated requests to protected `/api/simulations/*` return `401`; Cloud API refuses startup in `hybrid_api` without valid OIDC/JWKS config; User B accessing/cancelling/comparing User A's `simulation_id` returns `403`/`404`.
3. **Worker Plane Mutual Exclusion, Nonce Replay & Revocation (`T-3`):** User JWTs fail on `/api/internal/workers/*` (`403`); worker Ed25519 signatures fail on `/api/simulations/*` (`403`); missing/replayed `X-Worker-Nonce` (`worker_nonces`), tampered body, stale timestamp (`> 30s`), or `workers.status='revoked'` fail (`401`/`403`) across simulated multi-replica API instances.
4. **Public Status Projection & Fast/Concurrent Job Protocol:** `claimed`/`uploading` DB states project to API `status="running"` without Pydantic errors; sub-10s jobs reach `/upload-url` cleanly; periodic `/heartbeat` does not regress `uploading -> running`; concurrent `/claim` yields 1 winner (`FOR UPDATE SKIP LOCKED`); `checkpoints_valid=false` blocks `pinn_pretrained` claim; reaper requeues expired leases after `30s` and fails at `attempt >= max_attempts`; superseded Attempt 1 upload cannot overwrite `attempt_2.npz` and `/complete` or `/fail` returns `409 lease_lost`.
5. **Cooperative Cancel & `/fail` Protocol:** Cancelling a `running` job sets `cancel_requested_at`, aborts worker execution cleanly to `/fail`, and prevents any late `/complete` commit from marking the job `completed`.
6. **Artifact Integrity, Anti-OOM & Immutability (`T-4`):** Presigned `PUT > 32 MB`, compressed zip-bomb `.npz`, unexpected archive members, pickled `.npz`, shape-mismatched tensor, non-finite (`NaN`/`Inf`) field, or SHA-256 mismatch is rejected by `/complete` without transitioning job to `completed`; worker cannot alter `jobs.is_canonical`.
7. **Offline Degradation, `wait_for_completion` & Phase B Packaging:** With `workers` offline (`heartbeat > 60s`), `POST /api/simulations/run` (`pinn_*`) returns `503 worker_unavailable`; `wait_for_completion=true` behaves cleanly per `hybrid_api` contract; `/api/health/ready` remains `200` reporting `worker_status="offline"`; `GET /results` and `POST /compare` succeed on Cloud API CPU; Phase B container image builds and runs with zero `torch` installed and nullable `SystemInfoResponse.torch_version`.

---

## 5. Open Decisions Requiring Owner Sign-Off (`UD-1`..`UD-6`)

Tracked in full inside [TASK_017_MIGRATION_AND_ROLLBACK.md](./TASK_017_MIGRATION_AND_ROLLBACK.md#4-unresolved-architecture--product-decisions-ledger):
- **UD-1:** OIDC Identity Provider choice (Supabase Auth vs Auth0/Clerk vs direct GitHub/Google OIDC).
- **UD-2:** Cloud hosting stack (Cloudflare Pages + R2 + Render/Fly + Supabase/Neon vs single-vendor AWS).
- **UD-3:** Packaging sequencing (`Phase B` torch-free post-Step A–B vs temporary `Phase A` CPU-torch container).
- **UD-4:** Laptop-offline submission policy (`503 worker_unavailable` fail-fast vs bounded waiting queue).
- **UD-5:** Execution placement for pure-CPU `reference` runs (uniform Worker vs quota-bounded Cloud CPU).
- **UD-6:** Unauthenticated public read access to canonical case catalog (`/api/simulations/cases`) vs strict login gate.

---

## 6. Independent Review Disclosure

- External `claude` CLI is unavailable in this environment (`C:\Users\Subodh\AppData\Roaming\npm\claude.ps1` fails with missing `bin/claude.exe` binary; verified by independent reviewer and logged in [TASK_017_INDEPENDENT_REVIEW.md](./TASK_017_INDEPENDENT_REVIEW.md)). Independent fresh-context Round-1 and Round-2 reviews were executed via read-only `self` subagents inspecting the repository and all TASK 017 deliverables directly.
