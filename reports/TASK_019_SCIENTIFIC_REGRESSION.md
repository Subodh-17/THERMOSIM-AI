# TASK 019 — Phase 6 Scientific & Performance Regression Report

**Device Under Test:** `NVIDIA GeForce RTX 5070 Laptop GPU` (`CUDA 13.0`, `torch 2.14.0+cu130`, TF32 strictly disabled `allow_tf32=False`)  
**Scope:** Canonical re-verification (`local` checkpoints & numerical reference gates) + live network-separated `hybrid_api` RTX 5070 worker parity checks.

---

## 1. Canonical Re-Verification Gate (`reverify.py`) — `5 / 5 ALL PASS`

Executed `.\.venv\Scripts\python.exe reports\task011_evidence\scientific_and_performance\reverify.py reports\task019_evidence\reverify.json` (`task-8292`):

| Case | SHA-256 Prefix | `sha_match` | Fresh `rel_l2` | Recorded `rel_l2` | `rel_l2` Abs Diff | Gated `eps_e` (`Nt=401`) | Heldout PDE | Result |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| **`Case-0`** | `ad97c249596f` | `true` | `0.00046800` | `0.00046800` | `7.16e-9` | `0.0001678` (`<= 0.01`) | `1.31e-6` | **`PASS`** |
| **`Case-1A`** | `19023c61bb93` | `true` | `0.00199848` | `0.00199848` | `0.0` | `0.0071918` (`<= 0.01`) | `2.29e-4` | **`PASS`** |
| **`Case-1B`** | `281d1f6f46f0` | `true` | `0.00029371` | `0.00029371` | `1.45e-9` | `0.0000175` (`<= 0.005`) | `8.16e-6` | **`PASS`** |
| **`Case-2A`** | `4f3faa2575fb` | `true` | `0.00085212` | `0.00085212` | `5.20e-9` | `0.0004000` (`<= 0.01`) | `3.07e-6` | **`PASS`** |
| **`Case-2B`** | `67861bf81e55` | `true` | `0.00305239` | `0.00305239` | `0.0` | `0.0041879` (`<= 0.015`, post-step `t >= 20s`) | `2.17e-4` | **`PASS`** |

*(Note on `Case-2B` initial flux singularity: the documented `t -> 0` initial flux ratio remains logged informatively alongside the converged `t >= 20 s` post-step gate `0.4188% <= 1.5%` per `ADR-020` / `ADR-025`, with no threshold changes.)*

---

## 2. Hybrid Worker Execution Mode Parity (`PostgreSQL 18.6` + Outbound `RTX 5070` Worker)

Verified via live network-separated execution ([pg_rtx5070_e2e.json](./task019_evidence/pg_rtx5070_e2e.json)):
- **`Case-0`** (`101 x 201`, RTX 5070 `cuda`, `0.763 s`): JSON & `TSIM v1 float64` download match canonical `fields.npz` to **`2.49e-8`** (`float32` ULP parity); pure-CPU Cloud `/compare` (`analytical`) reports **`relative_l2_delta_t = 0.00046800`**.
- **`Case-2B`** (`101 x 101 x 101`, `StepLiftedHeatPINN`, RTX 5070 `cuda`, `1.160 s`): `TSIM v1 float64` download matches canonical `fields.npz` bit-for-bit (**`max_abs_diff = 0.0`**); pure-CPU Cloud `/compare` (`Crank-Nicolson` `nt=201` slicing parity) reports **`relative_l2_delta_t = 0.00305239`**.
- **In-Process Hybrid Worker E2E (`test_hybrid_worker_e2e.py`):** Verifies byte-identical (`max_abs_diff == 0.0`) output between remote worker artifact retrieval and direct `SimulationManager` execution, preserving IC/BC checks, energy auditing, plotting payloads, and comparison endpoints across both `local` and `hybrid_api` modes.
