# TASK 003.5 — Environment Reproducibility Audit Report (Audit C)

**Date:** 2026-12-14  
**Workspace:** `F:\wce 2027 thermosim AI\`

---

## 1. Existing `.venv` Inspection (Non-Destructive)

- **`.venv/pyvenv.cfg`:** `include-system-site-packages = true`, pointing to `C:\Users\Subodh\AppData\Local\Programs\Python\Python311` (`3.11.0`).
- **`pip list --local` inside `.venv`:** Showed **only** `pip 22.3`, `setuptools 65.5.0`, and editable `thermosim 0.1.0`. All 7 core runtime packages (`numpy 2.4.6`, `scipy 1.17.1`, `torch 2.14.0+cu130`, `matplotlib 3.11.1`, `pydantic 2.13.5`, `pytest 9.0.2`, `psutil 7.2.2`) are inherited from global Python 3.11.

---

## 2. Reproducibility Failure Discovered & Verified

Testing the original Task 003 `requirements.lock.txt` inside a **clean isolated Python 3.11 venv** (no `--system-site-packages`) via `pip install --dry-run` **failed** (`task-284`):
- `numpy==2.4.6` and `scipy==1.17.1` resolved from PyPI,
- **`torch==2.14.0+cu130` failed:** `ERROR: No matching distribution found for torch==2.14.0+cu130` because PyPI does not host PEP 440 `+cu130` local CUDA tags without `--extra-index-url https://download.pytorch.org/whl/cu130`.
- **Additional defects identified by EGM & Claude Pro:**
  1. `pyproject.toml` hard-pinned `torch==2.14.0+cu130` (breaking CPU/non-cu130 installs) and omitted `psutil`.
  2. `requirements.lock.txt` omitted transitive dependencies.
  3. `tests/test_environment_and_specs.py` unconditionally asserted `"RTX 5070" in torch.cuda.get_device_name(0)`, failing on any clean machine without that GPU.

---

## 3. Remediations Applied & Verified

1. **`pyproject.toml`:** Relaxed `dependencies` to clean PyPI-compatible bounds (`numpy>=2.4,<3`, `scipy>=1.17,<2`, `torch>=2.14,<3`, `matplotlib>=3.11,<4`, `pydantic>=2.13,<3`, `psutil>=7.0,<8`) and added `@pytest.mark.hardware`.
2. **`requirements.lock.txt`:** Added `--extra-index-url https://download.pytorch.org/whl/cu130` and pinned all **33 resolved packages** (including `torch==2.14.0+cu130` and full transitive graph + `-e .`).
3. **Clean-Venv Dry-Run Verification (`task-362`):**
   - Executed `uv pip install --dry-run --python <clean_venv> --index-strategy unsafe-best-match -r requirements.lock.txt` on a completely isolated Python 3.11 venv: **`Resolved 33 packages in 1.47s`** (exit code `0`).
4. **Cross-Machine Test Portability (`task-362`):**
   - `pytest` (full local RTX 5070 run): **`20 passed in 11.35s`**.
   - `pytest -m "not hardware"` (non-RTX-5070 portable subset): **`19 passed, 1 deselected in 11.31s`**.

*(Note: Existing working `.venv` and global Python 3.11 were preserved untouched; clean install resolution was verified via dry-run to avoid redundant multi-GB wheel downloads.)*
