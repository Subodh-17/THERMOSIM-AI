import type { PackedNumericField, ThermalColormap } from "../types/api";
import { isPackedField, type NumericFieldSource } from "./binaryTransport";

/** Explicit normalized [0..1] colorscales for plotly.js-dist-min v3 (avoids missing named presets). */
export const THERMAL_COLORSCALES: Record<ThermalColormap, [number, string][]> = {
  inferno: [
    [0.0, "#000004"],
    [0.1, "#160b39"],
    [0.2, "#420a68"],
    [0.3, "#6a176e"],
    [0.4, "#932667"],
    [0.5, "#bc3754"],
    [0.6, "#dd513a"],
    [0.7, "#f37819"],
    [0.8, "#fca50a"],
    [0.9, "#f6d746"],
    [1.0, "#fcffa4"],
  ],
  cividis: [
    [0.0, "#00224e"],
    [0.1, "#123570"],
    [0.2, "#3b496c"],
    [0.3, "#575d6d"],
    [0.4, "#707173"],
    [0.5, "#8a8678"],
    [0.6, "#a59c74"],
    [0.7, "#c3b369"],
    [0.8, "#e1cc55"],
    [0.9, "#fee838"],
    [1.0, "#fee838"],
  ],
  viridis: [
    [0.0, "#440154"],
    [0.1, "#482878"],
    [0.2, "#3e4989"],
    [0.3, "#31688e"],
    [0.4, "#26828e"],
    [0.5, "#1f9e89"],
    [0.6, "#35b779"],
    [0.7, "#6ece58"],
    [0.8, "#b5de2b"],
    [0.9, "#e2e418"],
    [1.0, "#fde725"],
  ],
};

export function transpose2D(mat: number[][]): number[][] {
  const nx = mat.length;
  const ny = nx > 0 ? mat[0].length : 0;
  const out: number[][] = Array.from({ length: ny }, () => new Array<number>(nx));
  for (let ix = 0; ix < nx; ix++) {
    for (let iy = 0; iy < ny; iy++) {
      out[iy][ix] = mat[ix][iy];
    }
  }
  return out;
}

export function scanFieldMinMax(field: NumericFieldSource): { min: number; max: number } {
  let lo = Infinity;
  let hi = -Infinity;
  if (isPackedField(field)) {
    const vals = field.values;
    for (let i = 0; i < vals.length; i++) {
      const v = vals[i];
      if (v < lo) lo = v;
      if (v > hi) hi = v;
    }
    if (!Number.isFinite(lo) || !Number.isFinite(hi)) {
      return { min: 0, max: 1 };
    }
    return { min: lo, max: hi };
  }
  for (let i = 0; i < field.length; i++) {
    const slice = field[i];
    if (!Array.isArray(slice) || slice.length === 0) continue;
    if (Array.isArray(slice[0])) {
      const mat = slice as number[][];
      for (let ix = 0; ix < mat.length; ix++) {
        const col = mat[ix];
        for (let iy = 0; iy < col.length; iy++) {
          const v = col[iy];
          if (v < lo) lo = v;
          if (v > hi) hi = v;
        }
      }
    } else {
      const row = slice as number[];
      for (let ix = 0; ix < row.length; ix++) {
        const v = row[ix];
        if (v < lo) lo = v;
        if (v > hi) hi = v;
      }
    }
  }
  if (!Number.isFinite(lo) || !Number.isFinite(hi)) {
    return { min: 0, max: 1 };
  }
  return { min: lo, max: hi };
}

/** Shared union range across primary and reference fields so neither heatmap saturates (G-31). */
export function computeUnionColorRange(
  primaryField: NumericFieldSource,
  refField: NumericFieldSource,
  fallbackMin: number,
  fallbackMax: number,
): { zmin: number; zmax: number } {
  const pRange = scanFieldMinMax(primaryField);
  const rRange = scanFieldMinMax(refField);
  const zmin = Math.min(fallbackMin, pRange.min, rRange.min);
  const zmax = Math.max(fallbackMax, pRange.max, rRange.max);
  return { zmin, zmax: zmax > zmin ? zmax : zmin + 1e-9 };
}

