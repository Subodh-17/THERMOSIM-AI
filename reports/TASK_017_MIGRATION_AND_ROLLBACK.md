# TASK 017 — Incremental Migration, Rollback Plan & Unresolved Decisions Ledger

**Status:** Design / Architecture Only (Not Implemented)  
**Baseline Commit:** `master @ 753b4b273f6a87893f6e9a40e360317cea4a8747`  
**Control-Plane Prerequisite:** Builds directly on [TASK_014_SIMULATION_MANAGER_EXTRACTION_ROADMAP.md](./TASK_014_SIMULATION_MANAGER_EXTRACTION_ROADMAP.md) (Phase 2 `ProblemResolver` already shipped cleanly in TASK 015 / verified in TASK 016).

---

## 1. Zero-Regression Migration Philosophy

1. **Preserve Local Mode (`ADR-026`) Throughout Every Step:** Every intermediate commit must leave `THERMOSIM_DEPLOYMENT_MODE=local` (`JobStore` SQLite `SCHEMA_VERSION = 1` + `.npz` + single-process `BackendRuntime`) passing the full existing `238` pytest tests, `11/64` Vitest checks, and `5/5` `reverify.py` scientific verification gates.
2. **No Scientific Math Modifications:** Zero changes to `src/thermosim/physics/`, `src/thermosim/pinn/`, `src/thermosim/reference/`, canonical checkpoints (`experiments/pinn/outputs/`), or `WCE_Hackathon_2027_PS3.pdf` evaluation rules. *(Moving pure-NumPy specification helpers `energy_window_start` / `resolve_step_lift_params` cleanly with backward-compatible re-exports in `thermosim.pinn` preserves numerical behavior byte-for-byte.)*
3. **Separate Code Extraction from Distributed Rollout:** Complete pure structural refactoring (Phases 3–5 + pure-NumPy import decoupling) *before* provisioning Zone 2 cloud services so local bugs and distributed bugs are never mixed in the same PR.

---

## 2. Incremental Implementation Phases (Anchored on Existing Roadmap)

### Step A — Finish `SimulationManager` Decomposition & `torch` Import Decoupling
Strictly preserves local `store.py` (`SCHEMA_VERSION = 1`) and all existing test monkeypatch hooks:
1. **Phase 3 (`presenter.py`):** Extract `ResultsPresenter` (`_open_completed_snapshot`, `_prepare_results_payload`, `_build_results_from_snapshot`, `get_results`, `get_results_binary`). Introduce storage-reader seam (`open_result_bytes(sim_id)`) supporting local disk (`JobStore`) and Zone 2 Object Storage (`S3/R2`) cleanly without rewriting slice/stride or `TSIM v1` logic (`binary_protocol.py`).
2. **Phase 3.5 (`reference_runner.py`):** Extract shared `solve_reference_grid` and `classify_reference_quality` (preserving `_solve_reference_grid` monkeypatch hooks across the 8 existing backend tests).
3. **Phase 4 (`comparator.py`):** Extract `ReferenceComparator` (preserving `_validated_2b_ref_cache` and `_resolve_validated_case2b_reference` test seams). Relocate pure-NumPy `energy_window_start` (`pinn/evaluate.py:175`, imported at `services.py:39,2095`) and `resolve_step_lift_params` (`pinn/model.py:77`, imported at `problem_resolver.py:13,348`) into zero-`torch` helpers (re-exported cleanly from `thermosim.pinn` for compatibility, or make `pinn/__init__.py` lazy like `parallel/__init__.py`).
4. **Phase 5 (`executor.py`):** Extract `SimulationExecutor` (`_gpu`, `_execute_job`, `_predict_on_grid`) and move `CheckpointCache` (`core.py:24-35`) out of Cloud API control/read startup paths so `app.py`, `core.py`, `problem_resolver.py`, `presenter.py`, `comparator.py`, and `services.py` import **zero `torch`** when running in `hybrid_api` mode.

### Step B — Introduce Runtime Mode, Persistence & Capability Interfaces
Add clean dependency-injected interfaces controlled by `THERMOSIM_DEPLOYMENT_MODE` (`local` default | `hybrid_api` | `worker`):
1. **`CapabilityProvider` & `BackendSettings` Updates (`core.py:366-369`, `problem_resolver.py:10,322`):**
   - Replace direct `torch.cuda.is_available()` and `self.checkpoint_cache.checkpoint_exists(prob.case_id)` calls inside `ProblemResolver` with an injected `CapabilityProvider`:
     - `LocalCapabilityProvider`: uses local GPU (`torch.cuda`) + `CheckpointCache` in `local` mode.
     - `WorkerRegistryCapabilityProvider`: inspects live Postgres `workers` table (`last_heartbeat_at`, `cuda_available`, `vram_total_mb`, `checkpoints_valid`) in `hybrid_api` mode without importing `torch` or requiring `model.pt` files on Cloud API disk (`BackendSettings.from_env` skips `THERMOSIM_OUTPUTS_DIR` checkpoint validation in `hybrid_api` mode).
