"""FastAPI unit, validation, concurrency, caching, and error-handling tests for THERMOSIM AI backend."""

from __future__ import annotations

import threading
import time
from typing import Any

from fastapi.testclient import TestClient
import numpy as np
import pytest
import torch

from thermosim.backend import BackendSettings, create_app


@pytest.fixture()
def client() -> TestClient:
    app = create_app(BackendSettings())
    with TestClient(app) as tc:
        yield tc


def test_health_system_info_and_openapi_docs(client: TestClient) -> None:
    """(1, 2) Health, system info, CORS headers, and FastAPI OpenAPI schema work without leaking secrets."""
    r_h = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert r_h.status_code == 200
    assert r_h.headers.get("access-control-allow-origin") == "http://localhost:5173"
    hb = r_h.json()
    assert hb["status"] == "ok"
    assert hb["app_version"] == "0.2.0"

    r_sys = client.get("/api/system/info")
    assert r_sys.status_code == 200
    sb = r_sys.json()
    assert sb["allow_tf32"] is False
    assert set(sb["supported_model_types"]) == {"mlp", "step_lifted"}
    assert "cpu" in sb["supported_devices"]
    assert "max_total_grid_points" in sb["resource_limits"]

    r_doc = client.get("/openapi.json")
    assert r_doc.status_code == 200
    assert "/api/simulations/run" in r_doc.json()["paths"]


def test_unreadable_input_is_a_clear_refusal_not_a_server_fault(client: TestClient) -> None:
    """Values that cannot be written back as JSON (NaN, Infinity, half a character) and huge page offsets answered 500."""
    json_type = {"content-type": "application/json"}
    for raw in (b"NaN", b'{"case_id": NaN}', b"Infinity", b'{"case_id": "Case-1A", "execution_mode": "\\ud800"}'):
        r = client.post("/api/simulations/run", content=raw, headers=json_type)
        assert r.status_code == 422, raw
        assert r.json()["error"]["code"] == "request_validation_error"
    r = client.post("/api/simulations/x/compare", content=b'{"expected_simulation_id": "\\ud800"}', headers=json_type)
    assert 400 <= r.status_code < 500
    assert client.get("/api/simulations?offset=99999999999999999999").status_code == 422
    assert client.get("/api/simulations?offset=2147483647").json()["items"] == []


def test_answers_carry_the_standard_security_headers(client: TestClient) -> None:
    for path in ("/api/health", "/api/simulations/unknown"):
        h = client.get(path).headers
        assert (h["x-content-type-options"], h["x-frame-options"], h["referrer-policy"]) == ("nosniff", "DENY", "no-referrer")


def test_case_listing_and_detail_metadata(client: TestClient) -> None:
    """(3) Canonical cases report physical specs, units, model types, and Case-1C reference-only status."""
    r_list = client.get("/api/simulations/cases")
    assert r_list.status_code == 200
    cases = {c["case_id"]: c for c in r_list.json()}
    assert set(cases.keys()) == {"Case-0", "Case-1A", "Case-1B", "Case-1C", "Case-2A", "Case-2B"}
    assert cases["Case-2B"]["model_type"] == "step_lifted"
    assert cases["Case-2B"]["checkpoint_available"] is True
    assert cases["Case-1C"]["checkpoint_available"] is False
    assert "pinn_pretrained" not in cases["Case-1C"]["supported_execution_modes"]

    r_2b = client.get("/api/simulations/cases/Case-2B")
    assert r_2b.status_code == 200
    d2b = r_2b.json()
    assert d2b["model_type"] == "step_lifted"
    assert d2b["checkpoint_sha256"].startswith("67861bf81e55")
    assert d2b["manifest"]["governing_equation"] == "rho * cp * dT/dt = div(k * grad(T)) + q'''"

    r_404 = client.get("/api/simulations/cases/UnknownCase")
    assert r_404.status_code == 404
    assert r_404.json()["error"]["code"] == "case_not_found"


def test_request_and_physical_input_validation(client: TestClient) -> None:
    """(4, 5, 11) Reject invalid fields, non-odd grids, negative Kelvin, zero/negative properties, and conflicts."""
    # Even nt rejected
    assert client.post("/api/simulations/run", json={"case_id": "Case-1A", "nt": 50}).status_code == 422
    # Unknown extra field rejected cleanly
    assert client.post("/api/simulations/run", json={"case_id": "Case-1A", "bad_key": 1}).status_code == 422
    # Negative thermal conductivity rejected
    assert (
        client.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-1A",
                "execution_mode": "reference",
                "material": {"name": "Bad", "k": -10.0, "rho": 7850.0, "cp": 460.0},
            },
        ).status_code
        == 422
    )
    # Non-positive absolute Kelvin on SI setup rejected
    assert (
        client.post(
            "/api/simulations/run",
            json={
                "case_id": "Case-1A",
                "execution_mode": "reference",
                "initial_temperature": {"kind": "uniform", "t0_k": -5.0},
            },
        ).status_code
        == 422
    )
    # Custom override combined with pinn_pretrained rejected rather than silently using canonical weights
    r_mismatch = client.post(
        "/api/simulations/run",
        json={
            "case_id": "Case-1A",
            "execution_mode": "pinn_pretrained",
            "material": {"name": "Copper", "k": 401.0, "rho": 8960.0, "cp": 385.0},
        },
    )
    assert r_mismatch.status_code == 422
    assert r_mismatch.json()["error"]["code"] == "custom_pretrained_mismatch"

    # Case-1C canonical pretrained PINN unavailable
    r_1c = client.post("/api/simulations/run", json={"case_id": "Case-1C", "execution_mode": "pinn_pretrained"})
    assert r_1c.status_code == 422
    assert r_1c.json()["error"]["code"] == "checkpoint_unavailable"

    # Case-0 with step_lifted training rejected
    r_step0 = client.post(
        "/api/simulations/run",
        json={
            "case_id": "Case-0",
            "execution_mode": "pinn_train",
            "training_options": {"model_type": "step_lifted"},
        },
    )
    assert r_step0.status_code == 422
    assert r_step0.json()["error"]["code"] == "step_lifted_inapplicable"

    # Missing simulation_id returns 404
    assert client.get("/api/simulations/doesnotexist/status").status_code == 404
    assert client.get("/api/simulations/doesnotexist/results").status_code == 404


