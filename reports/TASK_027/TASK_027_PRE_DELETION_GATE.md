# TASK 027 — Pre-Deletion Hard Gates & Scope Blocker Report

**Timestamp:** `2026-12-18T00:49:49+05:30`  
**Status:** **ALL 12 HARD GATES PASSED — BLOCKED AT DELETION STEP DUE TO MISSING `delete_repo` OAUTH SCOPE**

---

## 1. Pre-Deletion Hard Gates Verification (`12 / 12 PASS`)

| # | Gate Check | Result | Verified Value |
| :---: | :--- | :---: | :--- |
| 1 | Existing Repository Identity | **PASS** | `Subodh-17/THERMOSIM-AI` |
| 2 | Existing Repository Numeric ID | **PASS** | `1499744432` |
| 3 | Authenticated GitHub Login | **PASS** | `Subodh-17` |
| 4 | Admin Permission on Repository | **PASS** | `permissions.admin = true` |
| 5 | Backup Git Bundle Verification | **PASS** | `F:\THERMOSIM_AI_GIT_MIGRATION\TASK_026_REPLACEMENT\git_bundle\THERMOSIM-AI_all_refs.bundle` (`git bundle verify` exit `0`) |
| 6 | Mirror Clone `git fsck --full` | **PASS** | `git_mirror\THERMOSIM-AI.git` (`0` errors) |
| 7 | Release Assets SHA-256 Match | **PASS** | `v1.0.1` (`47,733,613` B, `bddada9e...`), `v1.0.0` (`47,731,703` B, `0b7f0366...`) |
| 8 | Replacement Staging HEAD Exact Match | **PASS** | `923d2af95d9878a3eedb7e4706ff1e32131041e5` |
| 9 | Clean History Attribution Check | **PASS** | All `38/38` commits authored & committed solely by `Subodh Bansode <subodh171011@gmail.com>`; `0` `Co-Authored-By:` or `@anthropic.com` entries |
| 10 | PS3 PDF & 5 Checkpoint SHA-256s Match | **PASS** | PDF `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF` & `5/5` `Case-0..2B` `model.pt` hashes match |
| 11 | Backup Manifests Verified | **PASS** | `manifests\final_pre_deletion_gate.json` present and verified |
| 12 | Replacement Working Tree & `fsck` Valid | **PASS** | `git fsck --full` exit `0` |

---

## 2. Exact Sanctioned Cutover Blocker Encountered

When executing Step 1 of Cutover (`gh repo delete Subodh-17/THERMOSIM-AI --yes`):
```text
gh : HTTP 403: Must have admin rights to Repository. (https://api.github.com/repos/Subodh-17/THERMOSIM-AI)
This API operation needs the "delete_repo" scope. To request it, run:  gh auth refresh -h github.com -s delete_repo
```
Verified via `gh api -i user`:
- Current `X-Oauth-Scopes`: `gist, read:org, repo, workflow` (**`delete_repo` scope absent**).

Per governance rules, this permission boundary cannot be bypassed. `Subodh-17/THERMOSIM-AI` (ID `1499744432`), all local backups, and replacement staging (`923d2af95d9878a3eedb7e4706ff1e32131041e5`) remain completely intact and untouched.

---

## 3. Exact Owner Action Required to Unblock Cutover

Choose **either** sanctioned option, then ask me to resume TASK 027 Cutover:
1. **Option A (Grant CLI Scope):** In your PowerShell terminal, run:
   ```powershell
   gh auth refresh -h github.com -s delete_repo
   ```
   and complete the GitHub browser confirmation so `gh repo delete` is permitted; **OR**
2. **Option B (Delete in GitHub Web UI, Do Not Recreate Yet):** Delete `Subodh-17/THERMOSIM-AI` via **Settings -> Danger Zone -> Delete this repository** in GitHub Web UI and confirm when deleted so I can immediately run `gh repo create`, push `923d2af95d9878a3eedb7e4706ff1e32131041e5` + tags, restore `v1.0.0`/`v1.0.1` releases, verify CI and single contributor (`Subodh-17`), and sync local refs.
