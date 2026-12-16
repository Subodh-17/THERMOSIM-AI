import type {
  CompareResponse,
  FieldTransportDType,
  PackedNumericField,
  SimulationResultsResponse,
} from "../types/api";

export type NumericFieldSource = number[][] | number[][][] | PackedNumericField;

const TSIM_MAGIC = [0x54, 0x53, 0x49, 0x4d] as const; // "TSIM"
const TSIM_HEADER_BYTES = 12;

interface BinaryArrayDescriptor {
  name: string;
  dtype: FieldTransportDType;
  shape: number[];
  byte_offset: number;
  byte_length: number;
}

interface BinaryEnvelopeMeta {
  arrays?: BinaryArrayDescriptor[];
  [key: string]: unknown;
}

function align8(n: number): number {
  return Math.ceil(n / 8) * 8;
}

export function isPackedField(src: NumericFieldSource): src is PackedNumericField {
  return !Array.isArray(src) && ArrayBuffer.isView(src.values);
}

export function decodeBinaryEnvelope(buffer: ArrayBuffer): {
  kind: number;
  dtype: FieldTransportDType;
  meta: BinaryEnvelopeMeta;
  arrays: Record<string, PackedNumericField>;
} {
  if (buffer.byteLength < TSIM_HEADER_BYTES) {
    throw new Error(`Truncated TSIM binary payload (${buffer.byteLength} bytes).`);
  }

  const bytes = new Uint8Array(buffer);
  for (let i = 0; i < 4; i++) {
    if (bytes[i] !== TSIM_MAGIC[i]) {
      throw new Error("Invalid binary transport header magic (expected TSIM).");
    }
  }

  const view = new DataView(buffer);
  const version = view.getUint8(4);
  const kind = view.getUint8(5);
  const dtypeCode = view.getUint8(6);
  const jsonLen = view.getUint32(8, true);

  if (version !== 1) {
    throw new Error(`Unsupported TSIM binary version ${version}.`);
  }
  if (kind !== 1 && kind !== 2) {
    throw new Error(`Unsupported TSIM payload kind ${kind}.`);
  }
  if (dtypeCode !== 1 && dtypeCode !== 2) {
    throw new Error(`Unsupported TSIM dtype code ${dtypeCode}.`);
  }
  const dtype: FieldTransportDType = dtypeCode === 1 ? "float32" : "float64";
  const bytesPerElem = dtypeCode === 1 ? 4 : 8;

  const headerEnd = TSIM_HEADER_BYTES + jsonLen;
  if (jsonLen === 0 || headerEnd > buffer.byteLength) {
    throw new Error("Truncated TSIM JSON metadata block.");
  }

  const decoder = new TextDecoder("utf-8", { fatal: true });
  const metaJson = decoder.decode(bytes.subarray(TSIM_HEADER_BYTES, headerEnd));
  const meta = JSON.parse(metaJson) as BinaryEnvelopeMeta;
  if (!meta || typeof meta !== "object" || Array.isArray(meta)) {
    throw new Error("TSIM metadata header must be a JSON object.");
  }

  const payloadStart = align8(headerEnd);
  const arrays: Record<string, PackedNumericField> = {};
  const descriptors = Array.isArray(meta.arrays) ? meta.arrays : [];

  for (const desc of descriptors) {
    if (desc.dtype !== dtype) {
      throw new Error(`Tensor '${desc.name}' dtype ${String(desc.dtype)} disagrees with header dtype ${dtype}.`);
    }
    const shape = desc.shape.map((d) => Number(d));
    if (shape.length < 2 || shape.length > 3 || shape.some((d) => !Number.isInteger(d) || d <= 0)) {
      throw new Error(`Invalid tensor shape for '${desc.name}': ${JSON.stringify(desc.shape)}.`);
    }
    const offset = Number(desc.byte_offset);
    const byteLength = Number(desc.byte_length);
    if (!Number.isInteger(offset) || offset < payloadStart || offset % 8 !== 0) {
      throw new Error(`Misaligned or out-of-bounds offset ${offset} for '${desc.name}'.`);
    }
    if (!Number.isInteger(byteLength) || byteLength < 0 || offset + byteLength > buffer.byteLength) {
      throw new Error(`Truncated binary tensor buffer for '${desc.name}'.`);
    }
    const elemCount = shape.reduce((acc, d) => acc * d, 1);
    if (byteLength !== elemCount * bytesPerElem) {
      throw new Error(
        `Tensor '${desc.name}' byte_length=${byteLength} mismatches shape=${shape.join("x")} * ${bytesPerElem}.`,
      );
    }
    const typedValues =
      dtype === "float32"
        ? new Float32Array(buffer, offset, elemCount)
        : new Float64Array(buffer, offset, elemCount);
    arrays[desc.name] = {
      values: typedValues,
      shape,
      dtype,
    };
  }

  return { kind, dtype, meta, arrays };
}

