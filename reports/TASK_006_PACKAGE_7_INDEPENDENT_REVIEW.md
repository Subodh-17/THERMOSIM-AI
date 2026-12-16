# TASK 006 Package 7 Independent Review Report (`G-07` & `G-28`)

**Date:** 2026-12-16  
**Reviewer:** Fresh-context adversarial reviewer (`self` conversation `ddd1dd1c-356b-4865-9066-cf3c2775ec90`)  
**Final Verdict:** **`PASS` (0 Critical · 0 High · 0 Medium · 3 Recorded Non-Blocking Low)**

---

## 1. Initial Review Round Findings (All Mediums Remediated)

The initial read-only audit challenged dependency locking, `.venv` metadata hygiene, Linux CUDA completeness, Uvicorn bind-guard bypass vectors, and documentation accuracy, returning `NO PASS (0 Critical · 0 High · 2 Medium · 4 Low)`:
1. **[Medium | G-07] Active `.venv` `pip check` failure & test dict-comprehension masking (`setuptools 65.5.0` vs `78.1.0`):** Fixed by updating `.venv` local `setuptools` to `78.1.0` (`uv pip install --no-deps setuptools==78.1.0`; `pip check` exits `0`) and switching `tests/test_dependencies_lock.py` to `sys.path`-order `installed.setdefault(...)`.
2. **[Medium | G-07] Missing Linux CUDA 13.0 / Triton transitive pins in `requirements.lock.txt`:** Fixed by pinning all 19 verified Linux `x86_64` CUDA 13.0 / Triton packages (`cuda-bindings`, `cuda-pathfinder`, `cuda-toolkit`, `nvidia-*`, `triton`) with `; sys_platform == "linux"` and Windows-only `colorama`/`tzdata` with `; sys_platform == "win32"`.
3. **[Low #6 | G-07] `README.md` Option A/B CPU & macOS clarity:** Fixed wording distinguishing locked CUDA 13.0 (`Option A`) from `--extra-index-url` CUDA vs CPU/macOS (`Option B`).

---

## 2. Re-Verification Round Verdict: **`PASS`**

After remediation, the fresh-context reviewer re-verified via read-only probes:
- `.\.venv\Scripts\python.exe -m pip check` -> exit `0` (`No broken requirements found.`)
- `.\.venv\Scripts\python.exe -m pytest tests/test_dependencies_lock.py -v` -> `3 passed in 3.09s`
- `uv pip install --dry-run --python .\.venv\Scripts\python.exe --index-strategy unsafe-best-match -r requirements.lock.txt` -> `Resolved 50 packages in 1.41s`
- `uv pip install --dry-run --python 3.11 --python-platform x86_64-unknown-linux-gnu --index-strategy unsafe-best-match -r requirements.lock.txt` -> `Resolved 67 packages in 2.33s`
- `README.md` Option A/B accuracy verified.

### Recorded Non-Blocking Low Observations (Tracked)
- **`L-P7-01`:** `uvicorn` CLI invoked with `--workers > 1` or `--reload` calls `config.bind_socket()` in the supervisor before workers import `thermosim.backend.app` (spawned workers still fail closed before `listen()`/serving; `--workers > 1` / `--reload` is unsupported for single-process `JobStore`/`gpu_lock`).
- **`L-P7-02`:** Programmatic `uvicorn.run(app, host="0.0.0.0", lifespan="off")` skips ASGI `lifespan` (and leaves `app.state.manager` uninitialized; CLI `--lifespan off` remains blocked at import time).
- **`L-P7-03`:** `python -m thermosim.backend` fails at `app.py` import time (exit `1` traceback) on disallowed `THERMOSIM_HOST` / `UVICORN_HOST` / `THERMOSIM_ALLOW_REMOTE` before `main()` prints exit `2` cleanly (still fails closed before opening any socket).
