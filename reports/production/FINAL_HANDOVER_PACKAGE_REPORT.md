# Final Handover Package Report

**Package:** `release/friend-handover/THERMOSIM_AI_Final_Handover.zip` (kept locally, ignored by Git, **not uploaded anywhere**)
**Manifest:** `release/friend-handover/MANIFEST.md` (committed)
**Built from:** commit `1b37a24`, files tracked in Git at that commit · deterministic build (two builds gave the same hash)

| Property | Value |
|---|---|
| Files | 315 (top folder `THERMOSIM_AI/`) |
| Archive size | 54,841,128 bytes (52.30 MB) |
| SHA-256 | `d6f747d1101aa440c78a69c2831e899f675bda9ee93efa7e24bbb343cdee3875` |
| Largest files | four `fields.npz` of 9.4–11.0 MB (Case-2A, Case-2B and two Case-2B candidates; read by the validation suite and tests); everything else < 1 MB |

## Contents

Included: `GETTING_STARTED.md` (top level), Python source, tests, frontend source with `package-lock.json`, `infra/` (Dockerfile, Render blueprint, cloud requirements, migrations `001`–`004`, `*.env.example` only, runbook), CI workflow, `pyproject.toml`, `requirements.lock.txt`, the five canonical checkpoints, three candidate checkpoints that the step-lifted model tests load, the 17 historical QA screenshots a test pins byte-for-byte, PINN and benchmark scripts with recorded results, `docs/` (including `TECH_STACK.md`, `PROJECT_ARCHITECTURE.md`, validation specifications), `research/`, `README.md`, `DECISIONS.md`, and selected verified evidence (scientific validation report, parallel computing audit, latest hardening release report with its test evidence).

Excluded: Git history, virtual environments, `node_modules`, caches and build output; every real `.env`, key or token (only examples); `runs/` (including the GPU worker's private key), `test-artifacts/`, `graphify-out/`, `.claude/`; candidate, ablation and archived experiment outputs; other reports; the original requirements PDF, slide deck, agent prompts and housekeeping records; `PROGRESS.md` and `PROJECT_CONTEXT.md`; any production data. Category counts and the full file list are in the manifest.

Differences from the repository: the top-level `GETTING_STARTED.md` is `docs/GETTING_STARTED.md` with its two doc links adjusted, and the packaged `README.md` omits its link to `PROGRESS.md`.

## Verification

| Check | Result |
|---|---|
| Full content listing | done (manifest, 315 entries) |
| Secret scan (private-key blocks, JWT-shaped tokens, Supabase secret/service keys, AWS key IDs, live Stripe keys) | 0 real secrets. 2 matches are the synthetic fixtures `ABCDEF` / `TOPSECRETKEYBYTES` in `tests/test_hybrid/test_worker_log_redaction.py` |
| Personal data (home-folder path, email, absolute project path) | 0 |
| No `.env`, `.pem`, `.key` or `runs/` entries | confirmed (build asserts it) |
| Markdown links resolve inside the package | all resolve except 26 links in the historical `docs/requirements/PS3_REQUIREMENTS_TRACEABILITY.md`, which point to repository reports not packaged (noted in the manifest) |
| First build (275 files) — clean extract → new Python 3.11 venv from `requirements.lock.txt` | OK with `uv pip install --index-strategy unsafe-best-match -r requirements.lock.txt` (the README's documented alternative to pip, used here for its cache): Python 3.11.0, torch 2.14.0+cu130, CUDA available, `thermosim` imported from the extracted folder |
| Extracted frontend: `npm ci`, `tsc --noEmit`, Vitest, `npm run build` | 159 packages; 15 files / 86 tests passed; build OK |
| Extracted backend smoke test | `python -m thermosim.backend` (port 8765): local mode, 6 cases listed; Case-0 `pinn_pretrained` run completed; comparison with the analytical solution: relative L2 0.044% (status `pass_with_limitations` on this non-default 101×21 grid) |
| First build, full portable suite (`pytest -m "not hardware" --ignore=tests/test_hybrid/test_network_separated_pg_e2e.py`) | **3 failed**, 331 passed, 5 skipped (836 s). Two step-lifted tests needed candidate checkpoints the package left out; one test needed the 17 pinned QA screenshots, which the repository cleanup had also untracked (fixed in the repository by re-tracking them, `1b37a24`) |
| Final build (315 files): the two failing test files | 15/15 passed |
| Final build, full portable suite | 325 passed, 5 skipped, 9 failed (556 s). All 9 failures were the browser tests stopping at their own prerequisite check because I had not run `npm ci` in this second extract. After `npm ci` those 9 passed (527 s). **Total: 334 passed, 5 skipped, 0 failed.** Skips: PostgreSQL-binary tests and the requirements-PDF release test (by design) |

Not verified: a CPU-only machine, Linux or macOS (instructions follow the documented options but were run on Windows with an NVIDIA GPU); installation with plain `pip` instead of `uv`; cloud mode from the package (it needs the reader's own accounts).
