# TASK 017 — THERMOSIM AI Hybrid Cloud + Local GPU Architecture

**Target Baseline:** `master @ 753b4b2` (`238 passed` pytest, `11/64` Vitest, `5/5` scientific `reverify.py` passing)  
**Scope:** Architecture & design specification only (`no cloud infrastructure implemented in TASK 017`).  
**Controlling Scientific Baseline:** `WCE_Hackathon_2027_PS3.pdf` (SHA-256 `7011a8e7fc28b11e97426488b4785c0573d0dce86ccd58a3bd3d43033b7a35cf`), preserving all governing equations, ICs/BCs, material properties, reference solvers, checkpoints (`Case-0`, `Case-1A`, `Case-1B`, `Case-2A`, `Case-2B`; `Case-1C` strictly Reference-Only), and evaluation gates unchanged.

---

## 1. Architectural Goals & Hard Constraints

1. **Zero Cloud GPU Assumption:** The cloud tier runs strictly on commodity CPU containers. All PINN checkpoint inference (`HeatPINN`, `StepLiftedHeatPINN`), on-demand PINN training, CUDA execution, and autograd First-Law flux audits execute exclusively on the local **NVIDIA GeForce RTX 5070 Laptop GPU** (`7.96 GB` VRAM, `torch 2.14.0+cu130`, TF32 disabled).
2. **Outbound-Only Laptop Connectivity:** Zero public inbound ports, reverse tunnels (`ngrok`/FRP), or LAN port-forwarding on the workstation. The local worker initiates outbound HTTPS (`TLS 1.3`) polling/reporting calls to the Cloud API.
3. **Preserve Existing Single-Process Workstation Mode (`ADR-026`):** Local development and offline judging continue working via `THERMOSIM_DEPLOYMENT_MODE=local` (`store.py` SQLite WAL + `.npz` + in-process `BackendRuntime`), keeping all 238 baseline tests intact.
4. **No Unnecessary Distributed Infrastructure:** Zero Redis, Celery, RabbitMQ, or Kubernetes. PostgreSQL (`FOR UPDATE SKIP LOCKED`) provides durable multi-host job coordination cleanly alongside private S3-compatible object storage for `.npz` tensor artifacts.

---

## 2. System Component Topology

```mermaid
flowchart LR
    U["Public / Demo Browser (Zone 0)"] -->|"HTTPS (CDN)"| FE["Cloud React + Vite SPA (Zone 1)"]
    U -->|"HTTPS + OIDC/JWT Bearer"| RP["TLS 1.3 Reverse Proxy / API Edge (Zone 1)"]
    RP -->|"Internal HTTP"| API["Cloud FastAPI Control & Read Plane (Zone 2, CPU-Only)"]
    API -->|"psycopg / SQL TLS"| PG[("Managed PostgreSQL 16: workers, jobs, worker_nonces, audit_log")]
    API -->|"Presigned PUT/GET + Verify"| OBJ[("Private Object Storage: results/<owner_key>/<sim_id>/attempt_<n>.npz")]
    LW["Local RTX 5070 Laptop Worker (Zone 3: thermosim.worker)"] -->|"Outbound HTTPS ONLY (Ed25519 + Nonce/TS + Heartbeat)"| RP
    LW -->|"Direct Presigned HTTPS PUT (.npz)"| OBJ
```

### Component Responsibilities

1. **Cloud Frontend (`frontend/`, CDN-Hosted Static SPA, Zone 1):**
   - Built with `npm run build` (`338.97 kB` initial JS / `98.85 kB` gzip + lazy `plotly.js-dist-min` `1.47 MB` gzip). Zero Node/Vite runtime proxy needed in production (`vite.config.ts` `/api` proxy applies only to local `dev`/`preview`).
   - Configured via `VITE_API_BASE_URL` targeting the HTTPS Cloud API origin.
   - Adds OIDC/JWT PKCE sign-in flow (`Authorization: Bearer <access_token>` attached inside [`client.ts`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/api/client.ts)), handles `401`/`403`/`503` cleanly, surfaces remote worker availability (`worker_status: online | stale | offline`) in header/telemetry, and preserves both JSON and `TSIM v1` binary decoding (`binaryTransport.ts`).
