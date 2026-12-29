"""The Cloud API solves small reference problems itself, so those runs do not need the GPU worker."""

from __future__ import annotations

import hashlib
import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
import numpy as np
import pytest

from tests.test_hybrid.hybrid_helpers import (
    LocalPostgresCluster,
    apply_all_migrations,
    enroll_active_worker,
    expected_checkpoint_hashes_from_manifests,
    find_pg_bin,
    generate_ed25519_test_keys,
    make_hybrid_harness,
    sign_test_worker_headers,
)
from thermosim.backend.app import create_app
from thermosim.backend.artifacts import build_attempt_object_key
from thermosim.backend.core import BackendError
from thermosim.backend.hybrid_repo import SQLiteHybridRepository
from thermosim.physics import get_canonical_case
from thermosim.reference import solve_reference

SERVER = "server-cpu"
SLAB = {"case_id": "Case-1A", "execution_mode": "reference", "reference_solver": "crank_nicolson", "nx": 101, "nt": 21}


def _auth(h: dict[str, Any], sub: str, role: str = "viewer") -> dict[str, str]:
    return {"Authorization": f"Bearer {h['oidc'].mint(sub, role=role)}"}


def _wait(tc: TestClient, sim_id: str, headers: dict[str, str], timeout_s: float = 30.0) -> dict[str, Any]:
    end = time.monotonic() + timeout_s
    while True:
        st = tc.get(f"/api/simulations/{sim_id}/status", headers=headers).json()
        if st["status"] not in ("queued", "running") or time.monotonic() > end:
            return st
        time.sleep(0.05)


def _worker_online(h: dict[str, Any], wid: str = "rtx") -> None:
    enroll_active_worker(h["repo"], wid)
    h["repo"].record_heartbeat(
        worker_id=wid, cuda_available=True, gpu_name="RTX", vram_total_mb=8151,
        checkpoint_hashes=expected_checkpoint_hashes_from_manifests(h["outputs_dir"]), checkpoints_valid=True,
        active_job_id=None, active_attempt=None, stage="idle",
    )


def _enqueue(repo: Any, sim_id: str, owner: str = "u", assigned: str | None = SERVER, **kw: Any) -> None:
    repo.enqueue_job(
        simulation_id=sim_id, owner_sub=owner, idempotency_key=None, is_canonical=True, request_json=dict(SLAB),
        assigned_worker_id=assigned, **kw,
    )


def _register_server(repo: Any) -> None:
    repo.register_worker(worker_id=SERVER, display_name="server", public_key_pem="none", initial_status="active")


def test_viewer_solves_the_steel_slab_with_the_worker_offline_and_the_result_survives_a_restart(tmp_path: Path) -> None:
    h = make_hybrid_harness(tmp_path)
    me = _auth(h, "viewer-1")
    with TestClient(h["app"]) as tc:
        assert tc.get("/api/health").json()["server_solver_max_points"] == 100_000
        r = tc.post("/api/simulations/run", json=SLAB, headers=me)
        assert r.status_code == 202, r.text
        assert r.json()["executed_on"] == "server"
        sim_id = r.json()["simulation_id"]
        done = _wait(tc, sim_id, me)
        assert done["status"] == "completed", done
        assert (done["validation_status"], done["scientifically_validated"]) == ("reference_only", False)
        # Solving here must never make the site claim that the GPU worker is there.
        health = tc.get("/api/health").json()
        assert (health["worker_status"], health["active_workers"]) == ("offline", 0)
        # Comparing needs no run access either, in both transports, but only for the viewer's own run.
        for query in ("", "?encoding=binary"):
            assert tc.post(f"/api/simulations/{sim_id}/compare{query}", headers=me).status_code == 200
            assert tc.post(f"/api/simulations/{sim_id}/compare{query}", headers=_auth(h, "viewer-2")).status_code == 404
            assert tc.post(f"/api/simulations/{sim_id}/compare{query}").status_code == 401

    restarted = create_app(h["settings"], hybrid_repo=h["repo"], artifact_store=h["art_store"], oidc_verifier=h["oidc"].make_verifier())
    with TestClient(restarted) as tc:
        res = tc.get(f"/api/simulations/{sim_id}/results", headers=me).json()
        assert tc.get(f"/api/simulations/{sim_id}/results", headers=_auth(h, "viewer-2")).status_code == 404
    assert res["metadata"]["reference_solver"] == "1D Crank-Nicolson (solve_banded)"
    assert (res["metadata"]["executed_on"], res["metadata"]["compute_device"]) == ("server", "cpu")
    expected = solve_reference(get_canonical_case("Case-1A"), nx=101, nt=21).T
    np.testing.assert_allclose(res["temperature_field"]["data"], expected, rtol=0, atol=1e-9)


