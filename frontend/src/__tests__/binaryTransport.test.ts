import { afterEach, describe, expect, it, vi } from "vitest";
import { apiClient, ApiClientError } from "../api/client";
import type { SimulationResultsResponse } from "../types/api";
import {
  decodeBinaryCompare,
  decodeBinaryResults,
  get1DFrameSlice,
  get2DFrameTransposed,
  get2DXRow,
  get2DYColumn,
  materializeNestedField,
} from "../utils/binaryTransport";
import { buildExportBundle, buildFrameCsvContent } from "../utils/csvExport";
import { computeFrameEvolution, computePairwiseParity, computeUnionColorRange } from "../utils/fieldAnalytics";

function buildTsimBuffer(
  kind: 1 | 2,
  dtype: "float32" | "float64",
  metaBase: Record<string, unknown>,
  arrays: { name: string; shape: number[]; values: number[] }[],
): ArrayBuffer {
  const bytesPerElem = dtype === "float32" ? 4 : 8;
  const align8 = (n: number) => (n + 7) & ~7;
  const rawPayloads = arrays.map((a) => {
    const ab = new ArrayBuffer(a.values.length * bytesPerElem);
    const view = dtype === "float32" ? new Float32Array(ab) : new Float64Array(ab);
    view.set(a.values);
    return new Uint8Array(ab);
  });

  let descriptors = arrays.map((a, i) => ({
    name: a.name,
    dtype,
    shape: a.shape,
    byte_offset: 0,
    byte_length: rawPayloads[i].byteLength,
  }));

  let metaBytes = new Uint8Array(0);
  const enc = new TextEncoder();
  for (let pass = 0; pass < 4; pass++) {
    metaBytes = enc.encode(
      JSON.stringify({
        ...metaBase,
        binary_protocol: { magic: "TSIM", version: 1, kind, dtype },
        arrays: descriptors,
      }),
    );
    let cursor = align8(12 + metaBytes.byteLength);
    descriptors = arrays.map((a, i) => {
      const desc = {
        name: a.name,
        dtype,
        shape: a.shape,
        byte_offset: cursor,
        byte_length: rawPayloads[i].byteLength,
      };
      cursor = align8(cursor + rawPayloads[i].byteLength);
      return desc;
    });
  }
  metaBytes = enc.encode(
    JSON.stringify({
      ...metaBase,
      binary_protocol: { magic: "TSIM", version: 1, kind, dtype },
      arrays: descriptors,
    }),
  );

  const totalSize =
    descriptors.length > 0
      ? descriptors[descriptors.length - 1].byte_offset + descriptors[descriptors.length - 1].byte_length
      : align8(12 + metaBytes.byteLength);
  const out = new ArrayBuffer(totalSize);
  const u8 = new Uint8Array(out);
  const dv = new DataView(out);
  u8.set([0x54, 0x53, 0x49, 0x4d], 0); // TSIM
  dv.setUint8(4, 1);
  dv.setUint8(5, kind);
  dv.setUint8(6, dtype === "float32" ? 1 : 2);
  dv.setUint8(7, 0);
  dv.setUint32(8, metaBytes.byteLength, true);
  u8.set(metaBytes, 12);
  descriptors.forEach((d, idx) => {
    u8.set(rawPayloads[idx], d.byte_offset);
  });
  return out;
}

function sampleMetaResult(): Omit<SimulationResultsResponse, "temperature_field"> & {
  temperature_field: Omit<SimulationResultsResponse["temperature_field"], "data"> & { data: number[][][] };
} {
  return {
    simulation_id: "sim_bin_2d",
    status: "completed",
    coordinates: {
      x: [0, 0.5],
      y: [0, 0.25, 0.5],
      t: [0, 1.0],
      units: { space: "m", time: "s", temperature: "K" },
    },
    temperature_field: {
      data: [],
      shape: [2, 2, 3],
      original_shape: [2, 2, 3],
      t_stride: 1,
      spatial_stride: 1,
      downsampled: false,
      temperature_min: 300,
      temperature_max: 350,
    },
    energy_metrics: {
      E_scale_J: 100,
      max_imbalance: 0.001,
      final_imbalance: 0.001,
      window_note: "full",
      full_interval_max_imbalance: 0.001,
      delta_U_J: [0, 10],
      Q_bdry_net_J: [0, 10],
      imbalance_ratio: [0, 0.001],
      boundary_flux_mismatch: null,
    },
    execution_timing: {
      total_elapsed_s: 0.2,
      inference_or_solve_elapsed_s: 0.15,
      energy_audit_elapsed_s: 0.04,
      model_load_elapsed_s: 0.01,
    },
    prediction_provenance: { is_prediction: true, source_label: "PINN" },
    metadata: {
      simulation_id: "sim_bin_2d",
      case_id: "Case-2A",
      is_canonical: true,
      scientifically_validated: true,
      validation_disclaimer: "Canonical Validated",
      governing_equation: "dT/dt = alpha laplacian(T)",
      material: {
        name: "Copper",
        k: 400,
        rho: 8960,
        cp: 385,
        units: { k: "W/(m*K)", rho: "kg/m^3", cp: "J/(kg*K)", alpha: "m^2/s" },
      },
      geometry: { Lx: 0.5, Ly: 0.5, units: "SI (m, s, K)" },
      initial_conditions: {
        description: "Uniform 300 K",
        units: "K",
        is_uniform: true,
        min: 300,
        max: 300,
        mean: 300,
        sample_probes: {},
      },
      boundary_conditions: {},
      time_interval: { t_min: 0, t_max: 1.0, units: "s" },
      resolution: { nx: 2, ny: 3, nt: 2, total_points: 12 },
      execution_mode: "pinn_pretrained",
      model_type: "mlp",
      checkpoint_identity: null,
      compute_device: "cpu",
      allow_tf32: false,
      reference_solver: null,
    },
  };
}

