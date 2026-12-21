# Phase H5.4 — Scientific Integrity Report

**Date:** 2026-12-21 (IST / UTC)
**HEAD:** `5ad66d2cfcaee7b529cf5610d15cf04db10de831`
**Verdict:** **`PASS`** *(zero changes to scientific equations, reference solvers, canonical checkpoints, or historical evidence; one MEDIUM hybrid metadata-trust gap `M3` noted in `PHASE_H5_4_SECURITY_REVIEW.md`)*

---

## 1. Protected Artifact & Checkpoint SHA-256 Verification (Before vs. After Full `pytest`)

| Artifact Path | Pre-Test SHA-256 | Post-Test SHA-256 | Match |
| :--- | :--- | :--- | :---: |
| `WCE_Hackathon_2027_PS3.pdf` | `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF` | `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF` | **EXACT** |
| `reports/task019_evidence/pg_rtx5070_e2e.json` | `2526CD6E56EB7B88AAB211515B02697AF0B4777C4916DBB7643981C5FAA8275A` | `2526CD6E56EB7B88AAB211515B02697AF0B4777C4916DBB7643981C5FAA8275A` | **EXACT** |
| `experiments/pinn/outputs/Case-0/model.pt` | `AD97C249596F86F7B6D21A8D6207E9DED4D49084EE203426D71A4482792FC442` | `AD97C249596F86F7B6D21A8D6207E9DED4D49084EE203426D71A4482792FC442` | **EXACT** |
| `experiments/pinn/outputs/Case-1A/model.pt` | `19023C61BB93D593069B3DEE9C2E162460738E2BA935841967939D25257FC82F` | `19023C61BB93D593069B3DEE9C2E162460738E2BA935841967939D25257FC82F` | **EXACT** |
| `experiments/pinn/outputs/Case-1B/model.pt` | `281D1F6F46F0C331FBC325A020DA30A68D121DD37AC31BAF3447A96E76198173` | `281D1F6F46F0C331FBC325A020DA30A68D121DD37AC31BAF3447A96E76198173` | **EXACT** |
| `experiments/pinn/outputs/Case-2A/model.pt` | `4F3FAA2575FB99DD8FDBD9D3469FCADE625F1FEBB485CCC4F643BAF4544373B3` | `4F3FAA2575FB99DD8FDBD9D3469FCADE625F1FEBB485CCC4F643BAF4544373B3` | **EXACT** |
| `experiments/pinn/outputs/Case-2B/model.pt` | `67861BF81E55C8F69F6C2508D81EAE6C2D40B36B0FE7B156FF33412C7A042CC5` | `67861BF81E55C8F69F6C2508D81EAE6C2D40B36B0FE7B156FF33412C7A042CC5` | **EXACT** |

*(Also verified by `tests/test_test_infrastructure.py::test_retained_historical_qa_evidence_is_unchanged` — **`PASSED`**.)*

---

## 2. Scientific Test Gates Executed (`pytest`)

- Analytical vs. Crank–Nicolson parity (`Case-0`, `Case-1A`, `Case-1B`, `Case-2A`): **`PASSED`**
- `Case-1C` step-Dirichlet Rannacher vs. analytical: **`PASSED`**
- `Case-2B` mixed-BC self-convergence & bounds: **`PASSED`**
- Canonical checkpoint scientific & energy conservation gates (`Case-0`, `1A`, `1B`, `2A`, `2B`): **`5/5 PASSED`**
- TF32-off enforcement & `float64` checkpoint roundtrip: **`PASSED`** (`enforce_tf32_off` verified by Claude at `src/thermosim/pinn/config.py:15-27`)
- `StepLiftedHeatPINN` (`Case-2B`) strict save/load, CPU/CUDA `fp32`/`fp64`, and autograd parity: **`PASSED`**
- Parallel prediction/training parity & determinism: **`PASSED`**
- `test_task022_backend_regressions.py` (`Case-0` SI Kelvin check, reference CPU-only `422`, SQLite rollback): **`PASSED`**

---

## 3. Honesty & Boundary Claims Audit

| Boundary Requirement | Status | Evidence |
| :--- | :---: | :--- |
| **`Case-1C` identified as Reference-Only** | **PASS** | `README.md:16,187,194`; `validation.py:48-56` (`reference_only: True`) — note Claude's check to confirm `reference_only` ranking vs `any_gate_failed` (`validation.py:1050` vs `1060`). |
| **Gloo DDP not mislabeled as spatial domain decomposition** | **PASS** | `README.md:17`; `PS3_REQUIREMENTS_TRACEABILITY.md:35` (`REQ-3.3-GH-01` explicitly unimplemented optional GOOD-TO-HAVE); `training.py:361` says `"sample-weighted data-parallel"`. |
| **No inference timing misrepresented as training speedup** | **PASS** | All H5.3/H5.4 reports explicitly state production GPU timings (`0.72–1.23 s`) are **pretrained inference/evaluation + packaging** at preview grids (`101×21`, `51×51×21`). |
| **No accuracy claim generalized beyond documented cases** | **PASS** | Preview vs. canonical resolution caveats are preserved in live `validation_assessment` metadata. |
| **No historical evidence overwritten** | **PASS** | `test_network_separated_pg_e2e.py` excluded; all hashes unchanged. |

*(Follow-up from Claude `M3`: enforce server-side clamping of `scientifically_validated=False` on Cloud `/complete` for non-canonical or non-`pinn_pretrained` jobs so a drifted worker cannot override scientific honesty labels.)*