def test_pinn_runs_are_open_to_viewers_but_need_the_worker(tmp_path: Path) -> None:
    h = make_hybrid_harness(tmp_path)
    with TestClient(h["app"]) as tc:
        for mode in ("pinn", "pinn_pretrained", "pinn_train"):
            body = {"case_id": "Case-1A", "execution_mode": mode, "nx": 101, "nt": 21}
            for role in ("viewer", "runner"):
                r = tc.post("/api/simulations/run", json=body, headers=_auth(h, role, role))
                assert (r.status_code, r.json()["error"]["code"]) == (503, "worker_unavailable")
        _worker_online(h)
        for i, mode in enumerate(("pinn_pretrained", "pinn_train")):
            body = {"case_id": "Case-1A", "execution_mode": mode, "device": "cuda", "nx": 101, "nt": 21}
            r = tc.post("/api/simulations/run", json=body, headers=_auth(h, f"v{i}"))
            assert (r.status_code, r.json()["executed_on"]) == (202, None), r.text
            # One at a time, so a new account cannot fill the workstation's queue.
            r = tc.post("/api/simulations/run", json=body, headers=_auth(h, f"v{i}"))
            assert (r.status_code, r.json()["error"]["code"]) == (429, "user_quota_exceeded")


def test_viewers_together_leave_half_of_the_queue_to_runners(tmp_path: Path) -> None:
    h = make_hybrid_harness(tmp_path)
    _worker_online(h)
    body = {"case_id": "Case-1A", "execution_mode": "pinn_pretrained", "nx": 101, "nt": 21}
    half = h["settings"].max_queued_jobs // 2
    with TestClient(h["app"]) as tc:
        codes = [tc.post("/api/simulations/run", json=body, headers=_auth(h, f"v{i}")).status_code for i in range(half + 1)]
        assert codes == [202] * half + [429]
        assert tc.post("/api/simulations/run", json=body, headers=_auth(h, "r", "runner")).status_code == 202


def test_size_limit_and_routing(tmp_path: Path) -> None:
    h = make_hybrid_harness(tmp_path)
    big = {**SLAB, "nx": 401, "nt": 251}  # 100,651 points
    with TestClient(h["app"]) as tc:
        for role in ("viewer", "runner"):
            r = tc.post("/api/simulations/run", json=big, headers=_auth(h, role, role))
            assert (r.status_code, r.json()["error"]["code"]) == (422, "server_grid_limit")
            assert "100,000" in r.json()["error"]["message"]

        _worker_online(h)
        r = tc.post("/api/simulations/run", json=big, headers=_auth(h, "r", "runner"))
        assert (r.status_code, r.json()["executed_on"]) == (202, None)  # waits for the workstation, as before
        r = tc.post("/api/simulations/run", json=big, headers=_auth(h, "v"))
        assert (r.status_code, r.json()["executed_on"]) == (202, None)


def test_time_limit_stops_a_run(tmp_path: Path) -> None:
    h = make_hybrid_harness(tmp_path, server_solver_timeout_s=1e-6)
    with TestClient(h["app"]) as tc:
        sim_id = tc.post("/api/simulations/run", json=SLAB, headers=_auth(h, "v")).json()["simulation_id"]
        done = _wait(tc, sim_id, _auth(h, "v"))
        assert (done["status"], done["error"]["code"]) == ("failed", "simulation_timeout")