2. **`JobRepository` & `ArtifactStore` Abstractions (Preserving `store.py`):**
   - Wrap `JobStore` cleanly alongside `PostgresJobRepository` (`SCHEMA_VERSION = 2` implementing `claimed`/`uploading -> "running"` API status projection, `worker_nonces`, and atomic quota checks) and `S3ArtifactStore` (attempt-scoped `attempt_<n>.npz` presigned PUT + `head_object`/streaming SHA-256/`ZIP_STORED` verification).
3. **API Schema & Route Extensions (`schemas.py:58`, `api.py:84-90`, `app.py:81-104`):**
   - Make `SystemInfoResponse.torch_version: str | None` nullable across `schemas.py:58` and `frontend/src/types/api.ts` (Phase B returns `None` on CPU-only Cloud API) and add `worker_status` / `worker_cuda_available` / `active_workers` to `HealthResponse` / `SystemInfoResponse`.
   - Handle `POST /api/simulations/run?wait_for_completion=true` explicitly in `hybrid_api` mode (`422 wait_not_supported_in_hybrid_mode` default, or bounded async DB poll `<= 15s` avoiding cross-host failure of in-process `job.done_event` at `services.py:1068-1087`).
   - Replace `app.py:81-104` warning-only remote bind behavior with fail-closed OIDC/JWKS startup validation in `hybrid_api` mode.
4. **Packaging Split (`P-ENV-01`):**
   - Split `[backend]` vs `[compute-cpu]`/`[compute-gpu]` extras in `pyproject.toml:14` so Phase B Cloud API builds without any `torch` wheel.

### Step C — AuthN, Tenant Isolation, CORS Hardening & Worker Plane
1. Add OIDC/PKCE Bearer JWT verification middleware (`PyJWT` + JWKS cache) and `owner_sub` scoping in `hybrid_api` mode; restrict unauthenticated access strictly to `THERMOSIM_DEPLOYMENT_MODE=local` (`127.0.0.1`).
2. Tighten `app.py:189` CORS (`allow_headers=["Authorization", "Content-Type"]`, `allow_credentials=False`, explicit CDN origin).
3. Implement `/api/internal/workers/*` (`heartbeat`, `jobs/claim`, `jobs/{id}/upload-url`, `jobs/{id}/complete`, `jobs/{id}/fail`) with Postgres `workers` Ed25519 signature verification, `±30s` timestamp check, mandatory `worker_nonces` replay check, and `10s` background lease/nonce reaper.
4. Implement standalone outbound-only `python -m thermosim.worker` reusing Phase 5 `SimulationExecutor` + local RTX 5070 `CheckpointCache` + uncompressed `np.savez` SHA-256 + presigned PUT upload.
5. Update `frontend/src/api/client.ts` & `types/api.ts` to attach `Authorization: Bearer <token>`, handle `401`/`403`/`503 worker_unavailable`, accept nullable `torch_version`, and show live worker status (`online` / `stale` / `offline`).

### Step D — Staged Cutover (Dark Launch -> Canary -> Demo Live)
1. **Stage 0 (Staging Cloud):** Deploy Managed Postgres 16 (`SCHEMA_VERSION = 2`) + Private Bucket + Cloud API in staging with real OIDC test tenant + local laptop worker pointed to staging URL. Execute all E2E security, lease-expiry, zip-bomb, cancel, and tamper gates.
2. **Stage 1 (Live Cloud + Local Instant Fallback):** Host CDN Frontend + Cloud API + online laptop worker; keep local `start_app.ps1` / `local` mode intact on workstation as instant fallback.
3. **Stage 2 (Public/Demo Cutover):** Switch CDN DNS / OIDC allowed origins to production demo URL after full sign-off.

---

## 3. Rollback Playbook (Zero-Data-Loss Controls)

