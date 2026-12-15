"""Package 3 Unit U3 TDD tests: non-cancelling async wait_for_completion semantics (D-06)."""

from __future__ import annotations

import asyncio
import threading
import time

from fastapi.testclient import TestClient
import httpx

from thermosim.backend.app import create_app
from thermosim.backend.core import BackendSettings


def test_u3_wait_timeout_does_not_cancel_running_job_and_queued_job_completes() -> None:
    app = create_app(BackendSettings(max_workers=1, job_timeout_s=0.4))
    with TestClient(app) as client:
        mgr = app.state.manager
        orig_solve = mgr._solve_reference_grid
        j1_entered = threading.Event()
        j1_release = threading.Event()
        calls = {"n": 0}

        def gated_solve(prob, x, y, t, solver_choice):
            calls["n"] += 1
            if calls["n"] == 1:
                j1_entered.set()
                j1_release.wait(timeout=4.0)
            return orig_solve(prob, x, y, t, solver_choice)

        mgr._solve_reference_grid = gated_solve  # type: ignore[method-assign]
        try:
            # 1) Single running job: wait_for_completion times out -> returns 'running' without setting cancel_event
            r1 = client.post(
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
            assert r1.status_code == 202
            b1 = r1.json()
            assert b1["status"] == "running"
            sim1 = b1["simulation_id"]
            assert mgr._get_job(sim1).cancel_event.is_set() is False
        finally:
            j1_release.set()
            mgr._solve_reference_grid = orig_solve  # type: ignore[method-assign]

    # 2) Queued job waiting behind worker finishes completed after HTTP wait timeout (baseline: cancelled)
    app2 = create_app(BackendSettings(max_workers=1, job_timeout_s=0.4))
    with TestClient(app2) as client2:
        mgr2 = app2.state.manager
        orig_solve2 = mgr2._solve_reference_grid
        blocker_entered = threading.Event()
        blocker_release = threading.Event()
        calls2 = {"n": 0}

        def gated_first(prob, x, y, t, solver_choice):
            calls2["n"] += 1
            if calls2["n"] == 1:
                blocker_entered.set()
                blocker_release.wait(timeout=4.0)
            return orig_solve2(prob, x, y, t, solver_choice)

        mgr2._solve_reference_grid = gated_first  # type: ignore[method-assign]
        try:
            r_blk = client2.post(
                "/api/simulations/run",
                json={"case_id": "Case-0", "execution_mode": "reference", "reference_solver": "analytical", "nx": 11, "nt": 11},
            )
            assert r_blk.status_code == 202
            assert blocker_entered.wait(timeout=3.0)

            t0 = time.perf_counter()
            r2 = client2.post(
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
            wait_elapsed = time.perf_counter() - t0
            assert r2.status_code == 202
            assert 0.30 <= wait_elapsed <= 1.2
            b2 = r2.json()
            assert b2["status"] == "queued"
            sim2 = b2["simulation_id"]

            blocker_release.set()
            deadline = time.perf_counter() + 4.0
            st2 = None
            while time.perf_counter() < deadline:
                st2 = client2.get(f"/api/simulations/{sim2}/status").json()
                if st2["status"] in ("completed", "failed", "cancelled"):
                    break
                time.sleep(0.02)
            assert st2 is not None and st2["status"] == "completed", f"Expected queued job to complete, got {st2}"
        finally:
            blocker_release.set()
            mgr2._solve_reference_grid = orig_solve2  # type: ignore[method-assign]


def test_u3_fifty_concurrent_waiters_keep_health_responsive_and_thread_pool_free() -> None:
    async def _run() -> None:
        app = create_app(BackendSettings(max_workers=2, max_queued_jobs=64, job_timeout_s=0.8))
        async with app.router.lifespan_context(app):
            mgr = app.state.manager
            orig_solve = mgr._solve_reference_grid
            release = threading.Event()

            def slow_solve(prob, x, y, t, solver_choice):
                release.wait(timeout=3.0)
                return orig_solve(prob, x, y, t, solver_choice)

            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
                ready_resp = await ac.post(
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
                assert ready_resp.status_code == 202
                ready_id = ready_resp.json()["simulation_id"]

                mgr._solve_reference_grid = slow_solve  # type: ignore[method-assign]
                try:
                    payload = {
                        "case_id": "Case-0",
                        "execution_mode": "reference",
                        "reference_solver": "analytical",
                        "nx": 11,
                        "nt": 11,
                        "wait_for_completion": True,
                    }
                    tasks = [asyncio.create_task(ac.post("/api/simulations/run", json=payload)) for _ in range(50)]
                    await asyncio.sleep(0.15)
                    t0 = time.perf_counter()
                    hr = await ac.get("/api/health")
                    h_ms = (time.perf_counter() - t0) * 1000.0
                    assert hr.status_code == 200
                    assert h_ms < 100.0, f"/api/health took {h_ms:.1f}ms under 50 concurrent waiters"

                    t1 = time.perf_counter()
                    rr = await ac.get(f"/api/simulations/{ready_id}/results")
                    r_ms = (time.perf_counter() - t1) * 1000.0
                    assert rr.status_code == 200
                    assert r_ms < 100.0, f"/results (to_thread) took {r_ms:.1f}ms under 50 waiters"

                    release.set()
                    responses = await asyncio.gather(*tasks)
                    assert all(r.status_code == 202 for r in responses)
                finally:
                    release.set()
                    mgr._solve_reference_grid = orig_solve  # type: ignore[method-assign]

    asyncio.run(_run())
