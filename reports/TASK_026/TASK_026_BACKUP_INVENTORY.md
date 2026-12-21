# TASK 026 — Complete Backup Inventory

**Dedicated Replacement Preparation Workspace:** `F:\THERMOSIM_AI_GIT_MIGRATION\TASK_026_REPLACEMENT\`  
**Active Project (Preserved Untouched):** `F:\wce 2027 thermosim AI\`  
**Prior Backups (Preserved Intact):** `F:\THERMOSIM_AI_GIT_MIGRATION\backup\` (`original_all_refs.bundle` SHA-256 `3cb7ebfdb17f7c0f25c1185e9b32afafe3b97e0d205bf0f91d473b47100c53f9`) & `task024_local_backup\`

---

## Subdirectory Structure & Verified Contents

| Directory | Contents Backed Up & Verified | Machine Manifest / Integrity |
| :--- | :--- | :--- |
| `git_mirror/` | Full bare mirror of `https://github.com/Subodh-17/THERMOSIM-AI.git` (`refs/heads/master`, `v1.0.0`, `v1.0.1`), plus `refs.txt`, `commits.txt`, `tags.txt` | `git fsck --full`: exit `0` |
| `git_bundle/` | `THERMOSIM-AI_all_refs.bundle` (`94,626,053` bytes, SHA-256 `3f0c0649b73a8866de5cd15317b4c6f02e0ea145464f9ee2d76d566c855ae43e`) + verified `restore_test_clone/` | `git bundle verify`: exit `0`; cloned HEAD `dd011e8d...` |
| `working_tree_backup/` | All `20` modified tracked files, `tracked_changes.patch`, and `runs_backend_index.db` (`runs/backend/index.db`) | `manifests/worktree_backup_manifest.json` (`100%` SHA-256 matched) |
| `untracked_files/` | All `82` untracked files from the active repo (`reports/TASK_021..025A`, evidence PNGs/JSONs, `runs_live/`, `bench_tmp/`, `test_task022_backend_regressions.py`) | `manifests/worktree_backup_manifest.json` (`100%` SHA-256 matched) |
| `release_assets/` | `v1.0.0/THERMOSIM_AI_FINAL_RELEASE.zip` (`47,731,703` B) & `v1.0.1/THERMOSIM_AI_FINAL_RELEASE.zip` (`47,733,613` B) | `0b7f0366...` & `bddada9e...` SHA-256 verified |
| `github_metadata/` | `github_inventory.json`, `releases_raw.json` (settings, branches, workflows, rulesets, secrets/vars names, zero values) | Captured via `gh api` |
| `workflows/` | `.github/workflows/ci.yml` (`1` active CI workflow) | SHA-256 matched |
| `scientific_checkpoints/` | All `15` `model.pt` weights under `experiments/pinn/outputs/` (all 5 canonical `Case-0..2B` + legacy baselines/ablations) | Exact SHA-256 verified |
| `project_documentation/` | `WCE_Hackathon_2027_PS3.pdf` (`7011A8E7...`), `README.md`, `PROGRESS.md`, `PROJECT_CONTEXT.md`, `DECISIONS.md`, `TASK_PROMPT.md` | `6/6` SHA-256 matched |
| `evidence/` | `scientific_and_parallel_verification.json`, `task022_ui_qa_report.json`, `reverify_snapshot.json` | `3/3` SHA-256 matched |
| `manifests/` | `git_and_release_backup.json`, `worktree_backup_manifest.json`, `replacement_file_classification.json`, `replacement_staging_summary.json`, `final_pre_deletion_gate.json`, `git_status_short.txt` | Complete JSON gate manifests |
| `replacement_staging/` | Staged Git repo `THERMOSIM-AI/` (`38` commits, `HEAD = 923d2af95d9878a3eedb7e4706ff1e32131041e5`, `core.autocrlf=false`) + `THERMOSIM-AI_replacement_candidate.bundle` (`aa84f47a...`) | `839/839` normalized files matched; `35/35` direct pytest passed |
| `reports/` | Synchronized copy of all `TASK_026_*.md` pre-deletion reports | Mirror of `reports/TASK_026/` |
