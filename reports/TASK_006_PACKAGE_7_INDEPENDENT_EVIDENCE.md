# TASK 006 Package 7 Independent Verification Evidence

**Reviewer Session:** `ddd1dd1c-356b-4865-9066-cf3c2775ec90`  
**Date:** 2026-12-16

## Observed Probe & Test Outputs (Post-Fix)

- **Reviewer `pip check`:** `No broken requirements found.` (exit code `0`)
- **Reviewer `setuptools` check:** `78.1.0 F:\wce 2027 thermosim AI\.venv\Lib\site-packages\setuptools\__init__.py`
- **Reviewer `pytest tests/test_dependencies_lock.py -v`:** `3 passed in 3.09s`
- **Clean Lock Resolution (Windows):**
  `uv pip install --dry-run --python 3.11 --python-platform x86_64-pc-windows-msvc --index-strategy unsafe-best-match -r requirements.lock.txt`
  -> `Resolved 50 packages in 1.01s` (`49` exact pins + editable `thermosim`, preserving `torch==2.14.0+cu130`)
- **Clean Lock Resolution (Linux x86_64 CUDA 13.0):**
  `uv pip install --dry-run --python 3.11 --python-platform x86_64-unknown-linux-gnu --index-strategy unsafe-best-match -r requirements.lock.txt`
  -> `Resolved 67 packages in 1.86s` (`66` exact platform/common pins + editable `thermosim`, preserving `torch==2.14.0+cu130`)
- **Full Sequential Regression Suite (Post-Final-Edit):**
  `.\.venv\Scripts\python.exe -m pytest -v --durations=15` -> **`212 passed in 1272.83s (0:21:12)`** (`0` failed, `0` skipped)
- **Frontend Verification:**
  - `npm --prefix frontend run typecheck`: `0` errors
  - `npm --prefix frontend test`: `7 passed (7)` files / `33 passed (33)` tests
  - `npm --prefix frontend run build`: `dist/assets/index-CZSyYc8N.js = 331.97 kB │ gzip: 96.74 kB` (`39.55s`)
- **Integrity Checks:**
  - `WCE_Hackathon_2027_PS3.pdf` SHA-256: `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF`
  - `torch`: `2.14.0+cu130` (`CUDA: True`, `NVIDIA GeForce RTX 5070 Laptop GPU`)
  - `git diff --name-only -- src/thermosim/physics src/thermosim/pinn src/thermosim/reference src/thermosim/parallel experiments`: empty (`0` changes)
  - `runs/` exists: `False`; leaked servers: `0`