function assertShapeMatchesCoordinates(
  shape: number[],
  coords: SimulationResultsResponse["coordinates"],
  label: string,
): void {
  if (shape[0] !== coords.t.length || shape[1] !== coords.x.length) {
    throw new Error(
      `${label} shape ${shape.join("x")} disagrees with coordinates (${coords.t.length}x${coords.x.length}).`,
    );
  }
  if (coords.y !== null) {
    if (shape.length !== 3 || shape[2] !== coords.y.length) {
      throw new Error(
        `${label} 2D shape ${shape.join("x")} disagrees with y axis length ${coords.y.length}.`,
      );
    }
  } else if (shape.length !== 2) {
    throw new Error(`${label} 1D shape ${shape.join("x")} expected rank 2.`);
  }
}

export function decodeBinaryResults(buffer: ArrayBuffer): SimulationResultsResponse {
  const { kind, dtype, meta, arrays } = decodeBinaryEnvelope(buffer);
  if (kind !== 1) {
    throw new Error(`Expected TSIM results payload (kind=1), got kind=${kind}.`);
  }
  const packed = arrays.temperature_field;
  if (!packed) {
    throw new Error("TSIM results payload missing temperature_field tensor.");
  }
  const res = meta as unknown as SimulationResultsResponse;
  assertShapeMatchesCoordinates(packed.shape, res.coordinates, "temperature_field");
  if (
    packed.shape.length !== res.temperature_field.shape.length ||
    packed.shape.some((d, idx) => d !== res.temperature_field.shape[idx])
  ) {
    throw new Error("Binary temperature_field shape disagrees with header metadata shape.");
  }

  return {
    ...res,
    temperature_field: {
      ...res.temperature_field,
      data: [],
      packed,
      transport_encoding: "binary",
      transport_dtype: dtype,
    },
  };
}

export function decodeBinaryCompare(buffer: ArrayBuffer): CompareResponse {
  const { kind, dtype, meta, arrays } = decodeBinaryEnvelope(buffer);
  if (kind !== 2) {
    throw new Error(`Expected TSIM compare payload (kind=2), got kind=${kind}.`);
  }
  const cmp = meta as unknown as CompareResponse;
  const packedRef = arrays.reference_temperature_field ?? null;
  const packedErr = arrays.abs_error_field ?? null;

  if (cmp.fields_shape) {
    if (!packedRef || !packedErr) {
      throw new Error("TSIM compare payload declared fields_shape without binary field tensors.");
    }
    const exp = cmp.fields_shape;
    for (const [name, tensor] of [
      ["reference_temperature_field", packedRef],
      ["abs_error_field", packedErr],
    ] as const) {
      if (tensor.shape.length !== exp.length || tensor.shape.some((d, idx) => d !== exp[idx])) {
        throw new Error(`Binary ${name} shape disagrees with fields_shape.`);
      }
    }
  }

  return {
    ...cmp,
    reference_temperature_field: null,
    abs_error_field: null,
    packed_reference_field: packedRef,
    packed_abs_error_field: packedErr,
    transport_encoding: "binary",
    transport_dtype: dtype,
  };
}

