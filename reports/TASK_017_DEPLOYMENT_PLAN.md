# TASK 017 — Deployment Plan (Hybrid Cloud + Local GPU)

**Status:** Design / Architecture Only (Not Implemented)  
**Baseline Commit:** `master @ 753b4b273f6a87893f6e9a40e360317cea4a8747`  
**Related Documents:** [TASK_017_HYBRID_ARCHITECTURE.md](./TASK_017_HYBRID_ARCHITECTURE.md), [TASK_017_SECURITY_THREAT_MODEL.md](./TASK_017_SECURITY_THREAT_MODEL.md), [TASK_017_JOB_PROTOCOL.md](./TASK_017_JOB_PROTOCOL.md)

---

## 1. Current Workspace Baseline (Verified Fact Inventory)

Before any cloud deployment can execute, the following repository state facts (observed directly in the workspace) define the starting baseline:

| Item | Observed State | Implication for Deployment |
| :--- | :--- | :--- |
| Git Remotes (`git remote -v`) | Empty (`0` configured remotes) | Remote origin & branch protection must be configured before CI/CD pipelines run. |
| CI/CD Workflows (`.github/`) | None present | GitHub Actions (or equivalent CI) must be created cleanly in implementation phase. |
| Containerization (`Dockerfile`) | None present | Separate Cloud API container image (CPU-only) and optional Worker packaging must be authored. |
| Environment Config (`.env`) | None present | Secret injection must come solely from platform secret managers / host OS keyring or DPAPI; zero `.env` commits. |
| Python Runtime | Python `3.11.0`, `.venv` currently has `include-system-site-packages = true` | **Packaging Debt (`P-ENV-01`):** Production images and rebuilt local worker `.venv` must use strict isolated environments (`include-system-site-packages = false`) with pinned lockfiles. |
| Local GPU Environment | `torch 2.14.0+cu130`, `cuda: True`, `NVIDIA GeForce RTX 5070 Laptop GPU` (`7.96 GB` VRAM), `numpy 2.4.6`, `fastapi 0.141.1` | Local worker requires CUDA PyTorch build (`cu130` or matching driver); Cloud API does **not** require CUDA. |
| Frontend Build | Node `v22.18.0`, `npm 10.9.3`, Vite `6.3.5` + React `19.1.0` + Plotly `3.0.1` (`frontend/vite.config.ts`) | Produces static bundle (`frontend/dist/`); dev/preview `/api` proxy only exists locally, so production needs `VITE_API_BASE_URL` or same-origin CDN routing. |
| Canonical Checkpoints (`experiments/pinn/outputs/`) | `Case-0` (`105,573 B`), `Case-1A` (`54,629 B`), `Case-1B` (`105,573 B`), `Case-2A` (`405,093 B`), `Case-2B` (`406,668 B`) — `1,077,536 B` (`< 1.1 MB`) total | Easily verified locally on the GPU worker; Cloud API does not execute PINN checkpoint inference. |
| PyTorch Import Boundary (`git grep "import torch" -- src/thermosim/`) | Present in `backend/app.py:20`, `backend/core.py:24`, `backend/problem_resolver.py:10`, `backend/services.py:21`, `parallel/`, `pinn/` (including eager `pinn/__init__.py` importing `evaluate.py` and `model.py` consumed via `energy_window_start` at `services.py:39,2095` and `resolve_step_lift_params` at `problem_resolver.py:13,348`). Zero imports in `physics/` and `reference/`. | Phase A ships CPU-only `torch`; Phase B requires decoupling both `backend/*` and those pure-NumPy helpers from eager `pinn/__init__.py`. |

---

## 2. Zone-by-Zone Hosting Topology

Zone boundaries align strictly with [TASK_017_HYBRID_ARCHITECTURE.md](./TASK_017_HYBRID_ARCHITECTURE.md) and [TASK_017_SECURITY_THREAT_MODEL.md](./TASK_017_SECURITY_THREAT_MODEL.md):