| Failure Scenario | Immediate Rollback Action | Data & State Preservation Guarantee | Recovery Verification |
| :--- | :--- | :--- | :--- |
| **Hybrid Cloud API Regression or Security Defect** | Roll Cloud API container back to `N-1` immutable git-SHA image tag via platform control plane; optionally set Cloud API read-only / revoke worker status. | Postgres `SCHEMA_VERSION = 2` uses additive **expand-only** migrations during phased releases; prior container remains schema-compatible. PITR snapshot available for emergency point recovery. | `/api/health/ready` returns `200`; existing completed jobs remain readable via `/results`. |
| **Compromised / Misbehaving Local Worker** | Mark `workers.status = 'revoked'` in Postgres (`workers` is the single authoritative key/status store across all API replicas). | In-flight lease (`<= 30s`) cleanly fails or requeues without dropping completed rows; attacker cannot forge completions or access DB/S3 root secrets. | Subsequent `/claim` and `/complete` calls from revoked worker return `403`. |
| **Laptop GPU Offline / Broken During Live Demo** | Stop `thermosim-worker`; either keep Cloud API serving pre-completed results + CPU `/compare` (`503` on new GPU runs) OR fall back cleanly to verified **local single-process demo mode** (`THERMOSIM_DEPLOYMENT_MODE=local` + `start_app.ps1`) on the workstation (`ADR-026`). | Local `store.py` SQLite + `outputs/` + `.npz` cache on workstation are never overwritten or deleted by hybrid mode. | `238` local pytest tests + `5/5` `reverify.py` pass immediately on workstation. |
| **Frontend OIDC / CORS Breakage** | Roll back Zone 1 CDN static deployment to previous immutable deployment ID. | Stateless static bundle rollback (`< 60s`), zero backend DB mutation. | Demo UI loads, authenticates via OIDC PKCE, and renders completed simulations cleanly. |
| **Object Storage Corrupt / Orphaned Objects** | Reject/flag affected job row cleanly (`409` SHA-256 / `ZIP_STORED` mismatch); attempt-scoped keys (`attempt_<n>.npz`) prevent stale attempts from clobbering newer objects. | Bucket versioning + `audit_log` + strict verification before commit protect existing completed artifacts. | Re-run simulation once fixed; lifecycle rule cleans uncommitted objects cleanly after 7 days. |

---

## 4. Unresolved Architecture & Product Decisions Ledger

| ID | Decision Question | Viable Options | Trade-off Summary & Default Recommendation |
| :--- | :--- | :--- | :--- |
| **UD-1** | **Identity Provider (OIDC) for Demo & Admin Users** | **A:** Supabase Auth (`OIDC` / Google / GitHub + JWKS)<br>**B:** Auth0 / Clerk<br>**C:** GitHub/Google OIDC directly via reverse proxy / Auth gateway | **Recommended Default: A or B** (managed OIDC + PKCE + role/user claims with zero custom password DB). |
| **UD-2** | **Cloud Hosting Vendor Selection** | **A:** Cloudflare Pages (Zone 1) + Render/Fly.io/Cloud Run (Zone 2 API, `>= 1 GB` RAM) + Supabase/Neon (Postgres 16) + Cloudflare R2 (Storage)<br>**B:** Single cloud (AWS ECS/App Runner + RDS + S3 + CloudFront) | **Option A** minimizes idle/egress costs (`$0` R2 egress for `.npz` transfers); **Option B** unifies IAM/VPC/secret management in one provider. |
| **UD-3** | **Initial Cloud API Packaging Order (`Phase A` vs `Phase B`)** | **A:** Ship **Phase A** (CPU-only `torch` wheel) earlier if Step A–B refactor is deferred<br>**B:** Finish Step A–B (`TASK_014` Phases 3–5 + NumPy helper decoupling) first and ship **Phase B** (`torch`-free slim Cloud API) | **Recommended Default: B** — eliminates ~200+ MB CPU `libtorch` from stateless API pods and completes `SimulationManager` decomposition cleanly first. |
| **UD-4** | **Laptop Offline Behavior on `POST /api/simulations/run` (`pinn_*`)** | **A:** Fail-fast HTTP **`503 worker_unavailable`** when `worker_status == 'offline'` (`age > 60s`)<br>**B:** Accept into durable `queued` state with bounded queue TTL (e.g., 10 min) so user can wake laptop shortly after | **Recommended Default: A (`503`)** for interactive hackathon/public demo UX so browsers never wait indefinitely when workstation is off. |
| **UD-5** | **Pure-CPU `execution_mode = "reference"` Routing** | **A:** Route all simulation `run` jobs uniformly to Zone 3 worker (Cloud API handles `/compare` CPU references only)<br>**B:** Execute small `reference` runs (`<= 50,000` grid points) directly on Cloud API CPU even while GPU worker sleeps | **Recommended Default: Start with A** for uniform telemetry/isolation, keeping **B** as an optional quota-bounded enhancement. |
| **UD-6** | **Pre-Populated Public Canonical Showcase vs Strict Authenticated Demo** | **A:** Require OIDC login for all `/api/simulations/*`<br>**B:** Allow unauthenticated read-only `GET /api/simulations/cases/*` (canonical metadata/catalog) while locking `/run`, `/cancel`, `/compare`, and user job history behind OIDC JWT | **Recommended Default: B** — canonical problem definitions stay inspectable on landing page, while any compute/tenant history requires verified OIDC identity (`T-1`, `T-2`). |
