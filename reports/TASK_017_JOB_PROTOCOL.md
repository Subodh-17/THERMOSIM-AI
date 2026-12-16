# TASK 017 — Durable Job Coordination & Result Protocol (`PostgreSQL SCHEMA_VERSION = 2`)

**Goal:** Coordinate asynchronous PINN/reference jobs cleanly between Cloud API (Zone 2) and Outbound-Only RTX 5070 Laptop Worker (Zone 3) without Redis/Celery, while preserving existing public API schemas (`schemas.py:319,337`, `frontend/src/types/api.ts:9`).

---

## 1. PostgreSQL Schema (`SCHEMA_VERSION = 2` DDL Summary)

Exactly **4 tables** constitute the authoritative coordination store:

```sql
-- 1. Registered GPU Workers (sole authoritative key, status, & capability store)
CREATE TABLE workers (
    worker_id          TEXT PRIMARY KEY,
    display_name       TEXT NOT NULL,
    public_key_pem     TEXT NOT NULL,
    status             TEXT NOT NULL CHECK (status IN ('pending', 'active', 'revoked')),
    cuda_available     BOOLEAN NOT NULL DEFAULT FALSE,
    gpu_name           TEXT,
    vram_total_mb      INTEGER,
    checkpoint_hashes  JSONB NOT NULL DEFAULT '{}'::jsonb,
    checkpoints_valid  BOOLEAN NOT NULL DEFAULT FALSE,
    last_heartbeat_at  TIMESTAMPTZ,
    active_job_id      TEXT,
    created_at_utc     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Durable Simulation Jobs (extends SQLite SCHEMA_VERSION = 1 cleanly)
CREATE TABLE jobs (
    seq                      BIGSERIAL PRIMARY KEY,
    simulation_id            TEXT NOT NULL UNIQUE,
    owner_sub                TEXT NOT NULL,
    status                   TEXT NOT NULL CHECK (status IN (
                                 'queued', 'claimed', 'running', 'uploading',
                                 'completed', 'failed', 'cancelled'
                             )),
    stage                    TEXT NOT NULL,
    attempt                  INTEGER NOT NULL DEFAULT 0,
    max_attempts             INTEGER NOT NULL DEFAULT 2,
    claimed_by_worker_id     TEXT REFERENCES workers(worker_id),
    lease_expires_at         TIMESTAMPTZ,
    heartbeat_at             TIMESTAMPTZ,
    cancel_requested_at      TIMESTAMPTZ,
    created_at_utc           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    started_at_utc           TIMESTAMPTZ,
    completed_at_utc         TIMESTAMPTZ,
    execution_time_s         DOUBLE PRECISION,
    error_json               JSONB,
    validation_status        TEXT NOT NULL,
    validation_label         TEXT NOT NULL,
    scientifically_validated BOOLEAN NOT NULL DEFAULT FALSE,
    is_canonical             BOOLEAN NOT NULL DEFAULT FALSE,
    request_json             JSONB NOT NULL,
    metadata_json            JSONB,
    snapshot_json            JSONB,
    result_object_key        TEXT,
    result_sha256            TEXT,
    result_bytes             BIGINT,
    results_expired          BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE INDEX idx_jobs_claimable ON jobs (created_at_utc) WHERE status = 'queued';
CREATE INDEX idx_jobs_owner_seq ON jobs (owner_sub, seq DESC);
CREATE INDEX idx_jobs_owner_active ON jobs (owner_sub) WHERE status IN ('queued', 'claimed', 'running', 'uploading');
CREATE INDEX idx_jobs_lease_expiry ON jobs (lease_expires_at) WHERE status IN ('claimed', 'running', 'uploading');

-- 3. Multi-Replica Worker Request Nonce Replay Cache
CREATE TABLE worker_nonces (
    worker_id   TEXT NOT NULL REFERENCES workers(worker_id) ON DELETE CASCADE,
    nonce       TEXT NOT NULL,
    expires_at  TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (worker_id, nonce)
);
CREATE INDEX idx_worker_nonces_expiry ON worker_nonces (expires_at);

-- 4. Security & Lifecycle Audit Log (append-only)
CREATE TABLE audit_log (
    id              BIGSERIAL PRIMARY KEY,
    occurred_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    actor_type      TEXT NOT NULL CHECK (actor_type IN ('user', 'worker', 'system')),
    actor_id        TEXT NOT NULL,
    action          TEXT NOT NULL,
    target_id       TEXT,
    source_ip       TEXT,
    outcome         TEXT NOT NULL,
    details_json    JSONB
);
```

