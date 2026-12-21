# TASK 026 — Authorized Cutover & Rollback Runbook

> [!CAUTION]
> **DO NOT EXECUTE UNTIL OWNER EXPLICITLY APPROVES REPOSITORY DELETION.**  
> Existing public `Subodh-17/THERMOSIM-AI` remains live and untouched during TASK 026 preparation.

---

## 1. Exact Cutover Sequence (Upon Explicit Approval)

### Step 1: Final Pre-Delete Check
Verify zero new remote changes since backup (`git ls-remote https://github.com/Subodh-17/THERMOSIM-AI.git` matches `dd011e8dc86e9d10d5c95a58b64b5901b1a89876`, `0` PRs/issues/forks).

### Step 2: Delete Existing Repository (Requires `delete_repo` Scope)
- Notice current `gh auth status` token scopes recorded in TASK 023 (`gist`, `read:org`, `repo`, `workflow`) — `gh auth refresh -h github.com -s delete_repo` (or deleting `Subodh-17/THERMOSIM-AI` manually via **GitHub Settings -> Danger Zone -> Delete this repository**) is required before `gh repo delete Subodh-17/THERMOSIM-AI --yes`.

### Step 3: Immediately Recreate Exact Repository Name & Metadata
```powershell
gh repo create Subodh-17/THERMOSIM-AI --public `
  --description "THERMOSIM AI — WCE Hackathon 2027 PS3 Physics-Informed Heat Conduction Workbench"
gh repo edit Subodh-17/THERMOSIM-AI --enable-issues --enable-wiki --enable-discussions=false
```

### Step 4: First Push of Verified Clean Replacement Staging History (`923d2af95d9878a3eedb7e4706ff1e32131041e5`)
```powershell
git --git-dir "F:\THERMOSIM_AI_GIT_MIGRATION\TASK_026_REPLACEMENT\replacement_staging\THERMOSIM-AI\.git" push `
  "https://github.com/Subodh-17/THERMOSIM-AI.git" `
  refs/heads/master:refs/heads/master `
  refs/tags/v1.0.0:refs/tags/v1.0.0 `
  refs/tags/v1.0.1:refs/tags/v1.0.1
gh repo edit Subodh-17/THERMOSIM-AI --default-branch master
```
*(Note: Pushing tags `v1.0.0` & `v1.0.1` alongside `master` ensures `Subodh-17/THERMOSIM-AI` has never indexed any `noreply@anthropic.com` / `claude` objects on GitHub's servers.)*

### Step 5: Recreate Preserved Releases `v1.0.0` & `v1.0.1` with Exact Original Assets
```powershell
gh release create v1.0.0 `
  "F:\THERMOSIM_AI_GIT_MIGRATION\TASK_026_REPLACEMENT\release_assets\v1.0.0\THERMOSIM_AI_FINAL_RELEASE.zip" `
  -R Subodh-17/THERMOSIM-AI --verify-tag `
  --title "THERMOSIM AI v1.0.0 (WCE Hackathon 2027 PS3)" `
  --notes "<original v1.0.0 notes + provenance note from github_metadata/releases_raw.json>"

gh release create v1.0.1 `
  "F:\THERMOSIM_AI_GIT_MIGRATION\TASK_026_REPLACEMENT\release_assets\v1.0.1\THERMOSIM_AI_FINAL_RELEASE.zip" `
  -R Subodh-17/THERMOSIM-AI --verify-tag `
  --title "THERMOSIM AI v1.0.1 (WCE Hackathon 2027 PS3 — Green CI)" `
  --notes "<original v1.0.1 notes + provenance note from github_metadata/releases_raw.json>"
```

### Step 6: Post-Cutover Verification
1. Verify GitHub Actions workflow `.github/workflows/ci.yml` passes on `923d2af95d9878a3eedb7e4706ff1e32131041e5`.
2. Verify **both** `/repos/Subodh-17/THERMOSIM-AI/contributors?anon=1` AND the live homepage sidebar fragment `/contributors_list` list **only `Subodh-17`** (`Counter = 1`).
3. Verify fresh `git -c core.autocrlf=false clone` SHA-256 of `WCE_Hackathon_2027_PS3.pdf` (`7011A8E7...`) and downloaded `v1.0.0`/`v1.0.1` ZIP hashes (`0b7f0366...` / `bddada9e...`).
4. Fast-forward active [`F:\wce 2027 thermosim AI\`](file:///f:/wce%202027%20thermosim%20AI) `master` safely via `git fetch origin && git reset --soft 923d2af95d9878a3eedb7e4706ff1e32131041e5`.

---

## 2. Rollback & Recovery Instructions

If cutover must be rolled back at any point:
1. Recreate `Subodh-17/THERMOSIM-AI` (if deleted) cleanly.
2. Push original exact pre-cutover state from verified Git bundle:
   ```powershell
   git clone --mirror "F:\THERMOSIM_AI_GIT_MIGRATION\TASK_026_REPLACEMENT\git_bundle\THERMOSIM-AI_all_refs.bundle" rollback_mirror.git
   git --git-dir rollback_mirror.git push "https://github.com/Subodh-17/THERMOSIM-AI.git" refs/heads/*:refs/heads/* refs/tags/*:refs/tags/*
   ```
   *(Pre-TASK-023 historical baseline `4ab334ac...` also remains preserved in `F:\THERMOSIM_AI_GIT_MIGRATION\backup\original_all_refs.bundle`, SHA-256 `3cb7ebfd...`.)*
3. Re-upload original release ZIPs from `release_assets/` with `releases_raw.json` metadata.
4. Active local workspace files can be restored from `working_tree_backup/` + `untracked_files/` (`worktree_backup_manifest.json`).
