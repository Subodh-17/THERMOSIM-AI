# TASK 027 — Repository Deletion & Recreation Log

## 1. Pre-Cutover Blocker & Owner-Executed Deletion
- Initial CLI attempt `gh repo delete Subodh-17/THERMOSIM-AI --yes` failed cleanly (`HTTP 403`, missing `delete_repo` OAuth scope on active keyring token) with zero repository changes.
- At `2026-12-18T00:52:05+05:30`, the repository owner confirmed deletion of legacy `Subodh-17/THERMOSIM-AI` (old numeric ID: `1499744432`, node ID: `R_kgDOWWRIsA`).
- Verified `GET /repos/Subodh-17/THERMOSIM-AI` returned `HTTP 404` (`Not Found`) under authenticated owner `Subodh-17` prior to recreation.

## 2. Fresh Public Recreation & Metadata Restoration

| Property | Old Repository | Recreated Repository |
| :--- | :--- | :--- |
| Full Name | `Subodh-17/THERMOSIM-AI` | `Subodh-17/THERMOSIM-AI` |
| Numeric Repository ID | `1499744432` | **`1501123779`** (**Confirmed New Repository ID**) |
| GraphQL Node ID | `R_kgDOWWRIsA` | `R_kgDOWXlUww` |
| Visibility | `public` (`private: false`) | `public` (`private: false`) |
| Default Branch | `master` | `master` |
| Description | `THERMOSIM AI — WCE Hackathon 2027 PS3 Physics-Informed Heat Conduction Workbench` | `THERMOSIM AI — WCE Hackathon 2027 PS3 Physics-Informed Heat Conduction Workbench` |
| Issues / Wiki / Discussions | `true` / `true` / `false` | `true` / `true` / `false` |
| Merge Policy | Merge / Squash / Rebase `true`; delete-on-merge `false` | Merge / Squash / Rebase `true`; delete-on-merge `false` |
