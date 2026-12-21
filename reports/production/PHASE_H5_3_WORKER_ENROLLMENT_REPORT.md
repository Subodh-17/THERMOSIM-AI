# Phase H5.3 — RTX 5070 Worker Enrollment Report

**Date:** 2026-12-21 (IST / UTC)
**Status:** **PASS** (Worker Enrolled, Authenticated, Online & Healthy)
**Worker ID:** `rtx5070-laptop-01`
**Cloud API Target:** `https://thermosim-cloud-api-4dkc.onrender.com` (strictly outbound HTTPS)
**Database:** Supabase `lydjkfrldbqlfccjbjck` (`public.workers`)

---

## 1. Key Generation & Secret Hygiene

- Executed documented CLI:
  ```powershell
  .\.venv\Scripts\python.exe -m thermosim.worker keygen --worker-id rtx5070-laptop-01 --key-out runs/worker/worker_ed25519.pem
  ```
- Private key path: `runs/worker/worker_ed25519.pem`
  - Confirmed git-ignored via `.gitignore:15:runs/` (`git check-ignore -v`).
  - Tightened Windows NTFS ACL via `icacls /inheritance:r /grant:r "HP\Subodh:(F)"` (owner-only full control, equivalent to POSIX `0o600`).
  - Private key material was **never** printed, logged, transmitted, or committed.
- Enrolled public key only (Ed25519 SPKI PEM) in `public.workers` with `status = 'active'`, `display_name = 'Local RTX 5070 Laptop GPU'`. Zero duplicate worker rows.

---

## 2. Live Cryptographic Protocol & Replay-Protection Verification

Tested directly against `POST https://thermosim-cloud-api-4dkc.onrender.com/api/internal/workers/heartbeat`:

| Test Case | HTTP Status | Error / Result Code | Status |
| :--- | :--- | :--- | :--- |
| Missing worker auth headers | `401` | `worker_unauthorized` | **PASS** |
| Cross-plane `Authorization: Bearer` header | `403` | `forbidden` (`User Bearer authentication is forbidden on worker endpoints.`) | **PASS** |
| Invalid Ed25519 signature (`00` × 64) | `401` | `worker_signature_invalid` | **PASS** |
| Stale timestamp (`now - 120s`, outside ±30s window) | `401` | `worker_timestamp_skew` | **PASS** |
| Valid Ed25519-signed heartbeat (fresh nonce) | `200` | `cancel_requested: false` | **PASS** |
| Exact replay of same nonce + signature | `401` | `worker_replay_detected` | **PASS** |

---

## 3. Outbound-Only Daemon Startup & Live Readiness

- Hardware & runtime verified locally: `torch 2.14.0+cu130`, `CUDA = True`, `NVIDIA GeForce RTX 5070 Laptop GPU`, `vram_total_mb = 8150`.
- Started outbound-only daemon:
  ```powershell
  .\.venv\Scripts\python.exe -m thermosim.worker run --worker-id rtx5070-laptop-01 --cloud-url https://thermosim-cloud-api-4dkc.onrender.com --key-file runs/worker/worker_ed25519.pem --heartbeat-s 10 --poll-s 2
  ```
- Inbound TCP `LISTENING` socket count (`netstat -ano -p TCP`): **`21` before → `21` after** (zero new listening ports, tunnels, or firewall openings).
- Live `GET /api/health/ready`:
  ```json
  {
    "status": "ready",
    "deployment_mode": "hybrid_api",
    "database": "ok",
    "artifact_store": "ok",
    "worker_status": "online",
    "active_workers": 1
  }
  ```
- Live `GET /api/system/info`:
  - `torch_version: null` (Render Cloud API remains strictly torch-free)
  - `cuda_available: true`
  - `cuda_device_name: "NVIDIA GeForce RTX 5070 Laptop GPU"`
  - `worker_status: "online"`
  - `max_storage_bytes: 891289600` (`850 MiB`)
- Live Supabase `public.workers` row:
  - `status: "active"`, `cuda_available: true`, `vram_total_mb: 8150`
  - **`checkpoints_valid: true`** across all 5 canonical checkpoints: `Case-0`, `Case-1A`, `Case-1B`, `Case-2A`, `Case-2B`.
  - Worker polling `POST /api/internal/workers/heartbeat` & `/jobs/claim` → continuous `HTTP/1.1 200 OK` *(Phase H5.3.1 update: `httpx`/`httpcore` `INFO` logs suppressed + `_SensitiveLogFilter` added in `src/thermosim/worker/__main__.py`; patched daemon restarted as `task-10822` with zero `HTTP Request:` lines and active heartbeat verified at `05:47:30Z`.)*

---

## 4. Next Step

Worker is online and ready for **Phase 3 (Controlled Production GPU Smoke Tests: `Case-0` and `Case-2B`)** submitted from `https://thermosim-ai.vercel.app/` after refreshing the signed-in session (so the new `thermosim_role: "runner"` claim is issued in the JWT).
