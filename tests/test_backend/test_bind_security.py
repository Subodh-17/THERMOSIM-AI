"""G-28 server bind safety and deployment boundary verification tests."""

from __future__ import annotations

import logging
import os
from pathlib import Path
import socket
import subprocess
import sys

from fastapi.testclient import TestClient
import httpx
import pytest
import uvicorn

from tests._e2e_support import ManagedProcess, REPO_ROOT, free_port, new_run_dir, wait_http_ok
from thermosim.backend.app import create_app, main as backend_main
from thermosim.backend.core import (
    BackendSettings,
    extract_uvicorn_cli_host,
    is_loopback_host,
    parse_allow_remote_env,
    validate_bind_host,
)


@pytest.mark.parametrize(
    "host",
    ["127.0.0.1", "127.0.1.1", "::1", "[::1]", "localhost", "LOCALHOST", "ip6-localhost", "::ffff:127.0.0.1"],
)
def test_loopback_hosts_accepted_by_default(host: str) -> None:
    assert is_loopback_host(host) is True
    assert validate_bind_host(host, allow_remote=False) == host


@pytest.mark.parametrize(
    "host",
    ["0.0.0.0", "::", "[::]", "192.168.1.25", "10.0.0.5", "thermosim.internal", "[::ffff:192.168.1.5]"],
)
def test_non_loopback_hosts_refused_without_allow_remote_and_allowed_with_opt_in(host: str) -> None:
    assert is_loopback_host(host) is False
    with pytest.raises(ValueError, match="THERMOSIM_ALLOW_REMOTE=1"):
        validate_bind_host(host, allow_remote=False, source="THERMOSIM_HOST")
    assert validate_bind_host(host, allow_remote=True, source="THERMOSIM_HOST") == host


@pytest.mark.parametrize(
    "bad_host",
    ["", "   ", "127.0.0.1\n0.0.0.0", "127.0.0.1:8000", "http://127.0.0.1", "[::1", "127.0.0.1/24", "bad host"],
)
def test_malformed_bind_hosts_fail_with_sanitized_error(bad_host: str) -> None:
    with pytest.raises(ValueError) as exc_info:
        validate_bind_host(bad_host, allow_remote=True, source="bind_host")
    msg = str(exc_info.value)
    assert "\n" not in msg
    assert "\r" not in msg


@pytest.mark.parametrize("raw,expected", [(None, False), ("0", False), (" 0 ", False), ("1", True), (" 1 ", True)])
def test_parse_allow_remote_env_valid_values(raw: str | None, expected: bool) -> None:
    assert parse_allow_remote_env(raw) is expected


@pytest.mark.parametrize("raw", ["", "   ", "true", "false", "yes", "2", "on", "bad\nsecret"])
def test_parse_allow_remote_env_rejects_invalid_values(raw: str) -> None:
    with pytest.raises(ValueError, match="THERMOSIM_ALLOW_REMOTE") as exc_info:
        parse_allow_remote_env(raw)
    assert "\n" not in str(exc_info.value)


def test_settings_from_env_blocks_non_loopback_via_thermosim_or_uvicorn_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("THERMOSIM_ALLOW_REMOTE", raising=False)
    monkeypatch.setenv("THERMOSIM_HOST", "0.0.0.0")
    with pytest.raises(ValueError, match="THERMOSIM_ALLOW_REMOTE=1"):
        BackendSettings.from_env()

    monkeypatch.delenv("THERMOSIM_HOST", raising=False)
    monkeypatch.setenv("UVICORN_HOST", "0.0.0.0")
    with pytest.raises(ValueError, match="THERMOSIM_ALLOW_REMOTE=1"):
        BackendSettings.from_env()

    monkeypatch.setenv("THERMOSIM_ALLOW_REMOTE", "1")
    cfg = BackendSettings.from_env()
    assert cfg.allow_remote is True
    assert cfg.bind_host == "0.0.0.0"


