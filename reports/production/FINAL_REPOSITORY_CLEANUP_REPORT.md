# Final Repository Cleanup Report

**Status:** stages 1–3 complete. The owner approved, on 2026-12-21, untracking all 216 files and the repositioning **without any project mention** in the README or About. §§1–7 are the original audit and proposal; §8 records what was done and verified.

Repository `Subodh-17/THERMOSIM-AI`, HEAD `31ba921`, 968 tracked files.

## 1. What is tracked today

| Area | Files | Size | Verdict |
|---|---|---|---|
| `src/`, `tests/`, `frontend/`, `infra/`, `.github/`, `pyproject.toml`, `requirements.lock.txt` | 186 | ~2.2 MB | Keep: code, tests, CI, migrations, deploy config, lock file |
| `experiments/` (canonical checkpoints, candidates, ablations, benchmark outputs, scripts) | 165 | 91.6 MB | Keep: the canonical `Case-*` checkpoints are needed by local mode and the Docker build; the candidates and ablations are the evidence behind ADR model choices |
| `docs/`, `research/` | 12 | 0.1 MB | Keep, except `docs/architecture/AI_TOOL_COORDINATION.md` (R1) |
| `reports/` | 580 | 19.4 MB | Keep the engineering, scientific and production reports; untrack R2–R5 |
| `deliverables/` | 15 | 3.0 MB | Untrack (R6) |
| Root documents | 10 | 0.2 MB | Keep `README.md`, `PROJECT_CONTEXT.md`, `PROGRESS.md`, `DECISIONS.md`; untrack the specification PDF and `TASK_PROMPT.md` (R1) |

Checked and clean: no `.env`, private key, token or service key is tracked or in history. The 4 "private key" matches in history are synthetic test fixtures (`ABCDEF`, `TOPSECRETKEYBYTES`) in the log-redaction tests and their reports. `.gitignore` already blocks `.env*`, `*.pem`, `*.key`, `runs/`, `outputs/`, `*.pt`/`*.npz` outside the versioned evidence, `node_modules/`, `dist/`, `test-artifacts/`, caches and `graphify-out/`.

## 2. Proposed: stop tracking 216 files (`git rm --cached`; local copies are kept)

| Group | Files | Size |
|---|---|---|
| R1 Organizer document and agent-process files | 3 | 0.07 MB |
| R2 GitHub attribution and repository-housekeeping records | 41 | 0.45 MB |
| R3 Screenshots and images under reports/ | 130 | 16.14 MB |
| R4 Raw test and probe logs | 24 | 0.10 MB |
| R5 Tool-generated diff dumps | 3 | 0.39 MB |
| R6 Project presentation deck and its builder | 15 | 2.96 MB |
| **Total proposed for untracking** | **216** | **20.12 MB** |
| Kept tracked | 752 | |

Why each group goes:

- **R1:** the organizer's problem-statement PDF is not the project's to republish and should not define the public project (the local file stays byte-identical, SHA-256 `7011a8e7…`). `TASK_PROMPT.md` and `AI_TOOL_COORDINATION.md` are agent prompts and coordination notes.
- **R2:** records of earlier contributor and repository cleanups; no value to users, and they contain the owner's personal email.
- **R3:** QA screenshots. The reports that cite them stay; the images remain in Git history.
- **R4:** raw pytest and probe logs; the reports summarise them.
- **R5:** `.patch` dumps of the review range, regenerable with `git diff`.
- **R6:** the project slide deck, its assets and the builder script.

What this does not do: **untracking does not shrink the repository or remove anything from history.** Old commits still contain these files. Removing them from history would need a rewrite and is not proposed.

Required follow-up edits if approved (part of the same change):

1. `tests/test_release_zip_verifier.py` reads the PDF unconditionally. Give it the same fallback it already has for the PPTX (synthetic bytes when the file is absent), so a fresh clone still passes. The test logic is unchanged.
2. `.gitignore`: add the R1–R6 paths, drop the `!reports/task006_*_evidence/*.log` exception, and ignore the local run folders listed in §5.
3. Fix links in `README.md` and `PROJECT_CONTEXT.md` that point to untracked files.

