# TASK 006 Package 6 Implementation Report — Large JSON Result Transport (`G-17`)

**Date:** 2026-12-16  
**Branch / Baseline:** `master` (based on Package 5 commit `3483dd8ba003bfc530068a88ad0a52f227043a6a`)  
**Scope Closed:** Medium gap **G-17** (Large JSON Result Transport optimization for 2D fields & comparison payloads)  
**Protected Boundaries:** Zero edits to `src/thermosim/{physics,pinn,reference,parallel}/`, `experiments/`, or `WCE_Hackathon_2027_PS3.pdf`.

---

## 1. Architecture Summary

Package 6 replaces multi-megabyte nested decimal JSON list serialization/parsing in interactive UI workflows with a framed, self-describing, little-endian IEEE-754 binary protocol (**`TSIM` v1**, `application/octet-stream`) negotiated transparently over the existing `/api/simulations/{simulation_id}/results` and `/api/simulations/{simulation_id}/compare` endpoints, paired with a zero-allocation `Float32Array` / `Float64Array` consumer pipeline across React analytics, Plotly visualizations, and exports.

### Key Design Properties
- **Backward Compatibility:** Default `GET /results` and `POST /compare` calls (`encoding="json"`) preserve 100% original nested JSON behavior and `max_response_points = 250,000`.
- **Negotiated Binary Transport (`encoding=binary&dtype=float32|float64`):**
  - **12-byte little-endian header** (`magic="TSIM"`, `version=1`, `kind=1|2`, `dtype_code=1|2`, `reserved=0`, `header_json_len`).
  - **UTF-8 metadata JSON** retaining all scalar coordinate axes (`x`, `y`, `t`), `temperature_min`, `temperature_max`, `energy_metrics`, comparison metrics (`relative_l2_delta_t`, `mae`, `rmse`, `l_inf`, `rmse_vs_time`, `l_inf_vs_time`), provenance, and `validation_assessment` in **exact `float64` precision**, alongside exact `arrays` descriptors (`name`, `dtype`, `shape`, `byte_offset`, `byte_length`).
  - **8-byte-aligned contiguous little-endian tensors** supporting zero-copy browser `Float32Array` / `Float64Array` views directly on top of the HTTP `ArrayBuffer`.
- **Precision Tiers:**
  - **Standard / Small Grids (`nx * (ny ?? 1) * nt <= 60,000`):** Frontend requests lossless `float64` binary automatically (0.0 K quantization error).
  - **Dense 2D Interactive Previews (`> 60,000` pts):** Frontend requests compact `float32` binary (`max |diff| = 0.00001526 K` measured at 300–400 K on `Case-2B`), reducing `/results` bytes by **77.8%** and `/compare` bytes by **79.2%**.
  - **On-Demand Lossless Upgrade & Benchmarking:** `"Load Full Resolution"` (up to `max_canonical_2d_grid_points = 1,030,301` on binary), `"Load Lossless float64"`, and `BenchmarkLab` explicitly fetch `dtype="float64"` binary (`0.0 K` diff vs nested `float64` JSON), and subsequent comparisons propagate `results.temperature_field.transport_dtype`.

---

## 2. Modified & Added Files

### Backend (`src/thermosim/backend/`)
| File | Key Changes | Link |
|---|---|---|
| `binary_protocol.py` | New framed `TSIM` v1 encoder & decoder enforcing finite values (`np.isfinite`, `allow_nan=False`), stabilized 8-byte aligned offsets, shape/byte_length parity, and strict bounds/dtype cross-checks. | [`binary_protocol.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/binary_protocol.py) |
| `services.py` | Shared [`_prepare_results_payload`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py#L2026-L2109) & [`_prepare_comparison_payload`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py#L2293-L2724) with explicit coordinate-vs-shape parity assertions, skipping `.tolist()` allocations for binary paths and admitting full canonical 2D grids (`1,030,301` pts) when `encoding="binary"`. | [`services.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/services.py) |
| `api.py` | Added `encoding: Literal["json", "binary"]` & `dtype: Literal["float32", "float64"]` query parameters on `/results` and `/compare`, returning `Response(media_type="application/octet-stream", headers={"X-ThermoSim-Encoding": ...})`. | [`api.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/api.py) |
| `app.py` | Added `expose_headers=["X-ThermoSim-Encoding"]` in `CORSMiddleware`. | [`app.py`](file:///F:/wce%202027%20thermosim%20AI/src/thermosim/backend/app.py) |

### Frontend (`frontend/src/`)
| File | Key Changes | Link |
|---|---|---|
| `types/api.ts` | Added `FieldTransportEncoding`, `FieldTransportDType`, `PackedNumericField`, and optional binary payload descriptors on `SimulationResultsResponse` / `CompareResponse`. | [`api.ts`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/types/api.ts) |
| `utils/binaryTransport.ts` | Added TSIM v1 `ArrayBuffer` decoder (`decodeBinaryEnvelope`, `decodeBinaryResults`, `decodeBinaryCompare`) with alignment, truncation, magic, version, dtype, and axis-shape guards, plus zero-copy frame/line-cut accessors & lazy `materializeNestedField`. | [`binaryTransport.ts`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/utils/binaryTransport.ts) |
| `api/client.ts` | Content-Type negotiation (`application/octet-stream` binary decode vs `application/json` mock/JSON fallback) with unified `AbortError` catching across `fetch`, `.arrayBuffer()`, and `.text()`. | [`client.ts`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/api/client.ts) |
| `utils/fieldAnalytics.ts` & `utils/csvExport.ts` | Native flat `TypedArray` fast paths in `scanFieldMinMax`, `computeFrameEvolution`, `computePairwiseParity`, and `buildFrameCsvContent`, with lazy nested-list materialization strictly inside `buildExportBundle`. | [`fieldAnalytics.ts`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/utils/fieldAnalytics.ts), [`csvExport.ts`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/utils/csvExport.ts) |
| `components/{VisualisationSuite,ComparisonPanel,BenchmarkLab}.tsx` & `App.tsx` | Zero-copy `Float32Array[]`/`Float64Array[]` rendering into Plotly `heatmap`/`surface`/`scatter`, memoized 2D union `[zmin, zmax]` computation in `ComparisonPanel`, transport indicator + `"Load Lossless float64"` control, `float64` parity in `BenchmarkLab`, and grid-size-aware dtype selection. | [`VisualisationSuite.tsx`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/components/VisualisationSuite.tsx), [`ComparisonPanel.tsx`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/components/ComparisonPanel.tsx), [`App.tsx`](file:///F:/wce%202027%20thermosim%20AI/frontend/src/App.tsx) |