describe("Package 6 binary transport & zero-copy typed analytics", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("decodes 2D float32 & float64 TSIM buffers accurately and preserves analytics & CSV/JSON export parity", () => {
    const flatValues = [
      300, 310, 320,
      305, 315, 325,
      330, 340, 350,
      335, 345, 350,
    ];
    const nested = [
      [
        [300, 310, 320],
        [305, 315, 325],
      ],
      [
        [330, 340, 350],
        [335, 345, 350],
      ],
    ];

    const buf = buildTsimBuffer(1, "float32", sampleMetaResult(), [
      { name: "temperature_field", shape: [2, 2, 3], values: flatValues },
    ]);
    const decoded = decodeBinaryResults(buf);
    expect(decoded.temperature_field.transport_encoding).toBe("binary");
    expect(decoded.temperature_field.transport_dtype).toBe("float32");
    expect(decoded.temperature_field.packed?.values).toBeInstanceOf(Float32Array);

    const packed = decoded.temperature_field.packed!;
    expect(materializeNestedField(packed)).toEqual(nested);
    expect(Array.from(get2DXRow(packed, 1, 0))).toEqual([330, 340, 350]);
    expect(Array.from(get2DYColumn(packed, 1, 2))).toEqual([350, 350]);

    const transPacked = get2DFrameTransposed(packed, 0);
    const transNested = get2DFrameTransposed(nested, 0);
    expect(transPacked.map((r) => Array.from(r))).toEqual(transNested);

    expect(computeFrameEvolution(packed, true, 2, 3)).toEqual(computeFrameEvolution(nested, true, 2, 3));
    expect(computePairwiseParity(packed, packed)).toEqual({ relL2: 0, rmse: 0, lInf: 0, nPoints: 12 });

    // 1D frame slice check
    expect(Array.from(get1DFrameSlice({ values: new Float64Array([1, 2, 3, 4]), shape: [2, 2], dtype: "float64" }, 1))).toEqual([
      3, 4,
    ]);

    // CSV export parity + JSON bundle materialization without internal packed buffer
    const csvPacked = buildFrameCsvContent(decoded, null, 1).content;
    const decodedNested: SimulationResultsResponse = {
      ...decoded,
      temperature_field: { ...decoded.temperature_field, data: nested, packed: undefined },
    };
    const csvNested = buildFrameCsvContent(decodedNested, null, 1).content;
    expect(csvPacked).toBe(csvNested);

    const jsonBundle = buildExportBundle(decoded, null);
    expect(jsonBundle.results.temperature_field.data).toEqual(nested);
    expect("packed" in jsonBundle.results.temperature_field).toBe(false);
  });

  it("decodes binary compare fields and rejects truncated, wrong-magic, and axis-mismatched payloads", () => {
    const cmpMeta = {
      simulation_id: "sim_cmp",
      primary_source: "PINN",
      reference_method: "Analytical",
      reference_config: { nx: 2, ny: 3, nt: 2, dx: 0.5, dy: 0.25, dt: 1.0, rannacher_startup: false },
      metrics: { relative_l2_delta_t: 0.001, relative_l2_abs: 0.0005, mae: 0.1, rmse: 0.2, l_inf: 0.4, units: "K" },
      energy_comparison: {
        primary_max_imbalance: 0.001,
        reference_max_imbalance: 0.0001,
        delta_u_final_primary_J: 10,
        delta_u_final_reference_J: 10,
        delta_u_rel_diff_at_final: 0,
      },
      rmse_vs_time: [0.1, 0.2],
      l_inf_vs_time: [0.2, 0.4],
      reference_temperature_field: null,
      abs_error_field: null,
      fields_downsampled: false,
      fields_shape: [2, 2, 3],
      limitations: [],
    };
    const refVals = [301, 311, 321, 306, 316, 326, 331, 341, 351, 336, 346, 355];
    const errVals = [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 5];

    const cmpBuf = buildTsimBuffer(2, "float64", cmpMeta, [
      { name: "reference_temperature_field", shape: [2, 2, 3], values: refVals },
      { name: "abs_error_field", shape: [2, 2, 3], values: errVals },
    ]);
    const cmp = decodeBinaryCompare(cmpBuf);
    expect(cmp.transport_dtype).toBe("float64");
    expect(cmp.packed_reference_field?.values).toBeInstanceOf(Float64Array);
    expect(computeUnionColorRange(cmp.packed_reference_field!, cmp.packed_abs_error_field!, 300, 320)).toEqual({
      zmin: 1,
      zmax: 355,
    });

    // Adversarial rejections
    expect(() => decodeBinaryResults(cmpBuf)).toThrow(/kind=1/);
    expect(() => decodeBinaryCompare(cmpBuf.slice(0, cmpBuf.byteLength - 8))).toThrow(/Truncated/);

    const badMagic = cmpBuf.slice(0);
    new Uint8Array(badMagic)[0] = 0x58;
    expect(() => decodeBinaryCompare(badMagic)).toThrow(/magic/i);

    const mismatchedMeta = sampleMetaResult();
    mismatchedMeta.coordinates.t = [0]; // mismatches shape [2, 2, 3]
    const mismatchBuf = buildTsimBuffer(1, "float32", mismatchedMeta, [
      { name: "temperature_field", shape: [2, 2, 3], values: refVals },
    ]);
    expect(() => decodeBinaryResults(mismatchBuf)).toThrow(/disagrees with coordinates/);
  });

  it("negotiates Content-Type seamlessly between binary stream and JSON mocks in apiClient and surfaces errors cleanly", async () => {
    const flatValues = [300, 310, 320, 305, 315, 325, 330, 340, 350, 335, 345, 350];
    const buf = buildTsimBuffer(1, "float32", sampleMetaResult(), [
      { name: "temperature_field", shape: [2, 2, 3], values: flatValues },
    ]);

    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(buf, {
          status: 200,
          headers: { "Content-Type": "application/octet-stream" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            ...sampleMetaResult(),
            temperature_field: {
              ...sampleMetaResult().temperature_field,
              data: [
                [
                  [300, 310, 320],
                  [305, 315, 325],
                ],
                [
                  [330, 340, 350],
                  [335, 345, 350],
                ],
              ],
            },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ error: { code: "simulation_results_expired", message: "Expired" } }), {
          status: 410,
          headers: { "Content-Type": "application/json" },
        }),
      );

    const binRes = await apiClient.getSimulationResults("sim_bin_2d", { autoDownsample: true });
    expect(binRes.temperature_field.transport_encoding).toBe("binary");
    expect(binRes.temperature_field.packed?.shape).toEqual([2, 2, 3]);

    const jsonFallback = await apiClient.getSimulationResults("sim_bin_2d", { autoDownsample: true });
    expect(jsonFallback.temperature_field.packed).toBeUndefined();
    expect((jsonFallback.temperature_field.data as number[][][])[1][1][2]).toBe(350);

    await expect(apiClient.getSimulationResults("sim_bin_2d")).rejects.toMatchObject({
      name: "ApiClientError",
      status: 410,
      code: "simulation_results_expired",
    } satisfies Partial<ApiClientError>);

    // Mid-stream AbortError while reading arrayBuffer maps cleanly to request_aborted
    fetchMock.mockResolvedValueOnce({
      ok: true,
      headers: new Headers({ "Content-Type": "application/octet-stream" }),
      arrayBuffer: async () => {
        throw new DOMException("Aborted stream", "AbortError");
      },
    } as unknown as Response);
    await expect(apiClient.getSimulationResults("sim_bin_2d")).rejects.toMatchObject({
      name: "ApiClientError",
      code: "request_aborted",
    } satisfies Partial<ApiClientError>);

    // Out-of-bounds slice accessors return empty safely
    expect(Array.from(get2DXRow({ values: new Float32Array(4), shape: [1, 2, 2], dtype: "float32" }, 5, 0))).toEqual([]);
    expect(Array.from(get2DYColumn({ values: new Float32Array(4), shape: [1, 2, 2], dtype: "float32" }, 0, 9))).toEqual([]);
    expect(get2DFrameTransposed([], 0)).toEqual([]);

    expect(fetchMock).toHaveBeenCalledTimes(4);
  });
});
