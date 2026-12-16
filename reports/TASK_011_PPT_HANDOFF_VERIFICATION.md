# TASK 011 — PPT Handoff Kit Verification

Generated 2026-12-16 by `build_kit.py finalize` (session scratch script; its checks are listed below). Results are recorded as produced.

## Deliverable

| Item | Value |
|---|---|
| Folder | `F:\wce 2027 thermosim AI\deliverables\THERMOSIM_AI_PPT_PREPARATION_KIT\` |
| Archive | `F:\wce 2027 thermosim AI\deliverables\THERMOSIM_AI_PPT_PREPARATION_KIT.zip` |
| Archive size | 14,206,360 bytes (13.5 MiB); folder ≈ 15 MB |
| Files in archive | 131 (130 content files + `MANIFEST_SHA256.txt`) |
| Archive SHA-256 | `fdf5c1aaf9edc22b9b69c2d7bdd8e5294b6ab13c56df88de71929c37b2e5bf18` |
| Compression | ZIP deflate, level 9 |

## Checks

| Check | Method | Result |
|---|---|---|
| Archive integrity | `zipfile.ZipFile.testzip()` (CRC of every member) | **pass** (no bad member) |
| Required files | `START_HERE.md`, `README.md`, `PROJECT_OVERVIEW.md`, `ORGANIZER_REQUIREMENTS.md`, `SCIENTIFIC_METHODOLOGY.md`, `SYSTEM_ARCHITECTURE.md`, `CANONICAL_CASES.md`, `RESULTS_AND_BENCHMARKS.md`, `UI_AND_FEATURES.md`, `LIMITATIONS_AND_FUTURE_WORK.md`, `PPT_SLIDE_BY_SLIDE_GUIDE.md`, `JUDGE_QA.md`, `SOURCE_AND_EVIDENCE_INDEX.md`, `MANIFEST_SHA256.txt`, diagram sources (`D_architecture_diagrams/*.mmd`), chart source data (`F_results_and_benchmarks/chart_source_data/*.csv`) | **all present** |
| Manifest | SHA-256 of every member against `MANIFEST_SHA256.txt` (130 entries) | **0 mismatches** |
| Forbidden paths | `.git`, `.venv`, `node_modules`, `__pycache__`, `.env`, `test-artifacts`, `*.pyc`, `*.log`, temp files | **none**; also re-checked by listing the archive |
| Secrets and personal data | regex scan of every text member: private keys, API-key and token patterns, `password=`, the owner's name and e-mail domain | **0 hits** |
| Images | all 77 PNGs opened and verified with Pillow 12.3.0 | **77 / 77 OK** |
| Organizer PDF | SHA-256 of the packaged copy | `7011a8e7…7a35cf`, **identical to the original** |
| Placeholders | grep for `PLACEHOLDER` in the kit documents | none |

## Contents and provenance

- **Fresh (2026-12-16):** canonical re-evaluation, API latency and payload probe, all 60 screenshots (30 before redesign on `b069457`, 30 after), the axe, layout and keyboard results, and the final gate numbers in `RESULTS_AND_BENCHMARKS.md` §5.
- **Historical, labelled as such:** parallel prediction and training benchmarks and their charts (commit `a181693`, 2026-12-15), plus the TASK 009 requirement matrix (verbatim copy, audited at `97b2db5`; one note added in `ORGANIZER_REQUIREMENTS.md` about its "MMS < 1e-12" wording).
- **Large artifacts:** five canonical `model.pt` checkpoints are included (54–407 kB each; SHA-256 match the originals). The five `fields.npz` prediction fields are **not** copied; `F_results_and_benchmarks/LARGE_ARTIFACTS_MANIFEST.csv` lists their size and SHA-256.
- **Licences:** the kit contains only project-authored text, data, diagrams, screenshots and checkpoints, plus the organizer's PS3 PDF, which is provided for reference. No third-party fonts, images or library code are bundled. The repository declares no licence file; reuse terms are for the owner to decide.

## Not checked

- The PowerPoint deck itself does not exist yet. This kit is its input.
- The Mermaid diagram sources were not rendered here.
