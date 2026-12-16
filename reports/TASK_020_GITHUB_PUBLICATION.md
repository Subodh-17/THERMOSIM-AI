# TASK 020 — GitHub Publication & Remote CI Verification Report

**Date:** `2026-12-17`  
**GitHub Account (`gh auth status`):** `Subodh-17` (scopes: `gist`, `read:org`, `repo`, `workflow`)  
**Published Repository URL:** `https://github.com/Subodh-17/THERMOSIM-AI` (**PUBLIC**, default branch `master`)  
**Publication Mode:** Clean non-force push (`git push`) of verified `master` commit history and annotated release tags (`v1.0.0`, `v1.0.1`). Zero history rewrites or force pushes performed.

---

## 1. Pre-Publication Destination & Tree Checks

1. Confirmed `gh repo view Subodh-17/THERMOSIM-AI` initially returned `"Could not resolve to a Repository"`, ensuring no existing repository would be overwritten.
2. Verified secret scan across `778` local proposed files (`0` hits) and Markdown relative link integrity (`0` broken links).
3. Created **public** repository `Subodh-17/THERMOSIM-AI` and pushed `master` + tags cleanly without `--force`.
4. Audited remote Git tree via `gh api repos/Subodh-17/THERMOSIM-AI/git/trees/master?recursive=1`:
   - `REMOTE_TRUNCATED: False`, `REMOTE_ENTRIES: 866` (at initial push `e323a41`), **`FORBIDDEN_REMOTE: []`** — `.venv/`, `node_modules/`, `dist/`, `runs/`, `__pycache__/`, `.pytest_cache/`, `.env`, `*.pem`, `*.key`, and `*.zip` are confirmed absent from remote Git.
   - Confirmed remote README rendering (`20,063` bytes at `https://github.com/Subodh-17/THERMOSIM-AI/blob/master/README.md`).

---

## 2. GitHub Actions CI Runs

| Run ID | Trigger Commit | Result | Details |
|---|---|---|---|
| `49892272087` | `e323a41` (`master` initial push) | `failure` (`frontend` ✓, `cloud-api-torch-free` ✗) | `Verify torch-free Cloud API startup boundary` and `Run strictly torch-free Cloud API control-plane & auth tests` passed; `Run torch-free scientific core and CSP tests` exited `2` because `PYTHONPATH=src pytest` on Linux omitted repo root `.` (`ModuleNotFoundError: No module named 'tests'` at `test_energy_conservation.py:20`). |
| **`49892798118`** | **`abd1abd`** (`.github/workflows/ci.yml` fix) | **`success` (100% GREEN)** | Updated [ci.yml](../.github/workflows/ci.yml) to `PYTHONPATH=src:. python -m pytest` (and added `test_release_zip_verifier.py`). **`frontend-build-and-test`** passed in **`39s`** (`npm ci`, `tsc --noEmit`, `npm test -- --run`, `npm run build`); **`cloud-api-torch-free`** passed in **`39s`** (torch-free import boundary, hybrid control-plane & auth tests, analytical/CN/energy/MMS/CSP/ZIP-verifier tests). URL: `https://github.com/Subodh-17/THERMOSIM-AI/actions/runs/49892798118`. |

---

## 3. Published GitHub Releases & Binary Assets

| Release Tag | Target Commit | Asset Name & URL | Verified Size & Remote SHA-256 Digest |
|---|---|---|---|
| **`v1.0.1` (Latest)** | **`abd1abd`** | [`THERMOSIM_AI_FINAL_RELEASE.zip`](https://github.com/Subodh-17/THERMOSIM-AI/releases/download/v1.0.1/THERMOSIM_AI_FINAL_RELEASE.zip) | **`47,733,613` bytes** · `sha256:bddada9ea324ddf4ea95515830f70b362d95eab8e01a1b1f7f5d8638e3e0f6a3` (`state: uploaded`) |
| `v1.0.0` | `e3aa9f1` | [`THERMOSIM_AI_FINAL_RELEASE.zip`](https://github.com/Subodh-17/THERMOSIM-AI/releases/download/v1.0.0/THERMOSIM_AI_FINAL_RELEASE.zip) | `47,731,703` bytes · `sha256:0b7f03665a0be7f293f6bb2a7a952a562e2cf9bea7fbbc40a9b2200e17e0dda4` |
