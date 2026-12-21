# TASK 027 — Restored Release & Asset Verification Report

Both `v1.0.0` and `v1.0.1` GitHub Releases were recreated on the new `Subodh-17/THERMOSIM-AI` repository (ID `1501123779`) using `--verify-tag`, the preserved metadata/descriptions from `github_metadata\releases_raw.json`, and the exact backed-up ZIP assets, then independently downloaded and hash-verified.

| Tag | New Release ID | Asset File | Exact Size [Bytes] | Expected & Freshly Verified SHA-256 Digest | Downloadable |
| :--- | :---: | :--- | :---: | :--- | :---: |
| **`v1.0.1`** | `486904628` | `THERMOSIM_AI_FINAL_RELEASE.zip` | `47,733,613` | `bddada9ea324ddf4ea95515830f70b362d95eab8e01a1b1f7f5d8638e3e0f6a3` | **Yes (`gh release download`)** |
| **`v1.0.0`** | `486904439` | `THERMOSIM_AI_FINAL_RELEASE.zip` | `47,731,703` | `0b7f03665a0be7f293f6bb2a7a952a562e2cf9bea7fbbc40a9b2200e17e0dda4` | **Yes (`gh release download`)** |

- Original ZIP assets matched **byte-for-byte**.
- Tag `v1.0.0` points to `7a065ed039f0a54e8f8451a95bf07b6c35cd20d8` (`c087a2e5ebd91859e474e3e309bb788feff778ec`), and tag `v1.0.1` points to `bd05cee45d6d51420da63fe4551bf40288906b0d` (`cfe9d8b46ab31f740c5034db7f3f87b7e7b2537e`).
