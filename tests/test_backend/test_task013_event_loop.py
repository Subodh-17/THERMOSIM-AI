"""TASK 013 Package C (B-ARCH-01) regression tests: keep FastAPI event loop & telemetry unblocked."""

from __future__ import annotations

import asyncio
from pathlib import Path
import threading
import time

import httpx

from thermosim.backend import BackendSettings, create_app


def test_barch01_all_blocking_routes_execute_off_event_loop_thread(tmp_path: Path) -> None:
    """Every blocking manager method invoked by FastAPI routes must run off the asyncio event-loop thread."""

    async def _run() -> None:
        app = create_app(BackendSettings(runs_dir=tmp_path / "runs_threads", max_workers=2))
        async with app.router.lifespan_context(app):
            loop_tid = threading.get_ident()
            mgr = app.state.manager
            observed_tids: dict[str, int] = {}

            def _wrap(name: str):
                orig = getattr(mgr, name)

                def _wrapper(*args, **kwargs):
                    observed_tids[name] = threading.get_ident()
                    return orig(*args, **kwargs)

                setattr(mgr, name, _wrapper)

            for method in (
                "health",
                "system_info",
                "list_cases",
                "get_case",
                "submit_simulation",
                "get_status",
                "cancel_simulation",
                "get_metadata",
                "list_simulations",
                "get_results",
                "get_results_binary",
                "compare_with_reference",
                "compare_with_reference_binary",
            ):
                _wrap(method)

            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
                assert (await ac.get("/api/health")).status_code == 200
                assert (await ac.get("/api/system/info")).status_code == 200
                assert (await ac.get("/api/simulations/cases")).status_code == 200
                assert (await ac.get("/api/simulations/cases/Case-0")).status_code == 200

                r_run = await ac.post(
                    "/api/simulations/run",
                    json={
                        "case_id": "Case-0",
                        "execution_mode": "reference",
                        "reference_solver": "analytical",
                        "nx": 11,
                        "nt": 11,
                        "wait_for_completion": True,
                    },
                )
                assert r_run.status_code == 202
                sid = r_run.json()["simulation_id"]
                assert (await ac.get(f"/api/simulations/{sid}/status")).status_code == 200
                assert (await ac.get(f"/api/simulations/{sid}/metadata")).status_code == 200
                assert (await ac.get(f"/api/simulations/{sid}/results")).status_code == 200
                assert (await ac.get(f"/api/simulations/{sid}/results?encoding=binary")).status_code == 200
                assert (
                    await ac.post(
                        f"/api/simulations/{sid}/compare",
                        json={"reference_solver": "analytical", "include_fields": False},
                    )
                ).status_code == 200
                assert (
                    await ac.post(
                        f"/api/simulations/{sid}/compare?encoding=binary",
                        json={"reference_solver": "analytical", "include_fields": False},
                    )
                ).status_code == 200
                assert (await ac.get("/api/simulations?limit=5")).status_code == 200

                # Submit & cancel another job to exercise cancel_simulation route offloading too
                r_c = await ac.post(
                    "/api/simulations/run",
                    json={
                        "case_id": "Case-0",
                        "execution_mode": "reference",
                        "reference_solver": "analytical",
                        "nx": 11,
                        "nt": 11,
                    },
                )
                assert r_c.status_code == 202
                sid_c = r_c.json()["simulation_id"]
                assert (await ac.post(f"/api/simulations/{sid_c}/cancel")).status_code == 200

            assert set(observed_tids.keys()) == {
                "health",
                "system_info",
                "list_cases",
                "get_case",
                "submit_simulation",
                "get_status",
                "cancel_simulation",
                "get_metadata",
                "list_simulations",
                "get_results",
                "get_results_binary",
                "compare_with_reference",
                "compare_with_reference_binary",
            }
            for name, tid in observed_tids.items():
                assert tid != loop_tid, f"{name} ran directly on asyncio event-loop thread!"

    asyncio.run(_run())


