# TASK 026 — Active Working-Tree Preservation Report

The active workspace [`F:\wce 2027 thermosim AI\`](file:///f:/wce%202027%20thermosim%20AI) was kept completely intact (zero `git reset`, `clean`, `stash`, or checkout operations).

| Preserved Category | Count Verified | Storage Location | Integrity Method |
| :--- | :---: | :--- | :--- |
| Tracked Modified Files (`TASK 021..024` + `test_package4_frontend_qa.py`) | **20** | `working_tree_backup/` + `tracked_changes.patch` | Source vs backup SHA-256 `20/20` exact match (`worktree_backup_manifest.json`) |
| Untracked Files (`TASK 021..025A` reports, evidence, screenshots, `runs_live`, `bench_tmp`, regression test) | **82** | `untracked_files/` | Source vs backup SHA-256 `82/82` exact match |
| Local SQLite Run Database | **1** | `working_tree_backup/runs_backend_index.db` | Exact SHA-256 copy of `runs/backend/index.db` (`18` job records) |
| Canonical & Ablation Checkpoints (`model.pt`) | **15** | `scientific_checkpoints/` | `15/15` exact SHA-256 verified |
| GitHub Workflows (`.github/workflows/ci.yml`) | **1** | `workflows/` | Exact SHA-256 verified |
| Root Docs & Organizer PDF | **6** | `project_documentation/` | `WCE_Hackathon_2027_PS3.pdf` `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF` |
| `git status --short` Entries Snapshot | **38** | `manifests/git_status_short.txt` | All pre-TASK-026 `37` entries + `reports/TASK_025A/` accounted for |
