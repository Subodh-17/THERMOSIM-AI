# TASK 018 — Phase 5 Regression & Verification Evidence

**Baseline Commit:** `master @ 753b4b273f6a87893f6e9a40e360317cea4a8747`  
**Verification Scope:** Post-final-edit full local + hybrid regression runs (`0` skipped, `0` failed).

---

## 1. Python Full Suite (`pytest -q`)

- **Command:** `.\.venv\Scripts\python.exe -m pytest -q` (executed after all Round-1 fixes)
- **Result:** **`246 passed in 525.70s (0:08:45)`** (`238` existing local/backend/scientific/E2E/lockfile tests + `8` hybrid tests split cleanly between [test_hybrid_cloud_control_plane.py](file:///F:/wce%202027%20thermosim%20AI/tests/test_hybrid/test_hybrid_cloud_control_plane.py) and [test_hybrid_worker_e2e.py](file:///F:/wce%202027%20thermosim%20AI/tests/test_hybrid/test_hybrid_worker_e2e.py)).
- **Torch-Free Cloud Control-Plane CI Simulation (`$env:PYTHONPATH="src"; sys.modules['torch'] = None`):** **`7 passed in 4.22s`** (`test_hybrid_cloud_control_plane.py`).
- **Targeted Hybrid + Lock + Core Backend Suite:** **`23 passed in 19.84s`** (`tests/test_hybrid/`, `tests/test_dependencies_lock.py`, `tests/test_backend/test_api_routes_and_validation.py`, `tests/test_backend/test_store.py`).

---

## 2. Hybrid Verification Matrix

| Test Function | Suite File | Scenarios Verified | Result |
| :--- | :--- | :--- | :--- |
| `test_torch_free_cloud_api_startup_manifest_only_and_fail_closed_env` | `test_hybrid_cloud_control_plane.py` | Subprocess blocks `import torch` (`sys.modules['torch'] = None`) importing Cloud API control plane without `.pt` checkpoints on disk (manifest-only SHA-256 loading); verifies `BackendSettings.from_env()` fails closed (`ValueError`) on missing `hybrid_api` env vars. | `PASSED` |
| `test_auth_failures_public_catalog_and_owner_isolation` | `test_hybrid_cloud_control_plane.py` | Verifies public `/api/health/live`, `/api/health/ready`, `/api/simulations/cases`, `/api/system/info` (`torch_version: null`); strict CORS; rejects missing/expired/forged `HS256` JWTs (`401`); RBAC (`403`); `270 KB` streaming body cap (`413`); `Idempotency-Key` deduplication; `404` & empty list cross-tenant isolation (`owner_sub`). | `PASSED` |
| `test_worker_auth_replay_plane_isolation_and_revocation` | `test_hybrid_cloud_control_plane.py` | Rejects user JWT on worker routes (`403`), worker headers on user routes (`403`), `> 30s` clock skew (`401`), body tampering (`401`), replayed nonce (`401 worker_replay_detected`), and admin-revoked worker (`403`). | `PASSED` |
| `test_atomic_claim_races_lease_expiry_and_offline_policy` | `test_hybrid_cloud_control_plane.py` | Rejects offline `/run` (`503 worker_unavailable`), runs 8-thread concurrent `/claim` race yielding strictly 1 winner, verifies attempt-1 S3 key isolation, lease reaper requeue after `35s`, `409 lease_lost` for stale worker, and terminal `worker_lost` after `max_attempts`. | `PASSED` |
| `test_artifact_zip_bomb_checksum_nonfinite_and_size_caps` | `test_hybrid_cloud_control_plane.py` | Verifies `ZIP_STORED` `.npz` round-trip, rejects `SHA-256` mismatch (`409`), compressed `ZIP_DEFLATED` zip-bomb `.npz` (`422`), unexpected `.pkl` entry (`422`), `NaN` values (`422`), and `> 32 MiB` uploads (`422`). | `PASSED` |
| `test_torch_free_overridden_case_and_cloud_compare_contract` | `test_hybrid_cloud_control_plane.py` | Preserves original custom `case_id` cleanly in `submit_simulation` & persisted `simulation_id`, exercises `sys.modules['torch'] = None` pure-CPU `/compare` verifying `canonical_metrics`, `reference_config`, and `Case-2B` `nt=201` slicing parity, plus pre-submit worker `/fail` coverage. | `PASSED` |
| `test_r2_sigv4_signing_and_postgres_schema_migration_contract` | `test_hybrid_cloud_control_plane.py` | Verifies AWS SigV4 presigned PUT URL/headers (`Content-Length`, Base64 `x-amz-checksum-sha256`), DDL table/index presence in [001_hybrid_schema_v2.sql](file:///F:/wce%202027%20thermosim%20AI/infra/migrations/001_hybrid_schema_v2.sql), and `PostgresHybridRepository` fail-closed empty DSN guard. | `PASSED` |
| `test_e2e_authenticated_cloud_to_local_worker_vertical_slice_and_cancel` | `test_hybrid_worker_e2e.py` | Verifies `python -m thermosim.worker keygen` hides private PEM; real RSA-2048 OIDC JWT -> Cloud API -> outbound Ed25519 `WorkerRunner` -> real RTX 5070 CUDA `Case-0` execution (`nx=101, nt=201`, `validation_status="pass"`) -> `.npz` presigned upload & verification -> JSON + `TSIM v1` binary decoding -> pure-CPU `/compare` -> byte-for-byte `max_abs_diff == 0.0` local checkpoint parity -> tamper `409` fail-closed -> queued/running cancel + simulated laptop shutdown abort. | `PASSED` |

---

## 3. Scientific Verification Gate (`reverify.py`)

- **Command:** `.\.venv\Scripts\python.exe reports\task011_evidence\scientific_and_performance\reverify.py reports\task018_evidence\reverify.json`
- **Result:** **`5 / 5 ALL PASS`** (unchanged SHA-256 checksums, zero scientific degradation):
  - `Case-0`: `rel_l2_fresh = 0.000468`, `eps_e_gated_fresh = 0.000168`, `pass = true`
  - `Case-1A`: `rel_l2_fresh = 0.001998`, `eps_e_gated_fresh = 0.007192`, `pass = true`
  - `Case-1B`: `rel_l2_fresh = 0.000294`, `eps_e_gated_fresh = 1.75e-05`, `pass = true`
  - `Case-2A`: `rel_l2_fresh = 0.000852`, `eps_e_gated_fresh = 0.000400`, `pass = true`
  - `Case-2B`: `rel_l2_fresh = 0.003052`, `eps_e_gated_fresh = 0.004188`, `pass = true`

---

## 4. Frontend Build & Test Verification (`frontend/`)

- **Vitest (`npm test -- --run`):** **`11 test files passed (64 tests) in 5.38s`**.
- **TypeScript & Production Bundle (`npx tsc --noEmit && npm run build`):** `tsc` `0` errors; Vite bundle built cleanly in **`17.67s`** producing `dist/index.html`, `dist/assets/*`, and preserving [frontend/public/_headers](file:///F:/wce%202027%20thermosim%20AI/frontend/public/_headers).

---

## 5. Architecture Graph & Limitation Disclosure

- **Backend AST DAG:** Checked across all 17 `src/thermosim/backend/*.py` modules -> **`MODULES: 17 CYCLES: []`**.
- **Controlled Environment Limitation:** Because external Supabase PostgreSQL / Cloudflare R2 / Render accounts are not yet provisioned (`git remote -v` empty; Docker Engine daemon inactive locally), `PostgresHybridRepository` SQL was verified via DDL/constructor inspection and `SQLiteHybridRepository` relational mirror execution rather than a live remote Postgres 16 cluster.