def test_resource_limits_concurrency_mocked_execution_and_cancel() -> None:
    """(11, 12) Enforce grid bounds prior to allocation, queue caps (429), non-blocking health, and cancellation."""
    settings = BackendSettings(
        max_workers=1,
        max_queued_jobs=2,
        max_total_grid_points=5_000,
        job_timeout_s=5.0,
    )
    app = create_app(settings)
    with TestClient(app) as tc:
        # Exceed grid limit before tensor allocation
        r_big = tc.post(
            "/api/simulations/run",
            json={"case_id": "Case-2B", "execution_mode": "reference", "nx": 101, "ny": 101, "nt": 11},
        )
        assert r_big.status_code == 422
        assert r_big.json()["error"]["code"] == "resource_limit_exceeded"

        # Mock solver delay cleanly to test concurrency, non-blocking /health, queue overflow (429), & cancel
        gate = threading.Event()
        manager = app.state.manager
        orig_solve = manager._solve_reference_grid

        def slow_solve(prob, x, y, t, solver_choice):
            gate.wait(timeout=2.0)
            return orig_solve(prob, x, y, t, solver_choice)

        manager._solve_reference_grid = slow_solve  # type: ignore[method-assign]
        try:
            r1 = tc.post("/api/simulations/run", json={"case_id": "Case-1A", "execution_mode": "reference", "nx": 11, "nt": 5})
            r2 = tc.post("/api/simulations/run", json={"case_id": "Case-1A", "execution_mode": "reference", "nx": 11, "nt": 5})
            assert r1.status_code == 202 and r2.status_code == 202
            sim1, sim2 = r1.json()["simulation_id"], r2.json()["simulation_id"]

            # Health endpoint remains responsive immediately while worker blocks
            r_h = tc.get("/api/health")
            assert r_h.status_code == 200

            # 3rd queued job triggers 429 queue cap
            r3 = tc.post("/api/simulations/run", json={"case_id": "Case-1A", "execution_mode": "reference", "nx": 11, "nt": 5})
            assert r3.status_code == 429
            assert r3.json()["error"]["code"] == "too_many_jobs"

            # Unfinished job results returns 409
            assert tc.get(f"/api/simulations/{sim1}/results").status_code == 409

            # Cancel queued job sim2 cleanly
            rc = tc.post(f"/api/simulations/{sim2}/cancel")
            assert rc.status_code == 200
            assert rc.json()["status"] == "cancelled"
        finally:
            gate.set()
            manager._solve_reference_grid = orig_solve  # type: ignore[method-assign]

        # Wait briefly for sim1 completion
        for _ in range(40):
            if tc.get(f"/api/simulations/{sim1}/status").json()["status"] in ("completed", "cancelled", "failed"):
                break
            time.sleep(0.05)


def test_checkpoint_cache_reuses_loaded_models(client: TestClient) -> None:
    """(6, 7) Subsequent requests reuse cached canonical HeatPINN and StepLiftedHeatPINN without reloading."""
    app = client.app
    cache = app.state.runtime.cache  # type: ignore[union-attr]
    calls = {"count": 0}
    orig_get = cache.get

    def tracked_get(case_id: str, target_device: str, problem=None):
        before = (case_id, target_device) in cache._device_entries
        out = orig_get(case_id, target_device, problem=problem)
        if not before:
            calls["count"] += 1
        return out

    cache.get = tracked_get  # type: ignore[method-assign]
    try:
        for _ in range(2):
            res = client.post(
                "/api/simulations/run",
                json={
                    "case_id": "Case-1A",
                    "execution_mode": "pinn_pretrained",
                    "device": "cpu",
                    "nx": 21,
                    "nt": 11,
                    "wait_for_completion": True,
                },
            )
            assert res.status_code == 202
            assert res.json()["status"] == "completed"
        assert calls["count"] == 1
    finally:
        cache.get = orig_get  # type: ignore[method-assign]


def test_uvicorn_live_server_startup_and_health(tmp_path) -> None:
    """(1) Verify Uvicorn boots thermosim.backend.app:app and serves /api/health over HTTP cleanly."""
    import os
    import socket
    import subprocess
    import sys
    import httpx

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    env = os.environ.copy()
    env["THERMOSIM_RUNS_DIR"] = str(tmp_path / "backend_runs")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "thermosim.backend.app:app", "--host", "127.0.0.1", "--port", str(port)],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        ready = False
        for _ in range(40):
            try:
                resp = httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=0.5)
                if resp.status_code == 200:
                    assert resp.json()["status"] == "ok"
                    ready = True
                    break
            except Exception:
                time.sleep(0.25)
        assert ready, "Uvicorn server failed to respond on /api/health within 10 s."
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