export function get1DFrameSlice(
  src: NumericFieldSource,
  frameIdx: number,
): Float32Array | Float64Array | number[] {
  if (!isPackedField(src)) {
    return (src as number[][])[frameIdx] ?? [];
  }
  const nt = src.shape[0] ?? 0;
  const nx = src.shape[1] ?? 0;
  if (frameIdx < 0 || frameIdx >= nt) return [];
  const start = frameIdx * nx;
  return src.values.subarray(start, start + nx);
}

export function get1DSpaceTimeRows(
  src: NumericFieldSource,
): (Float32Array | Float64Array)[] | number[][] {
  if (!isPackedField(src)) {
    return src as number[][];
  }
  const nt = src.shape[0] ?? 0;
  const nx = src.shape[1] ?? 0;
  const rows: (Float32Array | Float64Array)[] = new Array(nt);
  for (let k = 0; k < nt; k++) {
    rows[k] = src.values.subarray(k * nx, (k + 1) * nx);
  }
  return rows;
}

export function get2DFrameTransposed(
  src: NumericFieldSource,
  frameIdx: number,
): (Float32Array | Float64Array)[] | number[][] {
  if (!isPackedField(src)) {
    const mat = (src as number[][][])[frameIdx];
    if (!mat) return [];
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
  const nt = src.shape[0] ?? 0;
  const nx = src.shape[1] ?? 0;
  const ny = src.shape[2] ?? 0;
  if (frameIdx < 0 || frameIdx >= nt) return [];
  const frameBase = frameIdx * nx * ny;
  const out: (Float32Array | Float64Array)[] = new Array(ny);
  for (let iy = 0; iy < ny; iy++) {
    const row = src.dtype === "float32" ? new Float32Array(nx) : new Float64Array(nx);
    for (let ix = 0; ix < nx; ix++) {
      row[ix] = src.values[frameBase + ix * ny + iy];
    }
    out[iy] = row;
  }
  return out;
}

export function get2DXRow(
  src: NumericFieldSource,
  frameIdx: number,
  ix: number,
): Float32Array | Float64Array | number[] {
  if (!isPackedField(src)) {
    return (src as number[][][])[frameIdx]?.[ix] ?? [];
  }
  const nt = src.shape[0] ?? 0;
  const nx = src.shape[1] ?? 0;
  const ny = src.shape[2] ?? 0;
  if (frameIdx < 0 || frameIdx >= nt || ix < 0 || ix >= nx) return [];
  const start = frameIdx * nx * ny + ix * ny;
  return src.values.subarray(start, start + ny);
}

export function get2DYColumn(
  src: NumericFieldSource,
  frameIdx: number,
  iy: number,
): Float32Array | Float64Array | number[] {
  if (!isPackedField(src)) {
    return ((src as number[][][])[frameIdx] ?? []).map((col) => col[iy]);
  }
  const nt = src.shape[0] ?? 0;
  const nx = src.shape[1] ?? 0;
  const ny = src.shape[2] ?? 0;
  if (frameIdx < 0 || frameIdx >= nt || iy < 0 || iy >= ny) return [];
  const frameBase = frameIdx * nx * ny;
  const col = src.dtype === "float32" ? new Float32Array(nx) : new Float64Array(nx);
  for (let ix = 0; ix < nx; ix++) {
    col[ix] = src.values[frameBase + ix * ny + iy];
  }
  return col;
}

export function materializeNestedField(src: NumericFieldSource): number[][] | number[][][] {
  if (!isPackedField(src)) {
    return src;
  }
  const nt = src.shape[0] ?? 0;
  const nx = src.shape[1] ?? 0;
  if (src.shape.length === 2) {
    const out: number[][] = new Array(nt);
    for (let k = 0; k < nt; k++) {
      const start = k * nx;
      out[k] = Array.from(src.values.subarray(start, start + nx));
    }
    return out;
  }
  const ny = src.shape[2] ?? 0;
  const out: number[][][] = new Array(nt);
  for (let k = 0; k < nt; k++) {
    const plane: number[][] = new Array(nx);
    const frameBase = k * nx * ny;
    for (let ix = 0; ix < nx; ix++) {
      const start = frameBase + ix * ny;
      plane[ix] = Array.from(src.values.subarray(start, start + ny));
    }
    out[k] = plane;
  }
  return out;
}
