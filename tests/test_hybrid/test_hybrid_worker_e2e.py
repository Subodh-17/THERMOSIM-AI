"""Full E2E hybrid vertical slice tests exercising real RTX 5070 / PyTorch WorkerRunner over signed HTTP."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import threading
import time

from fastapi.testclient import TestClient
import numpy as np
import pytest

from thermosim.backend.artifacts import LocalDirectoryArtifactStore
from thermosim.backend.binary_protocol import decode_binary_envelope
from thermosim.backend.core import BackendRuntime, BackendSettings
from thermosim.backend.hybrid_repo import SQLiteHybridRepository
from thermosim.backend.schemas import SimulationRunRequest
from thermosim.backend.services import SimulationManager
from thermosim.worker import WorkerAPIClient, WorkerConfig, WorkerRunner

from .hybrid_helpers import enroll_active_worker, make_hybrid_harness, repo_root


def test_e2e_authenticated_cloud_to_local_worker_vertical_slice_and_cancel(tmp_path: Path) -> None:
    """Verify full authenticated OIDC -> Cloud API -> WorkerRunner vertical slice, parity, custom overrides, and shutdown."""
    h = make_hybrid_harness(tmp_path)
    repo: SQLiteHybridRepository = h["repo"]
    art_store: LocalDirectoryArtifactStore = h["art_store"]
    wid, priv = enroll_active_worker(repo)
    tok = h["oidc"].mint("demo-reviewer", role="runner")

    kg_res = subprocess.run(
        [sys.executable, "-m", "thermosim.worker", "keygen", "--worker-id", "kg-test", "--key-out", str(tmp_path / "kg.pem")],
        cwd=str(repo_root()),
        env={**dict(__import__("os").environ), "PYTHONPATH": str(repo_root() / "src")},
        capture_output=True,
        text=True,
        check=True,
    )
    assert "PRIVATE KEY" not in kg_res.stdout
    assert "PUBLIC KEY" in kg_res.stdout

    def _presigned_put_to_local_r2(put_url: str, headers: dict[str, str], payload: bytes) -> None:
        idx = put_url.index("/put/") + len("/put/")
        obj_key = put_url[idx:].split("?", 1)[0]
        assert int(headers["Content-Length"]) == len(payload)
        art_store.write_direct(obj_key, payload)

    with TestClient(h["app"]) as tc:
        wclient = WorkerAPIClient(
            base_url="http://testserver",
            worker_id=wid,
            private_key=priv,
            client=tc,  # type: ignore[arg-type]
            upload_put_fn=_presigned_put_to_local_r2,
            now_fn=h["clock"].now_ts,
        )
        runner = WorkerRunner(
            config=WorkerConfig(
                worker_id=wid,
                cloud_api_url="http://testserver",
                outputs_dir=h["outputs_dir"],
                heartbeat_interval_s=0.15,
                poll_interval_s=0.1,
            ),
            client=wclient,
        )
        try:
            hb = runner.send_heartbeat()
            assert hb["checkpoints_valid"] is True

            # 1. Canonical Case-0 PINN pretrained end-to-end execution
            r_sub = tc.post(
                "/api/simulations/run",
                json={"case_id": "Case-0", "execution_mode": "pinn_pretrained", "nx": 101, "nt": 201},
                headers={"Authorization": f"Bearer {tok}"},
            )
            assert r_sub.status_code == 202
            sim_id = r_sub.json()["simulation_id"]

            assert runner.run_once() is True

            st = tc.get(f"/api/simulations/{sim_id}/status", headers={"Authorization": f"Bearer {tok}"}).json()
            assert st["status"] == "completed"
            assert st["is_canonical"] is True
            assert st["scientifically_validated"] is True
            assert st["validation_status"] == "pass"

            r_res = tc.get(f"/api/simulations/{sim_id}/results", headers={"Authorization": f"Bearer {tok}"})
            assert r_res.status_code == 200
            T_cloud = np.asarray(r_res.json()["temperature_field"]["data"], dtype=np.float64)
            assert T_cloud.shape == (201, 101)
            assert np.all(np.isfinite(T_cloud))

            r_bin = tc.get(f"/api/simulations/{sim_id}/results?encoding=binary&dtype=float64", headers={"Authorization": f"Bearer {tok}"})
            assert r_bin.status_code == 200
            _kind, _dtype, decoded_meta, decoded_arrays = decode_binary_envelope(r_bin.content)
            assert decoded_meta["metadata"]["simulation_id"] == sim_id
            assert np.allclose(decoded_arrays["temperature_field"], T_cloud)

            # Canonical /compare retains overall_status == "pass" and populates canonical_validation_baseline + full reference_config
            r_cmp = tc.post(
                f"/api/simulations/{sim_id}/compare",
                json={"reference_solver": "auto", "include_fields": True},
                headers={"Authorization": f"Bearer {tok}"},
            )
            assert r_cmp.status_code == 200
            cmp_body = r_cmp.json()
            assert cmp_body["metrics"]["relative_l2_delta_t"] < 0.03
            assert cmp_body["validation_assessment"]["overall_status"] == "pass"
            assert cmp_body["canonical_validation_baseline"] is not None
            assert cmp_body["reference_config"]["reference_kind"] == "analytical_exact"

            # Byte-for-byte scientific parity with local workstation SimulationManager
            local_mgr = SimulationManager(BackendRuntime(BackendSettings(outputs_dir=h["outputs_dir"])), store=None)
            try:
                loc_st = local_mgr.submit_simulation(
                    SimulationRunRequest(case_id="Case-0", execution_mode="pinn_pretrained", nx=101, nt=201, wait_for_completion=False)
                )
                with local_mgr._jobs_lock:
                    loc_job = local_mgr._jobs[loc_st.simulation_id]
                assert loc_job.done_event.wait(timeout=30.0)
                loc_res = local_mgr.get_results(loc_st.simulation_id)
                T_local = np.asarray(loc_res.temperature_field.data, dtype=np.float64)
                assert np.max(np.abs(T_cloud - T_local)) == 0.0
            finally:
                local_mgr.shutdown()
                local_mgr.runtime.shutdown()

            # 2. Overridden canonical simulation runs cleanly through WorkerRunner & Cloud /compare (CRITICAL #2 fix)
            r_ov = tc.post(
                "/api/simulations/run",
                json={
                    "case_id": "Case-0",
                    "execution_mode": "reference",
                    "nx": 21,
                    "nt": 21,
                    "material": {"name": "Modified Steel", "k": 55.0, "rho": 7850.0, "cp": 460.0},
                },
                headers={"Authorization": f"Bearer {tok}"},
            )
            assert r_ov.status_code == 202
            ov_id = r_ov.json()["simulation_id"]
            assert runner.run_once() is True
            st_ov = tc.get(f"/api/simulations/{ov_id}/status", headers={"Authorization": f"Bearer {tok}"}).json()
            assert st_ov["status"] == "completed"
            assert st_ov["is_canonical"] is False
            r_cmp_ov = tc.post(
                f"/api/simulations/{ov_id}/compare",
                json={"reference_solver": "crank_nicolson"},
                headers={"Authorization": f"Bearer {tok}"},
            )
            assert r_cmp_ov.status_code == 200
            # R1-SCI-1: hybrid /compare discloses the same caveats as local mode (was hard-coded []).
            lims = r_cmp_ov.json()["limitations"]
            assert any(lim.startswith("Custom configuration:") for lim in lims)
            assert any("produced by a reference solver" in lim for lim in lims)
            assert cmp_body["limitations"] == []  # canonical PINN on its validated grid: nothing to disclose

            # 3. Corrupted R2 object fails closed (409)
            row = repo.get_job_for_owner(sim_id, "demo-reviewer")
            assert row is not None
            art_store.write_direct(row["result_object_key"], b"corrupted-bytes")
            assert tc.get(f"/api/simulations/{sim_id}/results", headers={"Authorization": f"Bearer {tok}"}).status_code == 409

            # 4. Pre-submit worker execution failure reports /fail cleanly instead of stranding lease (HIGH #5 fix)
            repo.enqueue_job(
                simulation_id="bad-worker-req",
                owner_sub="demo-reviewer",
                idempotency_key=None,
                is_canonical=False,
                request_json={"case_id": "UnknownCase", "execution_mode": "reference"},
            )
            claimed_bad = wclient.claim_job()
            assert claimed_bad is not None and claimed_bad["simulation_id"] == "bad-worker-req"
            runner._run_claimed_job(claimed_bad)
            bad_st = tc.get("/api/simulations/bad-worker-req/status", headers={"Authorization": f"Bearer {tok}"}).json()
            assert bad_st["status"] == "failed"

            # 5. Queued & running cancellation + laptop shutdown abort
            r_q = tc.post(
                "/api/simulations/run",
                json={"case_id": "Case-0", "execution_mode": "pinn_train", "training_options": {"adam_steps": 500}},
                headers={"Authorization": f"Bearer {tok}"},
            )
            q_id = r_q.json()["simulation_id"]
            assert tc.post(f"/api/simulations/{q_id}/cancel", headers={"Authorization": f"Bearer {tok}"}).json()["status"] == "cancelled"

            r_run2 = tc.post(
                "/api/simulations/run",
                json={"case_id": "Case-0", "execution_mode": "pinn_train", "training_options": {"adam_steps": 500}},
                headers={"Authorization": f"Bearer {tok}"},
            )
            sim2 = r_run2.json()["simulation_id"]
            claimed2 = wclient.claim_job()
            assert claimed2 is not None and claimed2["simulation_id"] == sim2
            assert tc.post(f"/api/simulations/{sim2}/cancel", headers={"Authorization": f"Bearer {tok}"}).status_code == 200
            runner._run_claimed_job(claimed2)
            assert tc.get(f"/api/simulations/{sim2}/status", headers={"Authorization": f"Bearer {tok}"}).json()["status"] == "cancelled"

            r_run3 = tc.post(
                "/api/simulations/run",
                json={"case_id": "Case-0", "execution_mode": "pinn_train", "training_options": {"adam_steps": 2000}},
                headers={"Authorization": f"Bearer {tok}"},
            )
            sim3 = r_run3.json()["simulation_id"]
            claimed3 = wclient.claim_job()
            assert claimed3 is not None and claimed3["simulation_id"] == sim3

            def _trigger_shutdown() -> None:
                time.sleep(0.15)
                runner.stop_event.set()

            sd_thread = threading.Thread(target=_trigger_shutdown, daemon=True)
            sd_thread.start()
            runner._run_claimed_job(claimed3)
            sd_thread.join(timeout=2.0)
            assert tc.get(f"/api/simulations/{sim3}/status", headers={"Authorization": f"Bearer {tok}"}).json()["status"] == "cancelled"
        finally:
            runner.close()
            wclient.close()


def test_worker_keeps_renewing_lease_during_slow_artifact_upload(tmp_path: Path) -> None:
    """R1-ARCH-1: heartbeats (lease renewals) must continue while the result artifact uploads."""
    h = make_hybrid_harness(tmp_path)
    art_store: LocalDirectoryArtifactStore = h["art_store"]
    wid, priv = enroll_active_worker(h["repo"])
    tok = h["oidc"].mint("slow-uplink", role="runner")
    upload_window: dict[str, float] = {}

    def _slow_put(put_url: str, headers: dict[str, str], payload: bytes) -> None:
        upload_window["start"] = time.monotonic()
        time.sleep(1.0)  # ~6 heartbeat intervals
        obj_key = put_url[put_url.index("/put/") + len("/put/"):].split("?", 1)[0]
        art_store.write_direct(obj_key, payload)
        upload_window["end"] = time.monotonic()

    with TestClient(h["app"]) as tc:
        wclient = WorkerAPIClient(
            base_url="http://testserver", worker_id=wid, private_key=priv, client=tc,  # type: ignore[arg-type]
            upload_put_fn=_slow_put, now_fn=h["clock"].now_ts,
        )
        beats: list[tuple[float, str, str | None]] = []
        real_heartbeat = wclient.heartbeat

        def _spy_heartbeat(**kw):  # type: ignore[no-untyped-def]
            beats.append((time.monotonic(), kw.get("stage"), kw.get("active_job_id")))
            return real_heartbeat(**kw)

        wclient.heartbeat = _spy_heartbeat  # type: ignore[method-assign]
        runner = WorkerRunner(
            config=WorkerConfig(
                worker_id=wid, cloud_api_url="http://testserver", outputs_dir=h["outputs_dir"],
                heartbeat_interval_s=0.15, poll_interval_s=0.1,
            ),
            client=wclient,
        )
        try:
            assert runner.send_heartbeat()["checkpoints_valid"] is True  # worker online before submit
            r = tc.post(
                "/api/simulations/run",
                json={"case_id": "Case-0", "execution_mode": "reference", "nx": 21, "nt": 21},
                headers={"Authorization": f"Bearer {tok}"},
            )
            assert r.status_code == 202, r.text
            sim_id = r.json()["simulation_id"]
            assert runner.run_once() is True
            st = tc.get(f"/api/simulations/{sim_id}/status", headers={"Authorization": f"Bearer {tok}"}).json()
            assert st["status"] == "completed"
        finally:
            runner.close()

    during = [b for b in beats if upload_window["start"] <= b[0] <= upload_window["end"]]
    assert len(during) >= 3, f"no lease renewal during upload: {beats}"
    assert all(stage == "uploading" and job == sim_id for _t, stage, job in during)


def test_worker_retries_failed_upload_with_a_fresh_presigned_url(tmp_path: Path) -> None:
    """The presigned PUT expires with the lease (L1), so a failed upload must not retry against the old URL."""
    from thermosim.worker.client import WorkerAPIError

    h = make_hybrid_harness(tmp_path)
    art_store: LocalDirectoryArtifactStore = h["art_store"]
    wid, priv = enroll_active_worker(h["repo"])
    tok = h["oidc"].mint("flaky-uplink", role="runner")
    urls: list[str] = []

    def _put_expired_first(put_url: str, headers: dict[str, str], payload: bytes) -> None:
        urls.append(put_url)
        if len(urls) == 1:
            raise WorkerAPIError(403, "artifact_upload_failed", "Presigned PUT rejected (403).")
        obj_key = put_url[put_url.index("/put/") + len("/put/"):].split("?", 1)[0]
        art_store.write_direct(obj_key, payload)

    with TestClient(h["app"]) as tc:
        wclient = WorkerAPIClient(
            base_url="http://testserver", worker_id=wid, private_key=priv, client=tc,  # type: ignore[arg-type]
            upload_put_fn=_put_expired_first, now_fn=h["clock"].now_ts,
        )
        requested: list[int] = []
        real_request = wclient.request_upload_url

        def _spy_request(*a, **kw):  # type: ignore[no-untyped-def]
            requested.append(1)
            return real_request(*a, **kw)

        wclient.request_upload_url = _spy_request  # type: ignore[method-assign]
        runner = WorkerRunner(
            config=WorkerConfig(
                worker_id=wid, cloud_api_url="http://testserver", outputs_dir=h["outputs_dir"],
                heartbeat_interval_s=0.15, poll_interval_s=0.1,
            ),
            client=wclient,
        )
        try:
            assert runner.send_heartbeat()["checkpoints_valid"] is True
            r = tc.post(
                "/api/simulations/run",
                json={"case_id": "Case-0", "execution_mode": "reference", "nx": 21, "nt": 21},
                headers={"Authorization": f"Bearer {tok}"},
            )
            assert r.status_code == 202, r.text
            sim_id = r.json()["simulation_id"]
            assert runner.run_once() is True
            st = tc.get(f"/api/simulations/{sim_id}/status", headers={"Authorization": f"Bearer {tok}"}).json()
            assert st["status"] == "completed"
        finally:
            runner.close()

    assert len(urls) == 2 and len(requested) == 2


def test_worker_fails_the_job_when_storage_permanently_rejects_the_upload(tmp_path: Path) -> None:
    """IR-MED-01: a permanent storage rejection fails the job once (no retry) instead of leaving it uploading."""
    from thermosim.worker.client import WorkerAPIError

    h = make_hybrid_harness(tmp_path)
    wid, priv = enroll_active_worker(h["repo"])
    tok = h["oidc"].mint("bad-creds", role="runner")
    urls: list[str] = []

    def _rejected(put_url: str, headers: dict[str, str], payload: bytes) -> None:
        urls.append(put_url)
        raise WorkerAPIError(502, "artifact_upload_rejected", "Object storage rejected the upload (403).")

    with TestClient(h["app"]) as tc:
        wclient = WorkerAPIClient(
            base_url="http://testserver", worker_id=wid, private_key=priv, client=tc,  # type: ignore[arg-type]
            upload_put_fn=_rejected, now_fn=h["clock"].now_ts,
        )
        runner = WorkerRunner(
            config=WorkerConfig(
                worker_id=wid, cloud_api_url="http://testserver", outputs_dir=h["outputs_dir"],
                heartbeat_interval_s=0.15, poll_interval_s=0.1,
            ),
            client=wclient,
        )
        try:
            assert runner.send_heartbeat()["checkpoints_valid"] is True
            r = tc.post(
                "/api/simulations/run",
                json={"case_id": "Case-0", "execution_mode": "reference", "nx": 21, "nt": 21},
                headers={"Authorization": f"Bearer {tok}"},
            )
            assert r.status_code == 202, r.text
            sim_id = r.json()["simulation_id"]
            assert runner.run_once() is True
            st = tc.get(f"/api/simulations/{sim_id}/status", headers={"Authorization": f"Bearer {tok}"}).json()
            assert st["status"] == "failed", st
        finally:
            runner.close()

    assert len(urls) == 1
