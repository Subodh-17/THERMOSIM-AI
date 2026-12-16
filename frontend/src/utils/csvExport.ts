import type { CompareResponse, SimulationResultsResponse } from "../types/api";
import { get1DFrameSlice, get2DXRow, materializeNestedField } from "./binaryTransport";

function escapeCsvAttr(raw: string): string {
  return raw.replace(/"/g, '""');
}

export function buildFrameCsvContent(
  results: SimulationResultsResponse,
  comparison: CompareResponse | null,
  safeFrame: number,
): { filename: string; content: string } {
  const { metadata, coordinates, temperature_field } = results;
  const is2D = metadata.geometry.Ly !== null && coordinates.y !== null;
  const spaceU = coordinates.units.space;
  const timeU = coordinates.units.time;
  const tempU = coordinates.units.temperature;
  const currentTime = coordinates.t[safeFrame] ?? 0;

  const scopedComparison = comparison && comparison.simulation_id === results.simulation_id ? comparison : null;
  const storedAssessment = metadata.validation_assessment ?? null;
  const ckptSha = metadata.checkpoint_identity?.checkpoint_sha256 ?? "none";
  const valCode = storedAssessment?.overall_status ?? "insufficient_evidence";
  const statusLabel = storedAssessment?.overall_label ?? metadata.validation_disclaimer;
  const refLabel = scopedComparison?.reference_method ?? metadata.reference_solver ?? "none";
  const refQualityKind =
    (scopedComparison?.reference_config?.reference_kind as string | undefined) ??
    metadata.reference_quality_kind ??
    "none";

  const origNx = metadata.resolution.nx;
  const origNy = metadata.resolution.ny;
  const origNt = metadata.resolution.nt;
  const origShape =
    temperature_field.original_shape ?? (is2D ? [origNt, origNx, origNy ?? origNx] : [origNt, origNx]);
  const expShape = temperature_field.shape;
  const origGrid = is2D ? `${origNx}x${origNy}x${origNt}` : `${origNx}x${origNt}`;
  const expGrid = is2D
    ? `${coordinates.x.length}x${coordinates.y?.length ?? 0}x${coordinates.t.length}`
    : `${coordinates.x.length}x${coordinates.t.length}`;
  const origTimeIdx = safeFrame * temperature_field.t_stride;
  const farDroppedX = (origNx - 1) % temperature_field.spatial_stride !== 0;
  const farDroppedY = is2D && origNy !== null ? (origNy - 1) % temperature_field.spatial_stride !== 0 : null;

  const lines: string[] = [];
  lines.push(
    `# case_id=${metadata.case_id}, simulation_id=${results.simulation_id}, is_canonical=${String(metadata.is_canonical)}, execution_mode=${metadata.execution_mode}, model_type=${metadata.model_type ?? "reference"}, checkpoint_sha256=${ckptSha}, allow_tf32=${String(metadata.allow_tf32)}`,
  );
  lines.push(
    `# validation_status=${valCode}, validation_label="${escapeCsvAttr(statusLabel)}", scientifically_validated=${String(metadata.scientifically_validated)}, reference_solver="${escapeCsvAttr(refLabel)}", reference_quality_kind=${refQualityKind}`,
  );
  lines.push(
    `# downsampled=${String(temperature_field.downsampled)}, t_stride=${temperature_field.t_stride}, spatial_stride=${temperature_field.spatial_stride}, original_grid=${origGrid}, exported_grid=${expGrid}, original_shape=${origShape.join("x")}, exported_shape=${expShape.join("x")}, exported_frame_index=${safeFrame}, original_time_index=${origTimeIdx}, t=${currentTime} ${timeU}, far_boundary_dropped_x=${String(farDroppedX)}${farDroppedY !== null ? `, far_boundary_dropped_y=${String(farDroppedY)}` : ""}`,
  );
  const fieldSrc = temperature_field.packed ?? temperature_field.data;
  if (!is2D) {
    lines.push(`x_${spaceU},T_${tempU}`);
    const row = get1DFrameSlice(fieldSrc, safeFrame);
    for (let i = 0; i < coordinates.x.length; i++) {
      lines.push(`${coordinates.x[i]},${row[i]}`);
    }
  } else {
    lines.push(`x_${spaceU},y_${spaceU},T_${tempU}`);
    const yLen = coordinates.y?.length ?? 0;
    for (let ix = 0; ix < coordinates.x.length; ix++) {
      const col = get2DXRow(fieldSrc, safeFrame, ix);
      for (let iy = 0; iy < yLen; iy++) {
        lines.push(`${coordinates.x[ix]},${coordinates.y![iy]},${col[iy]}`);
      }
    }
  }
  return {
    filename: `thermosim_${metadata.case_id}_frame_${safeFrame}.csv`,
    content: lines.join("\n"),
  };
}

export function buildExportBundle(results: SimulationResultsResponse, comparison: CompareResponse | null) {
  const { metadata, temperature_field } = results;
  const scopedComparison = comparison && comparison.simulation_id === results.simulation_id ? comparison : null;
  const { packed: _packedTemp, ...tempFieldPublic } = temperature_field;
  const exportResults: SimulationResultsResponse = {
    ...results,
    temperature_field: {
      ...tempFieldPublic,
      data: temperature_field.packed ? materializeNestedField(temperature_field.packed) : temperature_field.data,
    },
  };
  let exportComparison: CompareResponse | null = scopedComparison;
  if (scopedComparison) {
    const { packed_reference_field, packed_abs_error_field, ...cmpPublic } = scopedComparison;
    exportComparison = {
      ...cmpPublic,
      reference_temperature_field: packed_reference_field
        ? materializeNestedField(packed_reference_field)
        : scopedComparison.reference_temperature_field,
      abs_error_field: packed_abs_error_field
        ? materializeNestedField(packed_abs_error_field)
        : scopedComparison.abs_error_field,
    };
  }
  return {
    exported_at_utc: new Date().toISOString(),
    provenance: {
      simulation_id: results.simulation_id,
      case_id: metadata.case_id,
      is_canonical: metadata.is_canonical,
      is_canonical_resolution: metadata.is_canonical_resolution ?? false,
      execution_mode: metadata.execution_mode,
      model_type: metadata.model_type,
      checkpoint_identity: metadata.checkpoint_identity,
      compute_device: metadata.compute_device,
      allow_tf32: metadata.allow_tf32,
      resolution: metadata.resolution,
      material: metadata.material,
      geometry: metadata.geometry,
      initial_conditions: metadata.initial_conditions,
      boundary_conditions: metadata.boundary_conditions,
      metric_definitions: metadata.metric_definitions ?? {},
      numerical_tolerances: metadata.numerical_tolerances ?? {},
    },
    validation_assessment: metadata.validation_assessment ?? null,
    results: exportResults,
    comparison: exportComparison,
    comparison_validation_assessment: scopedComparison?.validation_assessment ?? null,
  };
}

export function downloadBlob(filename: string, content: string, mime: string): void {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
