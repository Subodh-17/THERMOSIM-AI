"""TASK 013 Package F (A-M-MOD) contract & regression tests for CanonicalCaseCatalog extraction."""

from __future__ import annotations

from pathlib import Path
import shutil

from fastapi.testclient import TestClient
import pytest

from thermosim.backend import BackendSettings, create_app
from thermosim.backend.catalog import CanonicalCaseCatalog
from thermosim.backend.services import BackendError

REPO_ROOT = Path(__file__).resolve().parents[2]
CANONICAL_OUTPUTS = REPO_ROOT / "experiments" / "pinn" / "outputs"


def test_ammod_catalog_standalone_evidence_caching_and_invalidation(tmp_path: Path) -> None:
    """CanonicalCaseCatalog inspects all canonical cases cleanly, caches valid JSON, and invalidates on edits."""
    out_dir = tmp_path / "outputs"
    for cid in ("Case-0", "Case-1A", "Case-1B", "Case-2A", "Case-2B"):
        shutil.copytree(CANONICAL_OUTPUTS / cid, out_dir / cid)

    catalog = CanonicalCaseCatalog(out_dir)
    summaries = {c.case_id: c for c in catalog.list_cases()}
    assert set(summaries.keys()) == {"Case-0", "Case-1A", "Case-1B", "Case-1C", "Case-2A", "Case-2B"}
    assert summaries["Case-1C"].checkpoint_available is False
    assert summaries["Case-1C"].scientifically_validated is False
    assert summaries["Case-1A"].checkpoint_available is True

    detail = catalog.get_case("Case-2A")
    assert detail.case_id == "Case-2A"
    assert detail.canonical_metrics is not None

    with pytest.raises(KeyError):
        catalog.get_case("Case-NonExistent")

    # Content-addressed cache invalidates when metrics.json changes
    metrics_p = out_dir / "Case-0" / "metrics.json"
    metrics_p.write_text("{corrupt", encoding="utf-8")
    data, err = catalog.read_canonical_evidence("Case-0")
    assert data is None
    assert err == "corrupt_json"

    # Tampered model.pt detected even with valid metrics JSON
    shutil.copy2(CANONICAL_OUTPUTS / "Case-0" / "metrics.json", metrics_p)
    pt_p = out_dir / "Case-0" / "model.pt"
    pt_p.write_bytes(pt_p.read_bytes() + b"\x00")
    _, err_sha = catalog.read_canonical_evidence("Case-0")
    assert err_sha == "checkpoint_hash_mismatch"


def test_ammod_manager_delegation_preserves_api_and_internal_hooks(tmp_path: Path) -> None:
    """SimulationManager delegates cleanly to self.catalog while preserving API & internal helper contracts."""
    app = create_app(BackendSettings(runs_dir=tmp_path / "runs_cat"))
    with TestClient(app) as tc:
        mgr = app.state.manager
        assert isinstance(mgr.catalog, CanonicalCaseCatalog)

        # Public API route parity
        r_list = tc.get("/api/simulations/cases")
        assert r_list.status_code == 200
        assert [c["case_id"] for c in r_list.json()] == [c.case_id for c in mgr.catalog.list_cases()]

        r_detail = tc.get("/api/simulations/cases/Case-1A")
        assert r_detail.status_code == 200
        assert r_detail.json()["case_id"] == "Case-1A"

        r_404 = tc.get("/api/simulations/cases/Unknown-Case")
        assert r_404.status_code == 404
        assert r_404.json()["error"]["code"] == "case_not_found"

        # Preserved internal delegator methods on SimulationManager
        has_ckpt, mtype, sha, cfg = mgr._case_checkpoint_info("Case-1A")
        assert has_ckpt is True and mtype == "step_lifted" and isinstance(sha, str) and cfg is not None
        metrics, ev_err = mgr._read_canonical_evidence("Case-1A", expected_ckpt_sha=sha)
        assert ev_err is None and isinstance(metrics, dict)
        assert mgr._read_canonical_metrics("Case-1A") == metrics

        with pytest.raises(BackendError) as exc_info:
            mgr.get_case("Unknown-Case")
        assert exc_info.value.status_code == 404 and exc_info.value.code == "case_not_found"
