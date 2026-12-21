# TASK 026 — Replacement History & File Classification Inventory

**Staged Repository:** `F:\THERMOSIM_AI_GIT_MIGRATION\TASK_026_REPLACEMENT\replacement_staging\THERMOSIM-AI\`  
**Parent Base (`dd011e8d...`):** Verified clean 37-commit history (`Subodh Bansode <subodh171011@gmail.com>`, 0 Claude/Anthropic trailers, preserves `v1.0.0` & `v1.0.1` tag ancestors)  
**Proposed Replacement `HEAD`:** `923d2af95d9878a3eedb7e4706ff1e32131041e5` (`tree: dcffb5456160f46d21942da6ce6af14f32a59a4d`, `38` commits total)  
**Full Machine Classification:** `F:\THERMOSIM_AI_GIT_MIGRATION\TASK_026_REPLACEMENT\manifests\replacement_file_classification.json`

---

## 1. File Classification Summary (`102` Pending Active Entries -> `87` Included, `15` Excluded)

| Classification | Count | Disposition in Replacement Commit `923d2af` | Representative Files |
| :--- | :---: | :--- | :--- |
| **Required source** | **14** | **Included** | `src/thermosim/backend/{problem_resolver,services}.py`, `frontend/{index.html,src/App.tsx,src/index.css,src/components/*.tsx}` |
| **Required tests** | **4** | **Included** | `frontend/src/__tests__/setup.ts`, `tests/{test_frontend_e2e,test_package4_frontend_qa,test_task022_backend_regressions}.py` |
| **Required documentation** | **29** | **Included** | `README.md`, `PROGRESS.md`, `PROJECT_CONTEXT.md`, `reports/TASK_021_*.md` (`4`), `TASK_022_*.md` (`8`), `TASK_023_MIGRATION_POINTER.md` (`1`), `TASK_024/*.md` (`10`), `TASK_025A/*.md` (`3`) |
| **Required scientific & verification evidence** | **40** | **Included** | `reports/task019_evidence/pg_rtx5070_e2e.json`, `reports/task021_evidence/` (JSONs, capture script, `17` PNGs), `reports/task022_evidence/` (JSONs, `11` PNGs), `reports/TASK_025A/` (`2` PNGs, `5` raw evidence JSON/HTML files) |
| **Temporary runtime cache / scratch files** | **15** | **Excluded (preserved in `untracked_files/` backup)** | `reports/task021_evidence/runs_live/{backend.lock,index.db,index.db-shm,index.db-wal}` (`4`), `reports/task022_evidence/runs_live/{backend.lock,index.db}` (`2`), `reports/task022_evidence/bench_tmp/*` (`9` raw `.npy` / tmp JSON files totaling ~12.4 MB) |

---

## 2. Important Windows `core.autocrlf` Staging Discovery

- During staging verification, checking out `WCE_Hackathon_2027_PS3.pdf` under default Windows `core.autocrlf=true` altered its working-copy bytes (`69,179` -> `69,285` B, SHA-256 `FA2C5D2D...`) even though the stored Git blob itself remained `7011A8E7...`.
- Staged `replacement_staging\THERMOSIM-AI\` with `core.autocrlf=false`, confirming **`PDF_SHA256 = 7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF`**, **`STAGING_TOTAL = 839` tracked files**, **`NORMALIZED_CONTENT_DIFFS = []`**, `0` secrets (`git grep`), `0` `Co-Authored-By:` trailers, and `git fsck --full` exit `0`.
- **Recommendation post-cutover:** Add `.gitattributes` (`*.pdf binary`, `*.pt binary`, `*.npz binary`, `*.npy binary`, `*.png binary`) so Windows clones never trigger CRLF conversion on `WCE_Hackathon_2027_PS3.pdf`.
- **License Note:** Repository contains `0` standalone `LICENSE`/`NOTICE` files (`licenseInfo: null` on GitHub; project metadata in `pyproject.toml`).
