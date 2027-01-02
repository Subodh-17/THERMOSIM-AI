"""Durable stdlib SQLite WAL + SHA-256-verified .npz JobStore (ADR-004)."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import io
import json
import logging
import os
from pathlib import Path
import sqlite3
import threading
from typing import Any

import numpy as np

log = logging.getLogger("thermosim.backend.store")

if os.name == "nt":
    import msvcrt
else:  # pragma: no cover - POSIX branch
    import fcntl


SCHEMA_VERSION = 1
_VALID_COLUMNS = frozenset(
    {
        "status",
        "stage",
        "started_at_utc",
        "completed_at_utc",
        "execution_time_s",
        "error_json",
        "validation_status",
        "validation_label",
        "scientifically_validated",
        "is_canonical",
        "metadata_json",
        "snapshot_json",
        "result_path",
        "result_sha256",
        "result_bytes",
        "results_expired",
    }
)


_NON_TERMINAL_STATUSES = frozenset({"queued", "running"})


class ResultExpiredError(Exception):
    """Raised when a job's row exists in history, but its stored .npz result has been evicted."""


class ResultCorruptError(Exception):
    """Raised when a stored .npz result is missing, unreadable, fails SHA-256 verification, or is malformed."""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _acquire_os_lock(lock_path: Path) -> Any:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(lock_path, "a+b")
    try:
        fh.seek(0, os.SEEK_END)
        if fh.tell() == 0:
            fh.write(b"0")
            fh.flush()
        fh.seek(0)
        if os.name == "nt":
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:  # pragma: no cover - POSIX branch
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        fh.close()
        raise RuntimeError(f"Another THERMOSIM backend instance holds the store lock at {lock_path}.") from exc
    return fh


def _release_os_lock(fh: Any) -> None:
    try:
        fh.seek(0)
        if os.name == "nt":
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:  # pragma: no cover - POSIX branch
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except OSError as exc:
        log.warning("the store lock was not released cleanly (%s)", type(exc).__name__)
    finally:
        fh.close()