def test_barch01_slow_sqlite_and_saturated_control_pool_do_not_stall_health(tmp_path: Path) -> None:
    """Even when control_executor is 100% saturated holding store._lock, /api/health & /api/system/info stay fast."""

    async def _run() -> None:
        app = create_app(BackendSettings(runs_dir=tmp_path / "runs_slow_sql", max_workers=2))
        async with app.router.lifespan_context(app):
            mgr = app.state.manager
            assert mgr.store is not None
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
                # Warm /health & /system/info first so one-time topology probe & pool threads exist
                assert (await ac.get("/api/health")).status_code == 200
                assert (await ac.get("/api/system/info")).status_code == 200

                r = await ac.post(
                    "/api/simulations/run",
                    json={
                        "case_id": "Case-0",
                        "execution_mode": "reference",
                        "reference_solver": "analytical",
                        "nx": 11,
                        "nt": 11,
                        "wait_for_completion": True,
                    },
                )
                sid = r.json()["simulation_id"]
                with mgr._jobs_lock:
                    mgr._jobs.pop(sid, None)

                orig_get = mgr.store.get
                entered_first = threading.Event()
                release = threading.Event()

                def blocked_get(target_id: str):
                    with mgr.store._lock:
                        entered_first.set()
                        release.wait(timeout=3.0)
                    return orig_get(target_id)

                mgr.store.get = blocked_get  # type: ignore[method-assign]
                try:
                    # Saturate all 8 control_executor threads (plus overflow queued) holding store._lock
                    stalled_tasks = [
                        asyncio.create_task(ac.get(f"/api/simulations/{sid}/status"))
                        for _ in range(12)
                    ]
                    await asyncio.to_thread(entered_first.wait, 2.0)

                    t0 = time.perf_counter()
                    h_resp = await ac.get("/api/health")
                    h_ms = (time.perf_counter() - t0) * 1000.0
                    assert h_resp.status_code == 200
                    assert h_resp.json()["store"] == "ok"
                    assert h_ms < 80.0, f"/api/health stalled {h_ms:.1f}ms during contended store._lock!"

                    t1 = time.perf_counter()
                    sys_resp = await ac.get("/api/system/info")
                    s_ms = (time.perf_counter() - t1) * 1000.0
                    assert sys_resp.status_code == 200
                    assert s_ms < 80.0, f"/api/system/info stalled {s_ms:.1f}ms behind saturated control_executor!"
                finally:
                    release.set()
                    mgr.store.get = orig_get  # type: ignore[method-assign]

                status_results = await asyncio.gather(*stalled_tasks)
                assert all(resp.status_code == 200 for resp in status_results)
                assert all(resp.json()["simulation_id"] == sid for resp in status_results)

    asyncio.run(_run())


def test_barch01_wait_for_offloads_status_lookup_without_stalling_loop(tmp_path: Path) -> None:
    """SimulationManager.wait_for must offload store.get lookups for missing/reloaded IDs too."""

    async def _run() -> None:
        app = create_app(BackendSettings(runs_dir=tmp_path / "runs_wait_offload"))
        async with app.router.lifespan_context(app):
            mgr = app.state.manager
            assert mgr.store is not None
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
                r = await ac.post(
                    "/api/simulations/run",
                    json={
                        "case_id": "Case-0",
                        "execution_mode": "reference",
                        "reference_solver": "analytical",
                        "nx": 11,
                        "nt": 11,
                        "wait_for_completion": True,
                    },
                )
                sid = r.json()["simulation_id"]
                with mgr._jobs_lock:
                    mgr._jobs.pop(sid, None)

                orig_get = mgr.store.get
                entered = threading.Event()
                release = threading.Event()

                def slow_get(target_id: str):
                    entered.set()
                    release.wait(timeout=3.0)
                    return orig_get(target_id)

                mgr.store.get = slow_get  # type: ignore[method-assign]
                try:
                    waiter = asyncio.create_task(mgr.wait_for(sid, timeout_s=0.1))
                    await asyncio.to_thread(entered.wait, 2.0)

                    t0 = time.perf_counter()
                    hr = await ac.get("/api/health")
                    h_ms = (time.perf_counter() - t0) * 1000.0
                    assert hr.status_code == 200
                    assert h_ms < 80.0
                finally:
                    release.set()
                    mgr.store.get = orig_get  # type: ignore[method-assign]

                st = await waiter
                assert st.simulation_id == sid
                assert st.status == "completed"

    asyncio.run(_run())


