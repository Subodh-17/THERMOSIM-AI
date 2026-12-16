-- THERMOSIM AI Hybrid Cloud + Local GPU Coordination Schema (PostgreSQL 16+, SCHEMA_VERSION = 2)
-- Safe for Supabase PostgreSQL (apply via Supabase SQL Editor / psql / migration runner before Cloud API rollout).

BEGIN;

CREATE TABLE IF NOT EXISTS schema_migrations (
    version      INTEGER PRIMARY KEY,
    applied_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    description  TEXT NOT NULL
);

-- 1. Registered GPU Workers (sole authoritative key, status, and capability store)
CREATE TABLE IF NOT EXISTS workers (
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

-- 2. Durable Simulation Jobs (extends local SQLite SCHEMA_VERSION = 1 cleanly)
CREATE TABLE IF NOT EXISTS jobs (
    seq                      BIGSERIAL PRIMARY KEY,
    simulation_id            TEXT NOT NULL UNIQUE,
    owner_sub                TEXT NOT NULL,
    idempotency_key          TEXT,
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

CREATE INDEX IF NOT EXISTS idx_jobs_claimable
    ON jobs (seq ASC)
    WHERE status = 'queued';

CREATE INDEX IF NOT EXISTS idx_jobs_owner_seq
    ON jobs (owner_sub, seq DESC);

CREATE INDEX IF NOT EXISTS idx_jobs_owner_active
    ON jobs (owner_sub)
    WHERE status IN ('queued', 'claimed', 'running', 'uploading');

CREATE INDEX IF NOT EXISTS idx_jobs_lease_expiry
    ON jobs (lease_expires_at)
    WHERE status IN ('claimed', 'running', 'uploading');

CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_owner_idempotency
    ON jobs (owner_sub, idempotency_key)
    WHERE idempotency_key IS NOT NULL;

-- 3. Multi-Replica Worker Request Nonce Replay Cache
CREATE TABLE IF NOT EXISTS worker_nonces (
    worker_id   TEXT NOT NULL REFERENCES workers(worker_id) ON DELETE CASCADE,
    nonce       TEXT NOT NULL,
    expires_at  TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (worker_id, nonce)
);

CREATE INDEX IF NOT EXISTS idx_worker_nonces_expiry
    ON worker_nonces (expires_at);

-- 4. Security & Lifecycle Audit Log (append-only)
CREATE TABLE IF NOT EXISTS audit_log (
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

INSERT INTO schema_migrations (version, description)
VALUES (2, 'TASK 018 hybrid workers, jobs with idempotency, worker_nonces, and audit_log')
ON CONFLICT (version) DO NOTHING;

COMMIT;