2. **Cloud API (`FastAPI + Pydantic v2`, Stateless Control & Read Plane, Zone 2):**
   - Deployed behind a TLS 1.3 reverse proxy. Never claims local GPU availability (`/api/system/info` reports `cloud_cuda_available=false` / `cuda_available` from registered worker capability, optional/nullable `torch_version: str | None` in `Phase B`, plus `worker_status` on `/api/health`).
   - Enforces OIDC/JWT AuthN, RBAC (`viewer` / `runner` / `admin`), Postgres-backed atomic concurrency quotas (`<= 4` active/queued per `owner_sub`, `<= 16` global queue depth) & per-identity rate limits, `owner_sub` tenant isolation, Pydantic bounds + `ProblemResolver` grid/RAM/VRAM/canonical validation, and PostgreSQL persistence (`jobs`).
   - Serves `/api/simulations` (owner-scoped), `/status` (projecting DB `claimed` and `uploading` -> public API `"running"` with preserved granular `stage` so existing `schemas.py:319,337` & `frontend/src/types/api.ts:9` contracts never break), `/cancel`, `/metadata`, `/results` (streams JSON or `TSIM v1` after loading/striding verified `.npz` from private object storage into optional per-instance `BoundedFieldCache`), and `/compare` (executes pure-NumPy/SciPy analytical or `splu` Crank-Nicolson reference comparisons on Cloud CPU, preserving `BoundedSemaphore` compare caps and `Case-2B` validated benchmark parity).
3. **PostgreSQL 16 Durable Coordination & Metadata Store (`SCHEMA_VERSION = 2`, Zone 2):**
   - Single authoritative store containing strictly four tables: `workers`, `jobs`, `worker_nonces`, and `audit_log` (`TASK_017_JOB_PROTOCOL.md`). User identity comes directly from verified OIDC JWT `sub` claims (`owner_sub`) without duplicating a separate user credential table.
   - Replaces local SQLite `index.db` in `hybrid_api` mode while preserving `ErrorDetail`, validation labels, `request_json`, `metadata_json`, and `snapshot_json` contracts.
4. **Cloud Private Object Storage (S3 / R2 / Supabase Storage, Zone 2):**
   - Stores immutable **uncompressed (`ZIP_STORED`, `np.savez`)** `allow_pickle=False` `.npz` result payloads matching `store.py:307` (`Case-2A` 2D grid raw array payload ~`8.24 MB`; strict object size cap `<= 32 MB` / `33,554,432` bytes).
   - Object keys are owner-hashed and attempt-scoped: `results/<owner_key>/<simulation_id>/attempt_<attempt>.npz` (`owner_key = sha256(owner_sub)[:32]`), eliminating unsafe OIDC `sub` characters and preventing stalled upload attempts from overwriting newer attempts.
   - Bucket is completely private (zero public read/write ACLs). Worker writes exclusively via single-use short-lived (`<= 120s`) presigned PUT URLs; Cloud API verifies `head_object` size, streaming SHA-256, `ZIP_STORED` central-directory bounds (preventing zip-bomb OOM), tensor shapes, and `np.isfinite` before marking `completed`.
5. **Local RTX 5070 GPU Worker (`python -m thermosim.worker` on Workstation, Zone 3):**
   - Holds canonical trained checkpoints (`experiments/pinn/outputs/Case-{0,1A,1B,2A,2B}/model.pt`, `54.6 kB`–`406.7 kB` each, `< 1.1 MB` total) verified at worker boot against `eval_manifest.json` SHA-256 digests.
   - Polls Cloud API **strictly outbound** (`POST /api/internal/workers/heartbeat`, `POST /api/internal/workers/jobs/claim`), executes `CheckpointCache`, `train_pinn`, `predict_cuda_gpu` (under `gpu_lock` + `enforce_tf32_off()`), and First-Law energy audits locally, uploads `.npz` via presigned PUT URL, and commits completion metadata + `result_sha256` (or `/fail`) back to Cloud API.

---

## 3. PostgreSQL vs. Existing SQLite (`store.py`) Evidence Comparison

