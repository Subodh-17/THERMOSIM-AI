# TASK 005C — Full-Stack Performance Report

**Date:** 2026-12-15  
**Hardware Environment:** NVIDIA GeForce RTX 5070 Laptop GPU (`torch 2.14.0+cu130`, `allow_tf32=False`), Windows 11, Python 3.11.0, Vite 6.4.6 production build + Microsoft Edge headless (Playwright).

---

## 1. Backend Endpoint & Solver Latencies (Live Measurements)

Measured via `TestClient` (FastAPI lifespan active, 3-5 warm trials per operation):

| Metric / Endpoint | Workload | Measured Median / Value |
| --- | --- | --- |
| `GET /api/health` | 5 trials | **`1.01 ms`** (`1.21 ms` in pytest smoke) |
| `GET /api/system/info` | 5 trials | **`1.24 ms`** |
| `GET /api/simulations/cases` | 5 canonical+ref summaries | **`3.31 ms`** |
| `Case-2B` (`StepLiftedHeatPINN`, CUDA) execute | `51 x 51 x 21 = 54,621` pts + First-Law energy + boundary flux | **`0.0404 s`** (`0.053 s` cold+warm smoke) |
| `Case-2A` (`HeatPINN`, CUDA) execute | `51 x 51 x 21 = 54,621` pts + First-Law energy + boundary flux | **`0.0355 s`** |
| `GET /api/simulations/{id}/results` | `51 x 51 x 21` full float JSON payload (`986.7 KB`) | **`5.67 ms`** (`6.2 ms` in pytest smoke) |
| `POST /api/simulations/{id}/compare` | `Case-2B` 2D Sparse Crank-Nicolson (`splu`, `51 x 51 x 21`) | **`0.0378 s`** |

---

## 2. Memory & CUDA VRAM Footprint

| Measurement | StepLiftedHeatPINN (`Case-2B`) | HeatPINN (`Case-2A`) | Notes |
| --- | --- | --- | --- |
| Peak CUDA Memory Allocated | **`175.69 MB`** | **`174.02 MB`** | Overhead difference of only `+1.67 MB` for exact analytical step lifting |
| Host Process RSS Delta (12 full 2D solves + comparisons) | `+12.2 MB` (`1200.0 MB -> 1212.2 MB`) | — | Bounded and stable across repeated runs |

---

## 3. End-to-End Real-Browser Render Timings (`tests/test_frontend_e2e.py`)

Measured end-to-end inside live Edge headless browser against `vite preview` + `uvicorn` (`1440x900` desktop):

| User Flow (Browser Navigation -> Plot Mounted) | Measured Wall Time |
| --- | --- |
| Portal initial load + `/api/health` + `/api/system/info` + `/api/simulations/cases` | **`1.407 s`** |
| `Case-2B` (`StepLiftedHeatPINN`) submit -> poll -> `primary-temperature-plot` rendered | **`0.872 s`** |
| `Case-2B` PINN vs Crank-Nicolson compare -> error heatmap rendered | **`0.137 s`** |
| Custom Copper + Gaussian (`31x31x11`) `reference` submit -> rendered | **`0.249 s`** |

## 4. Optimization / Fix Note
No synthetic caching or precision downgrades (`allow_tf32` stays strictly `false`) were introduced. Cooperative `cancel_check` in [`train_pinn`](file:///f:/wce%202027%20thermosim%20AI/src/thermosim/pinn/trainer.py#L53-L103) eliminated multi-second cancel tail latency during on-demand training.
