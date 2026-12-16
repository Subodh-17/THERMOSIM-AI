# TASK 019 — Phase 0 Forensic Preflight Report

**Timestamp:** `2026-12-16T20:17+05:30`  
**Project Root:** `F:\wce 2027 thermosim AI\`  
**Git Branch / HEAD:** `master @ 753b4b273f6a87893f6e9a40e360317cea4a8747` (`docs: close TASK 016 post-TASK-015 full regression and architecture gate`)  
**Git Remotes:** None configured (`git remote -v` empty)

---

## 1. Repository Working-Tree Inventory

- **Tracked Modified Files (TASK 018 workspace changes):**
  `DECISIONS.md`, `frontend/src/api/client.ts`, `frontend/src/types/api.ts`, `pyproject.toml`, `requirements.lock.txt`, `src/thermosim/backend/{api,app,catalog,core,problem_resolver,schemas,services}.py`, `src/thermosim/physics/__init__.py`, `src/thermosim/pinn/{evaluate,model}.py`, `tests/test_dependencies_lock.py`.
- **Untracked Deliverables & Task Work:**
  - `deliverables/THERMOSIM_AI_PPT_PREPARATION_KIT/` + `deliverables/THERMOSIM_AI_PPT_PREPARATION_KIT.zip` (`14,206,360` B, intact).
  - `reports/TASK_014_*.md`, `reports/TASK_017_*.md`, `reports/TASK_018_*.md`, `reports/task018_evidence/`.
  - `.dockerignore`, `.github/`, `frontend/.env.example`, `frontend/public/_headers`, `infra/`, `src/thermosim/backend/{artifacts,auth,hybrid_api,hybrid_repo,hybrid_service}.py`, `src/thermosim/physics/step_specs.py`, `src/thermosim/worker/`, `tests/test_hybrid/`.
- **Canonical Checkpoints & Controlling PDF:**
  - `WCE_Hackathon_2027_PS3.pdf` (`69,179` B) verified readable (`MUST-HAVE` vs `GOOD-TO-HAVE` distinctions intact).
  - `experiments/pinn/outputs/Case-{0,1A,1B,2A,2B}` intact (`reverify.py`: `5/5 ALL PASS`).

---

## 2. Installed Infrastructure, Tools & Environment Probe

| Capability | Observed Status | Evidence / Detail |
| :--- | :--- | :--- |
| **Python Environment** | **Available** | `.venv` (`Python 3.11.0`): `fastapi 0.141.1`, `uvicorn 0.52.4`, `psycopg 3.3.6`, `psycopg-binary 3.3.6`, `PyJWT 2.15.1`, `cryptography 46.0.7`, `httpx 0.28.1`, `alembic 1.20.0`, `playwright 1.63.0`, `python-pptx 1.0.2`, `pillow 12.3.0`, `matplotlib 3.11.1`, `pytest 9.0.2`, `torch 2.14.0+cu130` (RTX 5070 Laptop GPU). |
| **PostgreSQL 18.6** | **Available (Local Server Binary)** | `C:\Program Files\PostgreSQL\18\bin\{psql,initdb,pg_ctl,pg_isready}.exe` (`PostgreSQL 18.6`) installed. System service `postgresql-x64-18` runs on `127.0.0.1:5432` (password-protected, unaccessed). Unprivileged `initdb.exe` / `pg_ctl.exe` enables creating an ephemeral, isolated local test PostgreSQL cluster on a separate port (`55432`) for live Phase 1 & Phase 3 validation. |
| **Microsoft PowerPoint / Office** | **Available** | `C:\Program Files\Microsoft Office\Root\Office16\POWERPNT.EXE` + `win32com` + `python-pptx 1.0.2` installed for generating `.pptx` and exporting rendered PNG slide previews. |
| **Browsers (QA / Playwright)** | **Available** | `msedge.exe` (`True`) and `chrome.exe` (`True`), plus `PLAYWRIGHT_BROWSERS_PATH` configured. |
| **GitHub CLI (`gh`)** | **Authenticated (No Remote)** | Logged in as `Subodh-17` (`repo`, `workflow`, `read:org`, `gist` scopes); **no** `git remote` configured and **no** approval yet to create/push a repository. |
| **Docker Desktop** | **Stopped** | `docker.exe 29.8.2` present, `com.docker.service` stopped (`open //./pipe/dockerDesktopLinuxEngine` failed). Live container build is blocked unless Docker Engine is started. |
| **External Cloud CLIs / Credentials** | **Unavailable** | `supabase`, `wrangler`, `pip-audit`, `soffice`, and `claude.exe` (`claude.ps1` missing `bin/claude.exe`) are absent. Zero cloud secrets (`THERMOSIM_DATABASE_URL`, `THERMOSIM_OIDC_*`, `THERMOSIM_R2_*`, Render/Cloudflare/Supabase keys) exist in environment variables. |

