"""CLI entrypoint (`python -m thermosim.worker`) for keygen and outbound GPU worker."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import json
import logging
import os
from pathlib import Path
import signal
import sys

from .client import WorkerAPIClient
from .crypto import generate_ed25519_keypair, load_private_key_pem, save_private_key_secure
from .runner import WorkerConfig, WorkerRunner

log = logging.getLogger("thermosim.worker")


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
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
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