def test_extract_uvicorn_cli_host_and_from_env_enforcement(monkeypatch: pytest.MonkeyPatch) -> None:
    assert extract_uvicorn_cli_host(["uvicorn", "thermosim.backend.app:app", "--host", "0.0.0.0"]) == "0.0.0.0"
    assert extract_uvicorn_cli_host(["uvicorn", "thermosim.backend.app:app", "--host=::"]) == "::"
    assert extract_uvicorn_cli_host(["uvicorn", "thermosim.backend.app:app", "--port", "8000"]) is None

    monkeypatch.delenv("THERMOSIM_ALLOW_REMOTE", raising=False)
    monkeypatch.delenv("THERMOSIM_HOST", raising=False)
    monkeypatch.delenv("UVICORN_HOST", raising=False)
    monkeypatch.setattr(sys, "argv", ["uvicorn.exe", "thermosim.backend.app:app", "--host", "0.0.0.0", "--port", "8000"])
    with pytest.raises(ValueError, match="THERMOSIM_ALLOW_REMOTE=1"):
        BackendSettings.from_env()


def test_programmatic_uvicorn_server_refuses_non_loopback_before_socket_bind(
    caplog: pytest.LogCaptureFixture, tmp_path: Path
) -> None:
    caplog.set_level(logging.ERROR, logger="thermosim.backend")
    port = free_port()
    app = create_app(BackendSettings(runs_dir=tmp_path / "runs", log_level="INFO"))
    server = uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=port, log_level="warning"))

    with pytest.raises(SystemExit):
        server.run()

    assert server.started is False
    assert any("bind_guard_blocked" in rec.message for rec in caplog.records)
    # Confirm port was never bound
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        assert probe.connect_ex(("127.0.0.1", port)) != 0


def test_remote_opt_in_emits_explicit_security_warning(
    caplog: pytest.LogCaptureFixture, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    caplog.set_level(logging.WARNING, logger="thermosim.backend")
    monkeypatch.setenv("THERMOSIM_ALLOW_REMOTE", "1")
    monkeypatch.setenv("THERMOSIM_HOST", "0.0.0.0")
    monkeypatch.setenv("THERMOSIM_RUNS_DIR", str(tmp_path / "runs"))

    cfg = BackendSettings.from_env()
    app = create_app(cfg)
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200

    assert any("remote_bind_enabled" in rec.message and "TLS" in rec.message for rec in caplog.records)


def test_cli_main_rejects_non_loopback_and_invalid_port(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("THERMOSIM_ALLOW_REMOTE", raising=False)
    rc = backend_main(["--host", "0.0.0.0", "--port", "8000"])
    err = capsys.readouterr().err
    assert rc == 2
    assert "THERMOSIM_ALLOW_REMOTE=1" in err

    rc_port = backend_main(["--host", "127.0.0.1", "--port", "70000"])
    err_port = capsys.readouterr().err
    assert rc_port == 2
    assert "65535" in err_port


def test_subprocess_uvicorn_and_module_cli_bind_guard_and_loopback_boot() -> None:
    run_dir = new_run_dir("bind_guard")
    port_blocked_uv = free_port()
    port_ok = free_port()

    env_clean = os.environ.copy()
    env_clean.pop("THERMOSIM_ALLOW_REMOTE", None)
    env_clean.pop("THERMOSIM_HOST", None)
    env_clean.pop("UVICORN_HOST", None)
    env_clean["THERMOSIM_RUNS_DIR"] = str(run_dir / "runs")

    # 1. `python -m uvicorn ... --host 0.0.0.0` must fail before binding port
    r_uv = subprocess.run(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "thermosim.backend.app:app",
            "--host",
            "0.0.0.0",
            "--port",
            str(port_blocked_uv),
        ],
        cwd=str(REPO_ROOT),
        env=env_clean,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert r_uv.returncode != 0
    assert "THERMOSIM_ALLOW_REMOTE=1" in (r_uv.stdout + r_uv.stderr)

    # 2. `python -m thermosim.backend --host 127.0.0.1 --port <free>` boots cleanly and serves /api/health
    proc = ManagedProcess(
        name="thermosim-backend-loopback",
        cmd=[sys.executable, "-m", "thermosim.backend", "--host", "127.0.0.1", "--port", str(port_ok)],
        cwd=REPO_ROOT,
        env=env_clean,
        log_path=run_dir / "backend_loopback.log",
    )
    try:
        wait_http_ok(f"http://127.0.0.1:{port_ok}/api/health", proc, timeout=30.0)
        resp = httpx.get(f"http://127.0.0.1:{port_ok}/api/health", timeout=5.0)
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
    finally:
        proc.stop()