export function computeFrameEvolution(
  data: NumericFieldSource,
  is2D: boolean,
  nx: number,
  ny: number,
): { mins: number[]; maxs: number[]; centers: number[] } {
  if (isPackedField(data)) {
    const nt = data.shape[0] ?? 0;
    const pNx = data.shape[1] ?? nx;
    const pNy = data.shape[2] ?? Math.max(1, ny);
    const frameSize = is2D ? pNx * pNy : pNx;
    const cxIdx = Math.floor(pNx / 2);
    const cyIdx = Math.floor(pNy / 2);
    const mins: number[] = new Array(nt);
    const maxs: number[] = new Array(nt);
    const centers: number[] = new Array(nt);
    const vals = data.values;
    for (let k = 0; k < nt; k++) {
      const base = k * frameSize;
      let lo = Infinity;
      let hi = -Infinity;
      for (let idx = 0; idx < frameSize; idx++) {
        const v = vals[base + idx];
        if (v < lo) lo = v;
        if (v > hi) hi = v;
      }
      mins[k] = lo;
      maxs[k] = hi;
      centers[k] = is2D ? (vals[base + cxIdx * pNy + cyIdx] ?? 0) : (vals[base + cxIdx] ?? 0);
    }
    return { mins, maxs, centers };
  }
  const nt = data.length;
  const mins: number[] = new Array(nt);
  const maxs: number[] = new Array(nt);
  const centers: number[] = new Array(nt);
  const cxIdx = Math.floor(nx / 2);
  const cyIdx = Math.floor(ny / 2);

  for (let k = 0; k < nt; k++) {
    let lo = Infinity;
    let hi = -Infinity;
    if (!is2D) {
      const row = (data as number[][])[k];
      for (let i = 0; i < row.length; i++) {
        const v = row[i];
        if (v < lo) lo = v;
        if (v > hi) hi = v;
      }
      centers[k] = row[cxIdx] ?? 0;
    } else {
      const mat = (data as number[][][])[k];
      for (let ix = 0; ix < mat.length; ix++) {
        const col = mat[ix];
        for (let iy = 0; iy < col.length; iy++) {
          const v = col[iy];
          if (v < lo) lo = v;
          if (v > hi) hi = v;
        }
      }
      centers[k] = mat[cxIdx]?.[cyIdx] ?? 0;
    }
    mins[k] = lo;
    maxs[k] = hi;
  }
  return { mins, maxs, centers };
}

export interface ParityDiffStats {
  relL2: number;
  rmse: number;
  lInf: number;
  nPoints: number;
}

