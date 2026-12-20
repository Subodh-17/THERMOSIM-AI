-- THERMOSIM AI — SCHEMA_VERSION = 4: DB-backed storage quota reservations and safe owner deletion.
-- Forward-only, idempotent migration. Apply to Supabase AFTER 001 and 002 (NOT applied during Phase G local testing).
-- Preserves existing RLS lockdown (jobs already has RLS enabled with zero policies and anon/authenticated revoked).

BEGIN;

ALTER TABLE jobs
    ADD COLUMN IF NOT EXISTS reserved_upload_bytes BIGINT NOT NULL DEFAULT 0
        CHECK (reserved_upload_bytes >= 0);

ALTER TABLE jobs
    ADD COLUMN IF NOT EXISTS deletion_requested_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_jobs_storage_committed
    ON jobs (owner_sub, result_bytes)
    WHERE status = 'completed'
      AND results_expired = FALSE
      AND result_object_key IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_jobs_storage_reserved
    ON jobs (owner_sub, reserved_upload_bytes)
    WHERE status IN ('queued', 'claimed', 'running', 'uploading')
      AND reserved_upload_bytes > 0;

INSERT INTO schema_migrations (version, description)
VALUES (4, 'Phase G: add reserved_upload_bytes, deletion_requested_at, and storage accounting indexes on jobs')
ON CONFLICT (version) DO NOTHING;

COMMIT;
