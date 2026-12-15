# TASK 005D — Reproducibility, Setup & Documentation Audit

**Date:** 2026-12-15  
**Files Audited & Updated:** [`README.md`](file:///F:/wce%202027%20thermosim%20AI/README.md), [`pyproject.toml`](file:///F:/wce%202027%20thermosim%20AI/pyproject.toml), [`requirements.lock.txt`](file:///F:/wce%202027%20thermosim%20AI/requirements.lock.txt), [`frontend/package.json`](file:///F:/wce%202027%20thermosim%20AI/frontend/package.json), [`src/thermosim/backend/core.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/core.py)

---

## 1. Setup & Documentation Gaps Identified and Resolved

1. **Outdated `README.md` (Resolved):** Previously stopped at `Phase 3.5` without FastAPI backend startup, React/Vite frontend installation/startup, environment variable tables, benchmark commands, or hackathon demo instructions. Rewritten cleanly while preserving the Documentation Index and updating all TASK 005D links.
2. **Incomplete `pyproject.toml` Extras (Resolved):** Previously declared only core scientific deps (`numpy`, `scipy`, `torch`, `matplotlib`, `pydantic`, `psutil`) and `dev = ["pytest>=9.0,<10"]`, omitting backend (`fastapi`, `uvicorn`, `httpx`) and Playwright E2E extras (`playwright`) actually required to launch the web stack. Added `[project.optional-dependencies]` (`backend`, `e2e`, `all`) without touching pinned core versions.
3. **Environment Variable Accuracy (Verified):** Only documented environment variables genuinely parsed in source:
   - `THERMOSIM_CORS_ORIGINS` (`src/thermosim/backend/core.py`)
   - `VITE_API_PROXY_TARGET` (`frontend/vite.config.ts`)
   - `VITE_API_BASE_URL` (`frontend/src/api/client.ts`)

---

## 2. Clean-Workflow Audit Checklist

| Setup / Runtime Element | Audited Reality | Status / Limitation Disclosure |
|---|---|---|
| **Python Version** | `>=3.11,<3.12` (`Python 3.11.0` active in `.venv`) | Verified |
| **Core Lockfile** | `requirements.lock.txt` (`33` core CUDA 13.0 pins verified in Task 003.5) | Note: FastAPI/Uvicorn/Playwright were added to `.venv` during Phase 5 and are now captured in `pyproject.toml` optional groups (`[backend]`, `[e2e]`, `[all]`); `requirements.lock.txt` was preserved intact. |
| **Frontend Build Chain** | `frontend/package.json` (`React 19.1.0`, `Vite 6.3.5`, `TypeScript 5.8.3`, `Tailwind CSS 4.1.4`, `plotly.js-dist-min 3.0.1`) | Verified via `tsc --noEmit && vite build` (`23.39 s`) |
| **Checkpoints & Availability** | `experiments/pinn/outputs/Case-{0,1A,1B,2A,2B}/{model.pt,manifest.json}` | All present & SHA-256 verified; `Case-1C` cleanly absent (Reference-Only). |
| **CUDA Detection & CPU Fallback** | `system_info()` + `resolve_device()` auto-select CUDA when available and fall back to CPU (`device="cpu"`). | Portable `-m "not hardware"` pytest selection skips RTX 5070 hardware assertion (`tests/test_environment_and_specs.py::test_cuda_rtx_5070_hardware`). |
| **Clean-Machine Disclosure** | **Honest Limitation:** Reproducibility has NOT been tested on a wiped external machine / clean Linux container in this session; verification ran on the configured Windows 11 + RTX 5070 host inside `.venv`. Playwright launches Microsoft Edge (`channel="msedge"`), so non-Edge hosts must run `playwright install chromium` or install Edge. | Explicitly documented in `README.md`. |
