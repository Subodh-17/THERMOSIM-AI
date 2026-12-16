# TASK 020 — Preflight (Phase 0)

Date 2026-12-16. Read-only inspection before any TASK 020 change.

## 1. Who is doing what

The user chose that this Claude Code session runs **the whole campaign** (implementation, tests, packaging and publication). Both "Claude reviews" are therefore **fresh-context Claude subagents started by the implementing session**. They are not an external Claude Code Pro instance and not an Antigravity run, and every review report says so at the top.

GitHub destination, chosen by the user: new **public** repository **`Subodh-17/THERMOSIM-AI`**.

## 2. Repository baseline

| Item | Observed |
|---|---|
| Branch / HEAD | `master` @ `753b4b273f6a87893f6e9a40e360317cea4a8747` (27 commits); matches the TASK 019 baseline |
| Remotes | none |
| Uncommitted work | 22 modified tracked files (+896 / −213), including backend `app.py`, `core.py`, `schemas.py`, `services.py`, `api.py`, frontend `App.tsx`, `client.ts`, `Navbar.tsx`, `pyproject.toml` and `requirements.lock.txt`. Untracked: `src/thermosim/backend/{auth,artifacts,hybrid_api,hybrid_repo,hybrid_service}.py`, `src/thermosim/worker/`, `src/thermosim/physics/step_specs.py`, `tests/test_hybrid/`, `frontend/src/auth/`, `infra/`, `.github/workflows/ci.yml`, `.dockerignore`, `frontend/.env.example`, `frontend/public/_headers`, TASK 014/017/018/019 reports and evidence, `deliverables/` |
| Scientific files touched (uncommitted) | `physics/__init__.py` (re-exports), `pinn/evaluate.py` and `pinn/model.py`: `validation_axes`, `energy_window_start` and the step-lift parameters moved to the torch-free `physics/step_specs.py`. To be proven behaviour-neutral by `reverify.py` and the scientific tests |
| Tracked size | 642 files, ≈ 108 MB; git pack 81.65 MiB. ≈ 93 MB is `experiments/pinn/outputs`, mostly superseded candidate `fields.npz` files of about 11 MB each, committed in history |
| Ignored | `.venv/`, `frontend/node_modules`, `frontend/dist`, `test-artifacts/`, `graphify-out/`, caches, logs, `reports/task011_evidence/gates/` |
| Organizer PDF | `WCE_Hackathon_2027_PS3.pdf`, SHA-256 `7011a8e7…7a35cf` (unchanged) |

## 3. Environment and tools

| Tool | State |
|---|---|
| Python | 3.11.0 `.venv`, torch 2.14.0+cu130, CUDA available (RTX 5070 Laptop GPU, driver 592.27) |
| Node / npm | v22.18.0 / 10.9.3 |
| PostgreSQL | 18.6 binaries at `C:\Program Files\PostgreSQL\18` (tests start their own isolated cluster). **PostgreSQL 16 is not installed**, so 16-compatibility is unproven |
| Docker | CLI 29.8.2; `com.docker.service` **STOPPED** |
| GitHub CLI | 2.102.0, logged in as `Subodh-17` (scopes: repo, workflow, read:org, gist). No THERMOSIM repository exists among the account's 48 repos |
| pip-audit | not installed in `.venv` |
| python-pptx | 1.0.2 |
| CI | `.github/workflows/ci.yml`: a torch-free cloud-API job (cloud requirements plus 2 hybrid test files) and a frontend job (`npm ci`, `tsc`, Vitest, build); triggers on push/PR to `master` |
| Deck | `deliverables/THERMOSIM_AI_WCE_2027_FINAL.pptx` (15 slides, built by `deliverables/build_presentation.py`) |

## 4. Baseline gate (fresh)

| Gate | Command | Result |
|---|---|---|
| Full Python suite, sequential | `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --durations=20` | **252 passed in 601.83 s, rc 0** (22:03:21 → 22:13:27 +05:30). This closes the TASK 019 open item (251 passed, 1 isolation failure) |
| UI capture (before) | TASK 011 capture script, 34 views × 2 themes, 7 viewports (1920×1080 … 360×800) | 0 horizontal overflow, 0 axe-core WCAG 2.x A/AA violations |

The slowest tests include the live network-separated PostgreSQL + RTX 5070 worker + browser E2E (46.7 s), so the PostgreSQL and worker paths ran.

## 5. Known open items at start

- No live cloud deployment (Supabase, Render, Cloudflare): external prerequisite.
- Docker image never built locally, because the daemon is stopped.
- PostgreSQL 16 compatibility untested.
- `pip-audit` not run.
- TASK 019 deferred Lows L-2, L-3 and L-4 (defence-in-depth notes).
- The TASK 017–019 work must be committed before publication.
- The full git history must be secret-scanned before a public push.
