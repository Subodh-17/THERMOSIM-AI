# THERMOSIM AI — Friend Handover Package Manifest

- Archive: `THERMOSIM_AI_Final_Handover.zip` (top folder `THERMOSIM_AI/`)
- Built from commit `1b37a24` (files tracked in Git at that commit, read from the working tree)
- Files: 315 · uncompressed 55.13 MB · archive 52.30 MB
- SHA-256: `d6f747d1101aa440c78a69c2831e899f675bda9ee93efa7e24bbb343cdee3875`
- Start with `GETTING_STARTED.md` at the top of the archive.
- Differences from the repository: `GETTING_STARTED.md` is a copy of `docs/GETTING_STARTED.md` with links adjusted, and the README omits its link to `PROGRESS.md` (not packaged).
- `docs/requirements/PS3_REQUIREMENTS_TRACEABILITY.md` is a historical traceability matrix; its evidence links point to reports in the repository that are not in this package.

## Included

| Category | Files | Size |
|---|---|---|
| Getting-started guide (copy of docs/GETTING_STARTED.md with links adjusted) | 1 | 7.3 KB |
| Python source (scientific core, API, worker) | 49 | 0.77 MB |
| Tests | 68 | 0.73 MB |
| Frontend source and lock file | 58 | 0.64 MB |
| Infrastructure, migrations, env examples, runbook | 10 | 0.02 MB |
| CI workflow | 1 | 0.00 MB |
| Project manifests | 4 | 0.01 MB |
| Canonical PINN checkpoints (Case-0, 1A, 1B, 2A, 2B) | 46 | 25.47 MB |
| Candidate checkpoints used by the step-lifted model tests | 23 | 24.60 MB |
| Historical QA screenshots pinned by a test | 17 | 2.07 MB |
| PINN validation scripts and configs | 6 | 0.06 MB |
| Benchmark suite and recorded results | 8 | 0.51 MB |
| Recorded XPINN/cPINN validation data (used by the frontend) | 1 | 0.01 MB |
| Documentation (docs/, research/) | 14 | 0.15 MB |
| Top-level documents | 2 | 0.04 MB |
| Selected verified evidence (scientific validation, parallel computing audit, latest hardening release) | 7 | 0.04 MB |

## Excluded

