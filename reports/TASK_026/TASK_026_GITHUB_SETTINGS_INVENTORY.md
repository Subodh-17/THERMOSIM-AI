# TASK 026 — GitHub Settings & Exportability Inventory

**Source Evidence:** `F:\THERMOSIM_AI_GIT_MIGRATION\TASK_026_REPLACEMENT\github_metadata\github_inventory.json`

| Setting / Resource | Current Live Value on `Subodh-17/THERMOSIM-AI` | Recreated Automatically via Push/API? | Restoration Strategy |
| :--- | :--- | :---: | :--- |
| Repository Owner / Name | `Subodh-17` / `THERMOSIM-AI` | **Manual / `gh repo create`** | Recreate `Subodh-17/THERMOSIM-AI --public` right after deletion |
| Visibility | `PUBLIC` | Recreated at creation | Pass `--public` |
| Description | `THERMOSIM AI — WCE Hackathon 2027 PS3 Physics-Informed Heat Conduction Workbench` | Recreated via `gh repo edit` | Apply `--description` cleanly |
| Homepage URL & Topics | `homepageUrl: ""`, `topics: null` | Not set (`null`) | Keep empty or set intentionally |
| Default Branch | `master` (`protected: false`, `rulesets: []`) | Set on initial push / `gh repo edit --default-branch master` | Verify default branch is `master` |
| Features (Issues / Wiki / Discussions) | Issues: `true`, Wiki: `true`, Discussions: `false` | Set via `gh repo edit` | Apply exact flags cleanly |
| Merge Settings | `mergeCommitAllowed: true`, `squashMergeAllowed: true`, `rebaseMergeAllowed: true`, `deleteBranchOnMerge: false` | Set via `gh repo edit` | Defaults match |
| Collaborators / Permissions | `Subodh-17` (`admin`) only | Owner automatic | No external collaborators to re-invite |
| Branches / PRs / Issues / Milestones | `master` only (`0` PRs, `0` issues, `0` milestones) | N/A | Zero open PR/issue state lost |
| Stars / Watchers / Forks | `0` stars, `0` watchers, `0` forks | **Cannot be preserved** | Minimal disruption (`0/0/0`) |
| GitHub Actions Secrets & Variables | `0` secrets, `0` variables | N/A | Zero secrets to re-enter |
| Webhooks / Deploy Keys / GitHub Pages | `hooks: []`, `deploy_keys: []`, `pages: 404` | N/A | None configured |
| GitHub Actions Workflows | `.github/workflows/ci.yml` (`CI`) | Recreated automatically on push | Verify workflow triggers & passes |
| GitHub Actions Past Run Logs (`#1..#4`) | `4` historical runs (incl. `50088194876`) | **Permanently lost on delete** | Fresh run created on new push |
| GitHub Releases & Download Counts | `v1.0.0` (`485391880`), `v1.0.1` (`485397548`, `download_count: 1`) | **Must be recreated via `gh release create`** (`download_count` resets to `0`; release IDs change) | Upload verified local ZIPs from `release_assets/` |
| License | `licenseInfo: null` | Notice kept in `pyproject.toml` | No standalone `LICENSE` file in repo |
