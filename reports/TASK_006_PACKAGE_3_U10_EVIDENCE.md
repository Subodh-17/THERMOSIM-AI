# TASK 006 — Package 3 (Unit U10): Final Verification Evidence

**Date:** 2026-12-15  
**Branch / Base Commit:** `master` @ `cd6a6761eace95bb5b6d8d373cbe0075b6ee3335` (`cd6a676`)

---

## 1. Before-vs-After Live Behavior Comparison (`probe_baseline.py` + Persistent §7/§8)

| Scenario | Baseline (Pre-Package 3) | Post-Package 3 Observed | Unit |
|---|---|---|---|
| **§3 CPU training with `job_timeout_s=1.0`** | Ran `27.5 s` without in-loop abort; discarded at commit | `pinn_train cpu -> failed stage=timeout err=simulation_timeout wall=1.21s` | U2 |
| **§3 `wait_for_completion` past `wait_timeout`** | Cancelled job on wait expiry; misattributed error | HTTP returned at `1.02s status=running`; job finished `failed / simulation_timeout: 'Simulation exceeded job_timeout_s=1.0s.'` | U3 |
| **§4 Concurrent `/compare` storm (8 requests while queue full)** | Unbounded `to_thread` execution outside cap | `8 concurrent compares while queue full: statuses=[200, 429] total 2.8s` (`health active=1 queued=1`, threads `147->155`) | U4 |
| **§5 Cancel while queued on `gpu_lock`** | Blocked for `75 s` holding worker slot | `cancelled at 1s -> terminal cancelled after 0.06s more` | U2 |
| **§6 Lifespan shutdown with active work** | Blocked for `25.3 s` | `lifespan shutdown blocked for 0.01s` | U5 |
| **§7 Restart durability (`THERMOSIM_RUNS_DIR` set)** | Returned `HTTP 404` (state lost on restart) | `§7 persistent restart: 200 completed pass_with_limitations` | U7a/b/c |
| **§8 Eviction visibility (`max_stored_jobs` exceeded)** | Evicted job indistinguishable from unknown ID (`404`) | `old_status= 200 old_results= 410 simulation_results_expired | latest= 200` | U7a/b/c |

---

## 2. Canonical Cases & Scientific Artifact Hash Verification

- **All 6 canonical cases checked via backend services:**
  - `Case-0 pass validated= True`
  - `Case-1A pass_with_limitations validated= True`
  - `Case-1B pass validated= True`
  - `Case-1C reference_only validated= False`
  - `Case-2A pass validated= True`
  - `Case-2B pass_with_limitations validated= True`
- **Canonical checkpoint & metrics 16-hex SHA-256 prefixes (unchanged):**
  - `Case-0`: `model.pt=ad97c249596f86f7`, `metrics.json=228b75a6d3fe2e1e`
  - `Case-1A`: `model.pt=19023c61bb93d593`, `metrics.json=bdb7b41442ee155f`
  - `Case-1B`: `model.pt=281d1f6f46f0c331`, `metrics.json=2b3637ac72ea03cc`
  - `Case-2A`: `model.pt=4f3faa2575fb99dd`, `metrics.json=0ff07f919a1dec41`
  - `Case-2B`: `model.pt=67861bf81e55c8f6`, `metrics.json=2c8ee18815009ce2`
- **Problem statement PDF SHA-256 (`WCE_Hackathon_2027_PS3.pdf`):**
  - `7011A8E7FC28B11E97426488B4785C0573D0DCE86CCD58A3BD3D43033B7A35CF`
- **Protected-tree diff check:** `protected_exit=0` (zero modifications to `src/thermosim/{physics,pinn,reference,parallel}`, `experiments/`, `docs/`, `WCE_Hackathon_2027_PS3.pdf`).

---

## 3. Suite & Build Totals Summary

- **Frontend build (`npm --prefix frontend run build`):** Passed (`✓ 1638 modules transformed.`, `✓ built in 58.58s`).
- **Full sequential test suite (`.venv\Scripts\python.exe -m pytest -v --durations=15`):** **`154 passed in 857.48s (0:14:17)`** (`0 failed`, `0 skipped`).
