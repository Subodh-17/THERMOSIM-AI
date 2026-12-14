# Environment Verification Report — THERMOSIM AI (Task 003)

**Date:** 2026-12-14  
**Workspace:** `F:\wce 2027 thermosim AI\`  
**Python Environment:** `F:\wce 2027 thermosim AI\.venv\Scripts\python.exe` (created from Python `3.11.0` with `--system-site-packages`, preserving global Python `3.11.0` and Miniconda `base` Python `3.14.10` unmodified).

---

## 1. Verified Runtime & GPU Checks (Inside `.venv`)

| Check | Verified Value / Output |
|---|---|
| `sys.executable` | `F:\wce 2027 thermosim AI\.venv\Scripts\python.exe` |
| `sys.prefix` | `F:\wce 2027 thermosim AI\.venv` |
| Python Version | `3.11.0` |
| `numpy` | `2.4.6` |
| `scipy` | `1.17.1` |
| `matplotlib` | `3.11.1` |
| `pydantic` | `2.13.5` |
| `pytest` | `9.0.2` |
| `psutil` | `7.2.2` |
| `torch` | `2.14.0+cu130` (`torch.version.cuda = 13.0`) |
| `torch.cuda.is_available()` | `True` |
| GPU Device | `NVIDIA GeForce RTX 5070 Laptop GPU` (Compute Capability `(12, 0)`) |
| TF32 Runtime Check | `allow_tf32=False` and `get_float32_matmul_precision() == "highest"` (`tf32_off_verified: True`) |
| CUDA Autograd Check | `torch.autograd.grad((x**3).sum(), x)` on CUDA matched `[12.0, 27.0]` (`cuda_autograd_ok: True`) |
| Editable Package Install | `pip install --no-build-isolation --no-deps -e .` installed `thermosim-0.1.0` cleanly into `.venv` |

---

## 2. Repository & Organizer PDF Integrity

- **Git Initialization:** Initialized `.git` repository with `.gitignore` excluding `.venv/`, `__pycache__/`, `runs/`, `outputs/`, `.pytest_cache/`, `node_modules/`, and binary artifacts (`*.pt`, `*.npz`, `*.h5`).
- **Original PDF Preserved:** `WCE_Hackathon_2027_PS3.pdf` (`69,179` bytes, timestamp `2026-12-09 13:19:22`) verified unchanged.
- **Uninstalled Optional / Deferred Packages:** Neither `deepxde`, `mlflow`, nor unrelated packages were installed.
