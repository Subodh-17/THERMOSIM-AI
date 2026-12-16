# TASK 006 Package 6 Benchmark Report — Payload Transport Before vs. After (`G-17`)

**Date:** 2026-12-16  
**Benchmark Workload:** Canonical 2D `Case-2B` (`101x101x101 = 1,030,301` evaluated points; auto-downsampled preview `t_stride=2, spatial_stride=2` -> `[51, 51, 51] = 132,651` points), executed against FastAPI `TestClient` + `tracemalloc` + V8 (`node`), plus live Edge Playwright network inspection (`test_package6_transport_e2e.py`).

---

## 1. End-to-End Backend API Measurements (`Case-2B`)

### A. `GET /api/simulations/{id}/results`

| Configuration | Wire Bytes | Gzip (lvl 6) | Request Latency | Python Heap Peak | Result |
|---|---:|---:|---:|---:|---|
| **JSON Baseline** (`auto_downsample=true`) | `2,455,320 B` | `1,088,737 B` | `350.71 ms` | `8.94 MB` | Slow `.tolist()` + `JSONResponse` |
| **TSIM Binary `float64`** (`auto_downsample=true`) | `1,075,128 B` (**`-56.2%`**) | `880,079 B` (`-19.2%`) | `12.16 ms` (**`28.8x` faster**) | `4.15 MB` (`-53.6%`) | Lossless IEEE-754 (`0.0 K` diff) |
| **TSIM Binary `float32`** (`auto_downsample=true`, UI preview default) | **`544,524 B`** (**`-77.8%`**) | **`388,463 B`** (**`-64.3%`**) | **`9.78 ms`** (**`35.9x` faster**) | **`2.12 MB`** (**`-76.3%`**) | Interactive default |
| **TSIM Binary `float32`** (Full `101x101x101`) | `4,136,220 B` | `2,704,305 B` | `20.35 ms` | `15.83 MB` | Blocked (`HTTP 422`) in JSON |
| **TSIM Binary `float64`** (Full `101x101x101` `"Load Full Resolution"`) | `8,257,424 B` | `6,597,772 B` | `24.84 ms` | `23.69 MB` | Lossless full-res |

### B. `POST /api/simulations/{id}/compare` (`include_fields=true`, `[51, 51, 51]`)

| Configuration | Wire Bytes | Gzip (lvl 6) | Server + Serialize Total | Python Heap Peak | Max Pointwise Diff vs `float64` JSON |
|---|---:|---:|---:|---:|---:|
| **JSON Baseline** (`auto_downsample=true`) | `5,167,634 B` | `2,045,394 B` | `3,632.33 ms` *(cold CN)* | `39.38 MB` | Exact reference |
| **TSIM Binary `float64`** (`auto_downsample=true`) | `2,137,368 B` (**`-58.6%`**) | `1,480,803 B` (`-27.6%`) | `157.90 ms` *(warm CN)* | `23.70 MB` (`-39.8%`) | **`0.0 K`** (bit-identical) |
| **TSIM Binary `float32`** (`auto_downsample=true`) | **`1,076,156 B`** (**`-79.2%`**) | **`774,896 B`** (**`-62.1%`**) | `156.38 ms` *(warm CN)* | `23.70 MB` (`-39.8%`) | **`0.00001526 K`** (`1.53e-5 K`) |

---

## 2. Format Micro-Benchmark (`[51, 51, 51]` Encoding & JS V8 Decode Comparison)

Measured prior to integration to compare alternatives directly:

| Transport Format | Python Serialize Bytes | Encode Time | Python Peak | Client V8 Decode | Boxed Array Allocs (`132,651` pts) |
|---|---:|---:|---:|---:|---|
| Nested JSON (`float64`) | `2,574,529 B` | `294.72 ms` | `9.89 MB` | `10.71 ms` (`JSON.parse`) | ~`135,303` arrays/boxings |
| Compact Rounded JSON (`float32`) | `2,525,513 B` | `301.89 ms` | `9.83 MB` | ~`10 ms` (`JSON.parse`) | ~`135,303` arrays/boxings |
| Base64-in-JSON (`float32`) | `707,483 B` | `4.49 ms` | `2.02 MB` | `0.46 ms` + copy | Zero nested frame arrays |
| **TSIM Framed Binary `float32`** | **`530,660 B`** | **`0.45 ms`** | **`1.01 MB`** | **`< 1 ms`** zero-copy view | **Zero** (`Float32Array` view over `ArrayBuffer`) |

---

## 3. Live Headless Browser Verification (`test_package6_transport_e2e.py`)

Observed over real Vite preview + FastAPI HTTP traffic on Chromium/Edge (`test-artifacts/package6_transport/20261216T055815Z-000005a2286ef1ac/manifest.json`):
1. Initial `Case-2B` (`101x101x101`) preview fetch: **`544,524 B`**, `content-type: application/octet-stream`, `x-thermosim-encoding: tsim-v1-float32`.
2. `PINN vs Reference` comparison fetch: **`1,076,156 B`**, `content-type: application/octet-stream`, `x-thermosim-encoding: tsim-v1-float32`.
3. On-demand `"Load Full Resolution"` (`101x101x101`): **`8,257,456 B`**, `content-type: application/octet-stream`, `x-thermosim-encoding: tsim-v1-float64`.