def test_spatial_node_limit_and_case_2b_effective_nt_budget(tmp_path: Path) -> None:
    h = make_hybrid_harness(tmp_path)
    # 181 x 181 x 3 = 98,283 total points (below 100,000), but 32,761 spatial unknowns (above 10,201).
    wide_2d = {"case_id": "Case-2A", "execution_mode": "reference", "reference_solver": "crank_nicolson", "nx": 181, "ny": 181, "nt": 3}
    # 25 x 25 x 101 = 63,125 requested points, but Case-2B doubles nt=101 to 201 => 125,625 points.
    case_2b_over = {"case_id": "Case-2B", "execution_mode": "reference", "reference_solver": "crank_nicolson", "nx": 25, "ny": 25, "nt": 101}
    # 11 x 11 x 201 = 24,321 effective points and 121 spatial nodes: still allowed on the server.
    case_2b_ok = {"case_id": "Case-2B", "execution_mode": "reference", "reference_solver": "crank_nicolson", "nx": 11, "ny": 11, "nt": 101}
    with TestClient(h["app"]) as tc:
        for role in ("viewer", "runner"):
            r = tc.post("/api/simulations/run", json=wide_2d, headers=_auth(h, f"{role}-2d", role))
            assert (r.status_code, r.json()["error"]["code"]) == (422, "server_grid_limit")
            msg = r.json()["error"]["message"]
            assert "32,761" in msg and "10,201" in msg

        r_2b = tc.post("/api/simulations/run", json=case_2b_over, headers=_auth(h, "v-2b"))
        assert (r_2b.status_code, r_2b.json()["error"]["code"]) == (422, "server_grid_limit")
        msg_2b = r_2b.json()["error"]["message"]
        assert "125,625" in msg_2b and "nt=201" in msg_2b and "100,000" in msg_2b

        r_ok = tc.post("/api/simulations/run", json=case_2b_ok, headers=_auth(h, "v-ok"))
        assert (r_ok.status_code, r_ok.json()["executed_on"]) == (202, "server")
        assert _wait(tc, r_ok.json()["simulation_id"], _auth(h, "v-ok"))["status"] == "completed"


def test_2d_rannacher_checks_abort_before_each_splu(monkeypatch: pytest.MonkeyPatch) -> None:
    import thermosim.reference.crank_nicolson as cn

    splu_calls = 0
    real_splu = cn.splu

    def counting_splu(*args: Any, **kwargs: Any) -> Any:
        nonlocal splu_calls
        splu_calls += 1
        return real_splu(*args, **kwargs)

    monkeypatch.setattr(cn, "splu", counting_splu)

    def stop_immediately() -> None:
        raise TimeoutError("stop before first splu")

    with pytest.raises(TimeoutError, match="first splu"):
        solve_reference(get_canonical_case("Case-2B"), nx=11, ny=11, nt=11, check_abort=stop_immediately)
    assert splu_calls == 0

    abort_calls = 0

    def stop_on_second() -> None:
        nonlocal abort_calls
        abort_calls += 1
        if abort_calls == 2:
            raise TimeoutError("stop before second splu")

    with pytest.raises(TimeoutError, match="second splu"):
        solve_reference(get_canonical_case("Case-2B"), nx=11, ny=11, nt=11, check_abort=stop_on_second)
    assert splu_calls == 1


@pytest.mark.parametrize("case_id,ny", [("Case-1A", None), ("Case-2B", 21)])
def test_the_solver_can_be_stopped_between_time_steps(case_id: str, ny: int | None) -> None:
    calls = 0

    def stop_at_third() -> None:
        nonlocal calls
        calls += 1
        if calls == 3:
            raise TimeoutError("stop")

    with pytest.raises(TimeoutError):
        solve_reference(get_canonical_case(case_id), nx=21, ny=ny, nt=21, check_abort=stop_at_third)


def test_off_switch(tmp_path: Path) -> None:
    h = make_hybrid_harness(tmp_path, server_solver_max_points=0, reaper_interval_s=0.5)
    _register_server(h["repo"])
    _enqueue(h["repo"], "left-over", "v")
    with TestClient(h["app"]) as tc:
        assert tc.get("/api/health").json()["server_solver_max_points"] == 0
        assert tc.post("/api/simulations/run", json=SLAB, headers=_auth(h, "v")).status_code == 503
        assert tc.post("/api/simulations/run", json=SLAB, headers=_auth(h, "r", "runner")).status_code == 503
        done = _wait(tc, "left-over", _auth(h, "v"))
        assert (done["status"], done["error"]["code"]) == ("failed", "server_solver_off")


