"""CLI entrypoint (`python -m thermosim.worker`) for keygen and outbound GPU worker."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import json
import logging
import os
from pathlib import Path
import re
import signal
import sys
import traceback

from .client import WorkerAPIClient
from .crypto import generate_ed25519_keypair, load_private_key_pem, save_private_key_secure
from .runner import WorkerConfig, WorkerRunner

log = logging.getLogger("thermosim.worker")

_SENSITIVE_QUERY_RE = re.compile(
    r"(?i)([?&](?:X-Amz-[A-Za-z0-9-]+|access_token|refresh_token|id_token|token|sig|signature|code)=)[^&#\s\"']+"
)
_SENSITIVE_HEADER_RE = re.compile(
    r"(?i)(?:[\"']?)\b((?:Authorization|X-Worker-Signature|X-Worker-Nonce|x-amz-checksum-sha256)[\"']?\s*[:=]\s*)([\"']?)(?:(?:Bearer|Basic)\s+)?[^\s,;\"']+\2"
)
_PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
    re.DOTALL,
)


def redact_sensitive_text(text: str) -> str:
    """Redact private keys, presigned URL query params, and auth headers from log text."""
    out = _PRIVATE_KEY_RE.sub("[REDACTED_PRIVATE_KEY]", text)
    out = _SENSITIVE_QUERY_RE.sub(r"\1[REDACTED]", out)
    out = _SENSITIVE_HEADER_RE.sub(r"\1[REDACTED]", out)
    return out


class _SensitiveLogFilter(logging.Filter):
    """Defense-in-depth log filter ensuring signed URLs and credentials never hit output."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
        except Exception:
            record.msg = redact_sensitive_text(str(record.msg))
            record.args = ()
        else:
            redacted = redact_sensitive_text(rendered)
            if redacted != rendered:
                record.msg = redacted
                record.args = ()
        if record.exc_info:
            try:
                tb_text = "".join(traceback.format_exception(*record.exc_info))
            except Exception:
                tb_text = "<traceback formatting failed>"
            record.exc_text = redact_sensitive_text(tb_text).rstrip("\n")
            record.exc_info = None
        elif record.exc_text:
            record.exc_text = redact_sensitive_text(record.exc_text)
        if record.stack_info:
            record.stack_info = redact_sensitive_text(record.stack_info)
        return True


def configure_worker_logging(level: int = logging.INFO) -> None:
    """Configure worker logging while suppressing httpx/httpcore URL INFO chatter and redacting secrets."""
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
    filt = _SensitiveLogFilter()
    root = logging.getLogger()
    for handler in root.handlers:
        if not any(isinstance(f, _SensitiveLogFilter) for f in handler.filters):
            handler.addFilter(filt)
    for noisy in ("httpx", "httpcore"):
        noisy_logger = logging.getLogger(noisy)
        noisy_logger.setLevel(logging.WARNING)
        if not any(isinstance(f, _SensitiveLogFilter) for f in noisy_logger.filters):
            noisy_logger.addFilter(filt)


def _default_outputs_dir() -> Path:
    return Path(__file__).resolve().parents[3] / "experiments" / "pinn" / "outputs"


def _cmd_keygen(args: argparse.Namespace) -> int:
    kp = generate_ed25519_keypair()
    key_path = Path(args.key_out).expanduser().resolve()
    saved = save_private_key_secure(key_path, kp.private_key_pem)
    # Never print private key material to stdout or logs; print public key only
    print(
        json.dumps(
            {
                "worker_id": args.worker_id,
                "private_key_path": str(saved),
                "public_key_pem": kp.public_key_pem,
            },
            indent=2,
        )
    )
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    configure_worker_logging(logging.INFO)
    worker_id = (args.worker_id or os.environ.get("THERMOSIM_WORKER_ID") or "").strip()
    cloud_url = (args.cloud_url or os.environ.get("THERMOSIM_CLOUD_API_URL") or "").strip()
    key_file = (args.key_file or os.environ.get("THERMOSIM_WORKER_PRIVATE_KEY_FILE") or "").strip()
    outputs_dir = Path(args.outputs_dir or os.environ.get("THERMOSIM_OUTPUTS_DIR") or _default_outputs_dir()).resolve()

    if not worker_id or not cloud_url:
        print("ERROR: --worker-id (or THERMOSIM_WORKER_ID) and --cloud-url (or THERMOSIM_CLOUD_API_URL) required.", file=sys.stderr)
        return 2
    pem_env = os.environ.get("THERMOSIM_WORKER_PRIVATE_KEY_PEM", "").strip()
    if pem_env:
        priv_key = load_private_key_pem(pem_env)
    elif key_file:
        priv_key = load_private_key_pem(Path(key_file).read_text(encoding="utf-8"))
    else:
        print("ERROR: --key-file / THERMOSIM_WORKER_PRIVATE_KEY_FILE or THERMOSIM_WORKER_PRIVATE_KEY_PEM required.", file=sys.stderr)
        return 2

    cfg = WorkerConfig(
        worker_id=worker_id,
        cloud_api_url=cloud_url,
        outputs_dir=outputs_dir,
        heartbeat_interval_s=float(args.heartbeat_s),
        poll_interval_s=float(args.poll_s),
    )
    client = WorkerAPIClient(base_url=cloud_url, worker_id=worker_id, private_key=priv_key)
    runner = WorkerRunner(config=cfg, client=client)

    def _handle_sig(_signum: int, _frame: object) -> None:
        log.info("worker_shutdown_signal_received")
        runner.stop_event.set()

    signal.signal(signal.SIGINT, _handle_sig)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_sig)

    try:
        log.info(
            "worker_started worker_id=%s cuda=%s gpu=%s checkpoints=%d",
            worker_id,
            runner.cuda_available,
            runner.gpu_name,
            len(runner.checkpoint_hashes),
        )
        runner.run_forever()
    finally:
        runner.close()
        client.close()
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m thermosim.worker", description="THERMOSIM AI Local GPU Worker CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_kg = sub.add_parser("keygen", help="Generate Ed25519 worker identity keypair safely")
    p_kg.add_argument("--worker-id", required=True)
    p_kg.add_argument("--key-out", default="runs/worker/worker_ed25519.pem")

    p_run = sub.add_parser("run", help="Run outbound-only GPU simulation worker loop")
    p_run.add_argument("--worker-id", default=None)
    p_run.add_argument("--cloud-url", default=None)
    p_run.add_argument("--key-file", default=None)
    p_run.add_argument("--outputs-dir", default=None)
    p_run.add_argument("--heartbeat-s", type=float, default=10.0)
    p_run.add_argument("--poll-s", type=float, default=2.0)

    ns = parser.parse_args(list(argv) if argv is not None else None)
    if ns.command == "keygen":
        return _cmd_keygen(ns)
    return _cmd_run(ns)


if __name__ == "__main__":
    raise SystemExit(main())
