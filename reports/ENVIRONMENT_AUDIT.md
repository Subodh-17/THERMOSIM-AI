# Environment Audit Report — THERMOSIM AI

**Audit Date:** 2026-12-14  
**Workspace:** `F:\wce 2027 thermosim AI`  
**Audit Method:** Read-only system, runtime, and functional import probes (no packages installed, no drivers upgraded, no global config modified).

---

## 1. Existing Project Files & Repository State

- **Workspace contents:** Only `WCE_Hackathon_2027_PS3.pdf` (`69,179` bytes, timestamp `2026-12-09 13:19`) existed in `F:\wce 2027 thermosim AI\` prior to Task 001 documentation initialization.
- **Git repository status:** Not initialized (`git status` returned `fatal: not a git repository (or any of the parent directories): .git`).

---

## 2. Operating System, CPU, RAM & Storage

| Component | Verified Value |
|---|---|
| **OS** | Microsoft Windows 11 Home Single Language |
| **OS Version / Architecture** | `10.0.26300`, 64-bit |
| **CPU** | `Intel(R) Core(TM) i9-14900HX` |
| **CPU Cores / Logical Processors** | `24` physical cores / `32` logical processors |
| **CPU Max Clock (WMI)** | `2200` MHz |
| **Total System RAM** | `33,174,292` KB (~31.64 GiB) |
| **Free System RAM (at audit)** | `7,882,440` KB (~7.52 GiB) |
| **Disk Free Space** | `C:` 24.31 GB free, `D:` 43.29 GB free, `E:` 108.90 GB free, `F:` 154.30 GB free, `G:` 1056.85 GB free |

---

## 3. GPU, Driver & CUDA Status

Verified via `nvidia-smi` and `nvidia-smi --query-gpu=name,driver_version,memory.total,memory.free,compute_cap --format=csv`:

| Metric | Verified Value |
|---|---|
| **GPU Model** | `NVIDIA GeForce RTX 5070 Laptop GPU` |
| **Driver Version** | `592.27` |
| **CUDA Driver Version** | `13.1` |
| **Compute Capability** | `12.0` |
| **Total GPU Memory** | `8151 MiB` (~7.96 GiB) |
| **Free GPU Memory (at audit)** | `7754 MiB` (138 MiB used by host browser processes) |

---

## 4. Development Tools & Runtimes

| Tool | Status | Path / Version |
|---|---|---|
| **Git** | Available | `C:\Program Files\Git\cmd\git.exe` (`git version 2.55.0.windows.3`) |
| **Docker** | Available & Daemon Running | `C:\Program Files\Docker\Docker\resources\bin\docker.exe` (`Docker version 29.8.2, build 7fc2dff`, Server `29.8.2`, `OS=linux`) |
| **Node.js** | Available | `C:\nvm4w\nodejs\node.exe` (`v22.18.0`) |
| **npm** | Available | `C:\nvm4w\nodejs\npm.ps1` (`10.9.3`) |
| **uv** | Available | `C:\Users\Subodh\.local\bin\uv.exe` |
| **conda** | Available | `F:\Miniconda3\Scripts\conda.exe` |
| **py launcher** | Available | `C:\windows\py.exe` (lists `-V:3.12 *` and `-V:3.11`) |
| **agy CLI** | Available | `C:\Users\Subodh\AppData\Local\agy\bin\agy.exe` (`1.4.2`) |

---

## 5. Python Environments & Functional Library Verification

All 6 discovered Python interpreters were probed with an isolated read-only script that executed actual imports and tensor/numerical operations (not merely `pip list`).

### 5.1 Environment Inventory Summary

| Environment | Executable | Python Version | PyTorch / CUDA | NumPy / SciPy | Web / Test / Other |
|---|---|---|---|---|---|
| Miniconda `base` (default `python` on PATH) | `F:\Miniconda3\python.exe` | `3.14.10` | Not installed | Not installed | `pydantic 2.14.3` only |
| System Python 3.12 (`py -3.12`) | `C:\Users\Subodh\AppData\Local\Programs\Python\Python312\python.exe` | `3.12.10` | Not installed | Not installed | None of the probed packages |
| **System Python 3.11 (`python3` on PATH)** | `C:\Users\Subodh\AppData\Local\Programs\Python\Python311\python.exe` | **`3.11.0`** | **`torch 2.14.0+cu130` (CUDA + autograd verified)** | **`numpy 2.4.6`, `scipy 1.17.1` verified** | **`fastapi`, `uvicorn`, `pydantic`, `pytest`, `matplotlib`, `psycopg`, `h5py`, `pandas`** |
| Conda `osdagbridge-env` | `E:\Conda\envs\osdagbridge-env\python.exe` | `3.11.18` | Not installed | `numpy 2.4.6`, `scipy 1.17.1` | `matplotlib 3.10.9`, `pydantic 2.14.3`, `pandas 3.1.1` |
| Conda `osdagbridge-py312` | `E:\Conda\envs\osdagbridge-py312\python.exe` | `3.12.16` | Not installed | `numpy 2.5.5`, `scipy 1.18.1` | `matplotlib 3.11.2`, `plotly 7.1.0`, `pydantic 2.14.3`, `pandas 3.1.1` |
| Conda `osb-desktop` | `F:\Conda\envs\osb-desktop\python.exe` | `3.12.16` | Not installed | `numpy 2.5.5`, `scipy 1.18.1` | `matplotlib 3.10.9`, `plotly 7.2.0`, `numba 0.68.1`, `pydantic 2.14.3`, `pandas 3.1.2` |

Note: `uv python list --only-installed` additionally shows `cpython-3.12.15` and `cpython-3.10.22` in `C:\Users\Subodh\AppData\Roaming\uv\python\`.

### 5.2 Detailed Probe Results for Python 3.11 (`C:\Users\Subodh\AppData\Local\Programs\Python\Python311\python.exe`)

| Package | Status | Verified Details |
|---|---|---|
| `numpy` | **Usable** | `2.4.6` — array arithmetic (`op_ok=True`) |
| `scipy` | **Usable** | `1.17.1` — `scipy.integrate` import verified |
| `torch` | **Usable (CUDA + Autograd)** | `2.14.0+cu130`, `torch.version.cuda=13.0`, `cuda.is_available()=True`, device `NVIDIA GeForce RTX 5070 Laptop GPU`, CUDA tensor op (`cuda_op_ok=True`) and `torch.autograd.grad` on CUDA (`CUDA autograd: True`) verified |
| `matplotlib` | **Usable** | `3.11.1` |
| `fastapi` | **Usable** | `0.141.1` — `FastAPI` & `fastapi.testclient.TestClient` import verified |
| `uvicorn` | **Usable** | `0.52.4` |
| `pydantic` | **Usable** | `2.13.5` |
| `pytest` | **Usable** | `9.0.2` (`python -m pytest --version`) |
| `playwright` | **Partially Usable** | Package installed (`python -m playwright --version` -> `1.63.0`), but `PLAYWRIGHT_BROWSERS_PATH=E:\DevCaches\ms-playwright` and `%LOCALAPPDATA%\ms-playwright` contain no browser binaries |
| `psycopg` | **Usable** | `3.3.6` (`psycopg2` not installed) |
| `h5py` | **Usable** | `3.14.0` |
| `pandas` | **Usable** | `3.0.5` |
| `deepxde` | **Not installed** | `ModuleNotFoundError` across all 6 probed environments |
| `plotly` (Python) | **Not installed in Py3.11** | Present only in `osdagbridge-py312` (`7.1.0`) and `osb-desktop` (`7.2.0`) |
| `mlflow` | **Not installed** | `ModuleNotFoundError` across all 6 probed environments |
| `numba` | **Not installed in Py3.11** | Present only in `osb-desktop` (`0.68.1`) |

**Key Environment Finding:** The default `python` command on `PATH` points to Miniconda `base` (Python `3.14.10`), which has no PyTorch, NumPy, SciPy, or FastAPI. The CUDA-enabled stack (`torch 2.14.0+cu130`, `numpy`, `scipy`, `fastapi`, `pytest`) lives in **global Python 3.11.0**. When project implementation begins, a dedicated project virtual environment (e.g. via `uv venv` pinned to Python 3.11 or isolated venv) should be created rather than polluting global Python 3.11 or relying on `base` (Python 3.14).

---

## 6. AI & Developer Tooling Audit

| Tool / Plugin | Verified Status | Evidence & Notes |
|---|---|---|
| **Antigravity Hydrogen** | **Active** | Session running in Antigravity IDE (`agy 1.4.2`) with Gemini 4 Hydrogen (High), supporting `invoke_subagent`, `define_subagent`, MCP tools, and terminal execution (`enableTerminalSandbox: false`). |
| **EGM Plugin** | **Installed & Active** | `C:\Users\Subodh\.gemini\config\plugins\egm` (`version 0.1.0`, `https://egm.dev`). Exposes 7 skills (`egm-bootstrap`, `egm-brainstorm`, `egm-draft`, `egm-drift-report`, `egm-resolve`, `egm-review`, `egm-review-loop`) and 10 registered Goldfish subagent personas (`egm-zoom-out`, `egm-comprehension`, `egm-design`, `egm-implementation-readiness`, `egm-codebase-details`, `egm-inventive-catalyst`, `egm-structural`, `egm-style`, `egm-synthesizer`, `egm-bootstrap-orchestrator`). |
| **Ponytail Plugin** | **Installed & Active** | `C:\Users\Subodh\.gemini\config\plugins\ponytail` (`@dietrichgebert/ponytail` `v5.3.2`). Exposes skills: `ponytail`, `ponytail-audit`, `ponytail-debt`, `ponytail-gain`, `ponytail-help`, `ponytail-review`. |
| **AgentSkills** | **Active** | Built-in skills in `C:\Users\Subodh\.gemini\antigravity\builtin\skills` plus `egm`, `ponytail`, and `supabase` plugin skills. |
| **Graphify** | **CLI Installed (Skill not wired to `.gemini`)** | `graphify 0.9.129` at `C:\Users\Subodh\.local\bin\graphify.exe` and npm `graphifyy v0.9.129` (`graphify`, `graphify-mcp`). No `graphify` skill installed in `.gemini` and no `graphify-out/` graph in workspace yet. |
| **Claude Pro / Claude Code CLI** | **Broken CLI / Unverified UI Model** | `@anthropic-ai/claude-code` `v2.1.197` exists under `%APPDATA%\npm\node_modules`, but `bin/claude.exe` is missing (only `claude.exe.old.1797168997135` exists), causing `claude` invocations to fail with `CommandNotFoundException`. Claude Pro model availability inside the Antigravity UI model switcher cannot be verified from workspace/CLI files. |
| **Supabase Plugin & MCP** | **Installed** | `antigravity-plugins-partners/plugin/supabase` `0.1.17-agy.a224d9f1` (not required for local thermal simulation unless remote persistence is later justified). |

---

## 7. Incomplete / Blocked Inspections Explicitly Reported

1. **Playwright browser runtime execution:** `playwright 1.63.0` is importable in Python 3.11, but `E:\DevCaches\ms-playwright` is empty/missing; headless browser launch cannot run until browsers are provisioned in a later phase.
2. **Claude Pro availability:** Cannot verify whether a Claude Pro model is selectable or quota-enabled in the Antigravity UI from local files, and the local `claude` CLI binary is broken.
3. **External URLs in PDF Section 3.6:** Not fetched in this environment audit; listed for verification during the Research phase.