Personal data left in **kept** files (9 occurrences of the home-folder path or email in 6 files). Proposed: replace each with `<home>` / `<owner-email>` (text-only):

```text
  2  reports/TASK_020_CLAUDE_FINAL_REVIEW.md
  2  reports/production/DEPLOYMENT_AUDIT.md
  1  reports/production/PHASE_H5_1_DEPLOYMENT_READINESS_REPORT.md
  1  reports/production/PHASE_H5_4_FULL_REGRESSION_REPORT.md
  1  reports/production/PHASE_H5_4_SECURITY_REVIEW.md
  2  reports/production/PHASE_H5_5_INDEPENDENT_REVIEW.md
```

## 3. GitHub metadata

| Field | Current | Proposed |
|---|---|---|
| About | THERMOSIM AI — project specification Physics-Informed Heat Conduction Workbench | Physics-Informed Neural Network workbench for transient heat-transfer simulation, temperature prediction, and GPU-accelerated scientific computing. |
| Website | https://thermosim-ai.vercel.app | unchanged |
| Topics | none | `physics-informed-neural-networks`, `pinn`, `heat-transfer`, `heat-equation`, `scientific-computing`, `pytorch`, `cuda`, `fastapi`, `react`, `typescript`, `numerical-methods`, `computational-physics` |
| Social preview | none set | optional; GitHub only allows uploading it in Settings → General (owner action) |
| Repository name | THERMOSIM-AI | unchanged |
| Releases `v1.0.0`, `v1.0.1` | titled "… (project specification …)" | **leave unchanged**: they are accurate historical records of what was released then |

## 4. README and PROJECT_CONTEXT changes

- **Title and intro:** replace the "project specification — the project specification" line and intro with the suggested independent-project introduction.
- **Origin note:** add one line, "Started in response to a heat-transfer problem statement at project specification; developed independently since," so the history stays honest.
- **Stale status banners:** these still say "Not Yet Deployed" and `master @ dd011e8d`. Replace them with a short, current status (live frontend and API, $0/month, local RTX 5070 worker).
- **Capability matrix:** the "Live Public Cloud Hosting" row is out of date; update it to deployed and verified.
- **Sections:** "Live Project Demo & Troubleshooting" becomes "Troubleshooting". Remove the `deliverables/` bullet.
- **Documentation index:** drop links to untracked files and add `docs/TECH_STACK.md`, `docs/GETTING_STARTED.md` and `docs/PROJECT_ARCHITECTURE.md`.
- **New section:** a concise "Technology stack" section, inspected from the manifests.
- **`PROJECT_CONTEXT.md`:** describe the project as an independent PINN workbench. Keep the specification traceability document as historical requirements, not as "Source of Truth" (the local PDF stays unchanged).

## 5. Project directory audit (local working tree)

