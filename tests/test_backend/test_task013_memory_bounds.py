"""TASK 013 Package B (B-MEM-01) regression tests for byte-bounded result memory and eviction safety."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import gc
from pathlib import Path
import threading
import time

from fastapi.testclient import TestClient
import numpy as np
import pytest

from thermosim.backend import BackendSettings, create_app
from thermosim.backend.core import BoundedFieldCache, compute_field_nbytes


def _run_case(client: TestClient, *, case_id: str = "Case-2A", mode: str = "pinn_pretrained", **grid: int) -> dict:
    payload: dict[str, object] = {
        "case_id": case_id,
        "execution_mode": mode,
        "device": "cpu",
        "wait_for_completion": True,
    }
    if mode == "reference":
        payload["reference_solver"] = "analytical"
    payload.update(grid)
    r = client.post("/api/simulations/run", json=payload)
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["status"] == "completed", body
    return body


def test_bmem01_byte_bound_enforced_across_mixed_and_canonical_2d_jobs(tmp_path: Path) -> None:
    """BoundedFieldCache caps exact NumPy bytes below max_result_cache_mb while keeping compare/results/export intact."""
    runs_dir = tmp_path / "runs_mem_bound"
    # 101x101x101 float64 Case-2A ~ 8.24 MB; 10 MB allows 1 large entry in RAM and evicts older ones.
    app = create_app(
        BackendSettings(
            runs_dir=runs_dir,
            max_result_cache_mb=10.0,
            max_stored_jobs=16,
            max_response_points=1_100_000,
        )
    )
    with TestClient(app) as client:
        mgr = app.state.manager
        fc = app.state.runtime.field_cache

        ids: list[str] = []
        for _ in range(3):
            st = _run_case(client, case_id="Case-2A", nx=101, ny=101, nt=101)
            ids.append(st["simulation_id"])

        stats = fc.stats()
        assert stats["cached_bytes"] <= app.state.runtime.settings.max_result_cache_bytes
        assert stats["entry_count"] == 1
        assert fc.contains(ids[-1]) is True
        assert fc.contains(ids[0]) is False
        assert fc.contains(ids[1]) is False

        # _SimulationJob records never retain inline T_field copies when persisted cleanly
        with mgr._jobs_lock:
            for j in mgr._jobs.values():
                assert j._inline_T_field is None

        # Memory-evicted oldest canonical 2D job remains readable (JSON + binary float64), comparable, and inspectable
        oldest = ids[0]
        r_res_bin = client.get(f"/api/simulations/{oldest}/results?encoding=binary&dtype=float64")
        assert r_res_bin.status_code == 200
        assert len(r_res_bin.content) > 8_000_000

        r_res_json = client.get(f"/api/simulations/{oldest}/results?t_stride=10&spatial_stride=10")
        assert r_res_json.status_code == 200
        j_body = r_res_json.json()
        assert j_body["simulation_id"] == oldest
        assert len(j_body["temperature_field"]["data"]) == 11

        r_cmp = client.post(
            f"/api/simulations/{oldest}/compare",
            json={"reference_solver": "analytical", "include_fields": False},
        )
        assert r_cmp.status_code == 200
        assert r_cmp.json()["metrics"]["relative_l2_delta_t"] < 0.02

        # Cache byte budget stays strictly respected after lazy reloads too
        gc.collect()
        assert fc.stats()["cached_bytes"] <= app.state.runtime.settings.max_result_cache_bytes


def test_bmem01_zero_byte_cache_releases_arrays_immediately_and_survives_restart(tmp_path: Path) -> None:
    """With max_result_cache_mb=0.0, persistent mode leaves 0 cached bytes in RAM while keeping disk retrieval & compare working."""
    runs_dir = tmp_path / "runs_zero_cache"
    app1 = create_app(BackendSettings(runs_dir=runs_dir, max_result_cache_mb=0.0, max_response_points=250_000))
    with TestClient(app1) as c1:
        st = _run_case(c1, case_id="Case-1A", nx=101, nt=201)
        sid = st["simulation_id"]
        assert app1.state.runtime.field_cache.stats()["cached_bytes"] == 0
        assert app1.state.runtime.field_cache.stats()["entry_count"] == 0

        r_res = c1.get(f"/api/simulations/{sid}/results")
        assert r_res.status_code == 200
        assert len(r_res.json()["temperature_field"]["data"]) == 201
        assert app1.state.runtime.field_cache.stats()["cached_bytes"] == 0

        r_cmp = c1.post(f"/api/simulations/{sid}/compare", json={"reference_solver": "analytical", "include_fields": False})
        assert r_cmp.status_code == 200
        assert app1.state.runtime.field_cache.stats()["cached_bytes"] == 0

    # Restart recovery still loads seamlessly
    app2 = create_app(BackendSettings(runs_dir=runs_dir, max_result_cache_mb=0.0, max_response_points=250_000))
    with TestClient(app2) as c2:
        assert c2.get(f"/api/simulations/{sid}/results").status_code == 200
        assert app2.state.runtime.field_cache.stats()["cached_bytes"] == 0


def test_bmem01_concurrent_reads_pin_protected_during_eviction_and_evict_on_unpin(tmp_path: Path) -> None:
    """An actively borrowed entry cannot be dropped mid-read; once released, LRU eviction trims back to byte budget."""
    x = np.linspace(0.0, 1.0, 200, dtype=np.float64)
    t = np.linspace(0.0, 1.0, 200, dtype=np.float64)
    T_a = np.ones((200, 200), dtype=np.float64)
    T_b = np.full((200, 200), 2.0, dtype=np.float64)
    one_bytes = compute_field_nbytes(x=x, y=None, t=t, T_field=T_a)  # ~323 KB

    cache = BoundedFieldCache(max_bytes=int(one_bytes * 1.25))
    cache.put("sim_a", x=x, y=None, t=t, T_field=T_a)

    read_started = threading.Event()
    allow_finish = threading.Event()

    def slow_reader() -> float:
        with cache.borrow("sim_a") as snap:
            assert snap is not None
            read_started.set()
            assert allow_finish.wait(timeout=5.0)
            return float(np.mean(snap.T_field))

    with ThreadPoolExecutor(max_workers=1) as pool:
        fut = pool.submit(slow_reader)
        assert read_started.wait(timeout=5.0)

        # Insert sim_b exceeding max_bytes while sim_a is pinned -> sim_a MUST NOT be evicted while pinned
        evicted = cache.put("sim_b", x=x, y=None, t=t, T_field=T_b)
        assert "sim_a" not in evicted
        assert cache.contains("sim_a") is True
        assert cache.contains("sim_b") is True
        assert cache.stats()["pinned_count"] == 1

        allow_finish.set()
        assert fut.result(timeout=5.0) == pytest.approx(1.0)

    # Immediately upon unpin, sim_a is evicted so total cached_bytes <= max_bytes
    assert cache.contains("sim_a") is False
    assert cache.contains("sim_b") is True
    assert cache.stats()["pinned_count"] == 0
    assert cache.stats()["cached_bytes"] <= cache.max_bytes


def test_bmem01_inprocess_disk_corruption_409_and_ephemeral_410_and_failed_persistence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify disk corruption fails closed even while hot-cached, store failures leave zero cached bloat, and ephemeral eviction returns 410."""
    # 1. Persistent mode: hot-cached entry still detects same-size disk corruption immediately (409)
    runs_dir = tmp_path / "runs_corrupt_hot"
    app = create_app(BackendSettings(runs_dir=runs_dir, max_result_cache_mb=32.0))
    with TestClient(app) as tc:
        st = _run_case(tc, case_id="Case-0", mode="reference", nx=21, nt=21)
        sid = st["simulation_id"]
        assert app.state.runtime.field_cache.contains(sid) is True

        # Flip 1 byte in-place without changing file size
        npz_path = runs_dir / "results" / f"{sid}.npz"
        raw = bytearray(npz_path.read_bytes())
        raw[len(raw) // 2] ^= 0xFF
        npz_path.write_bytes(bytes(raw))

        r_res = tc.get(f"/api/simulations/{sid}/results")
        assert r_res.status_code == 409
        assert r_res.json()["error"]["code"] == "simulation_results_corrupt"
        assert app.state.runtime.field_cache.contains(sid) is False

        r_cmp = tc.post(f"/api/simulations/{sid}/compare", json={"reference_solver": "analytical", "include_fields": False})
        assert r_cmp.status_code == 409

        # Failed persistence leaves cache untouched and marks job failed
        before_bytes = app.state.runtime.field_cache.stats()["cached_bytes"]
        store = app.state.manager.store
        assert store is not None

        def failing_put(*_a, **_kw):
            raise OSError("simulated disk write failure")

        monkeypatch.setattr(store, "put_result", failing_put)
        r_fail = tc.post(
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
        assert r_fail.status_code == 202
        fail_id = r_fail.json()["simulation_id"]
        assert r_fail.json()["status"] == "failed"
        assert app.state.runtime.field_cache.contains(fail_id) is False
        assert app.state.runtime.field_cache.stats()["cached_bytes"] == before_bytes

    # 2. Ephemeral mode (runs_dir=None): byte cap evicts oldest -> 410 expired & history marks results_status='expired'
    # Case-1A 101x201 float64 is ~164 KB; 0.25 MB holds 1 job, evicting the oldest when the 2nd finishes.
    app_eph = create_app(BackendSettings(runs_dir=None, max_result_cache_mb=0.25))
    with TestClient(app_eph) as te:
        st1 = _run_case(te, case_id="Case-1A", mode="pinn_pretrained", nx=101, nt=201)
        st2 = _run_case(te, case_id="Case-1A", mode="pinn_pretrained", nx=101, nt=201)
        sid1, sid2 = st1["simulation_id"], st2["simulation_id"]
        assert app_eph.state.runtime.field_cache.contains(sid1) is False
        assert app_eph.state.runtime.field_cache.contains(sid2) is True

        assert te.get(f"/api/simulations/{sid1}/status").status_code == 200
        assert te.get(f"/api/simulations/{sid1}/metadata").status_code == 200
        r_exp = te.get(f"/api/simulations/{sid1}/results")
        assert r_exp.status_code == 410
        assert r_exp.json()["error"]["code"] == "simulation_results_expired"

        hist = {item["simulation_id"]: item for item in te.get("/api/simulations?limit=10").json()["items"]}
        assert hist[sid1]["results_available"] is False
        assert hist[sid1]["results_status"] == "expired"
        assert hist[sid2]["results_available"] is True
        assert hist[sid2]["results_status"] == "available"


def test_bmem01_byte_vs_count_bound_on_many_small_1d_jobs(tmp_path: Path) -> None:
    """Byte budget tracks actual bytes rather than rigid job counts (fits multiple tiny 1D jobs, evicts cleanly on limit)."""
    app = create_app(BackendSettings(runs_dir=tmp_path / "runs_1d_bytes", max_result_cache_mb=0.05))  # 51.2 KB
    with TestClient(app) as tc:
        fc = app.state.runtime.field_cache
        # Case-0 21x21 ~ 3.86 KB -> 8 jobs ~ 31 KB fit inside 51.2 KB; adding 101x101 (~83 KB? Wait: 81x81 ~ 53.8 KB) evicts.
        for _ in range(6):
            _run_case(tc, case_id="Case-0", mode="reference", nx=21, nt=21)
        s_small = fc.stats()
        assert s_small["entry_count"] == 6
        assert s_small["cached_bytes"] <= fc.max_bytes

        # Run a 61x61 Case-0 (~30.7 KB) -> keeps cached_bytes strictly <= 51.2 KB by evicting oldest 1D entries
        _run_case(tc, case_id="Case-0", mode="reference", nx=61, nt=61)
        s_after = fc.stats()
        assert s_after["cached_bytes"] <= fc.max_bytes
        assert s_after["entry_count"] < 7


def test_bmem01_ephemeral_unpin_deferred_eviction_and_replace_budget() -> None:
    """[M-1] Deferred unpin eviction & [L-1] replace_T_field view-copy/budget work safely in ephemeral mode."""
    app = create_app(BackendSettings(runs_dir=None, max_result_cache_mb=0.25))
    with TestClient(app) as tc:
        st1 = _run_case(tc, case_id="Case-1A", mode="pinn_pretrained", nx=101, nt=201)
        sid1 = st1["simulation_id"]
        fc = app.state.runtime.field_cache
        mgr = app.state.manager

        # Pin sid1 during sid2 completion so eviction defers until sid1 unpins
        with fc.borrow(sid1) as pinned:
            assert pinned is not None
            st2 = _run_case(tc, case_id="Case-1A", mode="pinn_pretrained", nx=101, nt=201)
            sid2 = st2["simulation_id"]
            assert fc.contains(sid1) is True
            assert fc.contains(sid2) is True

        # After unpin, deferred eviction removes sid1 and subsequent results/history report expired (410), not corrupt (409)
        assert fc.contains(sid1) is False
        assert fc.contains(sid2) is True
        r_exp = tc.get(f"/api/simulations/{sid1}/results")
        assert r_exp.status_code == 410
        assert r_exp.json()["error"]["code"] == "simulation_results_expired"

        hist = {item["simulation_id"]: item for item in tc.get("/api/simulations?limit=10").json()["items"]}
        assert hist[sid1]["results_status"] == "expired"
        assert hist[sid1]["results_available"] is False
        assert hist[sid2]["results_status"] == "available"

        # [L-1] replace_T_field isolates slice-view base buffers and enforces max_bytes
        huge_parent = np.zeros((2, 101, 201), dtype=np.float64)
        mgr._jobs[sid2].T_field = huge_parent[0, ::2, ::2]
        assert fc.contains(sid2) is True
        with fc.borrow(sid2) as snap2:
            assert snap2 is not None
            assert snap2.T_field.base is None  # copied independently of huge_parent
        oversized = np.ones((200, 300), dtype=np.float64)  # 480 KB > 250 KB cap
        assert fc.replace_T_field(sid2, oversized) is False
        assert fc.contains(sid2) is False
        assert tc.get(f"/api/simulations/{sid2}/results").status_code == 410


def test_bmem01_env_var_max_result_cache_mb_parsing_and_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    """[L-3] THERMOSIM_MAX_RESULT_CACHE_MB parses valid floats >= 0 and rejects negative/non-finite/invalid."""
    monkeypatch.setenv("THERMOSIM_MAX_RESULT_CACHE_MB", "12.5")
    s_ok = BackendSettings.from_env()
    assert s_ok.max_result_cache_mb == pytest.approx(12.5)
    assert s_ok.max_result_cache_bytes == int(12.5 * 1024 * 1024)

    monkeypatch.setenv("THERMOSIM_MAX_RESULT_CACHE_MB", "0")
    s_zero = BackendSettings.from_env()
    assert s_zero.max_result_cache_mb == 0.0
    assert s_zero.max_result_cache_bytes == 0

    for bad in ("-1", "-0.5", "nan", "inf", "not-a-number"):
        monkeypatch.setenv("THERMOSIM_MAX_RESULT_CACHE_MB", bad)
        with pytest.raises(ValueError, match="THERMOSIM_MAX_RESULT_CACHE_MB"):
            BackendSettings.from_env()
