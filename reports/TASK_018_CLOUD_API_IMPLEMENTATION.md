# TASK 018 — Phase 2 & 3 Cloud API & Durable Repository Implementation Report

**Baseline Commit:** `master @ 753b4b273f6a87893f6e9a40e360317cea4a8747`  
**Deployment Scope:** Implemented & tested locally; **not deployed publicly** (provider prerequisites documented in [TASK_018_ARCHITECTURE_DECISIONS.md](./TASK_018_ARCHITECTURE_DECISIONS.md)).

---

## 1. Torch-Free Cloud API Boundary (`ADR-029`)

To run `THERMOSIM_DEPLOYMENT_MODE=hybrid_api` inside CPU-only containers (`infra/Dockerfile.api`, `infra/requirements-cloud.txt`) without CUDA or PyTorch installed while preserving local execution (`ADR-026`):

1. **Pure-NumPy Spec Decoupling ([step_specs.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/physics/step_specs.py)):**
   - Moved pure-NumPy `StepLiftParams`, `resolve_step_lift_params`, `energy_window_start`, and `validation_axes` into `thermosim.physics.step_specs`, exported from [physics/__init__.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/physics/__init__.py), and preserved re-exports inside [pinn/model.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/model.py) and [pinn/evaluate.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/pinn/evaluate.py).
2. **Deferred `torch` / `pinn` / `parallel` Loading:**
   - Removed module-level `torch` and `thermosim.pinn` imports from [core.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/core.py), [problem_resolver.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/problem_resolver.py), [services.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py), and [app.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/app.py). Local mode pre-warms `torch` + `enforce_tf32_off()` inside `app.py` `lifespan()`, while `hybrid_api` stays 100% `torch`-free (`tests/test_hybrid/test_hybrid_cloud_control_plane.py` enforces `sys.modules['torch'] = None`).
   - Added `CapabilityProvider` ([core.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/core.py)): `LocalCapabilityProvider` wraps local CUDA + `CheckpointCache` for `local` mode, whereas `WorkerCapabilityProvider` reads registered worker fleet telemetry in `hybrid_api` mode without importing `torch`.
3. **Fail-Closed Hybrid Configuration & Bind Guard:**
   - `BackendSettings.from_env()` supports `THERMOSIM_DEPLOYMENT_MODE` (`local | hybrid_api | worker`), allows `0.0.0.0` bind host cleanly in `hybrid_api` behind TLS reverse proxies, skips local `.pt` checkpoint presence requirements on Cloud API pods (reading JSON manifests only), and **raises `ValueError` failing closed** if required `THERMOSIM_DATABASE_URL`, `THERMOSIM_OIDC_*`, or `THERMOSIM_R2_*` variables are absent.
4. **Edge Guardrails (`app.py`):**
   - Tightened CORS `allow_headers` from `["*"]` to explicit `["Authorization", "Content-Type", "Idempotency-Key"]` with `allow_credentials=False`.
   - Added streaming chunked HTTP middleware enforcing `max_request_body_bytes` (`262,144` B / `256 KB` default -> HTTP `413 payload_too_large` even on chunked transfer without pre-buffering unbounded payloads).

---

## 2. Durable Job Contract & API Planes

| Module | Responsibilities Implemented |
| :--- | :--- |
| [hybrid_repo.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/hybrid_repo.py) | `HybridJobRepository` protocol + `PostgresHybridRepository` (`psycopg3` with `prepare_threshold=None` for Supavisor/PgBouncer safety, `@contextmanager def _tx()` explicit commit/rollback safety, `FOR UPDATE OF j SKIP LOCKED`, `pg_advisory_xact_lock`, `worker_nonces`, `audit_log`) + `SQLiteHybridRepository` relational test harness implementing identical `SCHEMA_VERSION = 2` semantics (`infra/migrations/001_hybrid_schema_v2.sql`). |
| [artifacts.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/artifacts.py) | `ArtifactStore` protocol, zero-`boto3` AWS SigV4 `R2ArtifactStore`, `LocalDirectoryArtifactStore`, attempt-scoped owner-hashed keys (`results/<sha256(owner_sub)[:32]>/<sim_id>/attempt_<n>.npz`), `MAX_ARTIFACT_BYTES = 33_554_432`, uncompressed `ZIP_STORED` `.npz` serializer & anti-zip-bomb/NaN/pickle verifier (`validate_and_load_npz_bytes`). |
| [hybrid_service.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/hybrid_service.py) | Stateless Cloud control & read plane: public read-only `/cases`, `/health`, `/health/live`, `/health/ready`, `/system/info` (`torch_version: null`); owner-scoped `/simulations/*` (preserving client `case_id`, JSON & `TSIM v1` `/results`, pure-CPU `/compare` returning full `canonical_metrics` + `reference_config` + `Case-2B` `nt=201` slicing, idempotency keys, per-user/global queue caps, `503 worker_unavailable`, explicit `422` on `wait_for_completion=true`); signed `/api/internal/workers/*`. |
| [hybrid_api.py](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/hybrid_api.py) | Dedicated FastAPI `hybrid_router` mounted cleanly in `hybrid_api` mode, isolating user routes (`require_user`), admin worker status routes (`admin` role), and worker endpoints (`require_worker`), alongside a `10s` async reaper task (`reap_expired`). |

---

## 3. Packaging & Deployment Prep Files

- [infra/Dockerfile.api](file:///F:/wce%202027%20thermosim%20AI/infra/Dockerfile.api), [.dockerignore](file:///F:/wce%202027%20thermosim%20AI/.dockerignore) + [infra/requirements-cloud.txt](file:///F:/wce%202027%20thermosim%20AI/infra/requirements-cloud.txt) (unprivileged non-root CPU container copying JSON manifests only, excluding heavy `.pt`/`.npz` binaries and PyTorch/CUDA).
- [infra/migrations/001_hybrid_schema_v2.sql](file:///F:/wce%202027%20thermosim%20AI/infra/migrations/001_hybrid_schema_v2.sql) (Postgres 16 4-table DDL + `idx_jobs_claimable (seq ASC)` claim index + `schema_migrations`).
- [infra/render.yaml](file:///F:/wce%202027%20thermosim%20AI/infra/render.yaml), [infra/.env.cloud.example](file:///F:/wce%202027%20thermosim%20AI/infra/.env.cloud.example), [frontend/.env.example](file:///F:/wce%202027%20thermosim%20AI/frontend/.env.example), [frontend/public/_headers](file:///F:/wce%202027%20thermosim%20AI/frontend/public/_headers), [.github/workflows/ci.yml](file:///F:/wce%202027%20thermosim%20AI/.github/workflows/ci.yml).
- [frontend/src/api/client.ts](file:///F:/wce%202027%20thermosim%20AI/frontend/src/api/client.ts) & [frontend/src/types/api.ts](file:///F:/wce%202027%20thermosim%20AI/frontend/src/types/api.ts): optional `setAuthTokenProvider` Bearer injection and nullable `torch_version: string | null` (frontend Supabase OAuth login UI explicitly documented as future UI step in [DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md](../infra/DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md)).

**Architecture AST Invariant Check:** All 17 backend modules form a strict DAG (`MODULES: 17 CYCLES: []`).
