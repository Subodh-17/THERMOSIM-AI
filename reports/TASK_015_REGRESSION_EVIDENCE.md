# TASK 015 — Regression & Scientific Parity Evidence

**Audited Code State:** Uncommitted Phase 2 extraction on top of `master @ 3b5bd13` (`src/thermosim/backend/{core.py,problem_resolver.py,services.py}`, `tests/test_backend/test_task015_problem_resolver.py`)

---

## 1. Targeted & Relevant Backend Test Runs

| Check | Exact Command | Observed Result |
|---|---|---|
| **Syntax & Cold Import Graph** | `.venv\Scripts\python.exe -m py_compile src/thermosim/backend/core.py src/thermosim/backend/problem_resolver.py src/thermosim/backend/services.py tests/test_backend/test_task015_problem_resolver.py` ; `.venv\Scripts\python.exe -c "import thermosim.backend.problem_resolver, thermosim.backend.services, thermosim.backend; print('IMPORTS_OK')"` | Exit `0`, **`IMPORTS_OK`** (`0` circular imports) |
| **New Unit & `P3-L-2` Tests** | `.venv\Scripts\python.exe -m pytest -v tests/test_backend/test_task015_problem_resolver.py` | **`3 passed in 15.84s`** (`0` failed, `0` skipped) |
| **Full Backend + Remediation Regression Suite** | `.venv\Scripts\python.exe -m pytest -q tests/test_backend/ tests/test_package2_scientific_integrity.py tests/test_package2r_remediation.py tests/test_package2s_remediation.py tests/test_package2t_remediation.py tests/test_package8_api_cleanups.py` | **`152 passed in 88.81s (0:01:28)`** (`0` failed, `0` skipped) |
| **Canonical Scientific Parity & Checkpoint Hash Verification** | `.venv\Scripts\python.exe reports\task011_evidence\scientific_and_performance\reverify.py reports\task015_evidence\reverify_task015.json` | **`ALL PASS` (`5/5`)** — all checkpoint SHA-256 digests unchanged (`Case-0`, `Case-1A`, `Case-1B`, `Case-2A`, `Case-2B`); max `rel_l2_abs_diff = 7.1578e-9` |

---

## 2. Detailed Coverage Breakdown (`152 passed`)

- **Problem Validation, Case Catalog & Case-1C Reference-Only (`8` tests):** `tests/test_backend/test_api_routes_and_validation.py` (`6`), `tests/test_backend/test_task013_catalog_refactor.py` (`2`).
- **Case-2B Scientific Parity, Reference Comparisons & Internal Seams (`26` tests):** `tests/test_backend/test_backend_scientific_integration.py` (`4`), `tests/test_package2_scientific_integrity.py` (`5`), `tests/test_package2r_remediation.py` (`6`), `tests/test_package2s_remediation.py` (`6` incl. `_validated_2b_ref_cache` & `_resolve_validated_case2b_reference` monkeypatch), `tests/test_package2t_remediation.py` (`2`), `tests/test_package8_api_cleanups.py` (`4` incl. `_has_t0_dirichlet_ic_mismatch`).
- **Persistence, Reload `/compare` (`P3-L-2`), WAL Backup, Event Loop, Memory Bounds & Concurrency (`118` tests):** `test_task015_problem_resolver.py` (`3`), `test_reliability_persistence.py` (`7`), `test_task013_memory_bounds.py` (`7`), `test_task013_event_loop.py` (`5`), `test_task013_backup_restore.py` (`1`), `test_bind_security.py` (`42`), `test_reliability_settings.py` (`17`), `test_reliability_abort.py` (`6`), `test_reliability_logging.py` (`5`), `test_history_api.py` (`4`), `test_binary_transport.py` (`3`), `test_reliability_compare_admission.py` (`3`), `test_reliability_shutdown.py` (`3`), `test_reliability_wait.py` (`2`), `test_store.py` (`6`), `test_task011_store_lifecycle.py` (`3`).
