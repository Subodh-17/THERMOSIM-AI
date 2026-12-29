# TASK 006 Package 7 Verification & Test Report

**Date:** 2026-12-16  
**Baseline:** `a06c1f7c840f3e47cbd77a89a532b5b61fb60886` (`master`)

---

## 1. Environment & Dependency Lock Verification (`G-07`)

1. **Active `.venv` Integrity & `pip check`:**
   - Command: `.venv\Scripts\python.exe -m pip check`
   - Result: `No broken requirements found.` (exit code `0`)
   - Verified CUDA PyTorch unchanged: `torch 2.14.0+cu130`, `torch.cuda.is_available() == True` (`NVIDIA GeForce RTX 5070 Laptop GPU`).
2. **Clean-Environment Dry-Run Resolution (Windows & Linux x86_64 CUDA 13.0):**
   - Windows target:
     `uv pip install --dry-run --python 3.11 --python-platform x86_64-pc-windows-msvc --index-strategy unsafe-best-match -r requirements.lock.txt`
     -> **`Resolved 50 packages in 1.01s`** (exit code `0`, `torch==2.14.0+cu130`, zero unpinned packages).
   - Linux target:
     `uv pip install --dry-run --python 3.11 --python-platform x86_64-unknown-linux-gnu --index-strategy unsafe-best-match -r requirements.lock.txt`
     -> **`Resolved 67 packages in 1.86s`** (exit code `0`, `torch==2.14.0+cu130` + 19 Linux CUDA/Triton pins, zero unpinned packages).
3. **Dependency Consistency Test Suite (`tests/test_dependencies_lock.py`):**
   - `3 passed` as part of final suite: group separation (`dev` includes `hypothesis`), active `.venv` parity, transitive closure completeness, and AST import + `importorskip` coverage.

---

## 2. Server Bind Safety Verification (`G-28`)

- **`tests/test_backend/test_bind_security.py`** (**39 passed parametrized & integration cases**):
  - Loopback IPv4/IPv6/hostname acceptance (`127.0.0.1`, `127.0.1.1`, `::1`, `[::1]`, `localhost`, `LOCALHOST`, `ip6-localhost`, `::ffff:127.0.0.1`).
  - Non-loopback refusal without `THERMOSIM_ALLOW_REMOTE=1` and allowance with opt-in (`0.0.0.0`, `::`, `[::]`, LAN IPs, arbitrary hostnames).
  - Sanitized single-line error rejections for malformed hosts and invalid `THERMOSIM_ALLOW_REMOTE` values (`""`, `"true"`, `"yes"`, `"2"`, newlines).
  - Pre-bind blocking via `THERMOSIM_HOST`, `UVICORN_HOST`, `uvicorn` CLI `--host 0.0.0.0` subprocess, programmatic `uvicorn.Server(uvicorn.Config(app, host="0.0.0.0"))` (confirming socket never listens), and `python -m thermosim.backend --host 0.0.0.0` (exit code `2`).
  - Live `python -m thermosim.backend --host 127.0.0.1 --port <free>` subprocess serving `200 OK` on `/api/health` and clean `ManagedProcess` shutdown.
  - Explicit `remote_bind_enabled` security warning verified when `THERMOSIM_ALLOW_REMOTE=1` permits `0.0.0.0`.
- **`tests/test_backend/test_reliability_settings.py`** (`17 passed`) updated to test `THERMOSIM_HOST`, `THERMOSIM_ALLOW_REMOTE`, and `UVICORN_HOST` cleanup parity.

---

## 3. Frontend & Full Repository Verification (Post-Final-Edit)

- **Frontend checks (`frontend/`):**
  - `npm --prefix frontend run typecheck`: `0` errors.
  - `npm --prefix frontend test`: **`7 passed (7) files / 33 passed (33) tests`**.
  - `npm --prefix frontend run build`: built in `39.55s` (`dist/assets/index-CZSyYc8N.js = 331.97 kB / 96.74 kB gzip`).
- **Full sequential repository `pytest` suite (`.\.venv\Scripts\python.exe -m pytest -v --durations=15`):**
  - Executed **after** all Package 7 code, lockfile, test, and `README.md` edits completed:
  - Result: **`212 passed in 1272.83s (0:21:12)`** (`0` failed, `0` skipped, exit code `0`).
- **Protected Assets & Hygiene:**
  - the project specification PDF SHA-256 unchanged: `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF`.
  - `src/thermosim/{physics,pinn,reference,parallel}/` & `experiments/`: zero modifications.
  - Root `runs/` absent (`False`); zero leaked `uvicorn` or `vite` server processes.