def test_revoking_the_server_row_also_turns_it_off(tmp_path: Path) -> None:
    h = make_hybrid_harness(tmp_path)
    _register_server(h["repo"])
    h["repo"].set_worker_status(SERVER, "revoked")
    with TestClient(h["app"]) as tc:
        r = tc.post("/api/simulations/run", json=SLAB, headers=_auth(h, "v"))
        assert (r.status_code, r.json()["error"]["code"]) == (503, "server_solver_off")


def test_nobody_can_sign_requests_as_the_server(tmp_path: Path) -> None:
    h = make_hybrid_harness(tmp_path)
    with TestClient(h["app"]) as tc:
        sim_id = tc.post("/api/simulations/run", json=SLAB, headers=_auth(h, "v")).json()["simulation_id"]
        _wait(tc, sim_id, _auth(h, "v"))
        priv, _pem = generate_ed25519_test_keys()
        path = "/api/internal/workers/jobs/claim"
        hdrs = sign_test_worker_headers(
            worker_id=SERVER, private_key=priv, method="POST", path=path, body=b"{}", now_fn=h["clock"].now_ts, nonce="nonce-server-1"
        )
        assert tc.post(path, content=b"{}", headers=hdrs).status_code == 403


def test_viewer_limits_and_control_of_their_own_runs(tmp_path: Path) -> None:
    h = make_hybrid_harness(tmp_path, max_storage_bytes=100_000)
    repo = h["repo"]
    _register_server(repo)
    _enqueue(repo, "other", "someone-else")
    assert repo.claim_next_job(SERVER)["simulation_id"] == "other"  # keeps the server busy
    v, w = _auth(h, "v"), _auth(h, "w")
    with TestClient(h["app"]) as tc:
        sim_id = tc.post("/api/simulations/run", json=SLAB, headers=v).json()["simulation_id"]
        again = tc.post("/api/simulations/run", json=SLAB, headers=v)
        assert (again.status_code, again.json()["error"]["code"]) == (429, "user_quota_exceeded")
        assert tc.post(f"/api/simulations/{sim_id}/cancel", headers=w).status_code == 404
        assert tc.post(f"/api/simulations/{sim_id}/cancel", headers=v).json()["status"] == "cancelled"
        assert tc.delete(f"/api/simulations/{sim_id}", headers=w).status_code == 404
        assert tc.delete(f"/api/simulations/{sim_id}", headers=v).json()["deleted"] is True
        _enqueue(repo, "gpu-run", "v", assigned=None)
        assert tc.post("/api/simulations/gpu-run/cancel", headers=w).status_code == 404
        assert tc.post("/api/simulations/gpu-run/cancel", headers=v).json()["status"] == "cancelled"

        # Viewers may fill only half of the shared storage; the owner's runs keep the rest.
        repo.fail_job(simulation_id="other", worker_id=SERVER, attempt=1, error_code="x", error_message="x", execution_time_s=None)
        for expected in (202, 202, 202, 507):
            r = tc.post("/api/simulations/run", json=SLAB, headers=w)
            assert r.status_code == expected, r.text
            if expected == 202:
                assert _wait(tc, r.json()["simulation_id"], w)["status"] == "completed"
        assert tc.post("/api/simulations/run", json=SLAB, headers=_auth(h, "r", "runner")).status_code == 202


def test_a_run_cut_off_by_a_restart_is_finished_by_the_next_process(tmp_path: Path) -> None:
    h = make_hybrid_harness(tmp_path, reaper_interval_s=0.5)
    repo = h["repo"]
    _register_server(repo)
    _enqueue(repo, "cut-off", "v")
    assert repo.claim_next_job(SERVER)["attempt"] == 1  # the process dies here
    h["clock"].advance(31)
    with TestClient(h["app"]) as tc:
        done = _wait(tc, "cut-off", _auth(h, "v"))
        assert (done["status"], done["executed_on"]) == ("completed", "server")
    assert repo.get_job_for_owner("cut-off", "v")["attempt"] == 2