### Public API Status Projection Rule (`schemas.py` & `frontend/` Compatibility)
Internal database states `'claimed'` and `'uploading'` provide lease/reaper precision without breaking [`SimulationStatusResponse`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/schemas.py#L317-L329), [`SimulationHistoryItem`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/schemas.py#L332-L350), `services.py:1118,1231-1232`, or `frontend/src/types/api.ts:9`:
- **Read-Path Projection:** Cloud API maps `DB status IN ('claimed', 'uploading') -> API status = "running"` whenever returning `/status` or `/api/simulations`, while preserving exact granular `stage` (`"claimed"`, `"preparing"`, `"solving"`, `"auditing_energy"`, `"uploading"`).
- **Read-Time Validation Derivation:** Pending check applies across `"queued"`, `"claimed"`, `"running"`, and `"uploading"` identically -> `scientifically_validated = False`, `validation_status = "pending"`.

---

## 2. Job State Machine & Complete Transitions

```mermaid
stateDiagram-v2
    [*] --> queued : POST /api/simulations/run
    queued --> cancelled : POST /cancel (owner)
    queued --> claimed : Worker /claim (FOR UPDATE SKIP LOCKED, lease 30s)

    claimed --> running : Worker immediate /heartbeat (stage=preparing..solving)
    claimed --> uploading : Fast job skips directly via /upload-url
    claimed --> failed : Worker /fail OR lease expired & attempt >= max_attempts
    claimed --> queued : Lease expired & attempt < max_attempts (requeue)
    claimed --> cancelled : Worker honors cancel_requested_at OR reaper if cancelled

    running --> uploading : Worker requests presigned PUT via /upload-url
    running --> failed : Worker /fail OR lease expired & attempt >= max_attempts
    running --> queued : Lease expired & attempt < max_attempts (requeue)
    running --> cancelled : Worker honors cancel_requested_at OR reaper if cancelled

    uploading --> completed : Worker /complete verified by Cloud API (size + ZIP_STORED + SHA-256 + finite)
    uploading --> failed : Worker /fail OR lease expired & attempt >= max_attempts
    uploading --> queued : Lease expired & attempt < max_attempts (requeue)
    uploading --> cancelled : Reaper / complete-guard / /fail when cancel_requested_at IS NOT NULL
```

---

## 3. Atomic Claim, Lease, Heartbeat, Failure & Cancellation Protocol

1. **Worker Registration & Guarded Heartbeat (`POST /api/internal/workers/heartbeat`):**
   - Sent every **`10 s`** when idle or active, **and immediately upon picking up/starting execution** (`stage="preparing"`).
   - Payload: `{ worker_id, cuda_available, gpu_name, vram_total_mb, checkpoint_hashes, active_job_id, active_attempt, stage }`.
   - Cloud API verifies `checkpoint_hashes` against canonical SHA-256 manifest digests (`Case-0`, `Case-1A`, `Case-1B`, `Case-2A`, `Case-2B`), setting `workers.checkpoints_valid = true|false` and updating `last_heartbeat_at`.
   - If `active_job_id` is non-null, Cloud API guards status strictly against regressing `'uploading'`:
     ```sql
     UPDATE jobs
     SET status = CASE WHEN status = 'claimed' THEN 'running' ELSE status END,
         stage = $3,
         lease_expires_at = NOW() + INTERVAL '30 seconds',
         heartbeat_at = NOW()
     WHERE simulation_id = $1
       AND claimed_by_worker_id = $2
       AND attempt = $4
       AND status IN ('claimed', 'running', 'uploading')
     RETURNING cancel_requested_at IS NOT NULL AS cancel_requested;
     ```
   - Returns `{ cancel_requested: bool, checkpoints_valid: bool }`.

2. **Atomic Capability-Filtered Job Claim (`POST /api/internal/workers/jobs/claim`):**
   - Worker polls with outbound HTTPS long-poll (up to `20 s` server wait or `2 s` polling interval).
   - Rejects claim cleanly if `workers.status <> 'active'`.
   - Single PostgreSQL transaction enforces `checkpoints_valid` for `pinn_pretrained`:
     ```sql
     WITH next_job AS (
         SELECT j.simulation_id
         FROM jobs j
         JOIN workers w ON w.worker_id = $1 AND w.status = 'active'
         WHERE j.status = 'queued'
           AND j.cancel_requested_at IS NULL
           AND j.attempt < j.max_attempts
           AND (
               (j.request_json->>'execution_mode') <> 'pinn_pretrained'
               OR w.checkpoints_valid = TRUE
           )
         ORDER BY j.seq ASC
         FOR UPDATE OF j SKIP LOCKED
         LIMIT 1
     )
     UPDATE jobs j
     SET status = 'claimed',
         stage = 'claimed',
         claimed_by_worker_id = $1,
         attempt = j.attempt + 1,
         lease_expires_at = NOW() + INTERVAL '30 seconds',
         heartbeat_at = NOW(),
         started_at_utc = COALESCE(j.started_at_utc, NOW())
     FROM next_job
     WHERE j.simulation_id = next_job.simulation_id
     RETURNING j.simulation_id, j.request_json, j.attempt;
     ```

3. **Worker Failure / Abort Reporting (`POST /api/internal/workers/jobs/{id}/fail`):**
   - **Request Schema:** `{ attempt: int, error_code: str, error_message: str, execution_time_s: float | None, cancelled: bool = false }`.
   - **Server Enforcement:** Verifies `claimed_by_worker_id == worker_id`, `attempt == jobs.attempt`, and `status IN ('claimed', 'running', 'uploading')` (rejects superseded leases with `409 lease_lost`).
   - **Terminal State Transition:**
     - If `cancel_requested_at IS NOT NULL` or `cancelled == true`: transitions to `status = 'cancelled'`, `stage = 'cancelled'`, `scientifically_validated = FALSE`, `validation_status = 'fail'`, `validation_label = 'Not Validated (Execution Cancelled)'`, `error_json = {"code": "simulation_cancelled", ...}`.
     - Else: transitions to `status = 'failed'`, `stage = 'failed'`, `scientifically_validated = FALSE`, `validation_status = 'fail'`, `validation_label = 'Not Validated (Execution Failed)'`, sanitized `error_json` (no raw host paths or stack traces). Clears `claimed_by_worker_id` lock / `workers.active_job_id` and records `audit_log`.

4. **Cooperative Cancellation (`POST /api/simulations/{id}/cancel`):**
   - Cloud API authorizes `owner_sub`.
   - If `status == 'queued'`: transitions immediately in Postgres `queued -> cancelled` with `cancel_requested_at = NOW()`, `validation_status = 'fail'`, `validation_label = 'Not Validated (Execution Cancelled)'`.
   - If `status IN ('claimed', 'running', 'uploading')`: sets `cancel_requested_at = NOW()`. Next worker heartbeat returns `cancel_requested = true`; worker trips `cancel_event`, aborts CUDA/training loop cleanly, and calls `/fail` (`cancelled=true`). Any `/complete` arriving while `cancel_requested_at IS NOT NULL` is rejected (`409 simulation_cancelled`) and transitions the row to `status = 'cancelled'`.

---

## 4. Attempt-Scoped Bounded Artifact Upload, Verification & Retrieval

1. **Upload URL Request (`POST /api/internal/workers/jobs/{id}/upload-url`):**
   - Worker serializes **uncompressed `.npz` (`np.savez` / `ZIP_STORED`)** (`x`, `y` optional, `t`, `T_field` with `allow_pickle=False`), matching `store.py:307`, and computes exact `result_bytes` and lowercase hex `result_sha256`.
   - Request payload: `{ attempt: int, result_bytes: int, result_sha256: str }`.
   - Cloud API allows **both normal and fast sub-10s jobs**: checks `status IN ('claimed', 'running', 'uploading')`, `claimed_by_worker_id == worker_id`, `attempt == jobs.attempt`, `cancel_requested_at IS NULL`, `1 <= result_bytes <= 33_554_432` (`32 MB`), and atomically sets `status = 'uploading'`, `stage = 'uploading'`, `lease_expires_at = NOW() + INTERVAL '30 seconds'`.
   - Issues single-use presigned PUT URL (`TTL = 120s`) to attempt-scoped owner-safe key:
     `results/<sha256(owner_sub)[:32]>/<simulation_id>/attempt_<attempt>.npz`
     with signed `ContentLength = result_bytes` (and Base64-encoded `ChecksumSHA256` where supported).
2. **Completion & Cloud Verification (`POST /api/internal/workers/jobs/{id}/complete`):**
   - Worker submits `{ attempt, result_sha256, result_bytes, execution_time_s, validation_status, validation_label, scientifically_validated, metadata_json, snapshot_json }` *(Cloud API treats stored `jobs.is_canonical` from `/run` as immutable authority)*.
   - **Cancellation Gate:** If `cancel_requested_at IS NOT NULL` on matching lease, Cloud API marks `status = 'cancelled'` cleanly and returns `409 simulation_cancelled`.
   - **Mandatory Integrity & Anti-OOM Gate before commit:**
     1. `head_object` checks `ContentLength == result_bytes <= 33_554_432`.
     2. Streams bytes capped at `33_554_432` while hashing SHA-256 (`== result_sha256`).
     3. Inspects `zipfile.ZipFile` `infolist()` before decompression: rejects unexpected archive entries (`not <= {"x.npy", "y.npy", "t.npy", "T_field.npy"}`), rejects compressed entries (`compress_type != ZIP_STORED`), and rejects `sum(file_size) > 33_554_432`.
     4. Opens `np.load(io.BytesIO(raw), allow_pickle=False)` verifying `(nt, nx[, ny])` shapes against stored `request_json`/`metadata_json` and `np.all(np.isfinite(...))`.
   - Atomically commits `status = 'completed'`, `result_object_key = results/.../attempt_<attempt>.npz` WHERE `simulation_id = $1 AND claimed_by_worker_id = $2 AND attempt = $3 AND status = 'uploading' AND cancel_requested_at IS NULL`.
3. **Browser Retrieval (`GET /results`, `POST /compare`):**
   - Cloud API authorizes `owner_sub`, loads `jobs.result_object_key` from Object Storage (caching hot arrays in Cloud API's `BoundedFieldCache`), verifies `sha256(raw) == jobs.result_sha256` (`409` fail-closed on mismatch; `410` if `results_expired=true`), slices/strides `T_field` cleanly, and emits JSON or `TSIM v1` (`float32`/`float64`) identically to local mode.

---

## 5. Worker Offline, Laptop Sleep & Lease Reaper Handling

- **Background Reaper Loop (Cloud API every `10 s`):**
  1. Purges expired replay nonces: `DELETE FROM worker_nonces WHERE expires_at < NOW()`.
  2. Finds expired active jobs: `WHERE status IN ('claimed', 'running', 'uploading') AND lease_expires_at < NOW()`.
     - If `cancel_requested_at IS NOT NULL`: marks `status = 'cancelled'`, `validation_status = 'fail'`, `validation_label = 'Not Validated (Execution Cancelled)'`.
     - Else if `attempt < max_attempts` (`max_attempts = 2`): requeues cleanly (`status = 'queued'`, `stage = 'queued'`, clears `claimed_by_worker_id` and `lease_expires_at`, appends `audit_log`). Because S3 keys are `attempt_<attempt>.npz`, any late presigned PUT from the superseded attempt can **never** overwrite Attempt 2's artifact, and its `/complete` / `/fail` returns `409 lease_lost`.
     - Else (`attempt >= max_attempts`): transitions terminally to `status = 'failed'`, `validation_status = 'fail'`, `validation_label = 'Not Validated (Execution Failed)'`, `error_json = {"code": "worker_lost", "message": "GPU worker lease expired (workstation offline or slept)."}`.
- **Worker Health Gate on Submission:** `/api/health` exposes `worker_status`: `"online"` (`heartbeat <= 20s`), `"stale"` (`20s < age <= 60s`), `"offline"` (`age > 60s` or none). New GPU/PINN submissions return `503 worker_unavailable` when `"offline"` (`pinn_pretrained` also checks `checkpoints_valid = true`).
