# Final Release Archive Verification (`deliverables/THERMOSIM_AI_FINAL_RELEASE.zip`)

**Date:** `2026-12-17`  
**Release Commit (`HEAD` / Tag `v1.0.0`):** `e3aa9f113d73b3dd74f08f951e7d0d2cd518b07d`  
**Archive Builder:** [build_release_zip.py](../reports/task020_evidence/release/build_release_zip.py)  
**Archive Verifier:** [verify_release_zip.py](../reports/task020_evidence/release/verify_release_zip.py) (`4/4` unit tests in [test_release_zip_verifier.py](../tests/test_release_zip_verifier.py))

---

## 1. Archive Metadata & Checksums

| Property | Measured Value |
|---|---|
| Archive path | `deliverables/THERMOSIM_AI_FINAL_RELEASE.zip` (excluded from Git via `.gitignore`; shipped as GitHub Release `v1.0.0` asset) |
| Embedded Git commit | `e3aa9f113d73b3dd74f08f951e7d0d2cd518b07d` |
| Archive size (compressed) | **`47,731,703` bytes** (`45.52 MiB`) |
| Uncompressed total size | **`52,517,937` bytes** (`50.09 MiB`) |
| Archive SHA-256 | **`0b7f03665a0be7f293f6bb2a7a952a562e2cf9bea7fbbc40a9b2200e17e0dda4`** |
| Total ZIP entries | **`744`** (`742` tracked release files + `RELEASE_MANIFEST.json` + `CHECKSUMS.sha256`) |
| Excluded tracked raw/staging entries | `27` (`candidates_*/*.{npz,pt}`, `experiments/benchmarks/outputs_legacy_mlp_backup/`, `experiments/pinn/outputs_task004F8_staging/`) |
| Organizer PDF (`WCE_Hackathon_2027_PS3.pdf`) SHA-256 | `7011a8e7fc28b11e97426488b4785c0573d0dce86ccd58a3bd3d43033b7a35cf` (**exact match**) |
| Presentation (`THERMOSIM_AI_WCE_2027_FINAL.pptx`) | **`15` slides** verified |

---

## 2. Independent Standalone Verification (From Extracted Copy Outside Original Repo)

1. Extracted `deliverables/THERMOSIM_AI_FINAL_RELEASE.zip` into a fresh temporary directory outside `F:` workspace (`extracted_pkg/THERMOSIM_AI_FINAL_RELEASE`).
2. Changed working directory into `extracted_pkg/THERMOSIM_AI_FINAL_RELEASE` and executed the **extracted verifier itself** (`reports/task020_evidence/release/verify_release_zip.py`) against a second clean extraction directory (`re_extracted_verify`):
   - **Exit code:** **`0`**
   - **`failed`:** **`[]`**
   - **`duplicates` / `case_insensitive_duplicates` / `unsafe_paths` / `symlinks`:** `[]`
   - **`forbidden_files` / `secret_hits`:** `[]` (`infra/.env.cloud.example` and `infra/.env.worker.example` permitted cleanly)
   - **`checksum_mismatches` / `checksum_duplicates` / `files_not_in_checksums` / `checksum_entries_missing`:** `[]`
   - **`manifest_mismatches` / `manifest_duplicates` / `files_not_in_manifest` / `manifest_entries_missing` / `manifest_count_ok`:** `[]` / `true`
   - **`missing_required_files`:** `[]`
   - **`readme_file_links` / `readme_broken_relative_links`:** `0` / `[]`
   - **`organizer_pdf_sha256_ok` / `deck_slides`:** `true` / `15`

---

## 3. Standalone Smoke Suite Inside Extracted Package

Executed from `extracted_pkg/THERMOSIM_AI_FINAL_RELEASE` with `PYTHONPATH=<extracted>/src`:

```text
pytest -q tests/test_analytical_and_crank_nicolson.py tests/test_energy_conservation.py tests/test_mms_and_convergence.py tests/test_release_zip_verifier.py tests/test_hybrid/test_hybrid_cloud_control_plane.py tests/test_hybrid/test_auth_verification.py
```

- **Result:** **`31 passed in 16.85s`** (`0` failed, `0` skipped; `1` expected `zipfile` duplicate-entry warning triggered intentionally by the negative test in `test_release_zip_verifier.py`).