### 2.1 Zone 1: Cloud TLS Edge & Static Frontend (CDN)
- **Boundary Role:** Serves untrusted **Zone 0** internet browsers over `TLS 1.3`.
- **Artifact:** Production Vite build output (`frontend/dist/`).
- **Recommended Hosting Options:** Cloudflare Pages, Vercel Static, Netlify, or CloudFront + private S3 bucket behind TLS 1.3 edge (with HSTS, strict CSP, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`).
- **Routing & CORS:**
  - Preferred: Reverse-proxy `/api/*` under the same domain OR host UI on `https://app.<domain>` and API on `https://api.<domain>` with strict single-origin CORS (`allow_credentials=False`, `allow_headers=["Authorization", "Content-Type"]`, `allow_methods=["GET", "POST", "OPTIONS"]`, `expose_headers=["X-ThermoSim-Encoding"]`).
- **Auth Integration:** Frontend initiates OIDC Authorization Code Flow with PKCE directly with the managed IdP and attaches `Authorization: Bearer <access_token>` to API calls in `frontend/src/api/client.ts` (which currently handles `VITE_API_BASE_URL` and binary `application/octet-stream` decoding via `TSIM v1`, without auth header injection yet).
- **Caching Headers:** Immutable `Cache-Control: public, max-age=31536000, immutable` on hashed `/assets/*`; `Cache-Control: no-cache` on `index.html`.

### 2.2 Zone 2A: Cloud FastAPI Control & Read Plane (CPU-Only Stateless Container)
- **Workload Role:**
  - Validates OIDC JWTs (`iss`, `aud`, `exp`, `sub`) via JWKS and enforces `owner_sub` tenant isolation, edge rate limits, and atomic Postgres queue quotas (`<= 4` per `owner_sub`, `<= 16` global queue). **Startup Fail-Closed Guard:** Refuses startup in `hybrid_api` mode if OIDC issuer/audience/JWKS config is absent (`app.py:81-104` bind warning upgraded to fail-closed error cleanly).
  - Serves existing routes (`/api/system/info`, `/api/simulations/cases`, `/api/simulations/cases/{case_id}`, `/api/simulations`, `/api/simulations/{id}/status|metadata|results|cancel|compare`), `/api/health`, plus `/api/health/live`, `/api/health/ready`, and `/metrics`.
  - Projects internal DB `claimed`/`uploading` statuses cleanly to public API `"running"` (retaining granular `stage`) so existing `schemas.py:319,337` & `frontend/src/types/api.ts:9` stay intact.
  - Enqueues GPU/PINN/coupled jobs in Managed Postgres (`SCHEMA_VERSION = 2`), returning `503 worker_unavailable` if no eligible worker has heartbeated within `60 s` (or configured offline policy `UD-4`), and handles `wait_for_completion=true` explicitly (`422` or bounded DB poll `<= 15s`).
  - Handles `/api/internal/workers/*` (`heartbeat`, `jobs/claim`, `jobs/{id}/upload-url`, `jobs/{id}/complete`, `jobs/{id}/fail`) verified via Ed25519 request signatures against Postgres `workers.public_key_pem` + timestamp (`±30 s`) + Postgres `worker_nonces` replay store.
  - Issues short-lived (`<= 120 s` TTL) presigned PUT URLs (`<= 32 MB` `.npz` upload to `results/<owner_key>/<simulation_id>/attempt_<attempt>.npz`), performs `head_object` + streaming SHA-256 + `ZIP_STORED` header inspection + `allow_pickle=False` + finite shape checks on `/complete`, and serves strided JSON or `TSIM v1` `application/octet-stream` payloads.
  - *Pure-CPU Analytical/FD Path:* `physics/` and `reference/` require zero PyTorch (`numpy` + `scipy` only). `/compare` analytical or Crank-Nicolson `splu` comparisons run cleanly on Cloud API CPU even while the local GPU worker is offline.

#### Container Packaging Strategy: Phase A vs Phase B
Because `import torch` sits at top-level in `src/thermosim/backend/{app.py:20, core.py:24, problem_resolver.py:10, services.py:21}` AND `thermosim.pinn/__init__.py` eagerly loads PyTorch submodules alongside pure-NumPy helpers (`energy_window_start` at `services.py:39,2095` and `resolve_step_lift_params` at `problem_resolver.py:13,348`):
- **Strategy Phase A (Immediate Compatibility Fallback):**
  - Install `fastapi`, `uvicorn[standard]`, `pydantic>=2.13`, `numpy>=2.4`, `scipy>=1.17`, `psycopg[binary]`, `boto3`, `PyJWT`/`cryptography`, `psutil>=7.0`, plus **CPU-only PyTorch wheel** (`--index-url https://download.pytorch.org/whl/cpu`) so existing modules import cleanly while omitting multi-gigabyte CUDA/cuDNN/NCCL libraries.
  - `THERMOSIM_DEPLOYMENT_MODE=hybrid_api` skips local `model.pt` directory validation in `BackendSettings.from_env` (`core.py:366-369`), switches `ProblemResolver` (`problem_resolver.py:322`) to `WorkerRegistryCapabilityProvider` (inspecting Postgres `workers`), and blocks local GPU execution on Cloud API.
- **Strategy Phase B (Post-Phase 3–5 Slim Cloud Image — Recommended Long-Term):**
  - Complete Phases 3–5 decomposition **and** relocate pure-NumPy `energy_window_start` & `resolve_step_lift_params` out of eager `thermosim.pinn/__init__.py` (making `SystemInfoResponse.torch_version: str | None` nullable across `schemas.py:58` & `frontend/src/types/api.ts`).
  - Cloud API installs zero PyTorch (`numpy`, `scipy`, `fastapi`, `pydantic`, `psycopg`, `cryptography`, `boto3`, `psutil` only), yielding minimal image size and fast cold starts.

#### Health & Readiness Probes
- `GET /api/health`: Existing backend health response extended with `worker_status` (`"online"` `<= 20s`, `"stale"` `20s–60s`, `"offline"` `> 60s`), `worker_cuda_available`, `active_workers`.
- `GET /api/health/live`: Process-only liveness check (`200 OK` JSON `{status: "ok"}`), zero DB/storage calls.
- `GET /api/health/ready`: Verifies Postgres `SELECT 1` connectivity and Object Storage readiness (`200 OK` if ready, `503` otherwise). Reports `worker_status` as metadata without failing readiness when the laptop sleeps.

### 2.3 Zone 2B: State & Artifact Tier (Managed Postgres 16 + Private Object Storage)
- **Database: Managed Postgres 16 (Supabase Postgres, Neon, AWS RDS, or Cloud SQL)**
  - Authoritative 4-table schema (`workers`, `jobs`, `worker_nonces`, `audit_log`, `SCHEMA_VERSION = 2` in [TASK_017_JOB_PROTOCOL.md](./TASK_017_JOB_PROTOCOL.md)).
  - TLS enforced (`sslmode=require` or `verify-full`).
  - Automated daily snapshots + **Point-in-Time Recovery (PITR)** enabled (`>= 7 days` retention).
  - Local worker has **zero direct DB credentials or network access**.
- **Object Storage: Private S3-Compatible Bucket (Cloudflare R2, AWS S3, Backblaze B2, or GCS)**
  - Key pattern: `results/<sha256(owner_sub)[:32]>/<simulation_id>/attempt_<attempt>.npz` (`ZIP_STORED` uncompressed `.npz`).
  - `BlockAllPublicAccess = true`, SSE-S3/KMS encryption enabled, bucket versioning enabled.
  - Worker writes strictly via single-use presigned `PUT` (`<= 120s` TTL, signed `ContentLength <= 32 MB`, Base64 `ChecksumSHA256` where supported); Cloud API reads server-side.
  - Lifecycle rules: Abort incomplete multipart uploads after `1 day`; expire orphaned objects unreferenced by completed `jobs` after `7 days`; optionally pre-cache validated `Case-2B` reference arrays (`~16.4 MB` / `~65.4 MB`) if multi-replica pods need instant `/compare` warm starts.

### 2.4 Zone 3: Local GPU Worker (Developer Windows 11 + RTX 5070 Host)
- **Hardware / OS Baseline:** Windows 11 host with `NVIDIA GeForce RTX 5070 Laptop GPU` (`7.96 GB` VRAM), Python `3.11.0`, `torch 2.14.0+cu130`.
- **Execution Mode:** Standalone `python -m thermosim.worker` CLI/service running natively on Windows in a clean isolated Python `3.11` venv (`include-system-site-packages = false`, remediating `P-ENV-01`), retaining full `cu130` access and `enforce_tf32_off()`.
- **Network Posture:** **Outbound-only HTTPS (`443`)** to Zone 1/2 Cloud API (`/api/internal/workers/*`) and Object Storage presigned `PUT` URL. Zero inbound ports; `THERMOSIM_ALLOW_REMOTE=1` never used; zero reverse tunnels.
- **Windows Power & Lifecycle Notes:** Optional Task Scheduler / `NSSM` wrapper; AC "Best Performance" guidance for live demos. Sleep/lid-close drops heartbeat -> `30 s` lease expiry -> Cloud reaper requeues cleanly (`attempt < max_attempts`) or marks `worker_lost`; attempt-scoped S3 keys prevent late stale writes on wake.
- **Checkpoint Integrity:** Canonical `experiments/pinn/outputs/Case-{0,1A,1B,2A,2B}/model.pt` (`1,077,536 B` total) hashed at worker boot and checked on every `/heartbeat` (`workers.checkpoints_valid`).

---

## 3. Secrets & Configuration Matrix

| Secret / Config Key | Zone 1 (CDN / Edge) | Zone 2 (Cloud API / DB / S3) | Zone 3 (Local Worker) | Authority & Storage |
| :--- | :--- | :--- | :--- | :--- |
| `VITE_API_BASE_URL`, `VITE_OIDC_*` (Client ID/Issuer) | Public build-time env | N/A | N/A | Non-secret public values |
| OIDC JWKS / Audience / Issuer config | N/A | Cloud Secret Manager / env | N/A | Required at startup (`hybrid_api` fails closed if missing) |
| `DATABASE_URL` (Postgres RW role) | **NEVER** | Cloud Secret Manager (`sslmode=require`) | **NEVER** | Rotate quarterly / per incident |
| `S3_ACCESS_KEY_ID` / `S3_SECRET_ACCESS_KEY` | **NEVER** | Cloud Secret Manager (presign + read bucket scope) | **NEVER** (receives 120s presigned PUT only) | Rotate quarterly; least-privilege bucket IAM |
| Worker Public Keys & Revocation (`workers` table) | **NEVER** | Authoritative `workers` rows in Postgres | Public key copy only | Single source of truth across replicas; immediate `'revoked'` kill |
| `THERMOSIM_WORKER_PRIVATE_KEY` (Ed25519 seed) | **NEVER** | **NEVER** | Windows Credential Manager / DPAPI-protected user-ACL file | Rotate cleanly via `worker keygen` + new `workers` row |

---

## 4. Packaging & Dependency Split (`pyproject.toml` Future Target)

Current `pyproject.toml:14` bundles `torch>=2.14,<3` in core `[project.dependencies]`. When Phase 5 / hybrid implementation begins (not in TASK 017), split cleanly into:
1. Core math/schema package (`numpy>=2.4`, `scipy>=1.17`, `pydantic>=2.13`) — zero `torch` dependency (with pure-NumPy `energy_window_start` and `resolve_step_lift_params` decoupled from eager `thermosim.pinn`).
2. `[backend]` extra (`fastapi`, `uvicorn[standard]`, `psycopg[binary]`, `boto3`, `PyJWT`, `cryptography`, `psutil>=7.0`).
3. `[compute-cpu]` / `[compute-gpu]` extras (`torch>=2.14,<3`, explicit CPU vs `cu130` wheel index per target).
4. Reproducible lockfiles and clean `.venv` rebuild without `--system-site-packages` (`P-ENV-01`).

---

## 5. Observability, Memory Floor & Cost/Availability Trade-offs

- **Structured JSON Logs & `/metrics`:** Correlate `request_id`, `simulation_id`, `worker_id`, `owner_sub` (pseudonymized), `attempt`, `state_from -> state_to`, queue depth, reaper expirations, VRAM usage, and SHA-256 verification failures.
- **Cloud API Memory Sizing Floor (`>= 1 GB` RAM Recommended in Phase B):**
  - Code inspection (`services.py:1868,1918`, `core.py:288,900`) shows `BoundedFieldCache` (`32 MB`) + `_validated_2b_ref_cache` (`16.4 MB`) + `_high_nt_2b_ref_cache` (up to `65.4 MB`) + `max_concurrent_compares=2` concurrent `Case-2B` SciPy `splu` LU factorizations (~`100–150 MB` each) + streaming `.npz` check (`<= 32 MB`) can pressure `512 MB` pods. Set **`1 GB` RAM** as the recommended Phase B Cloud API minimum (or cap `max_concurrent_compares=1` on smaller `512 MB` instances). Phase A (CPU `libtorch`) typically needs `>= 2 GB` RAM.
  - Note cold-cache `/compare` on `Case-2B` executes a ~4s CPU `splu` reference solve once per pod unless prewarmed or loaded from Object Storage.
- **Availability Trade-off:** Eliminates cloud GPU rental (`$0` cloud GPU cost) cleanly, with the explicit dependency that live PINN GPU runs depend on the workstation being online (`503 worker_unavailable` otherwise).

---

## 6. Deployment & CI/CD Guardrails (For Future Implementation)

1. Configure remote Git repository + protected `master` branch (PR required, required CI checks).
2. CI gates on every PR: Python `pytest` suite (`238` local-mode tests + hybrid auth/lease/object/zip-bomb tests), frontend `tsc --noEmit` + Vitest + `vite build`, container build smoke check (`Dockerfile.api` verified without CUDA/torch in Phase B), and dependency vulnerability scan.
3. Expand-only SQL migrations for Postgres `SCHEMA_VERSION = 2` run **before** rolling out Cloud API image revisions.
4. Deploy immutable git-SHA container tags via staged rollout, keeping N-1 tag pinned for immediate rollback.
