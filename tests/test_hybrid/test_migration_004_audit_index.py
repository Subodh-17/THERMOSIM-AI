"""IR-LOW-03: migration 004 on a disposable PostgreSQL — idempotent, RLS and grants unchanged, index used."""

from __future__ import annotations

import json
from pathlib import Path

import psycopg
import pytest

from tests.test_hybrid.hybrid_helpers import LocalPostgresCluster, apply_all_migrations, find_pg_bin


def test_migration_004_is_idempotent_keeps_lockdown_and_serves_the_lookup(tmp_path: Path) -> None:
    pg_bin = find_pg_bin()
    if pg_bin is None:
        pytest.skip("PostgreSQL binaries unavailable in this environment.")
    cluster = LocalPostgresCluster(pg_bin, tmp_path / "pg_mig004")
    dsn = cluster.init_and_start()
    try:
        with psycopg.connect(dsn, autocommit=True) as conn:
            for role in ("anon", "authenticated"):  # stand-ins for Supabase's Data API roles
                conn.execute(f"CREATE ROLE {role} NOLOGIN")
            apply_all_migrations(conn)
            apply_all_migrations(conn)  # re-running every migration must be harmless

            versions = [r[0] for r in conn.execute("SELECT version FROM schema_migrations ORDER BY version")]
            assert versions == [2, 3, 4, 5]
            idx = conn.execute(
                "SELECT indexdef FROM pg_indexes WHERE tablename = 'audit_log' AND indexname = 'idx_audit_log_deleted_target_actor'"
            ).fetchone()
            assert idx is not None and "WHERE (action = 'simulation_deleted'::text)" in idx[0]

            rls = dict(conn.execute("SELECT relname, relrowsecurity FROM pg_class WHERE relname = 'audit_log'").fetchall())
            assert rls == {"audit_log": True}
            assert conn.execute("SELECT count(*) FROM pg_policies WHERE tablename = 'audit_log'").fetchone()[0] == 0
            for role in ("anon", "authenticated"):
                assert conn.execute(
                    "SELECT has_table_privilege(%s, 'audit_log', 'SELECT')", (role,)
                ).fetchone()[0] is False

            # Many unrelated audit rows plus a few deletions: the idempotency lookup must use the partial index.
            conn.execute(
                """
                INSERT INTO audit_log (actor_type, actor_id, action, target_id, outcome)
                SELECT 'user', 'user-' || (g % 50), CASE WHEN g % 1000 = 0 THEN 'simulation_deleted' ELSE 'simulation_submitted' END,
                       'sim-' || g, 'ok'
                FROM generate_series(1, 50000) AS g
                """
            )
            conn.execute("ANALYZE audit_log")
            plan = conn.execute(
                """
                EXPLAIN (FORMAT JSON)
                SELECT 1 FROM audit_log
                WHERE action = 'simulation_deleted' AND target_id = %s AND actor_id = %s
                LIMIT 1
                """,
                ("sim-1000", "user-0"),
            ).fetchone()[0]
            assert "idx_audit_log_deleted_target_actor" in json.dumps(plan)
            assert conn.execute(
                "SELECT 1 FROM audit_log WHERE action = 'simulation_deleted' AND target_id = 'sim-1000' AND actor_id = 'user-0'"
            ).fetchone() == (1,)
    finally:
        cluster.stop()
