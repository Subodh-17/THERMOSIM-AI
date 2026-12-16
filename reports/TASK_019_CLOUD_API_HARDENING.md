# TASK 019 — Phase 4 Artifact Storage & Cloud API Hardening Report

**Scope Audited & Hardened:** [artifacts.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/artifacts.py), [hybrid_repo.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/hybrid_repo.py), [hybrid_service.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/hybrid_service.py), [app.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/app.py), [worker/client.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/worker/client.py), [.gitignore](file:///F:/wce%202027%20thermosim%20AI/.gitignore)  
**Torch-Free Control-Plane Test Result (`sys.modules['torch'] = None`):** **`8 passed in 11.42s`** (`test_hybrid_cloud_control_plane.py`)

---

## 1. Hardening Upgrades Implemented in TASK 019

| Hardening Control | Implementation Site | Verification Evidence |
| :--- | :--- | :--- |
| **Idempotent `/complete` Replay** | `PostgresHybridRepository.complete_job`, `SQLiteHybridRepository.complete_job`, `HybridSimulationService.worker_complete_job` | Re-submitting identical `(worker_id, attempt, object_key, sha256, bytes)` returns HTTP `200` idempotently while rejecting mismatched attempts/digests (`409`). Verified in `test_hardening_orphan_cleanup_idempotent_complete_and_rate_limit`. |
| **Corrupt / Cancelled Upload Orphan Cleanup** | `HybridSimulationService.worker_complete_job` cleanup block | Calls `artifact_store.delete_object(obj_key)` whenever `.npz` verification fails (`409`/`422`) or a cancellation occurred (`409 simulation_cancelled`), preventing poisoned blobs from accumulating. |
| **Lease-Expiry Orphan Object Cleanup** | `reap_expired()` (`hybrid_repo.py`) + `_reaper_loop` (`app.py`) | Clears stale `result_object_key` on expired non-completed transitions and returns `orphan_object_keys` deleted by the Cloud API reaper. |
| **Bounded Worker Presigned PUT Retries** | `WorkerAPIClient.upload_presigned_npz` (`worker/client.py`) | Performs bounded 3-attempt exponential backoff (`0.25s`, `0.5s`) strictly on transient `httpx.TransportError` or HTTP `5xx` (never retries `4xx`). |
| **Per-User Sliding-Window Rate Limiting** | `HybridSimulationService._check_rate_limit` (`THERMOSIM_RATE_LIMIT_PER_MIN`, default `60/min`) | Bounds compute submission and comparison bursts per `owner_sub`, returning HTTP `429 rate_limit_exceeded` cleanly without Redis. |
| **Git Secret Ignore Guardrails** | `.gitignore` | Explicitly ignores `.env`, `.env.*` (preserving `.env.example` templates), `*.pem`, and `*.key`. |

---

## 2. Preserved Security & Integrity Baselines

- Private bucket policy (SigV4 `R2ArtifactStore`, zero public listing, attempt-scoped `results/<sha256(owner_sub)[:32]>/<sim_id>/attempt_<n>.npz` keys).
- Uncompressed `ZIP_STORED`-only `.npz` archive guard, `MAX_ARTIFACT_BYTES = 33_554_432` (`32 MiB`), `allow_pickle=False`, `np.isfinite`, SHA-256 verification, and exact shape enforcement.
- Streaming HTTP `413 payload_too_large` guard (`262,144` B), exact `THERMOSIM_CORS_ORIGINS` allowlist (`allow_credentials=False`), sanitized error payloads (zero stack traces/secrets), and untouched local filesystem `runs/` / SQLite behavior in `local` mode.
