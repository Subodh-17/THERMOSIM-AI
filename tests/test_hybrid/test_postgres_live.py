"""Live PostgreSQL integration suite validating 001_hybrid_schema_v2.sql and PostgresHybridRepository."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
from typing import Iterator

import psycopg
import pytest

from thermosim.backend.core import BackendError
from thermosim.backend.hybrid_repo import PostgresHybridRepository
from .hybrid_helpers import (
    apply_all_migrations,
    LocalPostgresCluster,
    MutableClock,
    find_pg_bin,
    generate_ed25519_test_keys,
)


@pytest.fixture(scope="module")
def pg_cluster(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[str, LocalPostgresCluster | None]]:
    external_dsn = os.environ.get("THERMOSIM_TEST_POSTGRES_DSN", "").strip()
    if external_dsn:
        yield external_dsn, None
        return

    pg_bin = find_pg_bin()
    if pg_bin is None:
        pytest.skip("PostgreSQL server binaries and THERMOSIM_TEST_POSTGRES_DSN unavailable in this environment.")

    root = tmp_path_factory.mktemp("thermosim_pg18_live")
    cluster = LocalPostgresCluster(pg_bin, root)
    dsn = cluster.init_and_start()
    try:
        with psycopg.connect(dsn, autocommit=True) as conn:
            apply_all_migrations(conn)
        yield dsn, cluster
    finally:
        cluster.stop()


def _reset_pg_tables(dsn: str) -> None:
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute("TRUNCATE TABLE worker_nonces, jobs, workers, audit_log RESTART IDENTITY CASCADE")


def test_live_postgres_supabase_anon_and_authenticated_roles_are_locked_out(
    pg_cluster: tuple[str, LocalPostgresCluster | None],
) -> None:
    """R1-SEC-1: with Supabase-style default grants, the Data API roles can neither read nor write any table."""
    dsn, _cluster = pg_cluster
    with psycopg.connect(dsn, autocommit=True) as admin:
        admin.execute("DROP DATABASE IF EXISTS rls_check")
        admin.execute("CREATE DATABASE rls_check")
        for role in ("anon", "authenticated"):
            if admin.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone() is None:
                admin.execute(f"CREATE ROLE {role} NOLOGIN")
    db_dsn = psycopg.conninfo.make_conninfo(dsn, dbname="rls_check")
    with psycopg.connect(db_dsn, autocommit=True) as conn:
        # What Supabase does for the public schema before any project table exists.
        conn.execute("GRANT USAGE ON SCHEMA public TO anon, authenticated")
        conn.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO anon, authenticated")
        conn.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO anon, authenticated")
        apply_all_migrations(conn)

        tables = ("schema_migrations", "workers", "jobs", "worker_nonces", "audit_log")
        rls = dict(conn.execute(
            "SELECT relname, relrowsecurity FROM pg_class WHERE relname = ANY(%s) AND relkind = 'r'", (list(tables),)
        ).fetchall())
        assert rls == {t: True for t in tables}

        for role in ("anon", "authenticated"):
            for table in tables:
                conn.execute(f"SET ROLE {role}")
                try:
                    with pytest.raises(psycopg.errors.InsufficientPrivilege):
                        conn.execute(f"SELECT * FROM {table}")
                finally:
                    conn.execute("RESET ROLE")
            conn.execute(f"SET ROLE {role}")
            try:
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    conn.execute(
                        "INSERT INTO workers (worker_id, display_name, public_key_pem, status) VALUES ('rogue', 'rogue', 'x', 'active')"
                    )
            finally:
                conn.execute("RESET ROLE")

        # The owner (the Cloud API's role) is unaffected by RLS.
        assert conn.execute("SELECT count(*) FROM jobs").fetchone()[0] == 0
    with psycopg.connect(dsn, autocommit=True) as admin:
        admin.execute("DROP DATABASE rls_check")


def test_live_postgres_migration_repeatability_indexes_constraints_and_fks(
    pg_cluster: tuple[str, LocalPostgresCluster | None],
) -> None:
    dsn, _cluster = pg_cluster
    # Apply every migration a second time to verify idempotency & schema_migrations uniqueness
    with psycopg.connect(dsn, autocommit=True) as conn:
        apply_all_migrations(conn)
        rows = conn.execute("SELECT version, description FROM schema_migrations ORDER BY version").fetchall()
        assert [int(r[0]) for r in rows] == [2, 3, 4, 5]

        tables = {
            r[0]
            for r in conn.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
            ).fetchall()
        }
        assert {"schema_migrations", "workers", "jobs", "worker_nonces", "audit_log"} <= tables

        indexes = {
            r[0]: r[1]
            for r in conn.execute(
                "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'public'"
            ).fetchall()
        }
        for idx_name in (
            "idx_jobs_claimable",
            "idx_jobs_owner_seq",
            "idx_jobs_owner_active",
            "idx_jobs_lease_expiry",
            "idx_jobs_owner_idempotency",
            "idx_jobs_storage_committed",
            "idx_jobs_storage_reserved",
            "idx_worker_nonces_expiry",
        ):
            assert idx_name in indexes
        assert "(seq)" in indexes["idx_jobs_claimable"] or "(seq ASC)" in indexes["idx_jobs_claimable"]
        cols = {r[0] for r in conn.execute("SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = 'jobs'").fetchall()}
        assert {"reserved_upload_bytes", "deletion_requested_at"} <= cols

        constraints = conn.execute(
            """
            SELECT constraint_type, constraint_name
            FROM information_schema.table_constraints
            WHERE table_schema = 'public' AND table_name IN ('workers', 'jobs', 'worker_nonces', 'audit_log')
            """
        ).fetchall()
        types = {r[0] for r in constraints}
        assert {"PRIMARY KEY", "FOREIGN KEY", "CHECK", "UNIQUE"} <= types

        # Foreign key enforcement: cannot insert job referencing unknown worker_id
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            conn.execute(
                """
                INSERT INTO jobs (
                    simulation_id, owner_sub, status, stage, claimed_by_worker_id,
                    validation_status, validation_label, request_json
                ) VALUES ('fk_test', 'u1', 'queued', 'queued', 'missing_worker', 'pending', 'Pending', '{}'::jsonb)
                """
            )


def test_live_postgres_repo_lifecycle_transactions_idempotency_and_isolation(
    pg_cluster: tuple[str, LocalPostgresCluster | None],
) -> None:
    dsn, _cluster = pg_cluster
    _reset_pg_tables(dsn)
    clock = MutableClock()
    repo = PostgresHybridRepository(dsn, now_fn=clock.now_dt_fn)
    try:
        assert repo.ping() is True
        _priv_a, pub_a = generate_ed25519_test_keys()
        _priv_b, pub_b = generate_ed25519_test_keys()

        # Worker registration + activation + invalid status error triggers rollback cleanly
        w_pending = repo.register_worker(worker_id="w_live_1", display_name="RTX 5070", public_key_pem=pub_a, initial_status="pending")
        assert w_pending["status"] == "pending"
        with pytest.raises(BackendError) as exc_unknown:
            repo.set_worker_status("no_such_worker", "active")
        assert exc_unknown.value.status_code == 404
        assert repo.ping() is True  # session remains clean after exception rollback

        # Mid-transaction DB error (unique simulation_id collision) rolls back cleanly
        repo.set_worker_status("w_live_1", "active")
        hb = repo.record_heartbeat(
            worker_id="w_live_1",
            cuda_available=True,
            gpu_name="NVIDIA GeForce RTX 5070 Laptop GPU",
            vram_total_mb=8151,
            checkpoint_hashes={"Case-0": "sha_case0"},
            checkpoints_valid=True,
            active_job_id=None,
            active_attempt=None,
            stage="idle",
        )
        assert hb["checkpoints_valid"] is True

        req = {"case_id": "Case-0", "execution_mode": "pinn_pretrained", "nx": 101, "nt": 201}
        j1, created1 = repo.enqueue_job(
            simulation_id="pg_sim_01",
            owner_sub="owner_alpha",
            idempotency_key="idem-1",
            is_canonical=True,
            request_json=req,
        )
        assert created1 is True
        # Duplicate idempotency_key for same owner returns existing job cleanly
        j1_dup, created1_dup = repo.enqueue_job(
            simulation_id="pg_sim_01_dup",
            owner_sub="owner_alpha",
            idempotency_key="idem-1",
            is_canonical=True,
            request_json=req,
        )
        assert created1_dup is False
        assert j1_dup["simulation_id"] == "pg_sim_01"

        # Same idempotency key for DIFFERENT owner creates a separate isolated job
        j2, created2 = repo.enqueue_job(
            simulation_id="pg_sim_02",
            owner_sub="owner_beta",
            idempotency_key="idem-1",
            is_canonical=True,
            request_json=req,
        )
        assert created2 is True
        assert j2["owner_sub"] == "owner_beta"

        # Duplicate simulation_id triggers UniqueViolation + _tx rollback cleanly without breaking repo
        with pytest.raises(psycopg.errors.UniqueViolation):
            repo.enqueue_job(
                simulation_id="pg_sim_01",
                owner_sub="owner_beta",
                idempotency_key=None,
                is_canonical=True,
                request_json=req,
            )
        assert repo.get_job_for_owner("pg_sim_01", "owner_beta") is None
        assert repo.get_job_for_owner("pg_sim_01", "owner_alpha") is not None
        assert len(repo.list_jobs_for_owner("owner_alpha")[0]) == 1

        # Claim -> invalid checkpoints check on secondary worker
        repo.register_worker(worker_id="w_live_no_ckpt", display_name="No Ckpt", public_key_pem=pub_b, initial_status="active")
        repo.record_heartbeat(
            worker_id="w_live_no_ckpt",
            cuda_available=False,
            gpu_name=None,
            vram_total_mb=None,
            checkpoint_hashes={},
            checkpoints_valid=False,
            active_job_id=None,
            active_attempt=None,
            stage="idle",
        )
        assert repo.claim_next_job("w_live_no_ckpt") is None  # pinn_pretrained skipped when checkpoints_valid=False

        claimed = repo.claim_next_job("w_live_1", lease_s=30.0)
        assert claimed is not None and claimed["simulation_id"] == "pg_sim_01"
        assert repo.get_job_for_worker("pg_sim_01", "w_live_1") is not None
        assert repo.get_job_for_worker("pg_sim_01", "w_live_no_ckpt") is None

        # Active heartbeat updates stage + extends lease
        clock.advance(10.0)
        hb_run = repo.record_heartbeat(
            worker_id="w_live_1",
            cuda_available=True,
            gpu_name="RTX 5070",
            vram_total_mb=8151,
            checkpoint_hashes={"Case-0": "sha_case0"},
            checkpoints_valid=True,
            active_job_id="pg_sim_01",
            active_attempt=1,
            stage="inferring",
            lease_s=30.0,
        )
        assert hb_run["cancel_requested"] is False

        # Reaper at t+10s must NOT reclaim active job (lease extends to t+40s)!
        clock.advance(15.0)  # total 25s (< 40s)
        reap_early = repo.reap_expired()
        assert reap_early["requeued"] == 0 and reap_early["failed_lost"] == 0

        # Upload & complete pg_sim_01 cleanly
        repo.mark_uploading(
            simulation_id="pg_sim_01",
            worker_id="w_live_1",
            attempt=1,
            object_key="results/owner_alpha/pg_sim_01/attempt_1.npz",
        )
        completed = repo.complete_job(
            simulation_id="pg_sim_01",
            worker_id="w_live_1",
            attempt=1,
            object_key="results/owner_alpha/pg_sim_01/attempt_1.npz",
            result_sha256="abc123",
            result_bytes=4096,
            execution_time_s=0.42,
            validation_status="pass",
            validation_label="Passed Validated Benchmark",
            scientifically_validated=True,
            metadata_json={"simulation_id": "pg_sim_01"},
            snapshot_json={"exec_mode_resolved": "pinn_pretrained"},
        )
        assert completed["status"] == "completed"

        # Nonce replay + expiry cleanup
        assert repo.consume_worker_nonce("w_live_1", "nonce-xyz", ttl_s=10) is True
        assert repo.consume_worker_nonce("w_live_1", "nonce-xyz", ttl_s=10) is False
        assert repo.consume_worker_nonce("w_live_1", "nonce-long", ttl_s=120) is True
        clock.advance(15.0)
        reap_nonces = repo.reap_expired()
        assert reap_nonces["nonces_purged"] == 1
        assert repo.consume_worker_nonce("w_live_1", "nonce-long", ttl_s=120) is False

        # Cancel workflow on pg_sim_02 while running + revocation check
        repo.claim_next_job("w_live_1", lease_s=30.0)
        repo.request_cancel("pg_sim_02", "owner_beta")
        hb_cancel = repo.record_heartbeat(
            worker_id="w_live_1",
            cuda_available=True,
            gpu_name="RTX 5070",
            vram_total_mb=8151,
            checkpoint_hashes={"Case-0": "sha_case0"},
            checkpoints_valid=True,
            active_job_id="pg_sim_02",
            active_attempt=1,
            stage="running",
            lease_s=30.0,
        )
        assert hb_cancel["cancel_requested"] is True
        # Worker reporting fail with cancel completes cancellation cleanly
        repo.fail_job(
            simulation_id="pg_sim_02",
            worker_id="w_live_1",
            attempt=1,
            error_code="simulation_cancelled",
            error_message="cancelled",
            execution_time_s=0.1,
            cancelled=True,
        )
        assert repo.get_job_for_owner("pg_sim_02", "owner_beta")["status"] == "cancelled"

        # Revocation prevents subsequent claims/heartbeats
        repo.set_worker_status("w_live_1", "revoked")
        with pytest.raises(BackendError) as exc_rev:
            repo.claim_next_job("w_live_1")
        assert exc_rev.value.status_code == 403
        events = repo.list_audit_events(limit=20)
        assert len(events) >= 5
    finally:
        repo.close()


def test_live_postgres_concurrent_skip_locked_claiming_lease_recovery_and_db_restart(
    pg_cluster: tuple[str, LocalPostgresCluster | None],
) -> None:
    dsn, cluster = pg_cluster
    _reset_pg_tables(dsn)
    clock = MutableClock()
    admin_repo = PostgresHybridRepository(dsn, now_fn=clock.now_dt_fn)
    try:
        worker_ids = [f"w_conc_{i}" for i in range(8)]
        for wid in worker_ids:
            _priv, pub = generate_ed25519_test_keys()
            admin_repo.register_worker(worker_id=wid, display_name=wid, public_key_pem=pub, initial_status="active")
            admin_repo.record_heartbeat(
                worker_id=wid,
                cuda_available=True,
                gpu_name="RTX 5070",
                vram_total_mb=8151,
                checkpoint_hashes={"Case-0": "sha"},
                checkpoints_valid=True,
                active_job_id=None,
                active_attempt=None,
                stage="idle",
            )
        admin_repo.enqueue_job(
            simulation_id="pg_race_job",
            owner_sub="owner_race",
            idempotency_key=None,
            is_canonical=True,
            request_json={"case_id": "Case-0", "execution_mode": "pinn_pretrained"},
            max_attempts=2,
        )

        # 8 distinct Postgres connections race to claim 1 job via FOR UPDATE OF j SKIP LOCKED
        def _attempt_claim(wid: str) -> dict | None:
            r = PostgresHybridRepository(dsn, now_fn=clock.now_dt_fn)
            try:
                return r.claim_next_job(wid, lease_s=20.0)
            finally:
                r.close()

        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(_attempt_claim, worker_ids))

        winners = [res for res in results if res is not None]
        assert len(winners) == 1
        first_worker = winners[0]["claimed_by_worker_id"]
        assert int(winners[0]["attempt"]) == 1

        # Lease expiry -> requeued once -> claimed again -> second expiry -> failed worker_lost
        clock.advance(25.0)
        reap1 = admin_repo.reap_expired()
        assert reap1["requeued"] == 1
        assert admin_repo.get_job_for_owner("pg_race_job", "owner_race")["status"] == "queued"

        second_claim = admin_repo.claim_next_job(first_worker, lease_s=20.0)
        assert second_claim is not None and int(second_claim["attempt"]) == 2
        clock.advance(25.0)
        reap2 = admin_repo.reap_expired()
        assert reap2["failed_lost"] == 1
        final_job = admin_repo.get_job_for_owner("pg_race_job", "owner_race")
        assert final_job["status"] == "failed" and final_job["stage"] == "worker_lost"

        # A run nobody takes for a day fails instead of holding its owner's slot for ever
        admin_repo.enqueue_job(
            simulation_id="pg_stale_job", owner_sub="owner_race", idempotency_key=None,
            is_canonical=True, request_json={"case_id": "Case-0", "execution_mode": "pinn_pretrained"}, max_attempts=2,
        )
        clock.advance(24 * 3600.0)
        assert admin_repo.reap_expired()["failed_lost"] == 0
        clock.advance(1.0)
        assert admin_repo.reap_expired()["failed_lost"] == 1
        stale = admin_repo.get_job_for_owner("pg_stale_job", "owner_race")
        assert stale["status"] == "failed" and "24 hours" in stale["error_json"]["message"]

        # Real PostgreSQL server restart + automatic reconnection recovery
        if cluster is not None:
            assert admin_repo.ping() is True
            cluster.restart()
            # First operation after server restart detects broken socket/session cleanly
            # Either ping() recovers immediately or returns False once before auto-reconnecting cleanly
            first_ping = admin_repo.ping()
            second_ping = admin_repo.ping()
            assert second_ping is True
            recovered = admin_repo.get_job_for_owner("pg_race_job", "owner_race")
            assert recovered is not None and recovered["status"] == "failed"
    finally:
        admin_repo.close()


def test_live_postgres_repo_connection_has_bounded_timeouts(
    pg_cluster: tuple[str, LocalPostgresCluster | None],
) -> None:
    """R1-ARCH-3: the shared API connection must not wait forever on a hung query or lock."""
    dsn, _cluster = pg_cluster
    _reset_pg_tables(dsn)
    repo = PostgresHybridRepository(dsn)
    try:
        with repo._tx() as cur:
            cur.execute("SHOW statement_timeout")
            assert cur.fetchone()["statement_timeout"] == "15s"
            cur.execute("SHOW lock_timeout")
            assert cur.fetchone()["lock_timeout"] == "10s"
        assert repo.count_jobs() == (0, 0)  # R1-ARCH-5: Postgres FILTER query runs and is empty after reset
    finally:
        repo.close()