/** Exact numerical difference between a parallel field and its sequential baseline. */
export function computePairwiseParity(
  fieldCandidate: NumericFieldSource,
  fieldBaseline: NumericFieldSource,
): ParityDiffStats {
  let sumSqDiff = 0;
  let sumSqBase = 0;
  let lInf = 0;
  let count = 0;

  if (isPackedField(fieldCandidate) && isPackedField(fieldBaseline)) {
    const cVals = fieldCandidate.values;
    const bVals = fieldBaseline.values;
    const n = Math.min(cVals.length, bVals.length);
    for (let i = 0; i < n; i++) {
      const diff = Math.abs(cVals[i] - bVals[i]);
      sumSqDiff += diff * diff;
      sumSqBase += bVals[i] * bVals[i];
      if (diff > lInf) lInf = diff;
    }
    const rmse = n > 0 ? Math.sqrt(sumSqDiff / n) : 0;
    const relL2 = sumSqBase > 0 ? Math.sqrt(sumSqDiff) / Math.sqrt(sumSqBase) : 0;
    return { relL2, rmse, lInf, nPoints: n };
  }

  const candArr = isPackedField(fieldCandidate)
    ? ((() => {
        const nt = fieldCandidate.shape[0] ?? 0;
        const nx = fieldCandidate.shape[1] ?? 0;
        if (fieldCandidate.shape.length === 2) {
          return Array.from({ length: nt }, (_, k) => Array.from(fieldCandidate.values.subarray(k * nx, (k + 1) * nx)));
        }
        const ny = fieldCandidate.shape[2] ?? 0;
        return Array.from({ length: nt }, (_, k) =>
          Array.from({ length: nx }, (_, ix) =>
            Array.from(fieldCandidate.values.subarray(k * nx * ny + ix * ny, k * nx * ny + (ix + 1) * ny)),
          ),
        );
      })() as number[][] | number[][][])
    : fieldCandidate;
  const baseArr = isPackedField(fieldBaseline)
    ? ((() => {
        const nt = fieldBaseline.shape[0] ?? 0;
        const nx = fieldBaseline.shape[1] ?? 0;
        if (fieldBaseline.shape.length === 2) {
          return Array.from({ length: nt }, (_, k) => Array.from(fieldBaseline.values.subarray(k * nx, (k + 1) * nx)));
        }
        const ny = fieldBaseline.shape[2] ?? 0;
        return Array.from({ length: nt }, (_, k) =>
          Array.from({ length: nx }, (_, ix) =>
            Array.from(fieldBaseline.values.subarray(k * nx * ny + ix * ny, k * nx * ny + (ix + 1) * ny)),
          ),
        );
      })() as number[][] | number[][][])
    : fieldBaseline;

  const tLen = Math.min(candArr.length, baseArr.length);
  for (let k = 0; k < tLen; k++) {
    const cSlice = candArr[k];
    const bSlice = baseArr[k];
    if (Array.isArray(cSlice[0]) && Array.isArray(bSlice[0])) {
      const cMat = cSlice as number[][];
      const bMat = bSlice as number[][];
      const nx = Math.min(cMat.length, bMat.length);
      for (let ix = 0; ix < nx; ix++) {
        const cCol = cMat[ix];
        const bCol = bMat[ix];
        const ny = Math.min(cCol.length, bCol.length);
        for (let iy = 0; iy < ny; iy++) {
          const diff = Math.abs(cCol[iy] - bCol[iy]);
          sumSqDiff += diff * diff;
          sumSqBase += bCol[iy] * bCol[iy];
          if (diff > lInf) lInf = diff;
          count++;
        }
      }
    } else {
      const cRow = cSlice as number[];
      const bRow = bSlice as number[];
      const nx = Math.min(cRow.length, bRow.length);
      for (let ix = 0; ix < nx; ix++) {
        const diff = Math.abs(cRow[ix] - bRow[ix]);
        sumSqDiff += diff * diff;
        sumSqBase += bRow[ix] * bRow[ix];
        if (diff > lInf) lInf = diff;
        count++;
      }
    }
  }

  const rmse = count > 0 ? Math.sqrt(sumSqDiff / count) : 0;
  const relL2 = sumSqBase > 0 ? Math.sqrt(sumSqDiff) / Math.sqrt(sumSqBase) : 0;
  return { relL2, rmse, lInf, nPoints: count };
}

export type { PackedNumericField };

export type BoundaryFluxAvailability =
  | { status: "available"; faces: string[]; values: number[]; hasZeroOnly: boolean }
  | { status: "empty" }
  | { status: "invalid" };

/** Classify boundary flux mismatch telemetry so empty `{}` or invalid values never render a blank bar chart. */
export function classifyBoundaryFluxMismatch(
  raw: Record<string, number> | null | undefined,
): BoundaryFluxAvailability {
  if (raw === null || raw === undefined) {
    return { status: "empty" };
  }
  if (typeof raw !== "object" || Array.isArray(raw)) {
    return { status: "invalid" };
  }
  const keys = Object.keys(raw);
  if (keys.length === 0) {
    return { status: "empty" };
  }
  const faces: string[] = [];
  const values: number[] = [];
  for (const face of keys) {
    const v = (raw as Record<string, unknown>)[face];
    if (typeof v !== "number" || !Number.isFinite(v) || v < 0) {
      return { status: "invalid" };
    }
    faces.push(face);
    values.push(v);
  }
  return {
    status: "available",
    faces,
    values,
    hasZeroOnly: values.every((v) => v === 0),
  };
}

/** Reconstructs full-resolution timestamps aligned 1-to-1 with un-strided backend energy arrays. */
export function buildEnergyTimeAxis(tMin: number, tMax: number, ntFull: number, nEnergy: number): number[] {
  if (nEnergy <= 0) return [];
  if (ntFull <= 1) return Array.from({ length: nEnergy }, () => tMin);
  const dt = (tMax - tMin) / (ntFull - 1);
  const startIdx = Math.max(0, ntFull - nEnergy);
  return Array.from({ length: nEnergy }, (_, i) => tMin + (startIdx + i) * dt);
}
