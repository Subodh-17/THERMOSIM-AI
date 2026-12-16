# TASK 020 — GitHub Repository Audit (Phase 7, before publication)

Date: 2026-12-17. Local repository: `F:\wce 2027 thermosim AI`, branch `master`.

## 1. Destination (verified, not assumed)

| Check | Result |
|---|---|
| Destination chosen by the user | `Subodh-17/THERMOSIM-AI`, **public** (user answers, 2026-12-16) |
| `gh auth status` | logged in as `Subodh-17` (keyring), scopes `repo`, `workflow`, `gist`, `read:org` |
| Owner type | `gh api users/Subodh-17` → `User` |
| Destination exists? | `gh repo view Subodh-17/THERMOSIM-AI` → "Could not resolve to a Repository". No existing repo is overwritten. |
| Local remotes | none (`git remote -v` empty), so no existing remote commits can be discarded |
| Commit e-mail | All commits carry the author's configured Gmail address. The user explicitly accepted that it becomes public ("Accept Gmail, push"); history is not rewritten. |

## 2. What is published

The published content is exactly the Git history of `master` (31 commits). The tip tracks 757 files. Push plan:
`git remote add origin https://github.com/Subodh-17/THERMOSIM-AI.git` → `git push -u origin master` (no force, no rewrite).

| Area | Content |
|---|---|
| `src/thermosim/` | physics, reference solvers, PINN, parallel, local backend, torch-free hybrid control plane, outbound worker |
| `tests/` | full regression suite (physics, PINN, backend, Playwright E2E, hybrid, PostgreSQL live, auth) |
| `frontend/` | React/TS source, tests, `package.json` + lockfile, `.env.example`, `_headers` (no `node_modules`, no `dist`) |
| `infra/` | Dockerfile, cloud requirements (exact pins), `render.yaml`, migrations 001 + 002, `.env.*.example` (placeholders only), runbook |
| `experiments/` | canonical checkpoints and benchmark evidence (`Case-0..2B`), training/benchmark scripts, historical TASK 004F candidate outputs |
| `docs/`, `reports/` | requirements traceability, architecture, validation, task reports and retained evidence |
| `deliverables/` | 15-slide deck, its builder and input assets, presentation verification |
| root | `README.md`, `PROGRESS.md`, `DECISIONS.md`, `PROJECT_CONTEXT.md`, `pyproject.toml`, `requirements.lock.txt`, organizer PDF (unchanged, SHA-256 `7011a8e7…a35cf`), `.github/workflows/ci.yml` |

## 3. What stays local (excluded from Git only, nothing deleted)

`.venv/`, `frontend/node_modules/`, `frontend/dist/`, every `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`,
`graphify-out/`, `test-artifacts/`, `runs/` (local simulation history and SQLite), temporary `*.log` files (candidate
diagnostics, TASK 013 dev-server logs, TASK 011 gate logs), `deliverables/THERMOSIM_AI_PPT_PREPARATION_KIT/` and its
`.zip` (duplicate of tracked content), `deliverables/slide_previews/` (intermediate PNG exports),
`deliverables/THERMOSIM_AI_FINAL_RELEASE.zip` (release artifact, distributed separately), any `.env`, `*.pem`, `*.key`.
All are covered by `.gitignore`; `git status --ignored` confirms none is tracked.

## 4. Safety scans

| Scan | Scope | Result |
|---|---|---|
| Credential patterns (private keys, AWS/GitHub/Slack/Google/Supabase secret keys, JWTs, DSN passwords, key/secret/token assignments) | 752 files proposed for the tip (the 5 files added since are covered by the history scan below) | 0 credentials; only `<PASSWORD>` placeholder in `infra/.env.cloud.example` |
| Same patterns over **every added line in all history** (`git log --all -p`) | 31 commits | 1 hit: the detection regex inside `reports/task020_evidence/release/verify_release_zip.py` (not a secret) |
| Sensitive paths ever committed (`.env`, `.pem`, `.key`, `.db`, `.sqlite`, `runs/`, `node_modules/`, `.venv/`, `__pycache__`, `.pyc`) | all history | only the three `.env*.example` templates |
| User e-mail in file contents | tip | 0 hits |
| Largest blobs in history | all history | 11.1 MB (`fields.npz`); far below GitHub's 100 MB per-file limit; pack size 81.65 MiB |

Known and accepted: many historical reports contain Windows paths such as `C:\Users\Subodh\...` and `F:\wce 2027
thermosim AI`. They reveal the same first name as the GitHub handle and the commit author; no other personal data.

## 5. Repository hygiene decisions

- Superseded TASK 004F candidate arrays (`candidates_*/fields.npz`, `model.pt`, 61 MB) remain tracked: they are already
  in history, removing them from the tip would not reduce the repository size, and history rewrite is forbidden. They are
  excluded from the release ZIP.
- `README.md` links are repository-relative (12 `file:///F:` links fixed), so they work on GitHub.
- CI (`.github/workflows/ci.yml`) runs on push/PR to `master` on `ubuntu-latest` with CPU-only, torch-free dependencies
  (`infra/requirements-cloud.txt`): torch-free import boundary, hybrid control-plane and auth tests, analytical/CN,
  energy and MMS science tests, CSP hash test; plus a frontend job (`npm ci`, `tsc`, Vitest, build). No CUDA packages are
  installed on GitHub runners. The GPU, Playwright and PostgreSQL-live parts of the suite are local-only.
