-- THERMOSIM AI — SCHEMA_VERSION = 5: index the repeat-DELETE idempotency lookup (IR-LOW-03).
-- Forward-only and safe to re-run. Apply AFTER 001-003. Adds one index; changes no data, no RLS and no grants.
--
-- hybrid_repo begin_delete_job / finalize_delete_job run, for a run that is already gone:
--   SELECT 1 FROM audit_log WHERE action = 'simulation_deleted' AND target_id = $1 AND actor_id = $2 LIMIT 1
-- Without an index that is a sequential scan of the whole audit log. The index is partial, so it only holds
-- one row per deleted run and stays small however many other audit events accumulate.
-- Plain CREATE INDEX (not CONCURRENTLY, which cannot run inside a transaction): it locks audit_log against
-- writes only while it builds, which is milliseconds at this table's size.

BEGIN;

CREATE INDEX IF NOT EXISTS idx_audit_log_deleted_target_actor
    ON audit_log (target_id, actor_id)
    WHERE action = 'simulation_deleted';

INSERT INTO schema_migrations (version, description)
VALUES (5, 'IR-LOW-03: partial index for the repeat-DELETE audit_log idempotency lookup')
ON CONFLICT (version) DO NOTHING;

COMMIT;
