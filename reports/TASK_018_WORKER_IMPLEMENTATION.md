# TASK 018 — Phase 4 Local GPU Worker Implementation Report

**Package:** `src/thermosim/worker/` (`python -m thermosim.worker` / `thermosim-worker` console script in [pyproject.toml](file:///F:/wce%202027%20thermosim%20AI/pyproject.toml))  
**Target Workstation:** Windows 11 + NVIDIA GeForce RTX 5070 Laptop GPU (`7.96 GB` VRAM, `torch 2.14.0+cu130`)

---

## 1. Worker Package Architecture

| Module | Responsibilities |
| :--- | :--- |
| [crypto.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/worker/crypto.py) | `generate_ed25519_keypair()`, `save_private_key_secure()` (`0o600`), `load_private_key_pem()`, `sign_worker_request()` constructing canonical `X-Worker-Id`, `X-Worker-Timestamp`, fresh `X-Worker-Nonce`, and Ed25519 signature over `METHOD\nPATH\nTS\nNONCE\nSHA256(BODY)`. `WorkerKeyPair.__repr__` redacts private material. |
| [client.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/worker/client.py) | `WorkerAPIClient`: strictly **outbound-only** `httpx.Client` (zero listening sockets; rejects non-HTTPS non-loopback Cloud URLs). Implements `heartbeat`, `claim_job`, `request_upload_url`, `upload_presigned_npz`, `complete_job`, and `fail_job`. |
| [runner.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/worker/runner.py) | `WorkerConfig` (`max_concurrent_jobs = 1` strictly enforced), `compute_canonical_checkpoint_hashes()`, `probe_local_cuda()`, and `WorkerRunner` orchestrating claim -> immediate `preparing` heartbeat -> periodic background heartbeats -> local scientific execution -> uncompressed `ZIP_STORED` `.npz` upload -> Cloud API `/complete` commit (with full exception/cleanup wrapper reporting `/fail` even on pre-submit validation failure). |
| [__main__.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/worker/__main__.py) | CLI subcommands `keygen` (prints JSON with `public_key_pem` only; never prints private key PEM) and `run` (handles `SIGINT`/`SIGTERM` cleanly). |

---

## 2. Safeguards Implemented

1. **Reuse of Verified Scientific Engine:** `WorkerRunner` runs claimed `request_json` payloads through an internal single-worker ephemeral `SimulationManager` (`max_workers=1`, `runs_dir=None`), preserving `enforce_tf32_off()`, `CheckpointCache`, `train_pinn`, `predict_cuda_gpu`, `solve_reference`, Simpson energy auditing, and `validation_assessment` byte-for-byte.
2. **Pre-Execution Failure & Clean Abort Coverage:** `_run_claimed_job` wraps schema validation, local submission, heartbeat startup, compute, upload, and commit inside one `try/except/finally` boundary so malformed or failing jobs immediately invoke `/api/internal/workers/jobs/{id}/fail` and release `_active_*` state cleanly.
3. **Server-Authoritative `simulation_id` & Post-Commit Clear:** Normalizes `metadata_json["simulation_id"]` to the Cloud job's `simulation_id` (enforced server-side too in [hybrid_service.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/hybrid_service.py)) and logs job completion **only** after `POST /api/internal/workers/jobs/{id}/complete` returns `200`.
4. **Cooperative Cancellation & Shutdown:** Heartbeat inspects `cancel_requested` (and `403`/`409` lease-loss) -> calls `local_manager.cancel_simulation(...)`. On `stop_event` (`SIGINT`/`SIGTERM`), active GPU work cancels cleanly, reports `/fail` with `cancelled=True`, clears `field_cache`, and invokes `torch.cuda.empty_cache()` when `torch` is loaded.
5. **Zero Inbound Exposure / Zero Credential Logging:** Opens zero TCP listen ports; `WorkerRunner` and `WorkerAPIClient` never log private key material or presigned URL query signatures.

**Operator Configuration Template:** [infra/.env.worker.example](file:///F:/wce%202027%20thermosim%20AI/infra/.env.worker.example).
