"""TASK 013 Package D (P-OPS-01) reproducible SQLite WAL online backup, SHA-256 verification, and restore tests."""

from __future__ import annotations

import hashlib
from pathlib import Path
import shutil
import sqlite3

from fastapi.testclient import TestClient
import numpy as np

from thermosim.backend import BackendSettings, create_app


def _hot_backup_runs_dir(src_runs_dir: Path, backup_dir: Path) -> dict[str, str]:
    """Perform a consistent online SQLite WAL backup + SHA-256 verified .npz copy."""
    backup_dir.mkdir(parents=True, exist_ok=True)
    (backup_dir / "results").mkdir(parents=True, exist_ok=True)
    src_db = src_runs_dir / "index.db"
    dst_db = backup_dir / "index.db"

    src_uri = f"{src_db.resolve().as_uri()}?mode=ro"
    src_conn = sqlite3.connect(src_uri, uri=True, timeout=30.0)
    dst_conn = sqlite3.connect(str(dst_db))
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    digests: dict[str, str] = {}
    verify_conn = sqlite3.connect(str(dst_db))
    verify_conn.row_factory = sqlite3.Row
    try:
        rows = verify_conn.execute(
            "SELECT simulation_id, result_path, result_sha256, result_bytes, results_expired FROM jobs"
        ).fetchall()
        for row in rows:
            rel = row["result_path"]
            if rel and int(row["results_expired"]) == 0:
                src_file = src_runs_dir / rel
                dst_file = backup_dir / rel
                dst_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_file, dst_file)
                payload = dst_file.read_bytes()
                actual_sha = hashlib.sha256(payload).hexdigest()
                assert actual_sha == row["result_sha256"]
                assert len(payload) == int(row["result_bytes"])
                digests[str(row["simulation_id"])] = actual_sha
    finally:
        verify_conn.close()
    return digests


def test_pops01_hot_wal_backup_restore_bit_identical_and_tamper_409(tmp_path: Path) -> None:
    """Online sqlite3.Connection.backup() captures live WAL rows and restores bit-identical results."""
    live_dir = tmp_path / "live_runs"
    backup_dir = tmp_path / "backup_snapshot"
    restore_dir = tmp_path / "restored_runs"
    corrupt_restore_dir = tmp_path / "corrupt_restored_runs"

    app1 = create_app(BackendSettings(runs_dir=live_dir, max_response_points=250_000))
    baseline_fields: dict[str, np.ndarray] = {}
    with TestClient(app1) as c1:
        r1 = c1.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-1A",
                "execution_mode": "pinn_pretrained",
                "device": "cpu",
                "nx": 51,
                "nt": 41,
                "wait_for_completion": True,
            },
        )
        assert r1.status_code == 202 and r1.json()["status"] == "completed"
        sid1 = r1.json()["simulation_id"]

        r2 = c1.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-0",
                "execution_mode": "reference",
                "reference_solver": "analytical",
                "nx": 21,
                "nt": 21,
                "wait_for_completion": True,
            },
        )
        assert r2.status_code == 202 and r2.json()["status"] == "completed"
        sid2 = r2.json()["simulation_id"]

        for sid in (sid1, sid2):
            res = c1.get(f"/api/simulations/{sid}/results")
            assert res.status_code == 200
            baseline_fields[sid] = np.asarray(res.json()["temperature_field"]["data"], dtype=np.float64)

        # Confirm WAL is active on disk while app1 still runs, then take a hot online backup
        wal_path = live_dir / "index.db-wal"
        assert wal_path.exists() and wal_path.stat().st_size > 0
        digests = _hot_backup_runs_dir(live_dir, backup_dir)
        assert set(digests.keys()) == {sid1, sid2}

    # Restore clean copy from backup (notice: no -wal, -shm, or backend.lock restored)
    shutil.copytree(backup_dir, restore_dir)
    app2 = create_app(BackendSettings(runs_dir=restore_dir, max_response_points=250_000))
    with TestClient(app2) as c2:
        health = c2.get("/api/health").json()
        assert health["store"] == "ok"
        assert health["recovered_interrupted_jobs"] == 0

        items = {it["simulation_id"]: it for it in c2.get("/api/simulations?limit=10").json()["items"]}
        assert set(items.keys()) == {sid1, sid2}
        assert items[sid1]["results_available"] is True
        assert items[sid2]["results_available"] is True

        for sid in (sid1, sid2):
            restored_res = c2.get(f"/api/simulations/{sid}/results")
            assert restored_res.status_code == 200
            restored_T = np.asarray(restored_res.json()["temperature_field"]["data"], dtype=np.float64)
            assert np.array_equal(restored_T, baseline_fields[sid])

        cmp_res = c2.post(
            f"/api/simulations/{sid1}/compare",
            json={"reference_solver": "analytical", "include_fields": False},
        )
        assert cmp_res.status_code == 200

    # Tamper 1 byte in restored sid2 .npz -> fail closed 409 on sid2 while sid1 remains healthy
    shutil.copytree(backup_dir, corrupt_restore_dir)
    tamper_npz = corrupt_restore_dir / "results" / f"{sid2}.npz"
    raw = bytearray(tamper_npz.read_bytes())
    raw[-1] ^= 0xFF
    tamper_npz.write_bytes(bytes(raw))

    app3 = create_app(BackendSettings(runs_dir=corrupt_restore_dir, max_response_points=250_000))
    with TestClient(app3) as c3:
        bad = c3.get(f"/api/simulations/{sid2}/results")
        assert bad.status_code == 409
        assert bad.json()["error"]["code"] == "simulation_results_corrupt"
        assert c3.get(f"/api/simulations/{sid1}/results").status_code == 200
