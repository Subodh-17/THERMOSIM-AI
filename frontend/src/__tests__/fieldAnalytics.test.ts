import { describe, expect, it } from "vitest";
import {
  buildEnergyTimeAxis,
  classifyBoundaryFluxMismatch,
  THERMAL_COLORSCALES,
  computeFrameEvolution,
  computePairwiseParity,
  computeUnionColorRange,
  scanFieldMinMax,
  transpose2D,
} from "../utils/fieldAnalytics";

describe("fieldAnalytics utilities (G-31 & Benchmark parity)", () => {
  it("provides explicit 11-stop [0..1] arrays for inferno, cividis, and viridis", () => {
    for (const key of ["inferno", "cividis", "viridis"] as const) {
      const stops = THERMAL_COLORSCALES[key];
      expect(stops).toHaveLength(11);
      expect(stops[0][0]).toBe(0);
      expect(stops[stops.length - 1][0]).toBe(1);
    }
  });

  it("transposes 2D matrices [nx][ny] -> [ny][nx] cleanly for Plotly heatmaps", () => {
    const mat = [
      [1, 2, 3],
      [4, 5, 6],
    ];
    expect(transpose2D(mat)).toEqual([
      [1, 4],
      [2, 5],
      [3, 6],
    ]);
  });

  it("computes shared union [zmin, zmax] across primary and reference fields without clipping (G-31)", () => {
    const primary = [
      [300, 310],
      [320, 330],
    ];
    const ref = [
      [295, 315],
      [325, 345],
    ];
    expect(scanFieldMinMax(primary)).toEqual({ min: 300, max: 330 });
    expect(computeUnionColorRange(primary, ref, 305, 325)).toEqual({ zmin: 295, zmax: 345 });
  });

  it("guards flat zero-span fields in computeUnionColorRange with positive delta", () => {
    const flat = [
      [300, 300],
      [300, 300],
    ];
    const range = computeUnionColorRange(flat, flat, 300, 300);
    expect(range.zmin).toBe(300);
    expect(range.zmax).toBeGreaterThan(300);
  });

  it("computes per-frame min, max, and domain center traces in 1D and 2D", () => {
    const data1D = [
      [300, 310, 350, 310, 300],
      [300, 305, 330, 305, 300],
    ];
    expect(computeFrameEvolution(data1D, false, 5, 0)).toEqual({
      mins: [300, 300],
      maxs: [350, 330],
      centers: [350, 330],
    });

    const data2D = [
      [
        [1, 2, 3],
        [4, 9, 6],
        [7, 8, 5],
      ],
    ];
    expect(computeFrameEvolution(data2D, true, 3, 3)).toEqual({
      mins: [1],
      maxs: [9],
      centers: [9],
    });
  });

  it("computes exact pairwise parity metrics (Rel L2, RMSE, Max |dT|)", () => {
    const base = [
      [100, 100],
      [100, 100],
    ];
    const candidate = [
      [101, 100],
      [100, 99],
    ];
    const parity = computePairwiseParity(candidate, base);
    expect(parity.nPoints).toBe(4);
    expect(parity.lInf).toBeCloseTo(1.0, 10);
    expect(parity.rmse).toBeCloseTo(Math.sqrt(2 / 4), 10);
    expect(parity.relL2).toBeCloseTo(Math.sqrt(2) / Math.sqrt(40000), 10);
  });

  it("reconstructs exact un-strided timestamps for downsampled energy_metrics arrays", () => {
    const times = buildEnergyTimeAxis(0, 1000, 101, 91);
    expect(times).toHaveLength(91);
    expect(times[0]).toBeCloseTo(100, 10);
    expect(times[90]).toBeCloseTo(1000, 10);
  });

  it("classifies boundary flux mismatch across empty, missing, valid non-empty, genuine zero, and invalid inputs", () => {
    expect(classifyBoundaryFluxMismatch(null)).toEqual({ status: "empty" });
    expect(classifyBoundaryFluxMismatch(undefined)).toEqual({ status: "empty" });
    expect(classifyBoundaryFluxMismatch({})).toEqual({ status: "empty" });
    expect(classifyBoundaryFluxMismatch({ left: 0.42, right: 1.85 })).toEqual({
      status: "available",
      faces: ["left", "right"],
      values: [0.42, 1.85],
      hasZeroOnly: false,
    });
    expect(classifyBoundaryFluxMismatch({ left: 0, right: 0 })).toEqual({
      status: "available",
      faces: ["left", "right"],
      values: [0, 0],
      hasZeroOnly: true,
    });
    expect(classifyBoundaryFluxMismatch({ right: Number.NaN })).toEqual({ status: "invalid" });
    expect(classifyBoundaryFluxMismatch({ left: 1.0, right: Number.POSITIVE_INFINITY })).toEqual({ status: "invalid" });
    expect(classifyBoundaryFluxMismatch({ right: -0.1 })).toEqual({ status: "invalid" });
    expect(classifyBoundaryFluxMismatch([] as unknown as Record<string, number>)).toEqual({ status: "invalid" });
  });
});