class JobStore:
    """Thread-safe local SQLite (WAL) job index and SHA-256-verified .npz result store."""

    def __init__(self, runs_dir: Path, conn: sqlite3.Connection, lock_fh: Any) -> None:
        self.runs_dir = runs_dir
        self.results_dir = runs_dir / "results"
        self.db_path = runs_dir / "index.db"
        self._conn = conn
        self._lock_fh = lock_fh
        self._lock = threading.Lock()
        self._closed = False
        self._healthy = True

    @classmethod
    def open(cls, runs_dir: Path) -> "JobStore":
        root = Path(runs_dir).resolve()
        root.mkdir(parents=True, exist_ok=True)
        (root / "results").mkdir(parents=True, exist_ok=True)

        lock_fh = _acquire_os_lock(root / "backend.lock")
        db_path = root / "index.db"
        conn: sqlite3.Connection | None = None
        try:
            conn = sqlite3.connect(str(db_path), check_same_thread=False, timeout=30.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA busy_timeout = 10000")
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")

            ver = int(conn.execute("PRAGMA user_version").fetchone()[0])
            if ver == 0:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS jobs (
                        seq INTEGER PRIMARY KEY AUTOINCREMENT,
                        simulation_id TEXT NOT NULL UNIQUE,
                        status TEXT NOT NULL,
                        stage TEXT NOT NULL,
                        created_at_utc TEXT NOT NULL,
                        started_at_utc TEXT,
                        completed_at_utc TEXT,
                        execution_time_s REAL,
                        error_json TEXT,
                        validation_status TEXT NOT NULL,
                        validation_label TEXT NOT NULL,
                        scientifically_validated INTEGER NOT NULL,
                        is_canonical INTEGER NOT NULL,
                        request_json TEXT NOT NULL,
                        metadata_json TEXT,
                        snapshot_json TEXT,
                        result_path TEXT,
                        result_sha256 TEXT,
                        result_bytes INTEGER,
                        results_expired INTEGER NOT NULL DEFAULT 0
                    );
                    CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
                    """
                )
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
                conn.commit()
            elif ver != SCHEMA_VERSION:
                raise RuntimeError(
                    f"Unsupported JobStore schema version {ver} at {db_path} (expected {SCHEMA_VERSION}). "
                    "Delete the runs directory to regenerate."
                )
        except Exception:
            if conn is not None:
                conn.close()
            _release_os_lock(lock_fh)
            raise
        return cls(root, conn, lock_fh)

    def close(self) -> None:
        self._closed = True
        self._healthy = False

        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.close()
                finally:
                    self._conn = None  # type: ignore[assignment]
            if self._lock_fh is not None:
                _release_os_lock(self._lock_fh)
                self._lock_fh = None

    def ping_status(self) -> str:
        """Non-contending health probe returning 'ok' or 'error' without stalling behind slow SQLite writes."""
        if self._closed or self._conn is None:
            return "error"
        if not self._lock.acquire(blocking=False):
            return "ok" if (self._healthy and not self._closed) else "error"
        try:
            if self._closed or self._conn is None:
                return "error"
            self._conn.execute("SELECT 1").fetchone()
            if self._closed:
                self._healthy = False
                return "error"
            self._healthy = True
            return "ok"
        except Exception:
            self._healthy = False
            return "error"
        finally:
            self._lock.release()

    def insert_job(self, record: dict[str, Any]) -> None:
        with self._lock:
            with self._conn:
                self._conn.execute(
                    """
                    INSERT INTO jobs (
                        simulation_id, status, stage, created_at_utc, started_at_utc,
                        completed_at_utc, execution_time_s, error_json, validation_status,
                        validation_label, scientifically_validated, is_canonical, request_json,
                        metadata_json, snapshot_json, result_path, result_sha256, result_bytes,
                        results_expired
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record["simulation_id"],
                        record["status"],
                        record["stage"],
                        record["created_at_utc"],
                        record.get("started_at_utc"),
                        record.get("completed_at_utc"),
                        record.get("execution_time_s"),
                        record.get("error_json"),
                        record["validation_status"],
                        record["validation_label"],
                        1 if record.get("scientifically_validated") else 0,
                        1 if record.get("is_canonical") else 0,
                        record["request_json"],
                        record.get("metadata_json"),
                        record.get("snapshot_json"),
                        record.get("result_path"),
                        record.get("result_sha256"),
                        record.get("result_bytes"),
                        1 if record.get("results_expired") else 0,
                    ),
                )

    def transition(self, sim_id: str, from_statuses: tuple[str, ...], **fields: Any) -> bool:
        allowed_from = tuple(s for s in from_statuses if s in _NON_TERMINAL_STATUSES)
        if not allowed_from or not fields:
            return False
        invalid = set(fields.keys()) - _VALID_COLUMNS
        if invalid:
            raise ValueError(f"Unsupported JobStore transition columns: {sorted(invalid)}")

        assignments: list[str] = []
        values: list[Any] = []
        for col, val in fields.items():
            if col in ("scientifically_validated", "is_canonical", "results_expired") and val is not None:
                val = 1 if val else 0
            assignments.append(f"{col} = ?")
            values.append(val)

        placeholders = ", ".join("?" for _ in allowed_from)
        sql = f"UPDATE jobs SET {', '.join(assignments)} WHERE simulation_id = ? AND status IN ({placeholders})"
        params = tuple(values) + (sim_id,) + allowed_from
        with self._lock:
            with self._conn:
                cur = self._conn.execute(sql, params)
                return cur.rowcount > 0

    def update_validation(
        self,
        sim_id: str,
        *,
        validation_status: str,
        validation_label: str,
        scientifically_validated: bool,
        metadata_json: str,
    ) -> None:
        with self._lock:
            with self._conn:
                self._conn.execute(
                    """
                    UPDATE jobs
                    SET validation_status = ?,
                        validation_label = ?,
                        scientifically_validated = ?,
                        metadata_json = ?
                    WHERE simulation_id = ? AND status = 'completed' AND validation_status != 'fail'
                    """,
                    (
                        validation_status,
                        validation_label,
                        1 if scientifically_validated else 0,
                        metadata_json,
                        sim_id,
                    ),
                )

    def put_result(
        self,
        sim_id: str,
        *,
        x: np.ndarray,
        t: np.ndarray,
        T_field: np.ndarray,
        y: np.ndarray | None = None,
    ) -> tuple[str, str, int]:
        arrays: dict[str, np.ndarray] = {
            "x": np.asarray(x, dtype=np.float64),
            "t": np.asarray(t, dtype=np.float64),
            "T_field": np.asarray(T_field, dtype=np.float64),
        }
        if y is not None:
            arrays["y"] = np.asarray(y, dtype=np.float64)

        buf = io.BytesIO()
        np.savez(buf, **arrays)
        payload = buf.getvalue()
        sha_hex = hashlib.sha256(payload).hexdigest()

        self.results_dir.mkdir(parents=True, exist_ok=True)
        final_path = self.results_dir / f"{sim_id}.npz"
        tmp_path = self.results_dir / f"{sim_id}.npz.tmp"
        try:
            with open(tmp_path, "wb") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, final_path)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
        return f"results/{sim_id}.npz", sha_hex, len(payload)

    def _read_and_verify_result_bytes(self, sim_id: str) -> bytes:
        with self._lock:
            row = self._conn.execute(
                "SELECT status, result_path, result_sha256, results_expired FROM jobs WHERE simulation_id = ?",
                (sim_id,),
            ).fetchone()
        if row is None:
            raise KeyError(sim_id)
        if int(row["results_expired"]) == 1:
            raise ResultExpiredError(f"Stored results for simulation '{sim_id}' have expired past retention limit.")
        rel_path = row["result_path"]
        expected_sha = row["result_sha256"]
        if not rel_path or not expected_sha:
            raise ResultCorruptError(f"Simulation '{sim_id}' lacks persisted result metadata or SHA-256 digest.")

        full_path = self.runs_dir / rel_path
        if not full_path.is_file():
            raise ResultCorruptError(f"Persisted result file missing for simulation '{sim_id}'.")
        try:
            raw = full_path.read_bytes()
        except OSError as exc:
            raise ResultCorruptError(f"Unable to read persisted result file for '{sim_id}'.") from exc

        actual_sha = hashlib.sha256(raw).hexdigest()
        if actual_sha != expected_sha:
            raise ResultCorruptError(
                f"SHA-256 mismatch loading persisted results for '{sim_id}': expected {expected_sha}, got {actual_sha}."
            )
        return raw

    def verify_result_integrity(self, sim_id: str) -> None:
        """Verify persisted .npz presence and SHA-256 without retaining deserialized arrays."""
        self._read_and_verify_result_bytes(sim_id)

    def load_result(self, sim_id: str) -> dict[str, np.ndarray | None]:
        raw = self._read_and_verify_result_bytes(sim_id)
        try:
            with np.load(io.BytesIO(raw), allow_pickle=False) as z:
                x = np.array(z["x"], dtype=np.float64, copy=True)
                t = np.array(z["t"], dtype=np.float64, copy=True)
                T_field = np.array(z["T_field"], dtype=np.float64, copy=True)
                y = np.array(z["y"], dtype=np.float64, copy=True) if "y" in z.files else None
        except Exception as exc:
            raise ResultCorruptError(f"Malformed persisted npz archive for '{sim_id}'.") from exc
        return {"x": x, "y": y, "t": t, "T_field": T_field}

    def get(self, sim_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM jobs WHERE simulation_id = ?", (sim_id,)).fetchone()
        return dict(row) if row is not None else None

    def list(self, *, limit: int = 50, offset: int = 0) -> tuple[list[dict[str, Any]], int]:
        with self._lock:
            total = int(self._conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0])
            rows = self._conn.execute(
                "SELECT * FROM jobs ORDER BY seq DESC LIMIT ? OFFSET ?",
                (max(0, int(limit)), max(0, int(offset))),
            ).fetchall()
        return [dict(r) for r in rows], total

    def list_summaries(self, *, limit: int = 25, offset: int = 0) -> tuple[list[dict[str, Any]], int]:
        """Return lightweight ordered job summaries without loading snapshot payloads or .npz arrays."""
        safe_limit = max(0, int(limit))
        safe_offset = max(0, int(offset))
        with self._lock:
            total = int(self._conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0])
            rows = self._conn.execute(
                """
                SELECT seq, simulation_id, status, stage, created_at_utc, started_at_utc,
                       completed_at_utc, execution_time_s, error_json, validation_status,
                       validation_label, scientifically_validated, is_canonical,
                       request_json, metadata_json, result_path, result_sha256,
                       result_bytes, results_expired
                FROM jobs
                ORDER BY seq DESC
                LIMIT ? OFFSET ?
                """,
                (safe_limit, safe_offset),
            ).fetchall()
        summaries: list[dict[str, Any]] = []
        base_dir = self.runs_dir.resolve()
        for row in rows:
            item = dict(row)
            rel_path = item.pop("result_path", None)
            res_sha = item.pop("result_sha256", None)
            res_bytes = item.pop("result_bytes", None)
            valid_file = False
            if (
                not bool(item.get("results_expired"))
                and isinstance(rel_path, str)
                and rel_path
                and isinstance(res_sha, str)
                and res_sha
            ):
                try:
                    expected_bytes = int(res_bytes) if res_bytes is not None else None
                    if expected_bytes is None or expected_bytes > 0:
                        candidate = (self.runs_dir / rel_path).resolve()
                        candidate.relative_to(base_dir)
                        if candidate.is_file():
                            st_size = candidate.stat().st_size
                            valid_file = st_size > 0 and (expected_bytes is None or st_size == expected_bytes)
                except (OSError, TypeError, ValueError):
                    valid_file = False
            item["result_file_valid"] = valid_file
            summaries.append(item)
        return summaries, total

    def recover(self) -> dict[str, int]:
        err_payload = json.dumps(
            {
                "code": "job_interrupted",
                "message": "Simulation interrupted by unexpected backend shutdown or restart.",
                "details": None,
            }
        )
        now = _utc_now_iso()
        with self._lock:
            with self._conn:
                cur = self._conn.execute(
                    """
                    UPDATE jobs
                    SET status = 'failed',
                        stage = 'interrupted',
                        scientifically_validated = 0,
                        validation_status = 'fail',
                        validation_label = 'Not Validated (Execution Failed)',
                        completed_at_utc = ?,
                        error_json = ?
                    WHERE status IN ('queued', 'running')
                    """,
                    (now, err_payload),
                )
                interrupted_count = int(cur.rowcount)

                active_paths = {
                    (self.runs_dir / r["result_path"]).resolve()
                    for r in self._conn.execute(
                        "SELECT result_path FROM jobs WHERE status = 'completed' AND results_expired = 0 AND result_path IS NOT NULL"
                    ).fetchall()
                }

        orphans_removed = 0
        if self.results_dir.is_dir():
            for entry in self.results_dir.iterdir():
                if not entry.is_file():
                    continue
                if entry.suffix in (".tmp", ".npz") and entry.resolve() not in active_paths:
                    try:
                        entry.unlink()
                        orphans_removed += 1
                    except OSError as exc:
                        log.warning("an unfinished file could not be removed (%s)", type(exc).__name__)
        return {"recovered_interrupted": interrupted_count, "orphans_removed": orphans_removed}

    def evict(
        self,
        *,
        max_results: int,
        max_history: int,
        out_evicted_ids: list[str] | None = None,
    ) -> dict[str, int]:
        results_evicted = 0
        rows_deleted = 0
        # Unlink only after COMMIT: a crash mid-eviction then leaves orphan files (swept by recover()),
        # never committed rows that point at deleted files.
        doomed: list[str] = []
        evicted_ids: list[str] = []
        with self._lock:
            with self._conn:
                # 1. Evict excess result files while keeping metadata rows
                res_rows = self._conn.execute(
                    """
                    SELECT simulation_id, result_path
                    FROM jobs
                    WHERE status = 'completed' AND results_expired = 0
                    ORDER BY seq DESC
                    """
                ).fetchall()
                for old in res_rows[max(0, int(max_results)) :]:
                    evicted_ids.append(str(old["simulation_id"]))
                    rel = old["result_path"]
                    if rel:
                        doomed.append(rel)
                    self._conn.execute(
                        "UPDATE jobs SET results_expired = 1, result_path = NULL WHERE simulation_id = ?",
                        (old["simulation_id"],),
                    )
                    results_evicted += 1

                # 2. Enforce max_history across terminal rows (newest kept)
                total = int(self._conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0])
                excess = total - max(0, int(max_history))
                if excess > 0:
                    old_rows = self._conn.execute(
                        """
                        SELECT simulation_id, result_path
                        FROM jobs
                        WHERE status IN ('completed', 'failed', 'cancelled')
                        ORDER BY seq ASC
                        LIMIT ?
                        """,
                        (excess,),
                    ).fetchall()
                    for old in old_rows:
                        evicted_ids.append(str(old["simulation_id"]))
                        rel = old["result_path"]
                        if rel:
                            doomed.append(rel)
                        self._conn.execute(
                            "DELETE FROM jobs WHERE simulation_id = ?",
                            (old["simulation_id"],),
                        )
                        rows_deleted += 1
            for rel in doomed:
                # Best effort: the rows are committed; a file held open (Windows) is an orphan that recover() sweeps.
                try:
                    (self.runs_dir / rel).unlink(missing_ok=True)
                except OSError as exc:
                    log.info("a deleted run's file is still open and will be removed at the next start (%s)", type(exc).__name__)
        if out_evicted_ids is not None:
            out_evicted_ids.extend(dict.fromkeys(evicted_ids))
        return {"results_evicted": results_evicted, "rows_deleted": rows_deleted}
