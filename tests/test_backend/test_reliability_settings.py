"""Package 3 Unit U6 TDD tests: THERMOSIM_* environment settings, validation, and test-harness isolation."""

from __future__ import annotations

from dataclasses import asdict
import logging
from pathlib import Path
import re

from fastapi.testclient import TestClient
import pytest

from tests._e2e_support import REPO_ROOT
from thermosim.backend.app import create_app
from thermosim.backend.core import BackendSettings


def test_u6_defaults_and_from_env_equality(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in (
        "THERMOSIM_CORS_ORIGINS",
        "THERMOSIM_MAX_WORKERS",
        "THERMOSIM_MAX_QUEUED_JOBS",
        "THERMOSIM_JOB_TIMEOUT_S",
        "THERMOSIM_SHUTDOWN_GRACE_S",
        "THERMOSIM_MAX_CONCURRENT_COMPARES",
        "THERMOSIM_MAX_STORED_JOBS",
        "THERMOSIM_MAX_JOB_HISTORY",
        "THERMOSIM_MAX_RESULT_CACHE_MB",
        "THERMOSIM_RUNS_DIR",
        "THERMOSIM_OUTPUTS_DIR",
        "THERMOSIM_TORCH_THREADS",
        "THERMOSIM_LOG_LEVEL",
        "THERMOSIM_HOST",
        "THERMOSIM_ALLOW_REMOTE",
        "UVICORN_HOST",
    ):
        monkeypatch.delenv(var, raising=False)

    direct = BackendSettings()
    assert direct.runs_dir is None
    assert direct.max_job_history == 1000
    assert direct.torch_threads is None
    assert direct.log_level == "INFO"

    from_env = BackendSettings.from_env()
    assert from_env.runs_dir == (REPO_ROOT / "runs" / "backend").resolve()

    d_direct = asdict(direct)
    d_env = asdict(from_env)
    d_direct.pop("runs_dir")
    d_env.pop("runs_dir")
    assert d_direct == d_env


def test_u6_env_overrides_and_empty_runs_dir_disables_persistence(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    custom_runs = tmp_path / "custom_runs"
    monkeypatch.setenv("THERMOSIM_MAX_WORKERS", "3")
    monkeypatch.setenv("THERMOSIM_MAX_QUEUED_JOBS", "9")
    monkeypatch.setenv("THERMOSIM_JOB_TIMEOUT_S", "45.5")
    monkeypatch.setenv("THERMOSIM_SHUTDOWN_GRACE_S", "4.0")
    monkeypatch.setenv("THERMOSIM_MAX_CONCURRENT_COMPARES", "4")
    monkeypatch.setenv("THERMOSIM_MAX_STORED_JOBS", "32")
    monkeypatch.setenv("THERMOSIM_MAX_JOB_HISTORY", "500")
    monkeypatch.setenv("THERMOSIM_RUNS_DIR", str(custom_runs))
    monkeypatch.setenv("THERMOSIM_TORCH_THREADS", "2")
    monkeypatch.setenv("THERMOSIM_LOG_LEVEL", "debug")

    s = BackendSettings.from_env()
    assert s.max_workers == 3
    assert s.max_queued_jobs == 9
    assert s.job_timeout_s == 45.5
    assert s.shutdown_grace_s == 4.0
    assert s.max_concurrent_compares == 4
    assert s.max_stored_jobs == 32
    assert s.max_job_history == 500
    assert s.runs_dir == custom_runs.resolve()
    assert s.torch_threads == 2
    assert s.log_level == "DEBUG"

    # Empty string disables persistence cleanly
    monkeypatch.setenv("THERMOSIM_RUNS_DIR", "   ")
    s_off = BackendSettings.from_env()
    assert s_off.runs_dir is None


@pytest.mark.parametrize(
    "var,val",
    [
        ("THERMOSIM_MAX_WORKERS", "0"),
        ("THERMOSIM_MAX_WORKERS", "abc"),
        ("THERMOSIM_MAX_QUEUED_JOBS", "-2"),
        ("THERMOSIM_JOB_TIMEOUT_S", "0"),
        ("THERMOSIM_JOB_TIMEOUT_S", "nan"),
        ("THERMOSIM_SHUTDOWN_GRACE_S", "-1"),
        ("THERMOSIM_MAX_CONCURRENT_COMPARES", "0"),
        ("THERMOSIM_MAX_STORED_JOBS", "0"),
        ("THERMOSIM_MAX_JOB_HISTORY", "0"),
        ("THERMOSIM_TORCH_THREADS", "0"),
        ("THERMOSIM_LOG_LEVEL", "TRACE"),
    ],
)
def test_u6_bad_env_values_fail_fast_with_var_name(
    monkeypatch: pytest.MonkeyPatch, var: str, val: str
) -> None:
    monkeypatch.setenv(var, val)
    with pytest.raises(ValueError, match=re.escape(var)):
        BackendSettings.from_env()


def test_u6_outputs_dir_without_checkpoints_fails_fast(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    empty_outputs = tmp_path / "empty_outputs"
    empty_outputs.mkdir()
    monkeypatch.setenv("THERMOSIM_OUTPUTS_DIR", str(empty_outputs))
    with pytest.raises(ValueError, match="THERMOSIM_OUTPUTS_DIR"):
        BackendSettings.from_env()


def test_u6_startup_logs_effective_settings(caplog: pytest.LogCaptureFixture, tmp_path: Path) -> None:
    caplog.set_level(logging.INFO, logger="thermosim.backend")
    app = create_app(BackendSettings(runs_dir=tmp_path / "runs", log_level="INFO"))
    with TestClient(app):
        pass
    msgs = [rec.getMessage() for rec in caplog.records if rec.name == "thermosim.backend"]
    assert any(
        "backend_startup" in m and "runs_dir=" in m and "outputs_dir=" in m and "log_level=INFO" in m
        for m in msgs
    ), msgs


def test_u6_every_live_uvicorn_test_sets_isolated_runs_dir() -> None:
    """Guard against live-server tests accidentally writing into the repo's runs/backend."""
    tests_root = REPO_ROOT / "tests"
    hits = []
    for py_file in sorted(tests_root.rglob("*.py")):
        if py_file.name == "test_reliability_settings.py":
            continue
        text = py_file.read_text(encoding="utf-8")
        if "thermosim.backend.app:app" in text:
            hits.append((py_file.relative_to(REPO_ROOT), text))

    assert hits, "Expected at least one live-server test file"
    for rel_path, text in hits:
        assert "THERMOSIM_RUNS_DIR" in text, (
            f"{rel_path} launches thermosim.backend.app:app without setting THERMOSIM_RUNS_DIR"
        )


def test_u6_torch_threads_applied_only_when_configured(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import torch

    calls: list[int] = []
    orig = torch.set_num_threads
    monkeypatch.setattr(torch, "set_num_threads", lambda n: calls.append(int(n)))
    try:
        with TestClient(create_app(BackendSettings(runs_dir=tmp_path / "r1"))):
            pass
        assert calls == []
        with TestClient(create_app(BackendSettings(runs_dir=tmp_path / "r2", torch_threads=4))):
            pass
        assert calls == [4]
    finally:
        monkeypatch.setattr(torch, "set_num_threads", orig)
