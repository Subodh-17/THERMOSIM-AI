# TASK 026 — Release & Asset Backup Verification

Both existing GitHub Releases (`v1.0.0` and `v1.0.1`) were downloaded independently from `Subodh-17/THERMOSIM-AI` into `F:\THERMOSIM_AI_GIT_MIGRATION\TASK_026_REPLACEMENT\release_assets\` and verified against expected sizes and SHA-256 digests without recreating or altering live releases.

| Tag | Release ID | Asset File | Exact Size [Bytes] | Expected & Verified SHA-256 Digest | Backup Path |
| :--- | :---: | :--- | :---: | :--- | :--- |
| **`v1.0.1`** | `485397548` | `THERMOSIM_AI_FINAL_RELEASE.zip` | `47,733,613` | `bddada9ea324ddf4ea95515830f70b362d95eab8e01a1b1f7f5d8638e3e0f6a3` | `release_assets\v1.0.1\THERMOSIM_AI_FINAL_RELEASE.zip` |
| **`v1.0.0`** | `485391880` | `THERMOSIM_AI_FINAL_RELEASE.zip` | `47,731,703` | `0b7f03665a0be7f293f6bb2a7a952a562e2cf9bea7fbbc40a9b2200e17e0dda4` | `release_assets\v1.0.0\THERMOSIM_AI_FINAL_RELEASE.zip` |

- Full raw GitHub release payloads (including release names, bodies, timestamps, and original build commit provenance) are archived in `github_metadata\releases_raw.json`.