---

## 3. Baseline Verification State (Pre-TASK 019 Edits)

- Full `pytest -q`: `246 passed in 525.70s` (`0` failed, `0` skipped)
- Torch-free control-plane (`sys.modules['torch'] = None`): `7 passed in 4.08s–4.22s`
- Frontend: `tsc --noEmit` (`0` errors), Vitest `11/64 passed in 5.38s`, `vite build` (`17.67s`)
- Scientific `reverify.py`: `5 / 5 ALL PASS`
- Backend AST dependency graph: `17` modules, `CYCLES: []`
- Independent TASK 018 Round 2 review (`118f16a4-d347-4a15-b48f-a37c98685353`): `PASS`

---

## 4. Security Gaps & Remaining Prerequisites Identified

1. **`.gitignore` Secret Patterns Missing:** `.gitignore` ignores `runs/`, `*.pt`, `*.npz`, etc., but does **not** explicitly ignore `.env`, `.env.*` (with `!.env.example` exceptions), `*.pem`, or `*.key`. Fix required in Phase 4/9 before any GitHub publication.
2. **Frontend Interactive Browser Authentication Missing:** `frontend/src/api/client.ts` exposes `setAuthTokenProvider(...)`, but login/logout UI, OAuth2 PKCE redirect + callback handling, token refresh, and `401` expiry recovery are not yet built (target of Phase 2).
3. **Live Cloud Infrastructure Blockers:** Supabase project, Cloudflare R2 bucket & Pages project, Render service, and target GitHub remote URL/push authorization remain external prerequisites.

---

## 5. Safe Execution Plan

Work that can and will proceed locally without external credentials or approvals:
- **Phase 1:** Real PostgreSQL 18.6 live validation on an isolated ephemeral `initdb` cluster (`test_postgres_live.py`, all 16 checks).
- **Phase 2:** Complete browser OAuth2 PKCE login/logout/refresh/RBAC UI + backend claims tests + Playwright real-browser auth tests.
- **Phase 3:** Network-separated real PostgreSQL 18.6 + out-of-process Uvicorn `hybrid_api` + real RTX 5070 outbound `WorkerRunner` E2E verification (and negative failure modes).
- **Phase 4 & 5:** API/artifact hardening (orphan/expired artifact cleanup, rate limiting, `.gitignore` secret hygiene, static container audit + runbook verification).
- **Phase 6:** Fresh `reverify.py` across `local` and real PostgreSQL-backed `hybrid_api` worker execution modes.
- **Phase 7:** Scope closure on Good-to-Have Domain-Decomposition PINN.
- **Phase 8:** Build & visually verify `deliverables/THERMOSIM_AI_WCE_2027_FINAL.pptx` using `python-pptx`, fresh app screenshots, and `POWERPNT.EXE` PNG exports.
- **Phase 9 & 10:** Update `README.md`, `PROGRESS.md`, documentation, secret/history/dependency audits, fresh-context independent review, and honest final release acceptance report — stopping cleanly at the GitHub push / cloud deploy external approval boundary.
