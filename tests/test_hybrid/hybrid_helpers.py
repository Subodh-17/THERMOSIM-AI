"""Shared torch-free fixtures and helpers for TASK 018 hybrid tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import time
from typing import Any

from cryptography.hazmat.primitives.asymmetric import ed25519, rsa
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat
import jwt

from thermosim.backend.app import create_app
from thermosim.backend.artifacts import LocalDirectoryArtifactStore
from thermosim.backend.auth import OIDCVerifier, WorkerSignatureVerifier, build_worker_signing_payload
from thermosim.backend.core import BackendSettings
from thermosim.backend.hybrid_repo import SQLiteHybridRepository


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def migration_sql_files() -> list[Path]:
    """All schema migrations in apply order (001, 002, ...)."""
    return sorted((repo_root() / "infra" / "migrations").glob("[0-9][0-9][0-9]_*.sql"))


def apply_all_migrations(conn: Any) -> None:
    for sql_path in migration_sql_files():
        conn.execute(sql_path.read_text(encoding="utf-8"))


def expected_checkpoint_hashes_from_manifests(outputs_dir: Path) -> dict[str, str]:
    """Read canonical model.pt SHA-256 hashes from eval_manifest.json (zero torch dependency)."""
    out: dict[str, str] = {}
    for cid in ("Case-0", "Case-1A", "Case-1B", "Case-2A", "Case-2B"):
        ev_p = outputs_dir / cid / "eval_manifest.json"
        if ev_p.is_file():
            data = json.loads(ev_p.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("checkpoint_sha256"), str):
                out[cid] = data["checkpoint_sha256"]
                continue
        pt_p = outputs_dir / cid / "model.pt"
        if pt_p.is_file():
            out[cid] = hashlib.sha256(pt_p.read_bytes()).hexdigest()
    return out


def generate_ed25519_test_keys() -> tuple[ed25519.Ed25519PrivateKey, str]:
    priv = ed25519.Ed25519PrivateKey.generate()
    pub_pem = priv.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo).decode("utf-8")
    return priv, pub_pem


def sign_test_worker_headers(
    *,
    worker_id: str,
    private_key: ed25519.Ed25519PrivateKey,
    method: str,
    path: str,
    body: bytes,
    now_fn: Any,
    nonce: str,
) -> dict[str, str]:
    ts_str = str(int(now_fn()))
    payload = build_worker_signing_payload(method=method, path=path, timestamp=ts_str, nonce=nonce, body=body)
    return {
        "X-Worker-Id": worker_id,
        "X-Worker-Timestamp": ts_str,
        "X-Worker-Nonce": nonce,
        "X-Worker-Signature": private_key.sign(payload).hex(),
    }


class MutableClock:
    def __init__(self, start: datetime | None = None) -> None:
        self.now_dt = start or datetime(2026, 12, 16, 13, 0, 0, tzinfo=timezone.utc)

    def now_dt_fn(self) -> datetime:
        return self.now_dt

    def now_ts(self) -> float:
        return self.now_dt.timestamp()

    def advance(self, seconds: float) -> None:
        self.now_dt = self.now_dt + timedelta(seconds=seconds)


class OIDCIssuerFixture:
    """Real RSA-2048 JWKS + JWT token minter for tests (zero mock signature verification)."""

    def __init__(self, issuer: str = "https://auth.example.supabase.co/auth/v1", audience: str = "authenticated") -> None:
        self.issuer = issuer
        self.audience = audience
        self._priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.kid = "test-rsa-key-1"
        jwk_dict = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self._priv.public_key()))
        jwk_dict["kid"] = self.kid
        jwk_dict["use"] = "sig"
        jwk_dict["alg"] = "RS256"
        self.jwks = {"keys": [jwk_dict]}

    def make_verifier(self) -> OIDCVerifier:
        return OIDCVerifier(issuer=self.issuer, audience=self.audience, static_jwks=self.jwks)

    def mint(
        self,
        sub: str,
        *,
        role: str = "runner",
        ttl_s: int = 3600,
    ) -> str:
        now = int(time.time())
        claims = {
            "sub": sub,
            "iss": self.issuer,
            "aud": self.audience,
            "iat": now,
            "exp": now + ttl_s,
            "app_metadata": {"thermosim_role": role},
        }
        return jwt.encode(claims, self._priv, algorithm="RS256", headers={"kid": self.kid})


def make_hybrid_harness(
    tmp_path: Path,
    *,
    outputs_dir: Path | None = None,
    max_concurrent_compares: int = 1,
    reaper_interval_s: float = 3600.0,
    **settings_overrides: Any,
) -> dict[str, Any]:
    clock = MutableClock()
    oidc_fx = OIDCIssuerFixture()
    repo = SQLiteHybridRepository(tmp_path / "hybrid.db", now_fn=clock.now_dt_fn)
    art_store = LocalDirectoryArtifactStore(tmp_path / "r2_bucket")
    eff_outputs = outputs_dir or (repo_root() / "experiments" / "pinn" / "outputs")

    settings = BackendSettings(
        deployment_mode="hybrid_api",
        outputs_dir=eff_outputs,
        runs_dir=None,
        cors_origins=("https://thermosim-ai.pages.dev",),
        max_concurrent_compares=max_concurrent_compares,
        max_user_active_jobs=4,
        max_queued_jobs=16,
        worker_lease_s=30.0,
        worker_stale_after_s=20.0,
        worker_offline_after_s=60.0,
        allow_unconfigured_hybrid_for_tests=True,
        **settings_overrides,
    )
    worker_verifier = WorkerSignatureVerifier(
        get_worker=repo.get_worker,
        consume_nonce=repo.consume_worker_nonce,
        now_fn=clock.now_ts,
    )
    app = create_app(
        settings,
        hybrid_repo=repo,
        artifact_store=art_store,
        oidc_verifier=oidc_fx.make_verifier(),
        worker_verifier=worker_verifier,
        reaper_interval_s=reaper_interval_s,
    )
    return {
        "app": app,
        "settings": settings,
        "repo": repo,
        "art_store": art_store,
        "oidc": oidc_fx,
        "clock": clock,
        "outputs_dir": eff_outputs,
    }


def enroll_active_worker(repo: SQLiteHybridRepository, worker_id: str = "rtx5070-test") -> tuple[str, ed25519.Ed25519PrivateKey]:
    priv, pub_pem = generate_ed25519_test_keys()
    repo.register_worker(
        worker_id=worker_id,
        display_name="RTX 5070 Test Laptop",
        public_key_pem=pub_pem,
        initial_status="active",
    )
    return worker_id, priv


def find_pg_bin() -> Path | None:
    env_bin = os.environ.get("THERMOSIM_POSTGRES_BIN")
    if env_bin and (Path(env_bin) / "initdb.exe").is_file():
        return Path(env_bin)
    pg18 = Path(r"C:\Program Files\PostgreSQL\18\bin")
    if (pg18 / "initdb.exe").is_file() and (pg18 / "pg_ctl.exe").is_file():
        return pg18
    which_initdb = shutil.which("initdb")
    if which_initdb:
        return Path(which_initdb).parent
    return None


def pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class LocalPostgresCluster:
    """Ephemeral isolated PostgreSQL cluster bound to 127.0.0.1:<free_port>."""

    def __init__(self, pg_bin: Path, root: Path) -> None:
        self.pg_bin = pg_bin
        self.root = root
        self.data_dir = root / "data"
        self.log_file = root / "postgres.log"
        self.port = pick_free_port()
        self.user = "thermosim_test"
        self.dbname = "thermosim_hybrid_test"

    def init_and_start(self) -> str:
        import psycopg

        initdb_exe = str(self.pg_bin / ("initdb.exe" if os.name == "nt" else "initdb"))
        pg_ctl_exe = str(self.pg_bin / ("pg_ctl.exe" if os.name == "nt" else "pg_ctl"))
        subprocess.run(
            [initdb_exe, "-D", str(self.data_dir), "-U", self.user, "-A", "trust", "--encoding=UTF8", "--no-locale"],
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        )
        subprocess.run(
            [
                pg_ctl_exe,
                "-D",
                str(self.data_dir),
                "-l",
                str(self.log_file),
                "-o",
                f"-p {self.port} -h 127.0.0.1",
                "-w",
                "start",
            ],
            check=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=60,
        )
        admin_dsn = f"postgresql://{self.user}@127.0.0.1:{self.port}/postgres"
        with psycopg.connect(admin_dsn, autocommit=True) as conn:
            conn.execute(f"CREATE DATABASE {self.dbname}")
        return self.dsn()

    def dsn(self) -> str:
        return f"postgresql://{self.user}@127.0.0.1:{self.port}/{self.dbname}"

    def restart(self) -> None:
        pg_ctl_exe = str(self.pg_bin / ("pg_ctl.exe" if os.name == "nt" else "pg_ctl"))
        subprocess.run(
            [
                pg_ctl_exe,
                "-D",
                str(self.data_dir),
                "-l",
                str(self.log_file),
                "-o",
                f"-p {self.port} -h 127.0.0.1",
                "-w",
                "restart",
            ],
            check=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=60,
        )

    def stop(self) -> None:
        pg_ctl_exe = str(self.pg_bin / ("pg_ctl.exe" if os.name == "nt" else "pg_ctl"))
        if self.data_dir.exists():
            subprocess.run(
                [pg_ctl_exe, "-D", str(self.data_dir), "-m", "immediate", "-w", "stop"],
                check=False,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=30,
            )
