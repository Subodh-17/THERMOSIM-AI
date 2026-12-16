# TASK 006 Package 6 Design Plan — Large JSON Result Transport (`G-17`)

## 1. Baseline Measurements (Observed Prior to Implementation)
Measured via `TestClient` + `tracemalloc` + V8 `node` on 2D `Case-2A` (`51x51x101`) and `Case-2B` (`101x101x101`):
- `RESULTS Case-2B (auto_downsample=true, shape=[51, 51, 51])`: **`2,455,321 B`** raw JSON (`1,088,739 B` gzip), `296.55 ms` server encode, `8.93 MB` Python heap peak, `36.60 ms` JSON parse.
- `COMPARE Case-2B (include_fields=true, fields_shape=[51, 51, 51])`: **`5,167,634 B`** raw JSON (`2,045,397 B` gzip), `3,718.65 ms` total (incl. CN solve + JSON serialization), `39.38 MB` Python heap peak, `77.90 ms` JSON parse.

Micro-benchmark comparison across `[51, 51, 51]` (`132,651` points):
| Alternative | `/results` Raw Bytes | Gzip Bytes | Python Encode | Python Peak RAM | Decision |
|---|---|---|---|---|---|
| Nested JSON (`float64`) | `2,574,529 B` | `1,177,896 B` | `294.72 ms` | `9.89 MB` | Baseline |
| Compact Rounded JSON (`float32`) | `2,525,513 B` | `792,925 B` | `301.89 ms` | `9.83 MB` | Rejected (negligible raw savings, slower CPU) |
| Base64-in-JSON (`float32`) | `707,483 B` | `503,859 B` | `4.49 ms` | `2.02 MB` | Viable fallback, +33% wire overhead vs raw binary |
| **Framed Binary `TSIM` v1 (`float32`)** | **`530,660 B`** | **`441,369 B`** | **`0.45 ms`** | **`1.01 MB`** | **Selected for interactive UI viz** |
| **Framed Binary `TSIM` v1 (`float64`)** | **`1,061,264 B`** | **`977,601 B`** | **`0.77 ms`** | **`2.02 MB`** | **Selected for lossless parity / full-res** |

Chunked frame-by-frame streaming was rejected because timeline scrubbing, global union min/max colorbar scanning, and CSV export require single-snapshot bounds cleanly without 50–100 extra HTTP round-trips.

## 2. Selected Design
1. **Protocol (`TSIM` v1 `application/octet-stream`)** (`src/thermosim/backend/binary_protocol.py`):
   - 12-byte little-endian header: `magic="TSIM"`, `version=1`, `kind` (`1=results`, `2=compare`), `dtype_code` (`1=float32`, `2=float64`), `reserved=0`, `header_json_len` (`uint32`).
   - UTF-8 JSON metadata header keeping all axes (`x`, `y`, `t`), statistics (`temperature_min`, `temperature_max`), energy metrics, `validation_assessment`, and scalar comparison metrics in full `float64`, plus explicit `arrays` descriptors (`name`, `dtype`, `shape`, `byte_offset`, `byte_length`).
   - Every tensor buffer aligned to an 8-byte boundary for direct zero-copy `Float32Array` / `Float64Array` view construction in browsers.
2. **Backward-Compatible Endpoint Negotiation** (`api.py`, `services.py`):
   - Keep `GET /api/simulations/{id}/results` and `POST /api/simulations/{id}/compare` unchanged by default (`encoding="json"`).
   - Add `encoding: Literal["json", "binary"] = "json"` and `dtype: Literal["float32", "float64"] = "float64"` query parameters.
   - Preserve route URL compatibility with existing `**/results**` and `/compare` route interceptors; `client.ts` checks `Content-Type` (`application/octet-stream` vs `application/json`) seamlessly.
   - Keep `max_response_points = 250,000` cap on JSON; allow up to `max_canonical_2d_grid_points = 1,030,301` on `encoding="binary"` so `"Load Full Resolution"` works reliably on `Case-2A`/`Case-2B`.
3. **Zero-Allocation Frontend TypedArray Pipeline** (`binaryTransport.ts`, `fieldAnalytics.ts`, `VisualisationSuite.tsx`, `ComparisonPanel.tsx`, `csvExport.ts`, `BenchmarkLab.tsx`):
   - Interactive viz requests `encoding=binary&dtype=float32` (78–79% smaller payloads, `<1 ms` typed-array view creation, `Float32Array[]` rows directly into Plotly `heatmap`/`surface`).
   - On-demand `"Load Full Resolution"` & `BenchmarkLab` request `encoding=binary&dtype=float64` (exact lossless IEEE-754 parity while ~58% smaller and >300x faster server encode).
   - Strict truncation, header bounds, 8-byte alignment, and axis-shape validation in `decodeBinaryResponse`.