def test_barch01_concurrent_cancel_and_status_under_load_and_store_close_ping(tmp_path: Path) -> None:
    """Concurrent cancel + status storms never lose/duplicate terminal transitions and store ping fails closed on close."""

    async def _run() -> None:
        app = create_app(BackendSettings(runs_dir=tmp_path / "runs_cancel_storm", max_workers=1, max_queued_jobs=32))
        async with app.router.lifespan_context(app):
            mgr = app.state.manager
            assert mgr.store is not None
            orig_solve = mgr._solve_reference_grid
            entered = threading.Event()
            release = threading.Event()

            def gated_solve(prob, x, y, t, solver_choice):
                entered.set()
                release.wait(timeout=3.0)
                return orig_solve(prob, x, y, t, solver_choice)

            mgr._solve_reference_grid = gated_solve  # type: ignore[method-assign]
            transport = httpx.ASGITransport(app=app)
            try:
                async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
                    run_tasks = [
                        asyncio.create_task(
                            ac.post(
                                "/api/simulations/run",
                                json={
                                    "case_id": "Case-0",
                                    "execution_mode": "reference",
                                    "reference_solver": "analytical",
                                    "nx": 11,
                                    "nt": 11,
                                },
                            )
                        )
                        for _ in range(10)
                    ]
                    runs = await asyncio.gather(*run_tasks)
                    assert all(r.status_code == 202 for r in runs)
                    sim_ids = [r.json()["simulation_id"] for r in runs]
                    await asyncio.to_thread(entered.wait, 2.0)

                    # Storm status & cancel concurrently across queued + running jobs
                    storm = []
                    for sid in sim_ids[1:]:
                        storm.append(asyncio.create_task(ac.post(f"/api/simulations/{sid}/cancel")))
                        storm.append(asyncio.create_task(ac.post(f"/api/simulations/{sid}/cancel")))
                        storm.append(asyncio.create_task(ac.get(f"/api/simulations/{sid}/status")))
                    storm_res = await asyncio.gather(*storm)
                    assert all(resp.status_code == 200 for resp in storm_res)

                    release.set()
                    for _ in range(40):
                        statuses = [
                            (await ac.get(f"/api/simulations/{sid}/status")).json()["status"]
                            for sid in sim_ids
                        ]
                        if all(s in ("completed", "cancelled", "failed") for s in statuses):
                            break
                        await asyncio.sleep(0.05)

                    # Every job reaches deterministic terminal state consistent between API & SQLite store
                    for sid in sim_ids:
                        api_st = (await ac.get(f"/api/simulations/{sid}/status")).json()
                        db_row = mgr.store.get(sid)
                        assert db_row is not None
                        assert api_st["status"] in ("completed", "cancelled")
                        assert api_st["status"] == db_row["status"]
                        if api_st["status"] == "cancelled":
                            assert api_st["scientifically_validated"] is False
            finally:
                release.set()
                mgr._solve_reference_grid = orig_solve  # type: ignore[method-assign]

        # Store was closed on lifespan exit -> ping_status fails closed cleanly without raising
        assert mgr.store.ping_status() == "error"

    asyncio.run(_run())


def test_barch01_cancel_persisted_evicted_job_does_not_self_deadlock(tmp_path: Path) -> None:
    """Cancelling an evicted/restarted job stored only in SQLite must not re-acquire non-reentrant _jobs_lock."""

    async def _run() -> None:
        runs_dir = tmp_path / "runs_cancel_evicted"
        app1 = create_app(BackendSettings(runs_dir=runs_dir))
        async with app1.router.lifespan_context(app1):
            tr1 = httpx.ASGITransport(app=app1)
            async with httpx.AsyncClient(transport=tr1, base_url="http://test") as ac1:
                r = await ac1.post(
                    "/api/simulations/run",
                    json={
                        "case_id": "Case-0",
                        "execution_mode": "reference",
                        "reference_solver": "analytical",
                        "nx": 11,
                        "nt": 11,
                        "wait_for_completion": True,
                    },
                )
                assert r.status_code == 202
                sid = r.json()["simulation_id"]

        # Restart so sid exists only in JobStore, not _jobs; cancel must return 200 completed without deadlock
        app2 = create_app(BackendSettings(runs_dir=runs_dir))
        async with app2.router.lifespan_context(app2):
            tr2 = httpx.ASGITransport(app=app2)
            async with httpx.AsyncClient(transport=tr2, base_url="http://test") as ac2:
                c_resp = await asyncio.wait_for(ac2.post(f"/api/simulations/{sid}/cancel"), timeout=3.0)
                assert c_resp.status_code == 200
                assert c_resp.json()["status"] == "completed"
                assert (await asyncio.wait_for(ac2.get(f"/api/simulations/{sid}/status"), timeout=3.0)).status_code == 200
                assert (await asyncio.wait_for(ac2.post("/api/simulations/missing_id/cancel"), timeout=3.0)).status_code == 404

    asyncio.run(_run())
