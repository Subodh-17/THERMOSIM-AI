# TASK 024 — Live GitHub & Release Verification Report

**Verified Live:** `2026-12-17T21:15:52+05:30` via `gh` CLI and `git ls-remote`

---

## 1. Live Remote State Summary

| Surface | Verified Observed Value |
| :--- | :--- |
| Repository & Default Branch | `Subodh-17/THERMOSIM-AI` (`PUBLIC`), default branch `master` |
| Remote `HEAD` & `refs/heads/master` | `dd011e8dc86e9d10d5c95a58b64b5901b1a89876` |
| Remote `refs/tags/v1.0.0` | Tag `7a065ed039f0a54e8f8451a95bf07b6c35cd20d8` -> Commit `c087a2e5ebd91859e474e3e309bb788feff778ec` |
| Remote `refs/tags/v1.0.1` | Tag `bd05cee45d6d51420da63fe4551bf40288906b0d` -> Commit `cfe9d8b46ab31f740c5034db7f3f87b7e7b2537e` |
| GitHub Actions Status | Run `50088194876` on `dd011e8dc86e9d10d5c95a58b64b5901b1a89876`: **`success`** |
| GitHub REST Contributors API | `[('Subodh-17', 37)]` (`1` contributor) |
| Reachable History Scan (`dd011e8d...`) | `37/37` commits authored/committed solely by `Subodh Bansode <subodh171011@gmail.com>`; `0` `Co-Authored-By:` trailers |
| `README.md` & `.github/workflows/ci.yml` | Verified readable in `https://github.com/Subodh-17/THERMOSIM-AI` fresh clone |

---

## 2. Preserved GitHub Releases & Byte-for-Byte Assets

| Release Tag | Release ID | Asset File | Asset Size | Verified SHA-256 Digest |
| :--- | :---: | :--- | :---: | :--- |
| **`v1.0.1`** | `485397548` | `THERMOSIM_AI_FINAL_RELEASE.zip` | `47,733,613` bytes | `bddada9ea324ddf4ea95515830f70b362d95eab8e01a1b1f7f5d8638e3e0f6a3` |
| **`v1.0.0`** | `485391880` | `THERMOSIM_AI_FINAL_RELEASE.zip` | `47,731,703` bytes | `0b7f03665a0be7f293f6bb2a7a952a562e2cf9bea7fbbc40a9b2200e17e0dda4` |

Both release descriptions preserve original build provenance SHAs (`abd1abde...` / `e3aa9f1...`) while documenting the rewritten tag target commits with identical source trees. No new release was created, no assets were re-uploaded, and no additional force-push was performed.