@pytest.mark.parametrize("storage_up", [True, False])
def test_a_restart_during_the_upload_leaves_no_file_behind(tmp_path: Path, storage_up: bool) -> None:
    h = make_hybrid_harness(tmp_path, reaper_interval_s=0.5)
    repo, store = h["repo"], h["art_store"]
    _register_server(repo)
    _enqueue(repo, "cut-off", "v")
    repo.claim_next_job(SERVER)
    first, second = (build_attempt_object_key("v", "cut-off", n) for n in (1, 2))
    repo.mark_uploading(simulation_id="cut-off", worker_id=SERVER, attempt=1, object_key=first, reserved_bytes=10)
    store.put_object(first, b"x", sha256_hex=hashlib.sha256(b"x").hexdigest())  # the process dies here
    h["clock"].advance(31)
    delete, tries = store.delete_object, []

    def _delete(key: str) -> None:
        tries.append(key)
        # Down: refused on every try. Up: only the clean-up pass before the second attempt is refused.
        if key == first and (not storage_up or len(tries) == 1):
            raise BackendError(502, "artifact_store_unreachable", "down")
        delete(key)

    store.delete_object = _delete
    with TestClient(h["app"]) as tc:
        done = _wait(tc, "cut-off", _auth(h, "v"))
    row = repo.get_job_for_owner("cut-off", "v")
    if storage_up:
        assert done["status"] == "completed" and row["result_object_key"] == second
        assert not store._safe_path(first).exists()
    else:
        assert (done["status"], done["error"]["code"]) == ("failed", "earlier_upload_not_removed")
        assert row["result_object_key"] == first and repo.get_storage_usage()["reserved_bytes"] == 10


@pytest.fixture(params=["sqlite", "postgres"])
def any_repo(request: pytest.FixtureRequest, tmp_path: Path):
    clock_holder = make_hybrid_harness(tmp_path)["clock"]
    if request.param == "sqlite":
        yield SQLiteHybridRepository(tmp_path / "queue.db", now_fn=clock_holder.now_dt_fn), clock_holder
        return
    pg_bin = find_pg_bin()
    if pg_bin is None:
        pytest.skip("PostgreSQL is not installed here")
    import psycopg

    from thermosim.backend.hybrid_repo import PostgresHybridRepository

    cluster = LocalPostgresCluster(pg_bin, tmp_path / "pg")
    dsn = cluster.init_and_start()
    try:
        with psycopg.connect(dsn) as conn:
            apply_all_migrations(conn)
        repo = PostgresHybridRepository(dsn, now_fn=clock_holder.now_dt_fn)
        yield repo, clock_holder
        repo.close()
    finally:
        cluster.stop()


def test_queue_rules_on_both_databases(any_repo: Any) -> None:
    repo, clock = any_repo
    _register_server(repo)
    enroll_active_worker(repo, "rtx")
    for sim_id, assigned in (("s1", SERVER), ("s2", SERVER), ("g1", None)):
        _enqueue(repo, sim_id, assigned=assigned)

    assert repo.claim_next_job("rtx")["simulation_id"] == "g1"  # skips the server's runs
    assert repo.claim_next_job("rtx") is None
    assert repo.claim_next_job(SERVER)["simulation_id"] == "s1"
    assert repo.claim_next_job(SERVER) is None  # one at a time

    clock.advance(31)
    assert repo.reap_expired()["requeued"] == 2
    assert repo.claim_next_job("rtx")["simulation_id"] == "g1"
    assert repo.claim_next_job(SERVER)["simulation_id"] == "s1"  # still the server's, second and last attempt
    clock.advance(31)
    repo.reap_expired()
    lost = repo.get_job_for_owner("s1", "u")
    assert lost["status"] == "failed"
    assert "server" in lost["error_json"]["message"] and "GPU" not in lost["error_json"]["message"]
    assert repo.claim_next_job(SERVER)["simulation_id"] == "s2"