| Dimension | Existing Local SQLite (`src/thermosim/backend/store.py`) | Proposed Hybrid PostgreSQL (`SCHEMA_VERSION = 2`) | Engineering Evidence & Rationale |
|---|---|---|---|
| **Multi-Host Access** | Single host only; uses local OS advisory file lock (`msvcrt.locking`/`fcntl.flock` on `backend.lock`, `store.py:61-90`). | Native TLS TCP client connections from Cloud API replicas cleanly without shared filesystem mounts. | SQLite WAL relies on local shared memory (`-shm`); NFS/SMB WAL causes database corruption. |
| **Write Concurrency** | Single `sqlite3.Connection` serialized by process-local `threading.Lock` (`store.py:102, 116`) + `PRAGMA busy_timeout = 10000`. | MVCC row-level locking; `SELECT ... FOR UPDATE SKIP LOCKED` claims queued jobs atomically across concurrent API/worker heartbeats. | Zero global DB mutex stalls between status polls, heartbeats, completions, and cancel requests. |
| **Tenant / Worker / Replay Metadata** | `SCHEMA_VERSION = 1` `jobs` table (`store.py:126-148`) lacks `owner_sub`, `worker_id`, and `lease_expires_at`. | Adds `owner_sub`, `workers` registry (`public_key_pem`, `status`, `checkpoints_valid`), `worker_nonces`, lease/heartbeat columns, `attempt`/`max_attempts`, and `audit_log`. | Clean migration boundary while keeping local `JobStore` untouched for `local` mode (`ADR-004`). |
| **Operational Overhead** | Zero external daemon; workstation-ideal. | One managed Postgres database; zero extra Redis/Celery brokers needed. | Right-sized durability without microservice/broker sprawl. |

---

## 4. Reference Solvers & `torch` Coupling Boundary (`src/thermosim/`)

Direct codebase inspection (`git grep -n "import torch" -- src/thermosim/`) establishes:
- `src/thermosim/physics/` and `src/thermosim/reference/` import **zero PyTorch** (`numpy` + `scipy` only).
- Currently, `src/thermosim/backend/{app.py:20, core.py:24, problem_resolver.py:10, services.py:21}` import `torch` at module top level, AND `thermosim.pinn/__init__.py` eagerly imports all `torch`-heavy modules while exporting pure-NumPy helpers consumed on the Cloud API read/validate path (`services.py:39,2095` calls `energy_window_start` from `pinn/evaluate.py:175`; `problem_resolver.py:13,348` calls `resolve_step_lift_params` from `pinn/model.py:77`; `core.py:27-35` imports 7 symbols from `thermosim.pinn`).
- **Design Implication:**
  - **Hybrid Phase A (Immediate Compatibility Fallback):** Cloud API container installs CPU-only `torch` wheel (`~200 MB` vs multi-GB CUDA wheel) while `ProblemResolver` & `BackendSettings` check worker capabilities via Postgres `workers`.
  - **Hybrid Phase B (Recommended Slim Cloud Image):** After finishing `SimulationManager` Phases 3–5 decomposition (`TASK_014_SIMULATION_MANAGER_EXTRACTION_ROADMAP.md`) AND relocating pure-NumPy `energy_window_start` / `resolve_step_lift_params` out of eager `pinn/__init__.py` (moving `CheckpointCache` + `SimulationExecutor` strictly into Zone 3 worker/compute extras), Cloud API runs pure `FastAPI + NumPy + SciPy + psycopg` with **zero `torch` package** in the cloud container!

---

## 5. Worker Offline, Blocking Wait & Reference Mode Boundaries

- **GPU/PINN Modes (`execution_mode in {"pinn_pretrained", "pinn_train"}`):** Always require an eligible online worker (`last_heartbeat_at` age `<= 60 s`; `pinn_pretrained` additionally requires `workers.checkpoints_valid = true`). Default policy: reject new PINN submissions with HTTP **`503 worker_unavailable`** when offline, never faking GPU execution in the cloud.
- **`wait_for_completion=True` (`api.py:84-90`):** In local mode, uses in-process `job.done_event` (`services.py:1068-1087`). Because remote worker execution spans multiple hosts/replicas, `hybrid_api` mode either performs bounded async PostgreSQL status polling (`wait_timeout_s <= 15s`, returning current status `202`/`200` on expiry) or cleanly rejects `wait_for_completion=true` with `422 wait_not_supported_in_hybrid_mode` (recommended default for public web UX alongside UI polling).
- **Read & Compare Routes (`/results`, `/compare`):** Executed cleanly by the Cloud API directly from Cloud Object Storage + CPU `numpy`/`scipy` even while the local GPU workstation sleeps. *(Execution placement of pure-CPU `reference` submissions is tracked explicitly as Decision `UD-5` in `TASK_017_MIGRATION_AND_ROLLBACK.md`.)*