- Git history (.git), Python virtual environments, node_modules, caches, build output (dist/)
- Real environment files and credentials: only *.env.example files are included; no .env, *.pem or *.key
- runs/ (local run data and the GPU worker's private key), test-artifacts/, graphify-out/, .claude/
- Other candidate, ablation and archived experiment outputs (benchmark archives, remaining candidates_*, ablation_*)
- reports/ (engineering and verification reports) except the selected evidence above and the one data file the frontend imports
- The original requirements PDF, slide deck, agent prompts and repository-housekeeping records
- PROGRESS.md and PROJECT_CONTEXT.md (internal project ledgers)
- Production database contents, user records and cloud artifacts (none are stored in the repository)

## Largest files

| File | Size |
|---|---|
| `experiments/pinn/outputs/candidates_task004F5/Case-2B_p15/fields.npz` | 11.04 MB |
| `experiments/pinn/outputs/Case-2B/fields.npz` | 11.02 MB |
| `experiments/pinn/outputs/candidates_task004F6/C3_erfc_step_lifted/fields.npz` | 11.02 MB |
| `experiments/pinn/outputs/Case-2A/fields.npz` | 9.38 MB |
| `experiments/pinn/outputs/Case-2A/comparison.png` | 0.75 MB |
| `experiments/pinn/outputs/Case-2B/comparison.png` | 0.56 MB |
| `experiments/pinn/outputs/candidates_task004F6/C3_erfc_step_lifted/comparison.png` | 0.56 MB |
| `experiments/pinn/outputs/Case-2B/model.pt` | 0.39 MB |
| `experiments/pinn/outputs/Case-2A/model.pt` | 0.39 MB |
| `experiments/pinn/outputs/candidates_task004F5/Case-2B_p15/model.pt` | 0.39 MB |

## Full file list

<details><summary>Show all files</summary>

```text
GETTING_STARTED.md
.dockerignore
.github/workflows/ci.yml
.gitignore
DECISIONS.md
README.md
docs/GETTING_STARTED.md
docs/PROJECT_ARCHITECTURE.md
docs/TECH_STACK.md
docs/architecture/SYSTEM_ARCHITECTURE.md
docs/architecture/TECHNOLOGY_ASSESSMENT.md
docs/requirements/PS3_REQUIREMENTS_TRACEABILITY.md
docs/validation/MATHEMATICAL_SPECIFICATION.md
docs/validation/PARALLEL_BENCHMARK_SPECIFICATION.md
docs/validation/PINN_TRAINING_SPECIFICATION.md
docs/validation/REFERENCE_SOLVER_SPECIFICATION.md
docs/validation/VALIDATION_PLAN.md
experiments/benchmarks/benchmark_configs.json
experiments/benchmarks/export_recorded_benchmarks.py
experiments/benchmarks/outputs/benchmark_results.json
experiments/benchmarks/outputs/prediction_benchmark_charts.png
experiments/benchmarks/outputs/prediction_benchmarks.csv
experiments/benchmarks/outputs/training_benchmark_charts.png
experiments/benchmarks/outputs/training_benchmarks.csv
experiments/benchmarks/run_parallel_benchmarks.py
experiments/pinn/configs.json
experiments/pinn/outputs/Case-0/comparison.png
experiments/pinn/outputs/Case-0/eval_manifest.json
experiments/pinn/outputs/Case-0/fields.npz
experiments/pinn/outputs/Case-0/heat_propagation_profiles.png
experiments/pinn/outputs/Case-0/history.json
experiments/pinn/outputs/Case-0/loss_history.png
experiments/pinn/outputs/Case-0/manifest.json
experiments/pinn/outputs/Case-0/metrics.json
experiments/pinn/outputs/Case-0/model.pt
experiments/pinn/outputs/Case-1A/comparison.png
experiments/pinn/outputs/Case-1A/eval_manifest.json
experiments/pinn/outputs/Case-1A/fields.npz
experiments/pinn/outputs/Case-1A/heat_propagation_profiles.png
experiments/pinn/outputs/Case-1A/history.json
experiments/pinn/outputs/Case-1A/loss_history.png
experiments/pinn/outputs/Case-1A/manifest.json
experiments/pinn/outputs/Case-1A/metrics.json
experiments/pinn/outputs/Case-1A/model.pt
experiments/pinn/outputs/Case-1B/comparison.png
experiments/pinn/outputs/Case-1B/eval_manifest.json
experiments/pinn/outputs/Case-1B/fields.npz
experiments/pinn/outputs/Case-1B/heat_propagation_profiles.png
experiments/pinn/outputs/Case-1B/history.json
experiments/pinn/outputs/Case-1B/loss_history.png
experiments/pinn/outputs/Case-1B/manifest.json
experiments/pinn/outputs/Case-1B/metrics.json
experiments/pinn/outputs/Case-1B/model.pt
experiments/pinn/outputs/Case-2A/comparison.png
experiments/pinn/outputs/Case-2A/eval_manifest.json
experiments/pinn/outputs/Case-2A/fields.npz
experiments/pinn/outputs/Case-2A/heat_propagation_profiles.png
experiments/pinn/outputs/Case-2A/history.json
experiments/pinn/outputs/Case-2A/loss_history.png
experiments/pinn/outputs/Case-2A/manifest.json
experiments/pinn/outputs/Case-2A/metrics.json
experiments/pinn/outputs/Case-2A/model.pt
experiments/pinn/outputs/Case-2B/comparison.png
experiments/pinn/outputs/Case-2B/eval_manifest.json
experiments/pinn/outputs/Case-2B/extended_physics.json
experiments/pinn/outputs/Case-2B/fields.npz
experiments/pinn/outputs/Case-2B/heat_propagation_profiles.png
experiments/pinn/outputs/Case-2B/history.json
experiments/pinn/outputs/Case-2B/loss_history.png
experiments/pinn/outputs/Case-2B/manifest.json
experiments/pinn/outputs/Case-2B/metrics.json
experiments/pinn/outputs/Case-2B/model.pt
experiments/pinn/outputs/candidates_task004F5/Case-2B_p15/comparison.png
experiments/pinn/outputs/candidates_task004F5/Case-2B_p15/eval_manifest.json
experiments/pinn/outputs/candidates_task004F5/Case-2B_p15/fields.npz
experiments/pinn/outputs/candidates_task004F5/Case-2B_p15/heat_propagation_profiles.png
experiments/pinn/outputs/candidates_task004F5/Case-2B_p15/history.json
experiments/pinn/outputs/candidates_task004F5/Case-2B_p15/loss_history.png
experiments/pinn/outputs/candidates_task004F5/Case-2B_p15/manifest.json
experiments/pinn/outputs/candidates_task004F5/Case-2B_p15/metrics.json
experiments/pinn/outputs/candidates_task004F5/Case-2B_p15/model.pt
experiments/pinn/outputs/candidates_task004F5/Case-2B_p15/summary.json
experiments/pinn/outputs/candidates_task004F5/Case-2B_p1_previous_canonical/eval_manifest.json
experiments/pinn/outputs/candidates_task004F5/Case-2B_p1_previous_canonical/history.json
experiments/pinn/outputs/candidates_task004F5/Case-2B_p1_previous_canonical/manifest.json
experiments/pinn/outputs/candidates_task004F5/Case-2B_p1_previous_canonical/metrics.json
experiments/pinn/outputs/candidates_task004F5/Case-2B_p1_previous_canonical/model.pt
experiments/pinn/outputs/candidates_task004F6/C3_erfc_step_lifted/comparison.png
experiments/pinn/outputs/candidates_task004F6/C3_erfc_step_lifted/fields.npz
experiments/pinn/outputs/candidates_task004F6/C3_erfc_step_lifted/heat_propagation_profiles.png
experiments/pinn/outputs/candidates_task004F6/C3_erfc_step_lifted/history.json
experiments/pinn/outputs/candidates_task004F6/C3_erfc_step_lifted/loss_history.png
experiments/pinn/outputs/candidates_task004F6/C3_erfc_step_lifted/manifest.json
experiments/pinn/outputs/candidates_task004F6/C3_erfc_step_lifted/model.pt
experiments/pinn/outputs/candidates_task004F6/C3_erfc_step_lifted/task004F6_metrics.json
experiments/pinn/remediate_case2b_candidates.py
experiments/pinn/results_summary.json
experiments/pinn/run_validation_suite.py
experiments/pinn/run_xpinn_validation.py
experiments/pinn/verify_case2b_c3_physics.py
frontend/.env.example
frontend/index.html
frontend/package-lock.json
frontend/package.json
frontend/public/_headers
frontend/public/favicon.svg
frontend/src/App.tsx
frontend/src/__tests__/binaryTransport.test.ts
frontend/src/__tests__/components.test.tsx
frontend/src/__tests__/contextStrip.test.tsx
frontend/src/__tests__/csvExport.test.ts
frontend/src/__tests__/fieldAnalytics.test.ts
frontend/src/__tests__/formatting.test.ts
frontend/src/__tests__/historyHydration.test.tsx
frontend/src/__tests__/mobileUxAndBenchmarkSync.test.tsx
frontend/src/__tests__/pkceAuth.test.tsx
frontend/src/__tests__/plotlyTitles.test.ts
frontend/src/__tests__/quotaAndDelete.test.tsx
frontend/src/__tests__/recordedBenchmarks.test.tsx
frontend/src/__tests__/setup.ts
frontend/src/__tests__/simulationRequest.test.ts
frontend/src/__tests__/visualisationCharts.test.tsx
frontend/src/__tests__/workerHealthRefresh.test.tsx
frontend/src/api/client.ts
frontend/src/auth/pkceAuth.ts
frontend/src/components/BenchmarkLab.tsx
frontend/src/components/ComparisonPanel.tsx
frontend/src/components/ContextStrip.tsx
frontend/src/components/DomainSchematic.tsx
frontend/src/components/Navbar.tsx
frontend/src/components/OverviewDashboard.tsx
frontend/src/components/PanelErrorBoundary.tsx
frontend/src/components/PlotlyChart.tsx
frontend/src/components/ProvenancePanel.tsx
frontend/src/components/RecordedBenchmarks.tsx
frontend/src/components/SimulationTimelineBar.tsx
frontend/src/components/SimulationWorkspace.tsx
frontend/src/components/ValidationAssessmentPanel.tsx
frontend/src/components/VisualisationSuite.tsx
frontend/src/data/recordedBenchmarks.ts
frontend/src/index.css
frontend/src/main.tsx
frontend/src/plotly.d.ts
frontend/src/styles/tokens.css
frontend/src/types/api.ts
frontend/src/utils/binaryTransport.ts
frontend/src/utils/csvExport.ts
frontend/src/utils/fieldAnalytics.ts
frontend/src/utils/formatting.ts
frontend/src/utils/historyState.ts
frontend/src/utils/simulationRequest.ts
frontend/src/utils/theme.ts
frontend/src/utils/validationStyles.ts
frontend/src/vite-env.d.ts
frontend/tsconfig.json
frontend/vercel.json
frontend/vite.config.ts
frontend/vitest.config.ts
infra/.env.cloud.example
infra/.env.worker.example
infra/DEPLOYMENT_AND_ROLLBACK_RUNBOOK.md
infra/Dockerfile.api
infra/migrations/001_hybrid_schema_v2.sql
infra/migrations/002_lock_down_data_api.sql
infra/migrations/003_storage_quota_and_deletion.sql
infra/migrations/004_audit_log_deletion_lookup_index.sql
infra/render.yaml
infra/requirements-cloud.txt
pyproject.toml
reports/TASK_005D_PARALLEL_COMPUTING_AUDIT.md
reports/TASK_005D_SCIENTIFIC_VALIDATION_REPORT.md
reports/production/ENGINEERING_HARDENING_RELEASE_REPORT.md
reports/production/ENGINEERING_HARDENING_TEST_EVIDENCE.md
reports/production/hardening_evidence/ir_low_03_query_plans.txt
reports/production/hardening_evidence/pip_audit.txt
reports/production/hardening_evidence/reverify_checkpoints.json
reports/production/xpinn_cpinn_case0_validation.json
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
requirements.lock.txt
research/MATHEMATICAL_RISK_REGISTER.md
research/REFERENCES_REVIEW.md
research/RESEARCH_PLAN.md
src/thermosim/__init__.py
src/thermosim/backend/__init__.py
src/thermosim/backend/__main__.py
src/thermosim/backend/api.py
src/thermosim/backend/app.py
src/thermosim/backend/artifacts.py
src/thermosim/backend/auth.py
src/thermosim/backend/binary_protocol.py
src/thermosim/backend/catalog.py
src/thermosim/backend/core.py
src/thermosim/backend/hybrid_api.py
src/thermosim/backend/hybrid_repo.py
src/thermosim/backend/hybrid_service.py
src/thermosim/backend/problem_resolver.py
src/thermosim/backend/schemas.py
src/thermosim/backend/services.py
src/thermosim/backend/store.py
src/thermosim/backend/validation.py
src/thermosim/parallel/__init__.py
src/thermosim/parallel/_cli.py
src/thermosim/parallel/_telemetry_proc.py
src/thermosim/parallel/benchmark.py
src/thermosim/parallel/config.py
src/thermosim/parallel/prediction.py
src/thermosim/parallel/results.py
src/thermosim/parallel/telemetry.py
src/thermosim/parallel/training.py
src/thermosim/physics/__init__.py
src/thermosim/physics/cases.py
src/thermosim/physics/conservation.py
src/thermosim/physics/metrics.py
src/thermosim/physics/problem.py
src/thermosim/physics/step_specs.py
src/thermosim/pinn/__init__.py
src/thermosim/pinn/config.py
src/thermosim/pinn/domain_decomp.py
src/thermosim/pinn/evaluate.py
src/thermosim/pinn/losses.py
src/thermosim/pinn/model.py
src/thermosim/pinn/sampling.py
src/thermosim/pinn/trainer.py
src/thermosim/reference/__init__.py
src/thermosim/reference/analytical.py
src/thermosim/reference/crank_nicolson.py
src/thermosim/worker/__init__.py
src/thermosim/worker/__main__.py
src/thermosim/worker/client.py
src/thermosim/worker/crypto.py
src/thermosim/worker/runner.py
tests/_e2e_support.py
tests/fixtures/historical_evidence_sha256.json
tests/test_analytical_and_crank_nicolson.py
tests/test_backend/test_api_routes_and_validation.py
tests/test_backend/test_backend_scientific_integration.py
tests/test_backend/test_binary_transport.py
tests/test_backend/test_bind_security.py
tests/test_backend/test_history_api.py
tests/test_backend/test_reliability_abort.py
tests/test_backend/test_reliability_compare_admission.py
tests/test_backend/test_reliability_logging.py
tests/test_backend/test_reliability_persistence.py
tests/test_backend/test_reliability_settings.py
tests/test_backend/test_reliability_shutdown.py
tests/test_backend/test_reliability_wait.py
tests/test_backend/test_store.py
tests/test_backend/test_task011_store_lifecycle.py
tests/test_backend/test_task013_backup_restore.py
tests/test_backend/test_task013_catalog_refactor.py
tests/test_backend/test_task013_event_loop.py
tests/test_backend/test_task013_memory_bounds.py
tests/test_backend/test_task015_problem_resolver.py
tests/test_dependencies_lock.py
tests/test_energy_conservation.py
tests/test_environment_and_specs.py
tests/test_frontend_csp.py
tests/test_frontend_e2e.py
tests/test_fullstack_integration.py
tests/test_hybrid/__init__.py
tests/test_hybrid/hybrid_helpers.py
tests/test_hybrid/test_auth_verification.py
tests/test_hybrid/test_h55_hardening.py
tests/test_hybrid/test_hybrid_cloud_control_plane.py
tests/test_hybrid/test_hybrid_worker_e2e.py
tests/test_hybrid/test_l3_deletion_recovery.py
tests/test_hybrid/test_local_artifact_store_links.py
tests/test_hybrid/test_low_findings.py
tests/test_hybrid/test_migration_004_audit_index.py
tests/test_hybrid/test_network_separated_pg_e2e.py
tests/test_hybrid/test_postgres_live.py
tests/test_hybrid/test_r2_storage.py
tests/test_hybrid/test_storage_quota_and_deletion.py
tests/test_hybrid/test_worker_log_redaction.py
tests/test_hybrid/test_worker_upload_retry.py
tests/test_mms_and_convergence.py
tests/test_nav_overflow_e2e.py
tests/test_package2_scientific_integrity.py
tests/test_package2r_frontend.py
tests/test_package2r_remediation.py
tests/test_package2s_frontend.py
tests/test_package2s_remediation.py
tests/test_package2t_remediation.py
tests/test_package3_frontend_polling.py
tests/test_package4_frontend_qa.py
tests/test_package5_history_e2e.py
tests/test_package6_transport_e2e.py
tests/test_package8_api_cleanups.py
tests/test_parallel/test_parallel_prediction.py
tests/test_parallel/test_parallel_training_and_benchmarks.py
tests/test_pinn/test_domain_decomposition_xpinn.py
tests/test_pinn/test_pinn_autograd_and_losses.py
tests/test_pinn/test_pinn_scientific_validation.py
tests/test_pinn/test_step_lifted_integration.py
tests/test_recorded_benchmarks_export.py
tests/test_release_zip_verifier.py
tests/test_task013_mobile_ux_e2e.py
tests/test_task022_backend_regressions.py
tests/test_test_infrastructure.py
```

</details>
