# TASK 006 Package 7 Implementation Report — Reproducible Environment Lock (`G-07`) & Deployment Boundary (`G-28`)

**Date:** 2026-12-16  
**Baseline Commit:** `a06c1f7c840f3e47cbd77a89a532b5b61fb60886` (`master`)  
**Targets Closed:** `G-07` (**High**), `G-28` (**Low**)

---

## 1. Summary of Changes

### 1.1 `G-07` — Reproducible Dependency Lock & Clean Extras Separation
- **`pyproject.toml`:**
  - Added `"hypothesis>=6.168,<7"` to `[project.optional-dependencies].dev` alongside `"pytest>=9.0,<10"`.
  - Kept runtime `[project.dependencies]` strictly minimal and PyPI-compatible (`numpy`, `scipy`, `torch>=2.14,<3`, `matplotlib`, `pydantic`, `psutil` without local `+cu130` tags), and kept `dev`, `backend` (`fastapi`, `uvicorn`, `httpx`), `e2e` (`playwright`), and `all` cleanly disjoint.
  - Added `[project.scripts]` entrypoint `thermosim-backend = "thermosim.backend.app:main"`.
- **`requirements.lock.txt`:**
  - Preserved `--extra-index-url https://download.pytorch.org/whl/cu130` for CUDA 13.0 PyTorch (`torch==2.14.0+cu130`).
  - Pinned all direct runtime, backend (`fastapi==0.141.1`, `uvicorn==0.52.4`, `httpx==0.28.1`), dev (`pytest==9.0.2`, `hypothesis==6.168.3`), and E2E (`playwright==1.63.0`) packages plus their complete verified transitive closures matching the tested `.venv`:
    - 49 cross-platform + Windows packages + `-e .` (`50` resolved on Windows `x86_64`), including Windows markers on `colorama==0.4.6 ; sys_platform == "win32"` and `tzdata==2026.4 ; sys_platform == "win32"`.
    - 19 verified Linux `x86_64` CUDA 13.0 / Triton transitive dependencies (`cuda-bindings`, `cuda-pathfinder`, `cuda-toolkit`, `nvidia-*`, `triton`) pinned with `; sys_platform == "linux"` (`67` resolved on Linux `x86_64`).
  - Synced active `.venv`'s shadowed seed `setuptools` (`65.5.0 -> 78.1.0`) via `--no-deps` so `pip check` passes cleanly (`No broken requirements found.`) with zero scientific package modifications.
- **`tests/test_dependencies_lock.py`:**
  - Verifies `[project.dependencies]` vs `dev`/`backend`/`e2e`/`all` disjointness and `hypothesis` inclusion in `dev`.
  - Evaluates environment markers, checks direct + non-optional transitive dependency closure coverage in `requirements.lock.txt`, matches `sys.path`-first active `.venv` distributions (`setdefault` so shadowed system site-packages cannot mask local drift), and scans `src/` + `tests/` AST imports / `pytest.importorskip` calls.

### 1.2 `G-28` — Loopback Default & Server Bind Safety Guard
- **`src/thermosim/backend/core.py`:**
  - Added `_sanitize_for_error`, `is_loopback_host`, `parse_allow_remote_env`, `validate_bind_host`, and `extract_uvicorn_cli_host`.
  - Rejects malformed bind hosts (empty/whitespace/control chars/URL schemes/`:port`/bad brackets) with single-line sanitized errors.
  - Enforces loopback-only hosts (`127.0.0.0/8`, `::1`, `[::1]`, `localhost`, `ip6-localhost`, `::ffff:127.0.0.1`) by default across `BackendSettings(bind_host=...)`, `THERMOSIM_HOST`, `UVICORN_HOST`, and `uvicorn` CLI `--host` unless `THERMOSIM_ALLOW_REMOTE=1` is explicitly set (`0` or unset keeps remote disabled; any other value raises a sanitized `ValueError`).
- **`src/thermosim/backend/app.py`, `__main__.py`, `__init__.py`:**
  - Added ASGI `lifespan` frame inspection (`_detect_uvicorn_server_config`) checking programmatic `uvicorn.Server`/`uvicorn.run` host configuration **before** Uvicorn binds any TCP socket (skipping UDS/FD binds), emitting `bind_guard_blocked` on refusal and `remote_bind_enabled` security warning when `THERMOSIM_ALLOW_REMOTE=1` binds non-loopback.
  - Added `serve(...)`, `main(...)`, and `python -m thermosim.backend` CLI (`--host`, `--port`, `--log-level`) validating port range (`1..65535`) and bind safety prior to Uvicorn startup.
- **`frontend/vite.config.ts` & `README.md`:**
  - Explicit `host: "127.0.0.1"` in Vite `server` and `preview` config blocks.
  - Updated `README.md` with clean-venv CUDA 13.0 vs CPU/macOS install instructions, `python -m thermosim.backend` and `uvicorn` launch steps, `THERMOSIM_HOST`/`THERMOSIM_PORT`/`THERMOSIM_ALLOW_REMOTE`, and explicit documentation of unauthenticated network exposure risks and required external TLS/auth/firewall controls.
