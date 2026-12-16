# TASK 019 — Phase 3 Worker & Network-Separated E2E Verification Report

**Test Scope Disclosure:** All network-separated E2E checks executed across isolated OS processes on the local Windows 11 workstation (**real PostgreSQL 18.6** + **torch-free Uvicorn `hybrid_api`** + **HTTP OIDC/JWKS PKCE** + **HTTP SigV4 R2-compatible storage** + **outbound-only `python -m thermosim.worker` on RTX 5070 Laptop GPU** + **Playwright headless Chromium**). This verifies full multi-process network-separated integration locally; public cloud deployment across Render/Supabase/R2/Cloudflare Pages remains **BLOCKED BY EXTERNAL PREREQUISITE** (account credentials unprovisioned).

---

## 1. Live Multi-Process Execution Evidence ([pg_rtx5070_e2e.json](./task019_evidence/pg_rtx5070_e2e.json))

- **Cloud API Subprocess Torch Isolation:** Bootstrapped `uvicorn thermosim.backend.app:app` with `sys.modules['torch'] = None`; `GET /api/system/info` returned `torch_version: null` while `/api/health/ready` reported `database: "ok"`, `artifact_store: "ok"`.
- **Outbound-Only Worker Verification (`rtx5070-pg-e2e`):**
  - `python -m thermosim.worker keygen` emitted public key PEM only cleanly (no private key stdout leakage).
  - `psutil.Process(worker_proc.pid).net_connections(kind="inet")` observed **`0` TCP `LISTEN` sockets** (strictly outbound HTTP polling & uploads).
  - Active device: **`NVIDIA GeForce RTX 5070 Laptop GPU`**, CUDA verified (`cuda_available: true`), 5 canonical checkpoint hashes verified (`checkpoints_valid: true`).
- **Actual GPU Executions via Real PostgreSQL 18.6 Queue + SigV4 R2 HTTP PUT:**
  - **`Case-0`** (`cloud_simulation_id = "b9149d4c5ad54df9"`): `execution_time_s = 0.763 s`, `compute_device = "cuda"`, `TSIM v1` `float64` & JSON parity (`local_canonical_max_abs_diff = 2.49e-8`), pure-CPU `/compare` `relative_l2_delta_t = 0.000468`.
  - **`Case-2B` (`StepLiftedHeatPINN`, `101x101x101`)** (`cloud_simulation_id = "3a9ecf65c73e4b88"`): `execution_time_s = 1.160 s`, `compute_device = "cuda"`, `TSIM v1` `float64` parity (`local_canonical_max_abs_diff = 0.0`), pure-CPU `/compare` `relative_l2_delta_t = 0.003052`.
- **Real Browser OAuth2 PKCE -> RTX 5070 Run -> Logout:** Built isolated Vite bundle (`VITE_OIDC_*` + `VITE_API_BASE_URL`), signed in as `rtx-demo@wce.edu` through Playwright headless Edge, submitted GPU simulation via UI, verified `Results & Visualisation` became enabled cleanly, and signed out clearing session storage.

---

## 2. Failure & Recovery Verification Matrix

| Failure / Edge Mode | Verification Suite | Result |
| :--- | :--- | :--- |
| Worker offline (`503 worker_unavailable`) | `test_network_separated_pg_e2e.py`, `test_hybrid_cloud_control_plane.py` | `PASS` |
| CUDA unavailable fallback / worker startup failure | `test_hybrid_worker_e2e.py`, `test_hybrid_cloud_control_plane.py` (`checkpoints_valid=False` skips PINN) | `PASS` |
| Duplicate `/claim` race & lease expiry | `test_postgres_live.py` (8-connection race), `test_hybrid_cloud_control_plane.py` | `PASS` |
| Idempotent `/complete` retry & duplicate upload | `test_hybrid_cloud_control_plane.py` (`test_hardening_orphan_cleanup_idempotent_complete_and_rate_limit`) | `PASS` |
| Invalid signature / replay nonce / expired timestamp | `test_hybrid_cloud_control_plane.py` (`401` across all 3 failure classes) | `PASS` |
| Corrupt `.npz` / zip bomb / non-finite / >32 MiB | `test_hybrid_cloud_control_plane.py` (`409` & `422` + orphan deletion) | `PASS` |
| Mid-run cancellation (`queued` & `running`) | `test_postgres_live.py`, `test_hybrid_worker_e2e.py` | `PASS` |
| Cloud API server restart recovery | `test_network_separated_pg_e2e.py` (terminated Uvicorn `cloud_api_1`, started `cloud_api_2` against live PG 18.6) | `PASS` |
| PostgreSQL restart reconnection | `test_postgres_live.py` (`pg_ctl restart` + transparent recovery) | `PASS` |
| Worker graceful shutdown & job cleanup | `test_hybrid_worker_e2e.py` (`stop_event` abort + `worker_lost` recovery) | `PASS` |
