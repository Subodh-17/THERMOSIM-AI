"""Durable hybrid coordination repositories (PostgreSQL 16 for production, SQLite relational harness for controlled tests)."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
import threading
from typing import Any, Callable, Iterator, Protocol

from .core import BackendError

ACTIVE_JOB_STATUSES = ("queued", "claimed", "running", "uploading")

# The Cloud API's own CPU solver. Its jobs carry this id in claimed_by_worker_id from the moment they are queued,
# so no workstation can claim them and the solver claims nothing else.
SERVER_WORKER_ID = "server-cpu"
_SERVER_LOST_MESSAGE = "The server restarted or stopped twice while solving this run. Start it again."
_WORKER_LOST_MESSAGE = "GPU worker lease expired (workstation offline or slept)."
_QUEUE_MAX_AGE = timedelta(hours=24)
_LEFTOVERS_PER_PASS = 20  # picked at random, so files that cannot be deleted do not keep the others waiting
_QUEUE_EXPIRED_MESSAGE = "No GPU workstation took this run within 24 hours. Start it again when the workstation is online."


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso_utc(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def _parse_iso(raw: str | None) -> datetime | None:
    if not raw:
        return None
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def project_public_status(db_status: str) -> str:
    """Map internal DB lease states ('claimed', 'uploading') onto existing public API status literals."""
    if db_status in ("claimed", "uploading"):
        return "running"
    return db_status


class HybridJobRepository(Protocol):
    """Abstract durable coordination store for hybrid Cloud API mode."""

    def close(self) -> None: ...
    def ping(self) -> bool: ...
    def count_jobs(self) -> tuple[int, int]: ...
    def register_worker(
        self,
        *,
        worker_id: str,
        display_name: str,
        public_key_pem: str,
        initial_status: str = "pending",
    ) -> dict[str, Any]: ...
    def set_worker_status(self, worker_id: str, status: str, actor_id: str = "operator") -> dict[str, Any]: ...
    def get_worker(self, worker_id: str) -> dict[str, Any] | None: ...
    def consume_worker_nonce(self, worker_id: str, nonce: str, ttl_s: int = 90) -> bool: ...
    def record_heartbeat(
        self,
        *,
        worker_id: str,
        cuda_available: bool,
        gpu_name: str | None,
        vram_total_mb: int | None,
        checkpoint_hashes: dict[str, str],
        checkpoints_valid: bool,
        active_job_id: str | None,
        active_attempt: int | None,
        stage: str,
        lease_s: float = 30.0,
    ) -> dict[str, Any]: ...
    def get_worker_fleet_status(
        self,
        *,
        stale_after_s: float = 20.0,
        offline_after_s: float = 60.0,
    ) -> dict[str, Any]: ...
    def get_storage_usage(self, *, owner_sub: str | None = None) -> dict[str, int]: ...
    def enqueue_job(
        self,
        *,
        simulation_id: str,
        owner_sub: str,
        idempotency_key: str | None,
        is_canonical: bool,
        request_json: dict[str, Any],
        max_user_active: int = 4,
        max_global_active: int = 16,
        max_attempts: int = 2,
        max_storage_bytes: int | None = None,
        max_user_storage_bytes: int | None = None,
        assigned_worker_id: str | None = None,
    ) -> tuple[dict[str, Any], bool]: ...
    def claim_next_job(self, worker_id: str, *, lease_s: float = 30.0) -> dict[str, Any] | None: ...
    def get_job_for_worker(self, simulation_id: str, worker_id: str) -> dict[str, Any] | None: ...
    def get_job_for_owner(self, simulation_id: str, owner_sub: str) -> dict[str, Any] | None: ...
    def list_jobs_for_owner(self, owner_sub: str, *, limit: int = 25, offset: int = 0) -> tuple[list[dict[str, Any]], int]: ...
    def request_cancel(self, simulation_id: str, owner_sub: str) -> dict[str, Any]: ...
    def begin_delete_job(self, simulation_id: str, owner_sub: str) -> dict[str, Any]: ...
    def finalize_delete_job(self, simulation_id: str, owner_sub: str, *, artifact_deleted: bool) -> dict[str, Any]: ...
    def mark_uploading(
        self,
        *,
        simulation_id: str,
        worker_id: str,
        attempt: int,
        object_key: str,
        lease_s: float = 30.0,
        reserved_bytes: int | None = None,
        max_storage_bytes: int | None = None,
        max_user_storage_bytes: int | None = None,
    ) -> dict[str, Any]: ...
    def release_upload_reservation(
        self,
        *,
        simulation_id: str,
        worker_id: str,
        attempt: int,
    ) -> None: ...
    def complete_job(
        self,
        *,
        simulation_id: str,
        worker_id: str,
        attempt: int,
        object_key: str,
        result_sha256: str,
        result_bytes: int,
        execution_time_s: float,
        validation_status: str,
        validation_label: str,
        scientifically_validated: bool,
        metadata_json: dict[str, Any],
        snapshot_json: dict[str, Any],
        max_storage_bytes: int | None = None,
        max_user_storage_bytes: int | None = None,
    ) -> dict[str, Any]: ...
    def fail_job(
        self,
        *,
        simulation_id: str,
        worker_id: str,
        attempt: int,
        error_code: str,
        error_message: str,
        execution_time_s: float | None,
        cancelled: bool = False,
        clear_object_key: bool = True,
    ) -> dict[str, Any]: ...
    def clear_leftover_object_key(self, simulation_id: str, object_key: str) -> None: ...
    def reap_expired(self) -> dict[str, Any]: ...
    def list_audit_events(self, *, target_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]: ...


class _BaseHybridRepository:
    """Shared validation, quota, and state-transition helpers for Postgres and SQLite repositories.

    Subclasses retain all DB-specific SQL, placeholders (`%s` vs `?`), locks, and transaction semantics.
    """

    _VALID_WORKER_STATUSES = ("pending", "active", "revoked")
    _CANCELLED_BY_USER_ERR_JSON = json.dumps({"code": "simulation_cancelled", "message": "Simulation cancelled by user request."})
    _CANCELLED_PRIOR_COMMIT_ERR_JSON = json.dumps({"code": "simulation_cancelled", "message": "Simulation cancelled prior to commit."})

    @classmethod
    def _validate_worker_status(cls, status: str) -> None:
        if status not in cls._VALID_WORKER_STATUSES:
            raise ValueError(f"Invalid worker status '{status}'.")

    @staticmethod
    def _storage_filter_clause(
        placeholder: str,
        *,
        owner_sub: str | None = None,
        exclude_simulation_id: str | None = None,
    ) -> tuple[str, tuple[Any, ...]]:
        where_parts: list[str] = []
        params: list[Any] = []
        if owner_sub is not None:
            where_parts.append(f"owner_sub = {placeholder}")
            params.append(owner_sub)
        if exclude_simulation_id is not None:
            where_parts.append(f"simulation_id <> {placeholder}")
            params.append(exclude_simulation_id)
        extra = (" AND " + " AND ".join(where_parts)) if where_parts else ""
        return extra, tuple(params)

    @staticmethod
    def _evaluate_storage_quota(
        fetch_usage: Callable[[str | None], dict[str, int]],
        *,
        owner_sub: str,
        add_bytes: int,
        max_storage_bytes: int | None,
        max_user_storage_bytes: int | None,
        at_cap_reject: bool = False,
    ) -> tuple[bool, str | None, dict[str, int]]:
        if max_storage_bytes is not None:
            g_usage = fetch_usage(None)
            exceeded = (
                (g_usage["total_bytes"] >= int(max_storage_bytes))
                if at_cap_reject
                else ((g_usage["total_bytes"] + int(add_bytes)) > int(max_storage_bytes))
            )
            if exceeded:
                return False, f"Application storage quota ({max_storage_bytes} bytes) reached.", g_usage
        if max_user_storage_bytes is not None:
            u_usage = fetch_usage(owner_sub)
            exceeded = (
                (u_usage["total_bytes"] >= int(max_user_storage_bytes))
                if at_cap_reject
                else ((u_usage["total_bytes"] + int(add_bytes)) > int(max_user_storage_bytes))
            )
            if exceeded:
                return False, f"Per-user storage quota ({max_user_storage_bytes} bytes) reached.", u_usage
        return True, None, {}

    @staticmethod
    def _quota_exceeded_error(msg_q: str | None, usage_q: dict[str, int], requested_bytes: int) -> BackendError:
        return BackendError(
            507,
            "storage_quota_exceeded",
            msg_q or "Storage quota exceeded.",
            details={"used_bytes": usage_q.get("total_bytes", 0), "requested_bytes": int(requested_bytes)},
        )

    @staticmethod
    def _compute_freed_bytes(row: dict[str, Any]) -> int:
        if row["status"] == "completed" and not bool(row.get("results_expired")) and row.get("result_object_key"):
            return int(row.get("result_bytes") or 0)
        if row["status"] in ("failed", "cancelled") and not bool(row.get("results_expired")) and row.get("result_object_key"):
            return max(int(row.get("result_bytes") or 0), int(row.get("reserved_upload_bytes") or 0))
        return 0

    @staticmethod
    def _validate_begin_delete(row: dict[str, Any], *, simulation_id: str, owner_sub: str) -> None:
        if row["owner_sub"] != owner_sub:
            raise BackendError(404, "simulation_not_found", f"Unknown simulation_id '{simulation_id}'.")
        if row["status"] in ACTIVE_JOB_STATUSES:
            raise BackendError(409, "simulation_active", "Cannot delete an active simulation; cancel it first.")

    @staticmethod
    def _validate_mark_uploading(
        row: dict[str, Any] | None,
        *,
        simulation_id: str,
        worker_id: str,
        attempt: int,
        object_key: str,
        reserved_bytes: int | None,
    ) -> int:
        if row is None:
            raise BackendError(404, "simulation_not_found", f"Unknown simulation_id '{simulation_id}'.")
        if row["claimed_by_worker_id"] != worker_id or int(row["attempt"]) != int(attempt) or row["status"] not in ("claimed", "running", "uploading"):
            raise BackendError(409, "lease_lost", "Worker no longer holds active lease for upload.")
        if row["cancel_requested_at"] is not None:
            raise BackendError(409, "simulation_cancelled", "Cancellation requested; aborting upload.")
        if row.get("deletion_requested_at") is not None:
            raise BackendError(409, "deletion_in_progress", "Simulation deletion in progress; aborting upload.")
        if row.get("result_object_key") not in (None, object_key):
            # The row is the only record of that file and of the space it holds. Naming another one would lose both.
            raise BackendError(
                503,
                "earlier_upload_not_removed",
                "The file of an earlier attempt is still in storage. It must be deleted before this attempt can upload.",
                details={"retry_safe": True},
            )
        return int(reserved_bytes) if reserved_bytes is not None else int(row.get("reserved_upload_bytes") or 0)

    @staticmethod
    def _classify_complete_preconditions(
        row: dict[str, Any] | None,
        *,
        simulation_id: str,
        worker_id: str,
        attempt: int,
        object_key: str,
        result_sha256: str,
        result_bytes: int,
    ) -> str:
        if row is None:
            raise BackendError(404, "simulation_not_found", f"Unknown simulation_id '{simulation_id}'.")
        if (
            row["status"] == "completed"
            and row["claimed_by_worker_id"] == worker_id
            and int(row["attempt"]) == int(attempt)
            and row["result_object_key"] == object_key
            and row["result_sha256"] == result_sha256
            and int(row["result_bytes"] or -1) == int(result_bytes)
        ):
            return "idempotent"
        if row.get("deletion_requested_at") is not None:
            raise BackendError(409, "simulation_deleted", "Simulation deletion in progress; rejecting completion.")
        if row["claimed_by_worker_id"] != worker_id or int(row["attempt"]) != int(attempt) or row["status"] != "uploading":
            raise BackendError(409, "lease_lost", "Worker does not hold active 'uploading' lease.")
        if row["cancel_requested_at"] is not None:
            return "cancel"
        return "ok"

    @staticmethod
    def _resolve_fail_transition(
        row: dict[str, Any] | None,
        *,
        simulation_id: str,
        worker_id: str,
        attempt: int,
        error_code: str,
        error_message: str,
        cancelled: bool,
        clear_object_key: bool,
    ) -> tuple[str, str, str, str | None, int]:
        if row is None:
            raise BackendError(404, "simulation_not_found", f"Unknown simulation_id '{simulation_id}'.")
        if row["claimed_by_worker_id"] != worker_id or int(row["attempt"]) != int(attempt) or row["status"] not in ("claimed", "running", "uploading"):
            raise BackendError(409, "lease_lost", "Worker does not hold active lease to report failure.")
        is_cancel = bool(cancelled or row["cancel_requested_at"] is not None)
        status = "cancelled" if is_cancel else "failed"
        val_label = "Not Validated (Execution Cancelled)" if is_cancel else "Not Validated (Execution Failed)"
        err_json = json.dumps({"code": "simulation_cancelled" if is_cancel else error_code, "message": error_message})
        if clear_object_key or not row.get("result_object_key"):
            new_obj_key = None
            new_reserved = 0
        else:
            # Preserve object key & reservation so quota keeps tracking the uncleaned S3 blob until deleted.
            new_obj_key = row.get("result_object_key")
            new_reserved = max(int(row.get("result_bytes") or 0), int(row.get("reserved_upload_bytes") or 0))
        return status, val_label, err_json, new_obj_key, new_reserved


class PostgresHybridRepository(_BaseHybridRepository):
    """Production PostgreSQL 16 (Supabase/Render) durable repository using psycopg3."""

    def __init__(self, dsn: str, *, now_fn: Callable[[], datetime] | None = None) -> None:
        if not dsn or not dsn.strip():
            raise ValueError("PostgresHybridRepository requires non-empty DATABASE_URL DSN.")
        self._dsn = dsn.strip()
        self._now = now_fn or _utc_now
        self._lock = threading.Lock()
        self._conn: Any = None

    def _get_conn(self) -> Any:
        import psycopg
        from psycopg.rows import dict_row

        if self._conn is None or self._conn.closed or getattr(self._conn, "broken", False):
            # prepare_threshold=None disables server-side prepared statements for Supabase/Supavisor pooler safety
            # Bounded waits: every API request shares this one connection behind a lock, so a
            # hung connect or query must fail fast instead of stalling the whole Cloud API.
            self._conn = psycopg.connect(
                self._dsn,
                row_factory=dict_row,
                prepare_threshold=None,
                autocommit=False,
                connect_timeout=10,
            )
            self._conn.execute("SET statement_timeout = '15s'")
            self._conn.execute("SET lock_timeout = '10s'")
            self._conn.commit()
        return self._conn

    def close(self) -> None:
        with self._lock:
            if self._conn is not None and not self._conn.closed:
                self._conn.close()
                self._conn = None

    @contextmanager
    def _tx(self) -> Iterator[Any]:
        """Serialize Postgres transaction with automatic rollback and broken-connection reset on error."""
        with self._lock:
            conn = self._get_conn()
            try:
                with conn.cursor() as cur:
                    yield cur
                conn.commit()
            except BaseException:
                try:
                    if not conn.closed and not getattr(conn, "broken", False):
                        conn.rollback()
                    else:
                        self._conn = None
                except Exception:
                    self._conn = None
                if getattr(conn, "broken", False) or conn.closed:
                    self._conn = None
                raise

    def count_jobs(self) -> tuple[int, int]:
        """(queued, active) across all owners, for /api/health."""
        with self._tx() as cur:
            cur.execute("SELECT COUNT(*) FILTER (WHERE status = 'queued') AS queued, COUNT(*) FILTER (WHERE status IN ('claimed', 'running', 'uploading')) AS active FROM jobs")
            row = cur.fetchone()
        return int(row["queued"]), int(row["active"])

    def ping(self) -> bool:
        try:
            with self._tx() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
            return True
        except Exception:
            with self._lock:
                self._conn = None
            return False

    def _audit(self, cur: Any, actor_type: str, actor_id: str, action: str, target_id: str | None, outcome: str, details: dict[str, Any] | None = None) -> None:
        cur.execute(
            """
            INSERT INTO audit_log (actor_type, actor_id, action, target_id, outcome, details_json)
            VALUES (%s, %s, %s, %s, %s, %s::jsonb)
            """,
            (actor_type, actor_id, action, target_id, outcome, json.dumps(details or {})),
        )

    def register_worker(
        self,
        *,
        worker_id: str,
        display_name: str,
        public_key_pem: str,
        initial_status: str = "pending",
    ) -> dict[str, Any]:
        self._validate_worker_status(initial_status)
        with self._tx() as cur:
            cur.execute(
                """
                INSERT INTO workers (worker_id, display_name, public_key_pem, status)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (worker_id) DO UPDATE
                SET display_name = EXCLUDED.display_name,
                    public_key_pem = EXCLUDED.public_key_pem,
                    status = CASE WHEN workers.status = 'revoked' THEN 'revoked'
                                  WHEN workers.public_key_pem <> EXCLUDED.public_key_pem
                                  THEN 'pending' ELSE workers.status END
                RETURNING *
                """,
                (worker_id, display_name, public_key_pem, initial_status),
            )
            row = dict(cur.fetchone())
            self._audit(cur, "system", "control_plane", "worker_registered", worker_id, "ok", {"status": row["status"]})
            return row

    def set_worker_status(self, worker_id: str, status: str, actor_id: str = "operator") -> dict[str, Any]:
        self._validate_worker_status(status)
        with self._tx() as cur:
            cur.execute("UPDATE workers SET status = %s WHERE worker_id = %s RETURNING *", (status, worker_id))
            row = cur.fetchone()
            if row is None:
                raise BackendError(404, "worker_unknown", f"Unknown worker '{worker_id}'.")
            self._audit(cur, "system" if actor_id == "operator" else "user", actor_id, "worker_status_changed", worker_id, status, {})
            return dict(row)

    def get_worker(self, worker_id: str) -> dict[str, Any] | None:
        with self._tx() as cur:
            cur.execute("SELECT * FROM workers WHERE worker_id = %s", (worker_id,))
            row = cur.fetchone()
            return dict(row) if row is not None else None

    def consume_worker_nonce(self, worker_id: str, nonce: str, ttl_s: int = 90) -> bool:
        expires = self._now() + timedelta(seconds=max(1, int(ttl_s)))
        with self._tx() as cur:
            cur.execute(
                """
                INSERT INTO worker_nonces (worker_id, nonce, expires_at)
                VALUES (%s, %s, %s)
                ON CONFLICT (worker_id, nonce) DO NOTHING
                """,
                (worker_id, nonce, expires),
            )
            return cur.rowcount == 1

    def record_heartbeat(
        self,
        *,
        worker_id: str,
        cuda_available: bool,
        gpu_name: str | None,
        vram_total_mb: int | None,
        checkpoint_hashes: dict[str, str],
        checkpoints_valid: bool,
        active_job_id: str | None,
        active_attempt: int | None,
        stage: str,
        lease_s: float = 30.0,
    ) -> dict[str, Any]:
        now = self._now()
        lease_until = now + timedelta(seconds=float(lease_s))
        with self._tx() as cur:
            cur.execute(
                """
                UPDATE workers
                SET cuda_available = %s,
                    gpu_name = %s,
                    vram_total_mb = %s,
                    checkpoint_hashes = %s::jsonb,
                    checkpoints_valid = %s,
                    last_heartbeat_at = %s,
                    active_job_id = %s
                WHERE worker_id = %s AND status = 'active'
                RETURNING checkpoints_valid
                """,
                (
                    bool(cuda_available),
                    gpu_name,
                    vram_total_mb,
                    json.dumps(checkpoint_hashes),
                    bool(checkpoints_valid),
                    now,
                    active_job_id,
                    worker_id,
                ),
            )
            wrow = cur.fetchone()
            if wrow is None:
                raise BackendError(403, "worker_not_active", f"Worker '{worker_id}' is not active.")
            cancel_requested = False
            if active_job_id and active_attempt is not None:
                cur.execute(
                    """
                    UPDATE jobs
                    SET status = CASE WHEN status = 'claimed' THEN 'running' ELSE status END,
                        stage = %s,
                        lease_expires_at = %s,
                        heartbeat_at = %s
                    WHERE simulation_id = %s
                      AND claimed_by_worker_id = %s
                      AND attempt = %s
                      AND status IN ('claimed', 'running', 'uploading')
                    RETURNING cancel_requested_at IS NOT NULL AS cancel_requested
                    """,
                    (stage, lease_until, now, active_job_id, worker_id, int(active_attempt)),
                )
                jrow = cur.fetchone()
                if jrow is not None:
                    cancel_requested = bool(jrow["cancel_requested"])
            return {"cancel_requested": cancel_requested, "checkpoints_valid": bool(checkpoints_valid)}

    def get_worker_fleet_status(
        self,
        *,
        stale_after_s: float = 20.0,
        offline_after_s: float = 60.0,
    ) -> dict[str, Any]:
        now = self._now()
        with self._tx() as cur:
            cur.execute("SELECT * FROM workers WHERE status = 'active' ORDER BY last_heartbeat_at DESC NULLS LAST")
            rows = [dict(r) for r in cur.fetchall()]
        return _summarize_fleet(rows, now=now, stale_after_s=stale_after_s, offline_after_s=offline_after_s)

    @classmethod
    def _storage_usage_cur(cls, cur: Any, *, owner_sub: str | None = None, exclude_simulation_id: str | None = None) -> dict[str, int]:
        extra, params = cls._storage_filter_clause("%s", owner_sub=owner_sub, exclude_simulation_id=exclude_simulation_id)
        cur.execute(
            f"""
            SELECT
                COALESCE(SUM(result_bytes) FILTER (
                    WHERE status = 'completed' AND results_expired = FALSE AND result_object_key IS NOT NULL
                ), 0) AS committed_bytes,
                COALESCE(SUM(
                    CASE
                        WHEN status IN ('queued', 'claimed', 'running', 'uploading') THEN reserved_upload_bytes
                        WHEN status IN ('failed', 'cancelled') AND results_expired = FALSE AND result_object_key IS NOT NULL
                            THEN GREATEST(COALESCE(result_bytes, 0), reserved_upload_bytes)
                        ELSE 0
                    END
                ), 0) AS reserved_bytes
            FROM jobs
            WHERE 1 = 1{extra}
            """,
            params,
        )
        row = cur.fetchone()
        committed = int(row["committed_bytes"] or 0)
        reserved = int(row["reserved_bytes"] or 0)
        return {"committed_bytes": committed, "reserved_bytes": reserved, "total_bytes": committed + reserved}

    def get_storage_usage(self, *, owner_sub: str | None = None) -> dict[str, int]:
        with self._tx() as cur:
            return self._storage_usage_cur(cur, owner_sub=owner_sub)

    def _check_storage_quota_cur(
        self,
        cur: Any,
        *,
        owner_sub: str,
        add_bytes: int,
        max_storage_bytes: int | None,
        max_user_storage_bytes: int | None,
        exclude_simulation_id: str | None = None,
        at_cap_reject: bool = False,
    ) -> tuple[bool, str | None, dict[str, int]]:
        return self._evaluate_storage_quota(
            lambda owner: self._storage_usage_cur(cur, owner_sub=owner, exclude_simulation_id=exclude_simulation_id),
            owner_sub=owner_sub,
            add_bytes=add_bytes,
            max_storage_bytes=max_storage_bytes,
            max_user_storage_bytes=max_user_storage_bytes,
            at_cap_reject=at_cap_reject,
        )

    def enqueue_job(
        self,
        *,
        simulation_id: str,
        owner_sub: str,
        idempotency_key: str | None,
        is_canonical: bool,
        request_json: dict[str, Any],
        max_user_active: int = 4,
        max_global_active: int = 16,
        max_attempts: int = 2,
        max_storage_bytes: int | None = None,
        max_user_storage_bytes: int | None = None,
        assigned_worker_id: str | None = None,
    ) -> tuple[dict[str, Any], bool]:
        now = self._now()
        with self._tx() as cur:
            # Fixed global lock ordering: thermosim_enqueue -> thermosim_storage_quota -> jobs row lock
            cur.execute("SELECT pg_advisory_xact_lock(hashtext('thermosim_enqueue'))")
            cur.execute("SELECT pg_advisory_xact_lock(hashtext('thermosim_storage_quota'))")
            if idempotency_key:
                cur.execute(
                    "SELECT * FROM jobs WHERE owner_sub = %s AND idempotency_key = %s",
                    (owner_sub, idempotency_key),
                )
                existing = cur.fetchone()
                if existing is not None:
                    return dict(existing), False

            cur.execute("SELECT COUNT(*) AS cnt FROM jobs WHERE status IN ('queued', 'claimed', 'running', 'uploading')")
            if int(cur.fetchone()["cnt"]) >= int(max_global_active):
                raise BackendError(429, "queue_full", f"Global queue limit ({max_global_active}) reached.")

            cur.execute(
                "SELECT COUNT(*) AS cnt FROM jobs WHERE owner_sub = %s AND status IN ('queued', 'claimed', 'running', 'uploading')",
                (owner_sub,),
            )
            if int(cur.fetchone()["cnt"]) >= int(max_user_active):
                raise BackendError(429, "user_quota_exceeded", f"Per-user active job quota ({max_user_active}) reached.")

            ok_q, msg_q, usage_q = self._check_storage_quota_cur(
                cur,
                owner_sub=owner_sub,
                add_bytes=0,
                max_storage_bytes=max_storage_bytes,
                max_user_storage_bytes=max_user_storage_bytes,
                at_cap_reject=True,
            )
            if not ok_q:
                raise BackendError(
                    507,
                    "storage_quota_exceeded",
                    msg_q or "Storage quota exceeded.",
                    details={"used_bytes": usage_q.get("total_bytes", 0)},
                )

            cur.execute(
                """
                INSERT INTO jobs (
                    simulation_id, owner_sub, idempotency_key, status, stage, attempt, max_attempts,
                    created_at_utc, validation_status, validation_label, scientifically_validated,
                    is_canonical, request_json, claimed_by_worker_id
                )
                VALUES (%s, %s, %s, 'queued', 'queued', 0, %s, %s, 'pending', 'Pending Execution Completion', FALSE, %s, %s::jsonb, %s)
                RETURNING *
                """,
                (simulation_id, owner_sub, idempotency_key, int(max_attempts), now, bool(is_canonical), json.dumps(request_json), assigned_worker_id),
            )
            row = dict(cur.fetchone())
            self._audit(cur, "user", owner_sub, "job_enqueued", simulation_id, "queued", {"is_canonical": is_canonical})
            return row, True

    def claim_next_job(self, worker_id: str, *, lease_s: float = 30.0) -> dict[str, Any] | None:
        now = self._now()
        lease_until = now + timedelta(seconds=float(lease_s))
        with self._tx() as cur:
            cur.execute("SELECT status, checkpoints_valid FROM workers WHERE worker_id = %s", (worker_id,))
            w = cur.fetchone()
            if w is None or w["status"] != "active":
                raise BackendError(403, "worker_not_active", f"Worker '{worker_id}' is not active.")
            is_server = worker_id == SERVER_WORKER_ID
            if is_server:
                # One server run at a time, also while two API processes overlap during a deploy.
                cur.execute("SELECT pg_advisory_xact_lock(hashtext('thermosim_server_solver'))")
                cur.execute(
                    "SELECT 1 FROM jobs WHERE claimed_by_worker_id = %s AND status IN ('claimed', 'running', 'uploading') LIMIT 1",
                    (worker_id,),
                )
                if cur.fetchone() is not None:
                    return None
            cur.execute(
                """
                WITH next_job AS (
                    SELECT j.simulation_id
                    FROM jobs j
                    JOIN workers w ON w.worker_id = %s AND w.status = 'active'
                    WHERE j.status = 'queued'
                      AND j.claimed_by_worker_id IS NOT DISTINCT FROM %s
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
                    claimed_by_worker_id = %s,
                    attempt = j.attempt + 1,
                    lease_expires_at = %s,
                    heartbeat_at = %s,
                    started_at_utc = COALESCE(j.started_at_utc, %s)
                FROM next_job
                WHERE j.simulation_id = next_job.simulation_id
                RETURNING j.*
                """,
                (worker_id, worker_id if is_server else None, worker_id, lease_until, now, now),
            )
            row = cur.fetchone()
            if row is not None:
                cur.execute("UPDATE workers SET active_job_id = %s WHERE worker_id = %s", (row["simulation_id"], worker_id))
                self._audit(cur, "worker", worker_id, "job_claimed", row["simulation_id"], "claimed", {"attempt": row["attempt"]})
            return dict(row) if row is not None else None

    def get_job_for_worker(self, simulation_id: str, worker_id: str) -> dict[str, Any] | None:
        with self._tx() as cur:
            cur.execute(
                "SELECT * FROM jobs WHERE simulation_id = %s AND claimed_by_worker_id = %s",
                (simulation_id, worker_id),
            )
            row = cur.fetchone()
            return dict(row) if row is not None else None

    def get_job_for_owner(self, simulation_id: str, owner_sub: str) -> dict[str, Any] | None:
        with self._tx() as cur:
            cur.execute("SELECT * FROM jobs WHERE simulation_id = %s AND owner_sub = %s", (simulation_id, owner_sub))
            row = cur.fetchone()
            return dict(row) if row is not None else None

    def list_jobs_for_owner(self, owner_sub: str, *, limit: int = 25, offset: int = 0) -> tuple[list[dict[str, Any]], int]:
        with self._tx() as cur:
            cur.execute("SELECT COUNT(*) AS cnt FROM jobs WHERE owner_sub = %s", (owner_sub,))
            total = int(cur.fetchone()["cnt"])
            cur.execute(
                "SELECT * FROM jobs WHERE owner_sub = %s ORDER BY seq DESC LIMIT %s OFFSET %s",
                (owner_sub, int(limit), int(offset)),
            )
            return [dict(r) for r in cur.fetchall()], total

    def request_cancel(self, simulation_id: str, owner_sub: str) -> dict[str, Any]:
        now = self._now()
        with self._tx() as cur:
            cur.execute("SELECT * FROM jobs WHERE simulation_id = %s AND owner_sub = %s FOR UPDATE", (simulation_id, owner_sub))
            row = cur.fetchone()
            if row is None:
                raise BackendError(404, "simulation_not_found", f"Unknown simulation_id '{simulation_id}'.")
            st = str(row["status"])
            if st == "queued":
                err_json = self._CANCELLED_BY_USER_ERR_JSON
                cur.execute(
                    """
                    UPDATE jobs
                    SET status = 'cancelled', stage = 'cancelled', cancel_requested_at = %s,
                        completed_at_utc = %s, validation_status = 'fail',
                        validation_label = 'Not Validated (Execution Cancelled)',
                        scientifically_validated = FALSE, error_json = %s::jsonb
                    WHERE simulation_id = %s
                    RETURNING *
                    """,
                    (now, now, err_json, simulation_id),
                )
                updated = dict(cur.fetchone())
            elif st in ("claimed", "running", "uploading"):
                cur.execute(
                    "UPDATE jobs SET cancel_requested_at = COALESCE(cancel_requested_at, %s) WHERE simulation_id = %s RETURNING *",
                    (now, simulation_id),
                )
                updated = dict(cur.fetchone())
            else:
                updated = dict(row)
            self._audit(cur, "user", owner_sub, "cancel_requested", simulation_id, str(updated["status"]), {})
            return updated

    def begin_delete_job(self, simulation_id: str, owner_sub: str) -> dict[str, Any]:
        now = self._now()
        with self._tx() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(hashtext('thermosim_storage_quota'))")
            cur.execute("SELECT * FROM jobs WHERE simulation_id = %s FOR UPDATE", (simulation_id,))
            row = cur.fetchone()
            if row is None:
                cur.execute(
                    """
                    SELECT 1 FROM audit_log
                    WHERE action = 'simulation_deleted' AND target_id = %s AND actor_id = %s
                    LIMIT 1
                    """,
                    (simulation_id, owner_sub),
                )
                if cur.fetchone() is not None:
                    return {"already_deleted": True, "object_key": None, "result_bytes": 0}
                raise BackendError(404, "simulation_not_found", f"Unknown simulation_id '{simulation_id}'.")
            self._validate_begin_delete(row, simulation_id=simulation_id, owner_sub=owner_sub)
            newly_marked = row.get("deletion_requested_at") is None
            cur.execute(
                """
                UPDATE jobs
                SET deletion_requested_at = COALESCE(deletion_requested_at, %s)
                WHERE simulation_id = %s AND owner_sub = %s
                RETURNING *
                """,
                (now, simulation_id, owner_sub),
            )
            updated = dict(cur.fetchone())
            if newly_marked:
                self._audit(cur, "user", owner_sub, "deletion_requested", simulation_id, "pending", {"result_bytes": int(updated.get("result_bytes") or 0)})
            return {
                "already_deleted": False,
                "row": updated,
                "object_key": updated.get("result_object_key"),
                "result_bytes": int(updated.get("result_bytes") or 0),
            }

    def finalize_delete_job(self, simulation_id: str, owner_sub: str, *, artifact_deleted: bool) -> dict[str, Any]:
        with self._tx() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(hashtext('thermosim_storage_quota'))")
            cur.execute("SELECT * FROM jobs WHERE simulation_id = %s AND owner_sub = %s FOR UPDATE", (simulation_id, owner_sub))
            row = cur.fetchone()
            if row is None:
                cur.execute(
                    """
                    SELECT 1 FROM audit_log
                    WHERE action = 'simulation_deleted' AND target_id = %s AND actor_id = %s
                    LIMIT 1
                    """,
                    (simulation_id, owner_sub),
                )
                if cur.fetchone() is not None:
                    return {"already_deleted": True, "artifact_deleted": False, "freed_bytes": 0}
                raise BackendError(404, "simulation_not_found", f"Unknown simulation_id '{simulation_id}'.")
            freed = self._compute_freed_bytes(row)
            cur.execute("DELETE FROM jobs WHERE simulation_id = %s AND owner_sub = %s", (simulation_id, owner_sub))
            self._audit(
                cur,
                "user",
                owner_sub,
                "simulation_deleted",
                simulation_id,
                "deleted",
                {"artifact_deleted": bool(artifact_deleted), "freed_bytes": freed},
            )
            return {"already_deleted": False, "artifact_deleted": bool(artifact_deleted), "freed_bytes": freed}

    def mark_uploading(
        self,
        *,
        simulation_id: str,
        worker_id: str,
        attempt: int,
        object_key: str,
        lease_s: float = 30.0,
        reserved_bytes: int | None = None,
        max_storage_bytes: int | None = None,
        max_user_storage_bytes: int | None = None,
    ) -> dict[str, Any]:
        now = self._now()
        lease_until = now + timedelta(seconds=float(lease_s))
        if reserved_bytes is not None and int(reserved_bytes) < 0:
            raise ValueError("reserved_bytes must be >= 0.")
        with self._tx() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(hashtext('thermosim_storage_quota'))")
            cur.execute("SELECT * FROM jobs WHERE simulation_id = %s FOR UPDATE", (simulation_id,))
            row = cur.fetchone()
            reserve_val = self._validate_mark_uploading(
                row,
                simulation_id=simulation_id,
                worker_id=worker_id,
                attempt=attempt,
                object_key=object_key,
                reserved_bytes=reserved_bytes,
            )
            if reserved_bytes is not None and (max_storage_bytes is not None or max_user_storage_bytes is not None):
                ok_q, msg_q, usage_q = self._check_storage_quota_cur(
                    cur,
                    owner_sub=str(row["owner_sub"]),
                    add_bytes=reserve_val,
                    max_storage_bytes=max_storage_bytes,
                    max_user_storage_bytes=max_user_storage_bytes,
                    exclude_simulation_id=simulation_id,
                    at_cap_reject=False,
                )
                if not ok_q:
                    cur.execute(
                        "UPDATE jobs SET reserved_upload_bytes = 0 WHERE simulation_id = %s AND result_object_key IS NULL",
                        (simulation_id,),
                    )
                    cur.connection.commit()
                    raise self._quota_exceeded_error(msg_q, usage_q, reserve_val)
            cur.execute(
                """
                UPDATE jobs
                SET status = 'uploading', stage = 'uploading', lease_expires_at = %s,
                    heartbeat_at = %s, result_object_key = %s, reserved_upload_bytes = %s
                WHERE simulation_id = %s
                RETURNING *
                """,
                (lease_until, now, object_key, reserve_val, simulation_id),
            )
            return dict(cur.fetchone())

    def release_upload_reservation(
        self,
        *,
        simulation_id: str,
        worker_id: str,
        attempt: int,
    ) -> None:
        with self._tx() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(hashtext('thermosim_storage_quota'))")
            cur.execute(
                """
                UPDATE jobs
                SET reserved_upload_bytes = 0
                WHERE simulation_id = %s
                  AND claimed_by_worker_id = %s
                  AND attempt = %s
                  AND status IN ('claimed', 'running', 'uploading')
                """,
                (simulation_id, worker_id, int(attempt)),
            )

    def complete_job(
        self,
        *,
        simulation_id: str,
        worker_id: str,
        attempt: int,
        object_key: str,
        result_sha256: str,
        result_bytes: int,
        execution_time_s: float,
        validation_status: str,
        validation_label: str,
        scientifically_validated: bool,
        metadata_json: dict[str, Any],
        snapshot_json: dict[str, Any],
        max_storage_bytes: int | None = None,
        max_user_storage_bytes: int | None = None,
    ) -> dict[str, Any]:
        now = self._now()
        with self._tx() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(hashtext('thermosim_storage_quota'))")
            cur.execute("SELECT * FROM jobs WHERE simulation_id = %s FOR UPDATE", (simulation_id,))
            row = cur.fetchone()
            pre = self._classify_complete_preconditions(
                row,
                simulation_id=simulation_id,
                worker_id=worker_id,
                attempt=attempt,
                object_key=object_key,
                result_sha256=result_sha256,
                result_bytes=result_bytes,
            )
            if pre == "idempotent":
                return dict(row)
            if pre == "cancel":
                err_json = self._CANCELLED_PRIOR_COMMIT_ERR_JSON
                cur.execute(
                    """
                    UPDATE jobs
                    SET status = 'cancelled', stage = 'cancelled', completed_at_utc = %s,
                        validation_status = 'fail', validation_label = 'Not Validated (Execution Cancelled)',
                        scientifically_validated = FALSE, error_json = %s::jsonb
                    WHERE simulation_id = %s
                    """,
                    (now, err_json, simulation_id),
                )
                cur.execute("UPDATE workers SET active_job_id = NULL WHERE worker_id = %s AND active_job_id = %s", (worker_id, simulation_id))
                # Do not roll back the cancellation state update before returning 409
                cur.connection.commit()
                raise BackendError(409, "simulation_cancelled", "Simulation cancelled before completion commit.")
            if max_storage_bytes is not None or max_user_storage_bytes is not None:
                ok_q, msg_q, usage_q = self._check_storage_quota_cur(
                    cur,
                    owner_sub=str(row["owner_sub"]),
                    add_bytes=int(result_bytes),
                    max_storage_bytes=max_storage_bytes,
                    max_user_storage_bytes=max_user_storage_bytes,
                    exclude_simulation_id=simulation_id,
                    at_cap_reject=False,
                )
                if not ok_q:
                    cur.execute(
                        "UPDATE jobs SET reserved_upload_bytes = GREATEST(reserved_upload_bytes, %s) WHERE simulation_id = %s",
                        (int(result_bytes), simulation_id),
                    )
                    cur.connection.commit()
                    raise self._quota_exceeded_error(msg_q, usage_q, int(result_bytes))
            cur.execute(
                """
                UPDATE jobs
                SET status = 'completed', stage = 'completed', completed_at_utc = %s,
                    execution_time_s = %s, validation_status = %s, validation_label = %s,
                    scientifically_validated = %s, metadata_json = %s::jsonb,
                    snapshot_json = %s::jsonb, result_object_key = %s, result_sha256 = %s,
                    result_bytes = %s, reserved_upload_bytes = 0, error_json = NULL
                WHERE simulation_id = %s
                RETURNING *
                """,
                (
                    now,
                    float(execution_time_s),
                    validation_status,
                    validation_label,
                    bool(scientifically_validated),
                    json.dumps(metadata_json),
                    json.dumps(snapshot_json),
                    object_key,
                    result_sha256,
                    int(result_bytes),
                    simulation_id,
                ),
            )
            updated = dict(cur.fetchone())
            cur.execute("UPDATE workers SET active_job_id = NULL WHERE worker_id = %s AND active_job_id = %s", (worker_id, simulation_id))
            self._audit(cur, "worker", worker_id, "job_completed", simulation_id, "completed", {"attempt": attempt, "result_bytes": result_bytes})
            return updated

    def fail_job(
        self,
        *,
        simulation_id: str,
        worker_id: str,
        attempt: int,
        error_code: str,
        error_message: str,
        execution_time_s: float | None,
        cancelled: bool = False,
        clear_object_key: bool = True,
    ) -> dict[str, Any]:
        now = self._now()
        with self._tx() as cur:
            cur.execute("SELECT * FROM jobs WHERE simulation_id = %s FOR UPDATE", (simulation_id,))
            row = cur.fetchone()
            status, val_label, err_json, new_obj_key, new_reserved = self._resolve_fail_transition(
                row,
                simulation_id=simulation_id,
                worker_id=worker_id,
                attempt=attempt,
                error_code=error_code,
                error_message=error_message,
                cancelled=cancelled,
                clear_object_key=clear_object_key,
            )
            cur.execute(
                """
                UPDATE jobs
                SET status = %s, stage = %s, completed_at_utc = %s,
                    execution_time_s = %s, validation_status = 'fail',
                    validation_label = %s, scientifically_validated = FALSE,
                    result_object_key = %s, reserved_upload_bytes = %s, error_json = %s::jsonb
                WHERE simulation_id = %s
                RETURNING *
                """,
                (status, status, now, execution_time_s, val_label, new_obj_key, new_reserved, err_json, simulation_id),
            )
            updated = dict(cur.fetchone())
            cur.execute("UPDATE workers SET active_job_id = NULL WHERE worker_id = %s AND active_job_id = %s", (worker_id, simulation_id))
            self._audit(cur, "worker", worker_id, "job_failed", simulation_id, status, {"code": error_code})
            return updated

    def clear_leftover_object_key(self, simulation_id: str, object_key: str) -> None:
        with self._tx() as cur:
            cur.execute(
                """
                UPDATE jobs
                SET result_object_key = NULL, reserved_upload_bytes = 0
                WHERE simulation_id = %s
                  AND status NOT IN ('completed', 'uploading')
                  AND result_object_key = %s
                """,
                (simulation_id, object_key),
            )

    def reap_expired(self) -> dict[str, Any]:
        now = self._now()
        requeued = 0
        failed_lost = 0
        cancelled = 0
        with self._tx() as cur:
            cur.execute("DELETE FROM worker_nonces WHERE expires_at < %s", (now,))
            nonces_purged = max(0, int(cur.rowcount))
            cur.execute(
                """
                SELECT * FROM jobs
                WHERE status IN ('claimed', 'running', 'uploading')
                  AND lease_expires_at < %s
                FOR UPDATE
                """,
                (now,),
            )
            expired = [dict(r) for r in cur.fetchall()]
            for row in expired:
                sid = row["simulation_id"]
                wid = row["claimed_by_worker_id"]
                if row["cancel_requested_at"] is not None:
                    err_json = json.dumps({"code": "simulation_cancelled", "message": "Simulation cancelled while worker lease expired."})
                    cur.execute(
                        """
                        UPDATE jobs
                        SET status = 'cancelled', stage = 'cancelled', completed_at_utc = %s,
                            validation_status = 'fail', validation_label = 'Not Validated (Execution Cancelled)',
                            scientifically_validated = FALSE, error_json = %s::jsonb
                        WHERE simulation_id = %s
                        """,
                        (now, err_json, sid),
                    )
                    cancelled += 1
                elif int(row["attempt"]) < int(row["max_attempts"]):
                    cur.execute(
                        """
                        UPDATE jobs
                        SET status = 'queued', stage = 'queued', claimed_by_worker_id = %s,
                            lease_expires_at = NULL, heartbeat_at = %s
                        WHERE simulation_id = %s
                        """,
                        (wid if wid == SERVER_WORKER_ID else None, now, sid),
                    )
                    requeued += 1
                    self._audit(cur, "system", "reaper", "lease_requeued", sid, "queued", {"attempt": row["attempt"]})
                else:
                    err_json = json.dumps({"code": "worker_lost", "message": _SERVER_LOST_MESSAGE if wid == SERVER_WORKER_ID else _WORKER_LOST_MESSAGE})
                    cur.execute(
                        """
                        UPDATE jobs
                        SET status = 'failed', stage = 'worker_lost', completed_at_utc = %s,
                            validation_status = 'fail', validation_label = 'Not Validated (Execution Failed)',
                            scientifically_validated = FALSE, error_json = %s::jsonb
                        WHERE simulation_id = %s
                        """,
                        (now, err_json, sid),
                    )
                    failed_lost += 1
                    self._audit(cur, "system", "reaper", "lease_expired", sid, "failed", {"worker_id": wid})
                if wid:
                    cur.execute("UPDATE workers SET active_job_id = NULL WHERE worker_id = %s AND active_job_id = %s", (wid, sid))
            # A run no workstation has taken: it would hold one of its owner's slots for ever. A requeued run waits from its requeue (heartbeat_at).
            cur.execute(
                """
                UPDATE jobs
                SET status = 'failed', stage = 'queue_expired', completed_at_utc = %s,
                    validation_status = 'fail', validation_label = 'Not Validated (Execution Failed)',
                    scientifically_validated = FALSE, error_json = %s::jsonb
                WHERE status = 'queued' AND claimed_by_worker_id IS NULL
                  AND GREATEST(created_at_utc, heartbeat_at) < %s
                RETURNING simulation_id
                """,
                (now, json.dumps({"code": "queue_expired", "message": _QUEUE_EXPIRED_MESSAGE}), now - _QUEUE_MAX_AGE),
            )
            for row in cur.fetchall():
                failed_lost += 1
                self._audit(cur, "system", "reaper", "queue_expired", row["simulation_id"], "failed", {})
            # Uploads whose run did not complete. The row keeps the name, and the space it holds, until the file is gone.
            cur.execute(
                f"""
                SELECT simulation_id, result_object_key FROM jobs
                WHERE result_object_key IS NOT NULL AND status NOT IN ('completed', 'uploading')
                  AND results_expired = FALSE
                ORDER BY random() LIMIT {_LEFTOVERS_PER_PASS}
                """
            )
            leftovers = [(str(row["simulation_id"]), str(row["result_object_key"])) for row in cur.fetchall()]
        return {
            "nonces_purged": nonces_purged,
            "requeued": requeued,
            "failed_lost": failed_lost,
            "cancelled": cancelled,
            "leftover_objects": leftovers,
        }

    def list_audit_events(self, *, target_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        with self._tx() as cur:
            if target_id:
                cur.execute("SELECT * FROM audit_log WHERE target_id = %s ORDER BY id DESC LIMIT %s", (target_id, int(limit)))
            else:
                cur.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT %s", (int(limit),))
            return [dict(r) for r in cur.fetchall()]


def _summarize_fleet(
    rows: list[dict[str, Any]],
    *,
    now: datetime,
    stale_after_s: float,
    offline_after_s: float,
) -> dict[str, Any]:
    online_workers = 0
    stale_workers = 0
    cuda_available = False
    checkpoints_valid = False
    gpu_name: str | None = None
    vram_total_mb: int | None = None

    for row in rows:
        if row.get("worker_id") == SERVER_WORKER_ID:
            continue  # the API's own solver must never make the GPU worker look online
        hb = row.get("last_heartbeat_at")
        if isinstance(hb, str):
            hb = _parse_iso(hb)
        if hb is None:
            continue
        age_s = max(0.0, (now - hb).total_seconds())
        if age_s <= offline_after_s:
            if age_s <= stale_after_s:
                online_workers += 1
            else:
                stale_workers += 1
            if bool(row.get("cuda_available")):
                cuda_available = True
                if gpu_name is None:
                    gpu_name = row.get("gpu_name")
                    vram_total_mb = row.get("vram_total_mb")
            if bool(row.get("checkpoints_valid")):
                checkpoints_valid = True

    if online_workers > 0:
        fleet_status = "online"
    elif stale_workers > 0:
        fleet_status = "stale"
    else:
        fleet_status = "offline"

    return {
        "worker_status": fleet_status,
        "active_workers": online_workers + stale_workers,
        "online_workers": online_workers,
        "stale_workers": stale_workers,
        "worker_cuda_available": cuda_available,
        "worker_gpu_name": gpu_name,
        "worker_vram_total_mb": vram_total_mb,
        "checkpoints_valid": checkpoints_valid,
    }


class SQLiteHybridRepository(_BaseHybridRepository):
    """Thread-safe SQLite relational repository implementing exact Postgres SCHEMA_VERSION=2 semantics for local/CI tests."""

    def __init__(
        self,
        db_path: Path | str = ":memory:",
        *,
        now_fn: Callable[[], datetime] | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._now = now_fn or _utc_now
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False, timeout=30.0)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS workers (
                worker_id          TEXT PRIMARY KEY,
                display_name       TEXT NOT NULL,
                public_key_pem     TEXT NOT NULL,
                status             TEXT NOT NULL CHECK (status IN ('pending', 'active', 'revoked')),
                cuda_available     INTEGER NOT NULL DEFAULT 0,
                gpu_name           TEXT,
                vram_total_mb      INTEGER,
                checkpoint_hashes  TEXT NOT NULL DEFAULT '{}',
                checkpoints_valid  INTEGER NOT NULL DEFAULT 0,
                last_heartbeat_at  TEXT,
                active_job_id      TEXT,
                created_at_utc     TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS jobs (
                seq                      INTEGER PRIMARY KEY AUTOINCREMENT,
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
                lease_expires_at         TEXT,
                heartbeat_at             TEXT,
                cancel_requested_at      TEXT,
                created_at_utc           TEXT NOT NULL,
                started_at_utc           TEXT,
                completed_at_utc         TEXT,
                execution_time_s         REAL,
                error_json               TEXT,
                validation_status        TEXT NOT NULL,
                validation_label         TEXT NOT NULL,
                scientifically_validated INTEGER NOT NULL DEFAULT 0,
                is_canonical             INTEGER NOT NULL DEFAULT 0,
                request_json             TEXT NOT NULL,
                metadata_json            TEXT,
                snapshot_json            TEXT,
                result_object_key        TEXT,
                result_sha256            TEXT,
                result_bytes             INTEGER,
                results_expired          INTEGER NOT NULL DEFAULT 0,
                reserved_upload_bytes    INTEGER NOT NULL DEFAULT 0 CHECK (reserved_upload_bytes >= 0),
                deletion_requested_at    TEXT
            );
            CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_owner_idempotency
                ON jobs (owner_sub, idempotency_key)
                WHERE idempotency_key IS NOT NULL;
            CREATE TABLE IF NOT EXISTS worker_nonces (
                worker_id   TEXT NOT NULL REFERENCES workers(worker_id) ON DELETE CASCADE,
                nonce       TEXT NOT NULL,
                expires_at  TEXT NOT NULL,
                PRIMARY KEY (worker_id, nonce)
            );
            CREATE TABLE IF NOT EXISTS audit_log (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                occurred_at   TEXT NOT NULL,
                actor_type    TEXT NOT NULL CHECK (actor_type IN ('user', 'worker', 'system')),
                actor_id      TEXT NOT NULL,
                action        TEXT NOT NULL,
                target_id     TEXT,
                source_ip     TEXT,
                outcome       TEXT NOT NULL,
                details_json  TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_audit_log_deleted_target_actor
                ON audit_log (target_id, actor_id)
                WHERE action = 'simulation_deleted';
            """
        )
        existing_cols = {r[1] for r in self._conn.execute("PRAGMA table_info(jobs)").fetchall()}
        if "reserved_upload_bytes" not in existing_cols:
            self._conn.execute(
                "ALTER TABLE jobs ADD COLUMN reserved_upload_bytes INTEGER NOT NULL DEFAULT 0 CHECK (reserved_upload_bytes >= 0)"
            )
        if "deletion_requested_at" not in existing_cols:
            self._conn.execute("ALTER TABLE jobs ADD COLUMN deletion_requested_at TEXT")
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def count_jobs(self) -> tuple[int, int]:
        """(queued, active) across all owners, for /api/health."""
        with self._lock:
            queued, active = self._conn.execute("SELECT SUM(status = 'queued'), SUM(status IN ('claimed', 'running', 'uploading')) FROM jobs").fetchone()
        return int(queued or 0), int(active or 0)

    def ping(self) -> bool:
        try:
            with self._lock:
                self._conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error:
            return False

    @staticmethod
    def _decode_job(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        d = dict(row)
        d["scientifically_validated"] = bool(d["scientifically_validated"])
        d["is_canonical"] = bool(d["is_canonical"])
        d["results_expired"] = bool(d["results_expired"])
        for jfield in ("request_json", "metadata_json", "snapshot_json", "error_json"):
            if isinstance(d.get(jfield), str):
                d[jfield] = json.loads(d[jfield])
        return d

    @staticmethod
    def _decode_worker(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        d = dict(row)
        d["cuda_available"] = bool(d["cuda_available"])
        d["checkpoints_valid"] = bool(d["checkpoints_valid"])
        if isinstance(d.get("checkpoint_hashes"), str):
            d["checkpoint_hashes"] = json.loads(d["checkpoint_hashes"])
        return d

    def _audit(self, actor_type: str, actor_id: str, action: str, target_id: str | None, outcome: str, details: dict[str, Any] | None = None) -> None:
        self._conn.execute(
            "INSERT INTO audit_log (occurred_at, actor_type, actor_id, action, target_id, outcome, details_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (_iso_utc(self._now()), actor_type, actor_id, action, target_id, outcome, json.dumps(details or {})),
        )

    def register_worker(
        self,
        *,
        worker_id: str,
        display_name: str,
        public_key_pem: str,
        initial_status: str = "pending",
    ) -> dict[str, Any]:
        self._validate_worker_status(initial_status)
        now_s = _iso_utc(self._now())
        with self._lock:
            with self._conn:
                self._conn.execute(
                    """
                    INSERT INTO workers (worker_id, display_name, public_key_pem, status, created_at_utc)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(worker_id) DO UPDATE SET
                        display_name = excluded.display_name,
                        public_key_pem = excluded.public_key_pem,
                        status = CASE WHEN workers.status = 'revoked' THEN 'revoked'
                                      WHEN workers.public_key_pem <> excluded.public_key_pem
                                      THEN 'pending' ELSE workers.status END
                    """,
                    (worker_id, display_name, public_key_pem, initial_status, now_s),
                )
                row = self._decode_worker(self._conn.execute("SELECT * FROM workers WHERE worker_id = ?", (worker_id,)).fetchone())
                assert row is not None
                self._audit("system", "control_plane", "worker_registered", worker_id, "ok", {"status": row["status"]})
                return row

    def set_worker_status(self, worker_id: str, status: str, actor_id: str = "operator") -> dict[str, Any]:
        self._validate_worker_status(status)
        with self._lock:
            with self._conn:
                cur = self._conn.execute("UPDATE workers SET status = ? WHERE worker_id = ?", (status, worker_id))
                if cur.rowcount == 0:
                    raise BackendError(404, "worker_unknown", f"Unknown worker '{worker_id}'.")
                row = self._decode_worker(self._conn.execute("SELECT * FROM workers WHERE worker_id = ?", (worker_id,)).fetchone())
                self._audit("system" if actor_id == "operator" else "user", actor_id, "worker_status_changed", worker_id, status, {})
                assert row is not None
                return row

    def get_worker(self, worker_id: str) -> dict[str, Any] | None:
        with self._lock:
            return self._decode_worker(self._conn.execute("SELECT * FROM workers WHERE worker_id = ?", (worker_id,)).fetchone())

    def consume_worker_nonce(self, worker_id: str, nonce: str, ttl_s: int = 90) -> bool:
        exp_s = _iso_utc(self._now() + timedelta(seconds=max(1, int(ttl_s))))
        with self._lock:
            with self._conn:
                cur = self._conn.execute(
                    "INSERT OR IGNORE INTO worker_nonces (worker_id, nonce, expires_at) VALUES (?, ?, ?)",
                    (worker_id, nonce, exp_s),
                )
                return cur.rowcount == 1

    def record_heartbeat(
        self,
        *,
        worker_id: str,
        cuda_available: bool,
        gpu_name: str | None,
        vram_total_mb: int | None,
        checkpoint_hashes: dict[str, str],
        checkpoints_valid: bool,
        active_job_id: str | None,
        active_attempt: int | None,
        stage: str,
        lease_s: float = 30.0,
    ) -> dict[str, Any]:
        now = self._now()
        now_s = _iso_utc(now)
        lease_s_str = _iso_utc(now + timedelta(seconds=float(lease_s)))
        with self._lock:
            with self._conn:
                cur = self._conn.execute(
                    """
                    UPDATE workers
                    SET cuda_available = ?, gpu_name = ?, vram_total_mb = ?, checkpoint_hashes = ?,
                        checkpoints_valid = ?, last_heartbeat_at = ?, active_job_id = ?
                    WHERE worker_id = ? AND status = 'active'
                    """,
                    (
                        int(bool(cuda_available)),
                        gpu_name,
                        vram_total_mb,
                        json.dumps(checkpoint_hashes),
                        int(bool(checkpoints_valid)),
                        now_s,
                        active_job_id,
                        worker_id,
                    ),
                )
                if cur.rowcount == 0:
                    raise BackendError(403, "worker_not_active", f"Worker '{worker_id}' is not active.")
                cancel_requested = False
                if active_job_id and active_attempt is not None:
                    self._conn.execute(
                        """
                        UPDATE jobs
                        SET status = CASE WHEN status = 'claimed' THEN 'running' ELSE status END,
                            stage = ?,
                            lease_expires_at = ?,
                            heartbeat_at = ?
                        WHERE simulation_id = ?
                          AND claimed_by_worker_id = ?
                          AND attempt = ?
                          AND status IN ('claimed', 'running', 'uploading')
                        """,
                        (stage, lease_s_str, now_s, active_job_id, worker_id, int(active_attempt)),
                    )
                    jrow = self._conn.execute("SELECT cancel_requested_at FROM jobs WHERE simulation_id = ?", (active_job_id,)).fetchone()
                    if jrow is not None and jrow["cancel_requested_at"] is not None:
                        cancel_requested = True
                return {"cancel_requested": cancel_requested, "checkpoints_valid": bool(checkpoints_valid)}

    def get_worker_fleet_status(
        self,
        *,
        stale_after_s: float = 20.0,
        offline_after_s: float = 60.0,
    ) -> dict[str, Any]:
        now = self._now()
        with self._lock:
            rows = [
                self._decode_worker(r)
                for r in self._conn.execute("SELECT * FROM workers WHERE status = 'active' ORDER BY last_heartbeat_at DESC").fetchall()
            ]
        return _summarize_fleet([r for r in rows if r is not None], now=now, stale_after_s=stale_after_s, offline_after_s=offline_after_s)

    def _storage_usage_unlocked(self, *, owner_sub: str | None = None, exclude_simulation_id: str | None = None) -> dict[str, int]:
        extra, params = self._storage_filter_clause("?", owner_sub=owner_sub, exclude_simulation_id=exclude_simulation_id)
        row = self._conn.execute(
            f"""
            SELECT
                COALESCE(SUM(CASE WHEN status = 'completed' AND results_expired = 0 AND result_object_key IS NOT NULL THEN COALESCE(result_bytes, 0) ELSE 0 END), 0),
                COALESCE(SUM(CASE
                    WHEN status IN ('queued', 'claimed', 'running', 'uploading') THEN COALESCE(reserved_upload_bytes, 0)
                    WHEN status IN ('failed', 'cancelled') AND results_expired = 0 AND result_object_key IS NOT NULL
                        THEN MAX(COALESCE(result_bytes, 0), COALESCE(reserved_upload_bytes, 0))
                    ELSE 0
                END), 0)
            FROM jobs
            WHERE 1 = 1{extra}
            """,
            params,
        ).fetchone()
        committed = int(row[0] or 0)
        reserved = int(row[1] or 0)
        return {"committed_bytes": committed, "reserved_bytes": reserved, "total_bytes": committed + reserved}

    def get_storage_usage(self, *, owner_sub: str | None = None) -> dict[str, int]:
        with self._lock:
            return self._storage_usage_unlocked(owner_sub=owner_sub)

    def _check_storage_quota_unlocked(
        self,
        *,
        owner_sub: str,
        add_bytes: int,
        max_storage_bytes: int | None,
        max_user_storage_bytes: int | None,
        exclude_simulation_id: str | None = None,
        at_cap_reject: bool = False,
    ) -> tuple[bool, str | None, dict[str, int]]:
        return self._evaluate_storage_quota(
            lambda owner: self._storage_usage_unlocked(owner_sub=owner, exclude_simulation_id=exclude_simulation_id),
            owner_sub=owner_sub,
            add_bytes=add_bytes,
            max_storage_bytes=max_storage_bytes,
            max_user_storage_bytes=max_user_storage_bytes,
            at_cap_reject=at_cap_reject,
        )

    def enqueue_job(
        self,
        *,
        simulation_id: str,
        owner_sub: str,
        idempotency_key: str | None,
        is_canonical: bool,
        request_json: dict[str, Any],
        max_user_active: int = 4,
        max_global_active: int = 16,
        max_attempts: int = 2,
        max_storage_bytes: int | None = None,
        max_user_storage_bytes: int | None = None,
        assigned_worker_id: str | None = None,
    ) -> tuple[dict[str, Any], bool]:
        now_s = _iso_utc(self._now())
        with self._lock:
            with self._conn:
                if idempotency_key:
                    existing = self._decode_job(
                        self._conn.execute("SELECT * FROM jobs WHERE owner_sub = ? AND idempotency_key = ?", (owner_sub, idempotency_key)).fetchone()
                    )
                    if existing is not None:
                        return existing, False
                g_cnt = int(
                    self._conn.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('queued', 'claimed', 'running', 'uploading')").fetchone()[0]
                )
                if g_cnt >= int(max_global_active):
                    raise BackendError(429, "queue_full", f"Global queue limit ({max_global_active}) reached.")
                u_cnt = int(
                    self._conn.execute(
                        "SELECT COUNT(*) FROM jobs WHERE owner_sub = ? AND status IN ('queued', 'claimed', 'running', 'uploading')",
                        (owner_sub,),
                    ).fetchone()[0]
                )
                if u_cnt >= int(max_user_active):
                    raise BackendError(429, "user_quota_exceeded", f"Per-user active job quota ({max_user_active}) reached.")
                ok_q, msg_q, usage_q = self._check_storage_quota_unlocked(
                    owner_sub=owner_sub,
                    add_bytes=0,
                    max_storage_bytes=max_storage_bytes,
                    max_user_storage_bytes=max_user_storage_bytes,
                    at_cap_reject=True,
                )
                if not ok_q:
                    raise BackendError(
                        507,
                        "storage_quota_exceeded",
                        msg_q or "Storage quota exceeded.",
                        details={"used_bytes": usage_q.get("total_bytes", 0)},
                    )
                self._conn.execute(
                    """
                    INSERT INTO jobs (
                        simulation_id, owner_sub, idempotency_key, status, stage, attempt, max_attempts,
                        created_at_utc, validation_status, validation_label, scientifically_validated,
                        is_canonical, request_json, claimed_by_worker_id
                    )
                    VALUES (?, ?, ?, 'queued', 'queued', 0, ?, ?, 'pending', 'Pending Execution Completion', 0, ?, ?, ?)
                    """,
                    (simulation_id, owner_sub, idempotency_key, int(max_attempts), now_s, int(bool(is_canonical)), json.dumps(request_json), assigned_worker_id),
                )
                self._audit("user", owner_sub, "job_enqueued", simulation_id, "queued", {"is_canonical": is_canonical})
                row = self._decode_job(self._conn.execute("SELECT * FROM jobs WHERE simulation_id = ?", (simulation_id,)).fetchone())
                assert row is not None
                return row, True

    def claim_next_job(self, worker_id: str, *, lease_s: float = 30.0) -> dict[str, Any] | None:
        now = self._now()
        now_s = _iso_utc(now)
        lease_s_str = _iso_utc(now + timedelta(seconds=float(lease_s)))
        with self._lock:
            with self._conn:
                w = self._conn.execute("SELECT status, checkpoints_valid FROM workers WHERE worker_id = ?", (worker_id,)).fetchone()
                if w is None or w["status"] != "active":
                    raise BackendError(403, "worker_not_active", f"Worker '{worker_id}' is not active.")
                ckpt_ok = bool(w["checkpoints_valid"])
                is_server = worker_id == SERVER_WORKER_ID
                if is_server and self._conn.execute(
                    "SELECT 1 FROM jobs WHERE claimed_by_worker_id = ? AND status IN ('claimed', 'running', 'uploading') LIMIT 1", (worker_id,)
                ).fetchone():
                    return None
                candidates = self._conn.execute(
                    "SELECT * FROM jobs WHERE status = 'queued' AND claimed_by_worker_id IS ? AND cancel_requested_at IS NULL "
                    "AND attempt < max_attempts ORDER BY seq ASC",
                    (worker_id if is_server else None,),
                ).fetchall()
                chosen: sqlite3.Row | None = None
                for cand in candidates:
                    req = json.loads(cand["request_json"])
                    if req.get("execution_mode") == "pinn_pretrained" and not ckpt_ok:
                        continue
                    chosen = cand
                    break
                if chosen is None:
                    return None
                sid = chosen["simulation_id"]
                new_attempt = int(chosen["attempt"]) + 1
                self._conn.execute(
                    """
                    UPDATE jobs
                    SET status = 'claimed', stage = 'claimed', claimed_by_worker_id = ?,
                        attempt = ?, lease_expires_at = ?, heartbeat_at = ?,
                        started_at_utc = COALESCE(started_at_utc, ?)
                    WHERE simulation_id = ? AND status = 'queued'
                    """,
                    (worker_id, new_attempt, lease_s_str, now_s, now_s, sid),
                )
                self._conn.execute("UPDATE workers SET active_job_id = ? WHERE worker_id = ?", (sid, worker_id))
                self._audit("worker", worker_id, "job_claimed", sid, "claimed", {"attempt": new_attempt})
                return self._decode_job(self._conn.execute("SELECT * FROM jobs WHERE simulation_id = ?", (sid,)).fetchone())

    def get_job_for_worker(self, simulation_id: str, worker_id: str) -> dict[str, Any] | None:
        with self._lock:
            return self._decode_job(
                self._conn.execute(
                    "SELECT * FROM jobs WHERE simulation_id = ? AND claimed_by_worker_id = ?",
                    (simulation_id, worker_id),
                ).fetchone()
            )

    def get_job_for_owner(self, simulation_id: str, owner_sub: str) -> dict[str, Any] | None:
        with self._lock:
            return self._decode_job(
                self._conn.execute("SELECT * FROM jobs WHERE simulation_id = ? AND owner_sub = ?", (simulation_id, owner_sub)).fetchone()
            )

    def list_jobs_for_owner(self, owner_sub: str, *, limit: int = 25, offset: int = 0) -> tuple[list[dict[str, Any]], int]:
        with self._lock:
            total = int(self._conn.execute("SELECT COUNT(*) FROM jobs WHERE owner_sub = ?", (owner_sub,)).fetchone()[0])
            rows = [
                self._decode_job(r)
                for r in self._conn.execute(
                    "SELECT * FROM jobs WHERE owner_sub = ? ORDER BY seq DESC LIMIT ? OFFSET ?",
                    (owner_sub, int(limit), int(offset)),
                ).fetchall()
            ]
            return [r for r in rows if r is not None], total

    def request_cancel(self, simulation_id: str, owner_sub: str) -> dict[str, Any]:
        now_s = _iso_utc(self._now())
        with self._lock:
            with self._conn:
                row = self._decode_job(
                    self._conn.execute("SELECT * FROM jobs WHERE simulation_id = ? AND owner_sub = ?", (simulation_id, owner_sub)).fetchone()
                )
                if row is None:
                    raise BackendError(404, "simulation_not_found", f"Unknown simulation_id '{simulation_id}'.")
                st = row["status"]
                if st == "queued":
                    err_json = self._CANCELLED_BY_USER_ERR_JSON
                    self._conn.execute(
                        """
                        UPDATE jobs
                        SET status = 'cancelled', stage = 'cancelled', cancel_requested_at = ?,
                            completed_at_utc = ?, validation_status = 'fail',
                            validation_label = 'Not Validated (Execution Cancelled)',
                            scientifically_validated = 0, error_json = ?
                        WHERE simulation_id = ?
                        """,
                        (now_s, now_s, err_json, simulation_id),
                    )
                elif st in ("claimed", "running", "uploading"):
                    self._conn.execute(
                        "UPDATE jobs SET cancel_requested_at = COALESCE(cancel_requested_at, ?) WHERE simulation_id = ?",
                        (now_s, simulation_id),
                    )
                updated = self._decode_job(self._conn.execute("SELECT * FROM jobs WHERE simulation_id = ?", (simulation_id,)).fetchone())
                assert updated is not None
                self._audit("user", owner_sub, "cancel_requested", simulation_id, updated["status"], {})
                return updated

    def begin_delete_job(self, simulation_id: str, owner_sub: str) -> dict[str, Any]:
        now_s = _iso_utc(self._now())
        with self._lock:
            with self._conn:
                row = self._decode_job(self._conn.execute("SELECT * FROM jobs WHERE simulation_id = ?", (simulation_id,)).fetchone())
                if row is None:
                    prior = self._conn.execute(
                        "SELECT 1 FROM audit_log WHERE action = 'simulation_deleted' AND target_id = ? AND actor_id = ? LIMIT 1",
                        (simulation_id, owner_sub),
                    ).fetchone()
                    if prior is not None:
                        return {"already_deleted": True, "object_key": None, "result_bytes": 0}
                    raise BackendError(404, "simulation_not_found", f"Unknown simulation_id '{simulation_id}'.")
                self._validate_begin_delete(row, simulation_id=simulation_id, owner_sub=owner_sub)
                newly_marked = row.get("deletion_requested_at") is None
                self._conn.execute(
                    "UPDATE jobs SET deletion_requested_at = COALESCE(deletion_requested_at, ?) WHERE simulation_id = ? AND owner_sub = ?",
                    (now_s, simulation_id, owner_sub),
                )
                updated = self._decode_job(self._conn.execute("SELECT * FROM jobs WHERE simulation_id = ?", (simulation_id,)).fetchone())
                assert updated is not None
                if newly_marked:
                    self._audit("user", owner_sub, "deletion_requested", simulation_id, "pending", {"result_bytes": int(updated.get("result_bytes") or 0)})
                return {
                    "already_deleted": False,
                    "row": updated,
                    "object_key": updated.get("result_object_key"),
                    "result_bytes": int(updated.get("result_bytes") or 0),
                }

    def finalize_delete_job(self, simulation_id: str, owner_sub: str, *, artifact_deleted: bool) -> dict[str, Any]:
        with self._lock:
            with self._conn:
                row = self._decode_job(
                    self._conn.execute("SELECT * FROM jobs WHERE simulation_id = ? AND owner_sub = ?", (simulation_id, owner_sub)).fetchone()
                )
                if row is None:
                    prior = self._conn.execute(
                        "SELECT 1 FROM audit_log WHERE action = 'simulation_deleted' AND target_id = ? AND actor_id = ? LIMIT 1",
                        (simulation_id, owner_sub),
                    ).fetchone()
                    if prior is not None:
                        return {"already_deleted": True, "artifact_deleted": False, "freed_bytes": 0}
                    raise BackendError(404, "simulation_not_found", f"Unknown simulation_id '{simulation_id}'.")
                freed = self._compute_freed_bytes(row)
                self._conn.execute("DELETE FROM jobs WHERE simulation_id = ? AND owner_sub = ?", (simulation_id, owner_sub))
                self._audit(
                    "user",
                    owner_sub,
                    "simulation_deleted",
                    simulation_id,
                    "deleted",
                    {"artifact_deleted": bool(artifact_deleted), "freed_bytes": freed},
                )
                return {"already_deleted": False, "artifact_deleted": bool(artifact_deleted), "freed_bytes": freed}

    def mark_uploading(
        self,
        *,
        simulation_id: str,
        worker_id: str,
        attempt: int,
        object_key: str,
        lease_s: float = 30.0,
        reserved_bytes: int | None = None,
        max_storage_bytes: int | None = None,
        max_user_storage_bytes: int | None = None,
    ) -> dict[str, Any]:
        now = self._now()
        now_s = _iso_utc(now)
        lease_s_str = _iso_utc(now + timedelta(seconds=float(lease_s)))
        if reserved_bytes is not None and int(reserved_bytes) < 0:
            raise ValueError("reserved_bytes must be >= 0.")
        with self._lock:
            with self._conn:
                row = self._decode_job(self._conn.execute("SELECT * FROM jobs WHERE simulation_id = ?", (simulation_id,)).fetchone())
                reserve_val = self._validate_mark_uploading(
                    row,
                    simulation_id=simulation_id,
                    worker_id=worker_id,
                    attempt=attempt,
                    object_key=object_key,
                    reserved_bytes=reserved_bytes,
                )
                if reserved_bytes is not None and (max_storage_bytes is not None or max_user_storage_bytes is not None):
                    ok_q, msg_q, usage_q = self._check_storage_quota_unlocked(
                        owner_sub=str(row["owner_sub"]),
                        add_bytes=reserve_val,
                        max_storage_bytes=max_storage_bytes,
                        max_user_storage_bytes=max_user_storage_bytes,
                        exclude_simulation_id=simulation_id,
                        at_cap_reject=False,
                    )
                    if not ok_q:
                        self._conn.execute(
                            "UPDATE jobs SET reserved_upload_bytes = 0 WHERE simulation_id = ? AND result_object_key IS NULL",
                            (simulation_id,),
                        )
                        self._conn.commit()
                        raise self._quota_exceeded_error(msg_q, usage_q, reserve_val)
                self._conn.execute(
                    """
                    UPDATE jobs
                    SET status = 'uploading', stage = 'uploading', lease_expires_at = ?,
                        heartbeat_at = ?, result_object_key = ?, reserved_upload_bytes = ?
                    WHERE simulation_id = ?
                    """,
                    (lease_s_str, now_s, object_key, reserve_val, simulation_id),
                )
                updated = self._decode_job(self._conn.execute("SELECT * FROM jobs WHERE simulation_id = ?", (simulation_id,)).fetchone())
                assert updated is not None
                return updated

    def release_upload_reservation(
        self,
        *,
        simulation_id: str,
        worker_id: str,
        attempt: int,
    ) -> None:
        with self._lock:
            with self._conn:
                self._conn.execute(
                    """
                    UPDATE jobs
                    SET reserved_upload_bytes = 0
                    WHERE simulation_id = ?
                      AND claimed_by_worker_id = ?
                      AND attempt = ?
                      AND status IN ('claimed', 'running', 'uploading')
                    """,
                    (simulation_id, worker_id, int(attempt)),
                )

    def complete_job(
        self,
        *,
        simulation_id: str,
        worker_id: str,
        attempt: int,
        object_key: str,
        result_sha256: str,
        result_bytes: int,
        execution_time_s: float,
        validation_status: str,
        validation_label: str,
        scientifically_validated: bool,
        metadata_json: dict[str, Any],
        snapshot_json: dict[str, Any],
        max_storage_bytes: int | None = None,
        max_user_storage_bytes: int | None = None,
    ) -> dict[str, Any]:
        now_s = _iso_utc(self._now())
        with self._lock:
            with self._conn:
                row = self._decode_job(self._conn.execute("SELECT * FROM jobs WHERE simulation_id = ?", (simulation_id,)).fetchone())
                pre = self._classify_complete_preconditions(
                    row,
                    simulation_id=simulation_id,
                    worker_id=worker_id,
                    attempt=attempt,
                    object_key=object_key,
                    result_sha256=result_sha256,
                    result_bytes=result_bytes,
                )
                if pre == "idempotent":
                    assert row is not None
                    return row
                if pre == "cancel":
                    err_json = self._CANCELLED_PRIOR_COMMIT_ERR_JSON
                    self._conn.execute(
                        """
                        UPDATE jobs
                        SET status = 'cancelled', stage = 'cancelled', completed_at_utc = ?,
                            validation_status = 'fail', validation_label = 'Not Validated (Execution Cancelled)',
                            scientifically_validated = 0, error_json = ?
                        WHERE simulation_id = ?
                        """,
                        (now_s, err_json, simulation_id),
                    )
                    self._conn.execute("UPDATE workers SET active_job_id = NULL WHERE worker_id = ? AND active_job_id = ?", (worker_id, simulation_id))
                    self._conn.commit()
                    raise BackendError(409, "simulation_cancelled", "Simulation cancelled before completion commit.")
                if max_storage_bytes is not None or max_user_storage_bytes is not None:
                    ok_q, msg_q, usage_q = self._check_storage_quota_unlocked(
                        owner_sub=str(row["owner_sub"]),
                        add_bytes=int(result_bytes),
                        max_storage_bytes=max_storage_bytes,
                        max_user_storage_bytes=max_user_storage_bytes,
                        exclude_simulation_id=simulation_id,
                        at_cap_reject=False,
                    )
                    if not ok_q:
                        self._conn.execute(
                            "UPDATE jobs SET reserved_upload_bytes = MAX(COALESCE(reserved_upload_bytes, 0), ?) WHERE simulation_id = ?",
                            (int(result_bytes), simulation_id),
                        )
                        self._conn.commit()
                        raise self._quota_exceeded_error(msg_q, usage_q, int(result_bytes))
                self._conn.execute(
                    """
                    UPDATE jobs
                    SET status = 'completed', stage = 'completed', completed_at_utc = ?,
                        execution_time_s = ?, validation_status = ?, validation_label = ?,
                        scientifically_validated = ?, metadata_json = ?, snapshot_json = ?,
                        result_object_key = ?, result_sha256 = ?, result_bytes = ?,
                        reserved_upload_bytes = 0, error_json = NULL
                    WHERE simulation_id = ?
                    """,
                    (
                        now_s,
                        float(execution_time_s),
                        validation_status,
                        validation_label,
                        int(bool(scientifically_validated)),
                        json.dumps(metadata_json),
                        json.dumps(snapshot_json),
                        object_key,
                        result_sha256,
                        int(result_bytes),
                        simulation_id,
                    ),
                )
                self._conn.execute("UPDATE workers SET active_job_id = NULL WHERE worker_id = ? AND active_job_id = ?", (worker_id, simulation_id))
                self._audit("worker", worker_id, "job_completed", simulation_id, "completed", {"attempt": attempt, "result_bytes": result_bytes})
                updated = self._decode_job(self._conn.execute("SELECT * FROM jobs WHERE simulation_id = ?", (simulation_id,)).fetchone())
                assert updated is not None
                return updated

    def fail_job(
        self,
        *,
        simulation_id: str,
        worker_id: str,
        attempt: int,
        error_code: str,
        error_message: str,
        execution_time_s: float | None,
        cancelled: bool = False,
        clear_object_key: bool = True,
    ) -> dict[str, Any]:
        now_s = _iso_utc(self._now())
        with self._lock:
            with self._conn:
                row = self._decode_job(self._conn.execute("SELECT * FROM jobs WHERE simulation_id = ?", (simulation_id,)).fetchone())
                status, val_label, err_json, new_obj_key, new_reserved = self._resolve_fail_transition(
                    row,
                    simulation_id=simulation_id,
                    worker_id=worker_id,
                    attempt=attempt,
                    error_code=error_code,
                    error_message=error_message,
                    cancelled=cancelled,
                    clear_object_key=clear_object_key,
                )
                self._conn.execute(
                    """
                    UPDATE jobs
                    SET status = ?, stage = ?, completed_at_utc = ?, execution_time_s = ?,
                        validation_status = 'fail', validation_label = ?, scientifically_validated = 0,
                        result_object_key = ?, reserved_upload_bytes = ?, error_json = ?
                    WHERE simulation_id = ?
                    """,
                    (status, status, now_s, execution_time_s, val_label, new_obj_key, new_reserved, err_json, simulation_id),
                )
                self._conn.execute("UPDATE workers SET active_job_id = NULL WHERE worker_id = ? AND active_job_id = ?", (worker_id, simulation_id))
                self._audit("worker", worker_id, "job_failed", simulation_id, status, {"code": error_code})
                updated = self._decode_job(self._conn.execute("SELECT * FROM jobs WHERE simulation_id = ?", (simulation_id,)).fetchone())
                assert updated is not None
                return updated

    def clear_leftover_object_key(self, simulation_id: str, object_key: str) -> None:
        with self._lock:
            with self._conn:
                self._conn.execute(
                    """
                    UPDATE jobs
                    SET result_object_key = NULL, reserved_upload_bytes = 0
                    WHERE simulation_id = ?
                      AND status NOT IN ('completed', 'uploading')
                      AND result_object_key = ?
                    """,
                    (simulation_id, object_key),
                )

    def reap_expired(self) -> dict[str, Any]:
        now = self._now()
        now_s = _iso_utc(now)
        requeued = 0
        failed_lost = 0
        cancelled = 0
        with self._lock:
            with self._conn:
                all_nonces = self._conn.execute("SELECT worker_id, nonce, expires_at FROM worker_nonces").fetchall()
                nonces_purged = 0
                for n in all_nonces:
                    exp_dt = _parse_iso(n["expires_at"])
                    if exp_dt is not None and exp_dt < now:
                        self._conn.execute("DELETE FROM worker_nonces WHERE worker_id = ? AND nonce = ?", (n["worker_id"], n["nonce"]))
                        nonces_purged += 1

                active_rows = self._conn.execute(
                    "SELECT * FROM jobs WHERE status IN ('claimed', 'running', 'uploading')"
                ).fetchall()
                for row in active_rows:
                    exp_dt = _parse_iso(row["lease_expires_at"])
                    if exp_dt is None or exp_dt >= now:
                        continue
                    sid = row["simulation_id"]
                    wid = row["claimed_by_worker_id"]
                    if row["cancel_requested_at"] is not None:
                        err_json = json.dumps({"code": "simulation_cancelled", "message": "Simulation cancelled while worker lease expired."})
                        self._conn.execute(
                            """
                            UPDATE jobs
                            SET status = 'cancelled', stage = 'cancelled', completed_at_utc = ?,
                                validation_status = 'fail', validation_label = 'Not Validated (Execution Cancelled)',
                                scientifically_validated = 0, error_json = ?
                            WHERE simulation_id = ?
                            """,
                            (now_s, err_json, sid),
                        )
                        cancelled += 1
                    elif int(row["attempt"]) < int(row["max_attempts"]):
                        self._conn.execute(
                            """
                            UPDATE jobs
                            SET status = 'queued', stage = 'queued', claimed_by_worker_id = ?,
                                lease_expires_at = NULL, heartbeat_at = ?
                            WHERE simulation_id = ?
                            """,
                            (wid if wid == SERVER_WORKER_ID else None, now_s, sid),
                        )
                        requeued += 1
                        self._audit("system", "reaper", "lease_requeued", sid, "queued", {"attempt": row["attempt"]})
                    else:
                        err_json = json.dumps({"code": "worker_lost", "message": _SERVER_LOST_MESSAGE if wid == SERVER_WORKER_ID else _WORKER_LOST_MESSAGE})
                        self._conn.execute(
                            """
                            UPDATE jobs
                            SET status = 'failed', stage = 'worker_lost', completed_at_utc = ?,
                                validation_status = 'fail', validation_label = 'Not Validated (Execution Failed)',
                                scientifically_validated = 0, error_json = ?
                            WHERE simulation_id = ?
                            """,
                            (now_s, err_json, sid),
                        )
                        failed_lost += 1
                        self._audit("system", "reaper", "lease_expired", sid, "failed", {"worker_id": wid})
                    if wid:
                        self._conn.execute("UPDATE workers SET active_job_id = NULL WHERE worker_id = ? AND active_job_id = ?", (wid, sid))
                # A run no workstation has taken: it would hold one of its owner's slots for ever. A requeued run waits from its requeue (heartbeat_at).
                for row in self._conn.execute(
                    "SELECT simulation_id, created_at_utc, heartbeat_at FROM jobs WHERE status = 'queued' AND claimed_by_worker_id IS NULL"
                ).fetchall():
                    waiting_since = _parse_iso(row["heartbeat_at"] or row["created_at_utc"])
                    if waiting_since is None or waiting_since >= now - _QUEUE_MAX_AGE:
                        continue
                    self._conn.execute(
                        """
                        UPDATE jobs
                        SET status = 'failed', stage = 'queue_expired', completed_at_utc = ?,
                            validation_status = 'fail', validation_label = 'Not Validated (Execution Failed)',
                            scientifically_validated = 0, error_json = ?
                        WHERE simulation_id = ? AND status = 'queued' AND claimed_by_worker_id IS NULL
                        """,
                        (now_s, json.dumps({"code": "queue_expired", "message": _QUEUE_EXPIRED_MESSAGE}), row["simulation_id"]),
                    )
                    failed_lost += 1
                    self._audit("system", "reaper", "queue_expired", row["simulation_id"], "failed", {})
                # Uploads whose run did not complete. The row keeps the name, and the space it holds, until the file is gone.
                leftovers = [
                    (str(row["simulation_id"]), str(row["result_object_key"]))
                    for row in self._conn.execute(
                        f"""
                        SELECT simulation_id, result_object_key FROM jobs
                        WHERE result_object_key IS NOT NULL AND status NOT IN ('completed', 'uploading')
                          AND results_expired = 0
                        ORDER BY random() LIMIT {_LEFTOVERS_PER_PASS}
                        """
                    ).fetchall()
                ]
        return {
            "nonces_purged": nonces_purged,
            "requeued": requeued,
            "failed_lost": failed_lost,
            "cancelled": cancelled,
            "leftover_objects": leftovers,
        }

    def list_audit_events(self, *, target_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            if target_id:
                rows = self._conn.execute("SELECT * FROM audit_log WHERE target_id = ? ORDER BY id DESC LIMIT ?", (target_id, int(limit))).fetchall()
            else:
                rows = self._conn.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()
            return [dict(r) for r in rows]