| Path | Tracked? | Size | Proposal |
|---|---|---|---|
| `.venv/`, `frontend/node_modules/`, caches, `graphify-out/` | ignored | ~80 MB | keep as is |
| `runs/` (includes the worker's private key) | ignored | 6 MB | keep as is; **never** moved or packaged |
| `test-artifacts/` | ignored | 419 MB | keep (per-run test evidence); can be deleted later if the owner wants the space |
| `reports/task021_evidence/runs_live/`, `reports/task022_evidence/runs_live/`, `reports/task022_evidence/bench_tmp/` | untracked, **not** ignored | small | add to `.gitignore` so they can't be committed by accident |
| `.claude/` | untracked, not ignored | <1 MB | add to `.gitignore` |
| `release/friend-handover/` | new | — | holds the ZIP (ignored) and `MANIFEST.md` (tracked) |

**No moves or renames proposed.** The 255 top-level `reports/TASK_*.md` files are cross-referenced by path and commit SHA in other reports, tests and the Docker build; moving them would break those references for cosmetic gain. New documentation goes in `docs/`.

## 6. Friend handover ZIP — proposed scope

Include: `src/`; `tests/`; `frontend/` (without `node_modules`, `dist`, `test-results`); `infra/` (only the `.env.*.example` files); `.github/`; `pyproject.toml`; `requirements.lock.txt`; `experiments/pinn/*.py` and `configs.json` / `results_summary.json`; the five canonical `experiments/pinn/outputs/Case-*` checkpoints (needed to run simulations; about 26 MB, including the `fields.npz` files read by the parallel-benchmark tests and the validation suite); `experiments/benchmarks/` scripts and `outputs/benchmark_results.json`; `reports/production/xpinn_cpinn_case0_validation.json` and `reports/task011_evidence/scientific_and_performance/reverify.py` (used by the app and docs); `docs/`; `research/`; `README.md`; `DECISIONS.md`; `GETTING_STARTED.md`.

Exclude: `.git`, `.venv`, `node_modules`, caches, `runs/` and any key, every `.env` (only examples), `test-artifacts/`, `graphify-out/`, candidate and ablation outputs, `reports/` except the two files above, `deliverables/`, the specification PDF, `TASK_PROMPT.md`, `PROGRESS.md`, `.claude/`, and anything with production data or personal details.

Checks before calling it done: full content listing; secret and personal-data scan; largest-file list; every path in the docs resolves inside the ZIP; extract it to a clean folder, create a fresh venv from the lock file and run the portable tests and the frontend build there; record size and SHA-256. The ZIP is not uploaded anywhere.

## 7. Risks

- **Fresh clones lose R1–R6 files.** Only the release-zip test depends on them; it is fixed as above.
- **Broken links in old reports.** Kept reports that link to untracked screenshots or records will show broken links on GitHub; locally they still work.
- **Untracking ≠ deletion.** History still contains the files and personal details listed; only a history rewrite would remove them.

## 8. Applied and verified (2026-12-21)

| Item | Result |
|---|---|
| Untracked | 216 files in commit `8a17508` (`git rm --cached`); all 216 local copies verified present; requirements PDF SHA-256 still `7011a8e7…` |
| Correction | The 17 screenshots in `reports/qa_screenshots_task005B/` and `task005C/` are pinned byte-for-byte by `tests/test_test_infrastructure.py::test_retained_historical_qa_evidence_is_unchanged`; a clean-copy test run showed untracking them breaks that test on a fresh clone. They were re-tracked in `1b37a24`, so **199** files are untracked in total |
| `.gitignore` | R1–R6 paths, local run folders, `.claude/` and `release/friend-handover/*.zip` ignored; old `task006` log exception removed |
| Test | `tests/test_release_zip_verifier.py` skips when the local-only PDF is absent; with the PDF present it still runs (4 passed). In a clean extract without the PDF it skips |
| Personal data | 9 occurrences in 6 kept reports replaced with `<home>` / `<owner-email>`; `git grep` for the home path or email in tracked files: 0 |
| README / PROJECT_CONTEXT / `pyproject.toml` | Independent-project introduction, current status, technology stack section, documentation index; 0 mentions of the project in README and PROJECT_CONTEXT |
| `docs/validation/*` | 4 specs no longer link the unpublished PDF (`6f72320`) |
| New docs | `docs/TECH_STACK.md`, `docs/GETTING_STARTED.md`, `docs/PROJECT_ARCHITECTURE.md` |
| GitHub About | "Physics-Informed Neural Network workbench for transient heat-transfer simulation, temperature prediction, and GPU-accelerated scientific computing." (verified on the live page); website unchanged |
| Topics | the 12 proposed topics set |
| Releases, repository name, social preview | unchanged (social preview can only be uploaded by the owner in Settings) |
| Tests after the change | release-zip, dependency-lock, recorded-benchmark export, scientific validation, analytical/Crank–Nicolson and energy tests: 26 passed; frontend `tsc`, 86/86 Vitest, production build: pass |
| CI / deploy | GitHub Actions run `50832041243` (both jobs) success on `6f72320`; Render `dep-dckk61c9v7es73brbn30` live on `6f72320`; Vercel success; production ready, worker online |
| Directory moves / renames | none (as proposed) |

Known remaining limits: untracked files and the personal details in them still exist in Git history (only a history rewrite would remove them); 26 files (25 older reports and the historical requirements matrix) still link to the unpublished PDF, and some reports link to untracked screenshots; those links are broken on GitHub but work locally.

## Appendix — exact paths proposed for untracking

### R1 Organizer document and agent-process files (3 files)

```text
TASK_PROMPT.md
the project specification PDF
docs/architecture/AI_TOOL_COORDINATION.md
```

### R2 GitHub attribution and repository-housekeeping records (41 files)

```text
reports/TASK_020_GITHUB_REPOSITORY_AUDIT.md
reports/TASK_022_GITHUB_ATTRIBUTION_AUDIT.md
reports/TASK_024/TASK_024_CONTRIBUTOR_CLEANUP.md
reports/TASK_024/TASK_024_DOCUMENTATION_UPDATE.md
reports/TASK_024/TASK_024_FINAL_ACCEPTANCE.md
reports/TASK_024/TASK_024_GITHUB_ATTRIBUTION_ROOT_CAUSE.md
reports/TASK_024/TASK_024_LOCAL_REPOSITORY_RECONCILIATION.md
reports/TASK_024/TASK_024_PROJECT_STATE_AUDIT.md
reports/TASK_024/TASK_024_RELEASE_VERIFICATION.md
reports/TASK_024/TASK_024_SCIENTIFIC_INTEGRITY.md
reports/TASK_024/TASK_024_SECURITY_RELIABILITY_AUDIT.md
reports/TASK_024/TASK_024_TEST_RESULTS.md
reports/TASK_025A/GITHUB_SUPPORT_REQUEST.md
reports/TASK_025A/TASK_025A_ATTRIBUTION_RECHECK.md
reports/TASK_025A/TASK_025A_FINAL_STATUS.md
reports/TASK_025A/github_graphs_contributors.png
reports/TASK_025A/github_homepage_full.png
reports/TASK_025A/raw_evidence/contributors_api.json
reports/TASK_025A/raw_evidence/contributors_list_fragment.html
reports/TASK_025A/raw_evidence/graphql_probe.json
reports/TASK_025A/raw_evidence/reverify_snapshot.json
reports/TASK_025A/raw_evidence/stats_contributors_api.json
reports/TASK_026/TASK_026_BACKUP_INVENTORY.md
reports/TASK_026/TASK_026_CUTOVER_AND_ROLLBACK.md
reports/TASK_026/TASK_026_FINAL_ACCEPTANCE.md
reports/TASK_026/TASK_026_FINAL_PRE_DELETION_REVIEW.md
reports/TASK_026/TASK_026_GITHUB_SETTINGS_INVENTORY.md
reports/TASK_026/TASK_026_GIT_BACKUP_VERIFICATION.md
reports/TASK_026/TASK_026_RELEASE_BACKUP_VERIFICATION.md
reports/TASK_026/TASK_026_REPLACEMENT_FILE_INVENTORY.md
reports/TASK_026/TASK_026_TEST_RESULTS.md
reports/TASK_026/TASK_026_WORKTREE_PRESERVATION.md
reports/TASK_027/TASK_027_CI_RESULTS.md
reports/TASK_027/TASK_027_CONTRIBUTOR_VERIFICATION.md
reports/TASK_027/TASK_027_DELETION_AND_RECREATION.md
reports/TASK_027/TASK_027_FINAL_ACCEPTANCE.md
reports/TASK_027/TASK_027_PRE_DELETION_GATE.md
reports/TASK_027/TASK_027_PUBLICATION.md
reports/TASK_027/TASK_027_RELEASE_VERIFICATION.md
reports/TASK_027/github_graphs_contributors_after_cutover.png
reports/TASK_027/github_homepage_after_cutover.png
```

### R3 Screenshots and images under reports/ (130 files)

```text
reports/production/ui_evidence/after/desktop_1_overview.jpg
reports/production/ui_evidence/after/desktop_2_workspace_case2b.jpg
reports/production/ui_evidence/after/desktop_3_results_heatmap.jpg
reports/production/ui_evidence/after/desktop_4_compare.jpg
reports/production/ui_evidence/after/desktop_5_benchmarks.jpg
reports/production/ui_evidence/after/mobile_1_overview.jpg
reports/production/ui_evidence/after/mobile_2_workspace_case2b.jpg
reports/production/ui_evidence/after/mobile_3_results_heatmap.jpg
reports/production/ui_evidence/after/mobile_4_compare.jpg
reports/production/ui_evidence/after/mobile_5_benchmarks.jpg
reports/production/ui_evidence/before/desktop_1_overview.jpg
reports/production/ui_evidence/before/desktop_2_workspace_case2b.jpg
reports/production/ui_evidence/before/desktop_3_results_heatmap.jpg
reports/production/ui_evidence/before/desktop_4_compare.jpg
reports/production/ui_evidence/before/desktop_5_benchmarks.jpg
reports/production/ui_evidence/before/mobile_1_overview.jpg
reports/production/ui_evidence/before/mobile_2_workspace_case2b.jpg
reports/production/ui_evidence/before/mobile_3_results_heatmap.jpg
reports/production/ui_evidence/before/mobile_4_compare.jpg
reports/production/ui_evidence/before/mobile_5_benchmarks.jpg
reports/qa_screenshots_package4_after/01_overview_desktop_dark.png
reports/qa_screenshots_package4_after/01b_overview_desktop_light.png
reports/qa_screenshots_package4_after/02_workspace_case2b_desktop_dark.png
reports/qa_screenshots_package4_after/03_results_heatmap_desktop_dark.png
reports/qa_screenshots_package4_after/04_results_charts_desktop_dark.png
reports/qa_screenshots_package4_after/05_results_compare_desktop_dark.png
reports/qa_screenshots_package4_after/06_results_provenance_desktop_dark.png
reports/qa_screenshots_package4_after/07_benchmarks_lab_desktop_dark.png
reports/qa_screenshots_package4_after/08_overview_mobile_light.png
reports/qa_screenshots_package4_before/01_overview_desktop.png
reports/qa_screenshots_package4_before/02_workspace_case2b_desktop.png
reports/qa_screenshots_package4_before/03_results_heatmap_desktop.png
reports/qa_screenshots_package4_before/04_results_charts_desktop.png
reports/qa_screenshots_package4_before/05_results_compare_desktop.png
reports/qa_screenshots_package4_before/06_results_provenance_desktop.png
reports/qa_screenshots_package4_before/07_overview_mobile.png
reports/qa_screenshots_task005B/01_overview_desktop.png
reports/qa_screenshots_task005B/02_workspace_case2b_desktop.png
reports/qa_screenshots_task005B/03_results_heatmap_case2b_desktop.png
reports/qa_screenshots_task005B/04_scientific_charts_desktop.png
reports/qa_screenshots_task005B/05_pinn_vs_reference_desktop.png
reports/qa_screenshots_task005B/06_overview_tablet.png
reports/qa_screenshots_task005C/01_overview_desktop.png
reports/qa_screenshots_task005C/02_workspace_case2b_desktop.png
reports/qa_screenshots_task005C/03_results_heatmap_case2b_desktop.png
reports/qa_screenshots_task005C/04_scientific_charts_desktop.png
reports/qa_screenshots_task005C/05_pinn_vs_reference_desktop.png
reports/qa_screenshots_task005C/06_overview_tablet.png
reports/qa_screenshots_task005C/07_custom_results_desktop.png
reports/qa_screenshots_task005C/08_cancelled_job_desktop.png
reports/qa_screenshots_task005C/09_overview_mobile.png
reports/qa_screenshots_task005C/10_backend_offline_desktop.png
reports/qa_screenshots_task005C/11_backend_reconnected_desktop.png
reports/task011_evidence/ui_screenshots/20261216_after_final/dark_benchmarks_1440.png
reports/task011_evidence/ui_screenshots/20261216_after_final/dark_overview_1440.png
reports/task011_evidence/ui_screenshots/20261216_after_final/dark_overview_390x844.png
reports/task011_evidence/ui_screenshots/20261216_after_final/dark_results_1440.png
reports/task011_evidence/ui_screenshots/20261216_after_final/dark_results_charts_1440.png
reports/task011_evidence/ui_screenshots/20261216_after_final/dark_results_provenance_1440.png
reports/task011_evidence/ui_screenshots/20261216_after_final/dark_running_1440.png
reports/task011_evidence/ui_screenshots/20261216_after_final/dark_workspace_390x844.png
reports/task011_evidence/ui_screenshots/20261216_after_final/dark_workspace_case2a_1440.png
reports/task011_evidence/ui_screenshots/20261216_after_final/light_overview_1440.png
reports/task011_evidence/ui_screenshots/20261216_after_final/light_overview_768x1024.png
reports/task011_evidence/ui_screenshots/20261216_after_final/light_results_compare_1440.png
reports/task011_evidence/ui_screenshots/20261216_after_final/light_workspace_case2a_1440.png
reports/task011_evidence/ui_screenshots/20261216_before_b069457/dark_benchmarks_1440.png
reports/task011_evidence/ui_screenshots/20261216_before_b069457/dark_overview_1440.png
reports/task011_evidence/ui_screenshots/20261216_before_b069457/dark_overview_390x844.png
reports/task011_evidence/ui_screenshots/20261216_before_b069457/dark_results_1440.png
reports/task011_evidence/ui_screenshots/20261216_before_b069457/light_results_compare_1440.png
reports/task011_evidence/ui_screenshots/20261216_before_b069457/light_workspace_case2a_1440.png
reports/task013_evidence/pkg_a_charts/case0_charts_dark.png
reports/task013_evidence/pkg_a_charts/case1a_charts_dark.png
reports/task013_evidence/pkg_a_charts/case2a_charts_dark.png
reports/task013_evidence/pkg_a_charts/case2a_charts_light.png
reports/task013_evidence/pkg_e_mobile/desktop_1280_dark_benchmarks.png
reports/task013_evidence/pkg_e_mobile/mobile_390_dark_overview.png
reports/task013_evidence/pkg_e_mobile/mobile_390_light_bench_synced.png
reports/task013_evidence/pkg_e_mobile/mobile_390_light_benchmarks.png
reports/task013_evidence/pkg_e_mobile/tablet_768_dark_benchmarks.png
reports/task020_evidence/ui/after/csp_strict_3d_surface.png
reports/task020_evidence/ui/after/dark_overview_1440.png
reports/task020_evidence/ui/after/dark_overview_390x844.png
reports/task020_evidence/ui/after/dark_results_compare_1440.png
reports/task020_evidence/ui/after/dark_workspace_390x844.png
reports/task020_evidence/ui/after/dark_workspace_case2a_1440.png
reports/task020_evidence/ui/after/light_results_1440.png
reports/task020_evidence/ui/after/mobile_390_results_heatmap_touch.png
reports/task020_evidence/ui/before/dark_overview_1440.png
reports/task020_evidence/ui/before/dark_overview_390x844.png
reports/task020_evidence/ui/before/dark_results_compare_1440.png
reports/task020_evidence/ui/before/dark_workspace_390x844.png
reports/task020_evidence/ui/before/dark_workspace_case2a_1440.png
reports/task020_evidence/ui/before/light_results_1440.png
reports/task020_evidence/ui/r2_after/desk_benchmark_table.png
reports/task020_evidence/ui/r2_after/desk_compare_1d.png
reports/task020_evidence/ui/r2_after/desk_heatmap.png
reports/task020_evidence/ui/r2_after/desk_schematic.png
reports/task020_evidence/ui/r2_after/m390_compare_1d.png
reports/task020_evidence/ui/r2_after/m390_heatmap.png
reports/task020_evidence/ui/r2_after/m390_schematic.png
reports/task021_evidence/screenshots/01_desk_overview.png
reports/task021_evidence/screenshots/02_desk_workspace_1d.png
reports/task021_evidence/screenshots/03_desk_case1c_ref_only_and_validation.png
reports/task021_evidence/screenshots/04_desk_results_1d.png
reports/task021_evidence/screenshots/05_desk_compare_1d.png
reports/task021_evidence/screenshots/06_desk_workspace_2d_schematic.png
reports/task021_evidence/screenshots/07_desk_results_2d.png
reports/task021_evidence/screenshots/08_desk_results_3d.png
reports/task021_evidence/screenshots/09_desk_compare_2d.png
reports/task021_evidence/screenshots/10_desk_metadata.png
reports/task021_evidence/screenshots/11_desk_benchmarks.png
reports/task021_evidence/screenshots/12_m390_overview.png
reports/task021_evidence/screenshots/13_m390_schematic.png
reports/task021_evidence/screenshots/14_m390_heatmap.png
reports/task021_evidence/screenshots/15_desk_session_history_after_restart.png
reports/task021_evidence/screenshots/16_desk_reopened_persisted_case2b.png
reports/task021_evidence/screenshots/17_desk_backend_offline_error_state.png
reports/task022_evidence/screenshots/01_desk1440_overview_dark.png
reports/task022_evidence/screenshots/02_desk1440_overview_light.png
reports/task022_evidence/screenshots/03_desk1440_workspace_validation.png
reports/task022_evidence/screenshots/04_desk1440_results_2d.png
reports/task022_evidence/screenshots/05_desk1440_compare_2d.png
reports/task022_evidence/screenshots/06_desk1440_metadata.png
reports/task022_evidence/screenshots/07_desk1440_benchmarks.png
reports/task022_evidence/screenshots/08_tab1024_overview.png
reports/task022_evidence/screenshots/09_tab1024_workspace.png
reports/task022_evidence/screenshots/10_m390_overview.png
reports/task022_evidence/screenshots/11_m390_results_2d.png
```

### R4 Raw test and probe logs (24 files)

```text
reports/task006_package1_evidence/failure.log
reports/task006_package1_evidence/interrupt.log
reports/task006_package1_evidence/l02_injected_stop_failure_failpath.log
reports/task006_package1_evidence/l02_injected_stop_failure_passpath.log
reports/task006_package1_evidence/pytest_full.log
reports/task006_package1_evidence/pytest_full_after_review_fixes.log
reports/task006_package3_evidence/probe_baseline.log
reports/task006_package3_final_review_evidence/full_suite.log
reports/task006_package3_final_review_evidence/probe_baseline_rerun.log
reports/task006_package3_final_review_evidence/targeted.log
reports/task006_package3r_final_review_evidence/full_suite.log
reports/task006_package3r_final_review_evidence/full_suite_venv.log
reports/task006_package3r_final_review_evidence/m2_plain.log
reports/task006_package3r_final_review_evidence/m2_root.log
reports/task006_package3r_final_review_evidence/m3c_backend.log
reports/task006_package3r_final_review_evidence/probe_cmp.log
reports/task006_package3r_final_review_evidence/probe_hang.log
reports/task006_package3r_final_review_evidence/probe_live.log
reports/task006_package3r_final_review_evidence/probe_m1.log
reports/task006_package3r_final_review_evidence/probe_m3.log
reports/task006_package3r_final_review_evidence/probe_race.log
reports/task006_package3r_final_review_evidence/six_3r.log
reports/task006_package3r_final_review_evidence/six_base.log
reports/task006_package3r_final_review_evidence/targeted.log
```

### R5 Tool-generated diff dumps (3 files)

```text
reports/production/review_package/MANIFEST.txt
reports/production/review_package/final_local_commit.patch
reports/production/review_package/final_range.patch
```

### R6 Project presentation deck and its builder (15 files)

```text
deliverables/FINAL_RELEASE_ZIP_VERIFICATION.md
deliverables/PRESENTATION_VERIFICATION.md
deliverables/THERMOSIM_AI_FINAL.pptx
deliverables/build_presentation.py
deliverables/presentation_assets/charts/case2b_field_preview.png
deliverables/presentation_assets/charts/chart_accuracy.png
deliverables/presentation_assets/charts/chart_energy.png
deliverables/presentation_assets/charts/chart_pred_speedup.png
deliverables/presentation_assets/charts/chart_train_speedup.png
deliverables/presentation_assets/charts/diagram_hybrid_arch.png
deliverables/presentation_assets/screenshots/ui_benchmarks.png
deliverables/presentation_assets/screenshots/ui_overview.png
deliverables/presentation_assets/screenshots/ui_results_2d.png
deliverables/presentation_assets/screenshots/ui_results_compare.png
deliverables/presentation_assets/screenshots/ui_workspace.png
```
