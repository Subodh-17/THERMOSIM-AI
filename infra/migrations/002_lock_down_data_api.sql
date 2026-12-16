-- THERMOSIM AI — SCHEMA_VERSION = 3: close the Supabase Data API (PostgREST) path to every table.
-- Supabase serves the `public` schema to the `anon` and `authenticated` roles, and the anon key ships
-- in the browser bundle. Only the Cloud API, connected as the role that owns these tables (the role
-- that ran the migrations), may read or write them. A table owner bypasses RLS, so the API is unaffected.
-- Safe to re-run; safe on plain PostgreSQL where the Supabase roles do not exist.

BEGIN;

ALTER TABLE schema_migrations ENABLE ROW LEVEL SECURITY;
ALTER TABLE workers           ENABLE ROW LEVEL SECURITY;
ALTER TABLE jobs              ENABLE ROW LEVEL SECURITY;
ALTER TABLE worker_nonces     ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_log         ENABLE ROW LEVEL SECURITY;
-- No policies are created on purpose: with RLS on and no policy, non-owner roles see and change nothing.

DO $$
DECLARE
    r TEXT;
BEGIN
    FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
            EXECUTE format('REVOKE ALL ON TABLE schema_migrations, workers, jobs, worker_nonces, audit_log FROM %I', r);
            EXECUTE format('REVOKE ALL ON SEQUENCE jobs_seq_seq, audit_log_id_seq FROM %I', r);
        END IF;
    END LOOP;
END
$$;

INSERT INTO schema_migrations (version, description)
VALUES (3, 'TASK 020 R1-SEC-1: enable RLS on all tables and revoke Supabase anon/authenticated access')
ON CONFLICT (version) DO NOTHING;

COMMIT;
