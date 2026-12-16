"""Package 5 tests for persistent simulation run history (`GET /api/simulations`)."""

from __future__ import annotations

from pathlib import Path
import sqlite3
import time

from fastapi.testclient import TestClient
import numpy as np

from thermosim.backend.app import create_app
from thermosim.backend.core import BackendSettings
from thermosim.backend.store import JobStore


def _reference_req(case_id: str = "Case-1A", *, nx: int = 41, nt: int = 21) -> dict:
    return {
        "case_id": case_id,
        "execution_mode": "reference",
        "device": "cpu",
        "reference_solver": "crank_nicolson",
        "nx": nx,
        "nt": nt,
        "wait_for_completion": True,
    }


def _assert_no_internal_leaks(payload_text: str, runs_dir: Path | None = None) -> None:
    forbidden = ("result_path", "result_sha256", "Traceback", "File \"", ".npz")
    for token in forbidden:
        assert token not in payload_text, f"Forbidden internal token {token!r} leaked in history payload"
    if runs_dir is not None:
        assert str(runs_dir) not in payload_text
        assert str(runs_dir.resolve()) not in payload_text


def test_history_pagination_ordering_validation_and_bounds(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs_page"
    app = create_app(BackendSettings(runs_dir=runs_dir, max_stored_jobs=16, max_job_history=64))
    created_ids: list[str] = []

    with TestClient(app) as client:
        empty = client.get("/api/simulations")
        assert empty.status_code == 200
        assert empty.json() == {
            "items": [],
            "total": 0,
            "limit": 25,
            "offset": 0,
            "has_more": False,
            "store": "ok",
            "recovered_interrupted_jobs": 0,
        }

        for idx in range(5):
            resp = client.post(
                "/api/simulations/run",
                json=_reference_req("Case-1A" if idx % 2 == 0 else "Case-1B", nx=31, nt=15),
            )
            assert resp.status_code == 202
            data = resp.json()
            assert data["status"] == "completed"
            created_ids.append(data["simulation_id"])

        # Deterministic newest-first ordering (seq DESC) & pagination
        p1 = client.get("/api/simulations", params={"limit": 2, "offset": 0})
        assert p1.status_code == 200
        b1 = p1.json()
        assert b1["total"] == 5
        assert b1["limit"] == 2
        assert b1["offset"] == 0
        assert b1["has_more"] is True
        assert [item["simulation_id"] for item in b1["items"]] == list(reversed(created_ids))[:2]

        p2 = client.get("/api/simulations", params={"limit": 2, "offset": 2})
        assert p2.status_code == 200
        b2 = p2.json()
        assert b2["has_more"] is True
        assert [item["simulation_id"] for item in b2["items"]] == list(reversed(created_ids))[2:4]

        p3 = client.get("/api/simulations", params={"limit": 2, "offset": 4})
        assert p3.status_code == 200
        b3 = p3.json()
        assert b3["has_more"] is False
        assert [item["simulation_id"] for item in b3["items"]] == [created_ids[0]]

        p_past = client.get("/api/simulations", params={"limit": 2, "offset": 20})
        assert p_past.status_code == 200
        assert p_past.json()["items"] == []
        assert p_past.json()["has_more"] is False

        # Bound validation -> 422
        assert client.get("/api/simulations", params={"limit": 0}).status_code == 422
        assert client.get("/api/simulations", params={"limit": 101}).status_code == 422
        assert client.get("/api/simulations", params={"offset": -1}).status_code == 422

        # Rich fields check & zero internal leakage
        full = client.get("/api/simulations", params={"limit": 25, "offset": 0})
        _assert_no_internal_leaks(full.text, runs_dir)
        newest = full.json()["items"][0]
        assert newest["case_id"] == "Case-1A"
        assert newest["execution_mode"] == "reference"
        assert newest["compute_device"] == "cpu"
        assert newest["nx"] == 31
        assert newest["nt"] == 15
        assert newest["results_available"] is True
        assert newest["results_status"] == "available"
        assert newest["created_at_utc"]


def test_history_in_memory_store_disabled_fallback() -> None:
    app = create_app(BackendSettings(runs_dir=None))
    with TestClient(app) as client:
        r1 = client.post("/api/simulations/run", json=_reference_req("Case-1A", nx=25, nt=11))
        r2 = client.post("/api/simulations/run", json=_reference_req("Case-1B", nx=25, nt=11))
        assert r1.status_code == 202 and r2.status_code == 202
        id1, id2 = r1.json()["simulation_id"], r2.json()["simulation_id"]

        hist = client.get("/api/simulations", params={"limit": 1, "offset": 0})
        assert hist.status_code == 200
        body = hist.json()
        assert body["store"] == "disabled"
        assert body["total"] == 2
        assert body["has_more"] is True
        assert [i["simulation_id"] for i in body["items"]] == [id2]
        assert body["items"][0]["results_available"] is True
        assert body["items"][0]["results_status"] == "available"
        _assert_no_internal_leaks(hist.text)


def test_history_survives_restart_eviction_interruption_and_corruption(tmp_path: Path, monkeypatch) -> None:
    runs_dir = tmp_path / "runs_lifecycle"
    app1 = create_app(BackendSettings(runs_dir=runs_dir, max_stored_jobs=2, max_job_history=20))
    sim_ids: list[str] = []

    with TestClient(app1) as c1:
        for _ in range(3):
            resp = c1.post("/api/simulations/run", json=_reference_req("Case-1A", nx=25, nt=11))
            assert resp.status_code == 202
            sim_ids.append(resp.json()["simulation_id"])

        # Pre-seed one interrupted running job + one corrupt JSON row + one zero-byte result file row
        store = app1.state.manager.store
        assert store is not None
        store.insert_job(
            {
                "simulation_id": "interrupted_job_01",
                "status": "running",
                "stage": "running_inference",
                "created_at_utc": "2026-12-16T04:00:00+00:00",
                "is_canonical": True,
                "scientifically_validated": False,
                "validation_status": "pending",
                "validation_label": "Pending Execution Completion",
                "request_json": '{"case_id":"Case-1A","execution_mode":"pinn_pretrained","device":"cpu","parallel_backend":"auto","nx":101,"nt":51}',
            }
        )

    # Simulate missing .npz on newest kept job[1] and malformed metadata on a synthetic completed row before app2 startup
    db_path = runs_dir / "index.db"
    with sqlite3.connect(db_path) as conn:
        rel = conn.execute(
            "SELECT result_path FROM jobs WHERE simulation_id = ?", (sim_ids[1],)
        ).fetchone()[0]
        (runs_dir / rel).write_bytes(b"")  # 0-byte corrupt file
        conn.execute(
            """
            INSERT INTO jobs (
                simulation_id, status, stage, created_at_utc, is_canonical,
                scientifically_validated, validation_status, validation_label,
                request_json, metadata_json, result_path, result_sha256, result_bytes, results_expired
            ) VALUES (?, 'completed', 'completed', '2026-12-16T03:00:00+00:00', 1, 1, 'pass', 'Canonical Validated',
                      '{broken-json', '{also-broken', 'results/missing.npz', 'abc', 100, 0)
            """,
            ("corrupt_meta_01",),
        )
        conn.commit()

    # Verify JobStore.load_result and np.load are NEVER called when listing history
    def _forbid(*args, **kwargs):
        raise AssertionError("History listing must not load .npz result arrays")

    monkeypatch.setattr(JobStore, "load_result", _forbid)
    monkeypatch.setattr(np, "load", _forbid)

    app2 = create_app(BackendSettings(runs_dir=runs_dir, max_stored_jobs=2, max_job_history=20))
    with TestClient(app2) as c2:
        t0 = time.perf_counter()
        resp = c2.get("/api/simulations", params={"limit": 25, "offset": 0})
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert resp.status_code == 200
        _assert_no_internal_leaks(resp.text, runs_dir)
        assert elapsed_ms < 2000.0

        data = resp.json()
        assert data["store"] == "ok"
        assert data["recovered_interrupted_jobs"] == 1
        assert data["total"] == 5

        by_id = {item["simulation_id"]: item for item in data["items"]}

        # Oldest evicted job -> expired & uninspectable
        assert by_id[sim_ids[0]]["status"] == "completed"
        assert by_id[sim_ids[0]]["results_available"] is False
        assert by_id[sim_ids[0]]["results_status"] == "expired"

        # 0-byte truncated .npz -> corrupt & uninspectable
        assert by_id[sim_ids[1]]["status"] == "completed"
        assert by_id[sim_ids[1]]["results_available"] is False
        assert by_id[sim_ids[1]]["results_status"] == "corrupt"

        # Newest valid job -> still available after restart
        assert by_id[sim_ids[2]]["status"] == "completed"
        assert by_id[sim_ids[2]]["results_available"] is True
        assert by_id[sim_ids[2]]["results_status"] == "available"

        # Interrupted job recovered fail-closed
        intr = by_id["interrupted_job_01"]
        assert intr["status"] == "failed"
        assert intr["is_interrupted"] is True
        assert intr["scientifically_validated"] is False
        assert intr["results_available"] is False
        assert intr["results_status"] == "unavailable"
        assert intr["error"]["code"] == "job_interrupted"

        # Corrupt JSON / missing file row degraded cleanly without HTTP 500
        corrupt = by_id["corrupt_meta_01"]
        assert corrupt["case_id"] == "custom-problem"
        assert corrupt["results_available"] is False
        assert corrupt["results_status"] == "corrupt"


def test_history_pending_cancelled_path_traversal_and_snapshot_isolation(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs_edge"
    app = create_app(BackendSettings(runs_dir=runs_dir))
    secret_outside = tmp_path / "outside_secret.npz"
    secret_outside.write_bytes(b"SECRET_DO_NOT_EXPOSE")

    with TestClient(app) as client:
        ok = client.post("/api/simulations/run", json=_reference_req("Case-1A", nx=21, nt=11)).json()["simulation_id"]
        db_path = runs_dir / "index.db"
        with sqlite3.connect(db_path) as conn:
            # 1) Queued & running rows -> pending, never scientifically_validated
            conn.execute(
                """
                INSERT INTO jobs (simulation_id, status, stage, created_at_utc, is_canonical,
                                  scientifically_validated, validation_status, validation_label, request_json)
                VALUES
                  ('q_job_01', 'queued', 'queued', '2026-12-16T04:01:00+00:00', 1, 1, 'pass', 'Forged', '{"case_id":"Case-1A","execution_mode":"pinn_pretrained","device":"cpu","nx":101,"nt":51}'),
                  ('r_job_02', 'running', 'preparing', '2026-12-16T04:02:00+00:00', 1, 1, 'pass', 'Forged', '{"case_id":"Case-1B","execution_mode":"pinn_pretrained","device":"cpu","nx":101,"nt":51}'),
                  ('c_job_03', 'cancelled', 'cancelled', '2026-12-16T04:03:00+00:00', 1, 1, 'pass', 'Forged', '{"case_id":"Case-1A","execution_mode":"reference","device":"cpu","nx":21,"nt":11}')
                """
            )
            # 2) Path traversal + non-integer result_bytes + corrupt snapshot_json that must NOT break list_summaries
            conn.execute(
                """
                INSERT INTO jobs (simulation_id, status, stage, created_at_utc, is_canonical,
                                  scientifically_validated, validation_status, validation_label,
                                  request_json, metadata_json, snapshot_json, result_path, result_sha256, result_bytes, results_expired)
                VALUES
                  ('trav_job_04', 'completed', 'completed', '2026-12-16T04:04:00+00:00', 1, 1, 'pass', 'Canonical',
                   '{"case_id":"Case-1A","execution_mode":"reference","device":"cpu","nx":21,"nt":11}',
                   '{"case_id":"Case-1A","execution_mode":"reference","compute_device":"cpu","resolution":{"nx":21,"ny":null,"nt":11}}',
                   '{corrupt_snapshot_ignored', '../outside_secret.npz', 'deadbeef', 'not-an-int', 0)
                """
            )
            # 3) Corrupt snapshot_json + truncated file size on valid row ok -> detected by st_size != result_bytes
            conn.execute(
                "UPDATE jobs SET snapshot_json = '{bad_snap', result_bytes = result_bytes + 50 WHERE simulation_id = ?",
                (ok,),
            )
            conn.commit()

        resp = client.get("/api/simulations", params={"limit": 25, "offset": 0})
        assert resp.status_code == 200
        _assert_no_internal_leaks(resp.text, runs_dir)
        by_id = {i["simulation_id"]: i for i in resp.json()["items"]}

        assert by_id["q_job_01"]["results_status"] == "pending"
        assert by_id["q_job_01"]["scientifically_validated"] is False
        assert by_id["r_job_02"]["results_status"] == "pending"
        assert by_id["r_job_02"]["scientifically_validated"] is False
        assert by_id["c_job_03"]["results_status"] == "unavailable"
        assert by_id["c_job_03"]["scientifically_validated"] is False
        assert by_id["trav_job_04"]["results_available"] is False
        assert by_id["trav_job_04"]["results_status"] == "corrupt"
        assert by_id[ok]["results_available"] is False
        assert by_id[ok]["results_status"] == "corrupt"
