import {
  ChevronLeft,
  ChevronRight,
  Download,
  GitCompare,
  Pause,
  Play,
  RotateCcw,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import type {
  CompareResponse,
  OverallValidationStatusCode,
  ReferenceSolverChoice,
  SimulationResultsResponse,
  ValidationAxisStatus,
  ValidationAxisStatusCode,
} from "../types/api";
import { PlotlyChart } from "./PlotlyChart";

interface VisualisationSuiteProps {
  results: SimulationResultsResponse;
  comparison: CompareResponse | null;
  isComparing: boolean;
  onRunComparison: (solver: ReferenceSolverChoice) => void;
}

function axisBadgeStyle(status: ValidationAxisStatusCode): string {
  switch (status) {
    case "pass":
      return "border-emerald-500/40 bg-emerald-500/10 text-emerald-300";
    case "pass_with_limitations":
    case "warning":
    case "unvalidated":
      return "border-amber-500/40 bg-amber-500/10 text-amber-300";
    case "fail":
    case "insufficient_evidence":
      return "border-rose-500/40 bg-rose-500/10 text-rose-300";
    case "not_run":
    case "not_applicable":
      return "border-slate-700 bg-slate-800/80 text-slate-300";
    default: {
      const _exhaustive: never = status;
      void _exhaustive;
      return "border-rose-500/40 bg-rose-500/10 text-rose-300";
    }
  }
}

function overallBadgeStyle(status?: OverallValidationStatusCode | "unknown"): string {
  if (!status) {
    return "border-rose-500/40 bg-rose-500/10 text-rose-300";
  }
  switch (status) {
    case "pass":
      return "border-emerald-500/40 bg-emerald-500/10 text-emerald-300";
    case "reference_only":
      return "border-cyan-500/40 bg-cyan-500/10 text-cyan-200";
    case "fail":
    case "insufficient_evidence":
    case "unknown":
      return "border-rose-500/40 bg-rose-500/10 text-rose-300";
    case "pass_with_limitations":
    case "unvalidated":
      return "border-amber-500/40 bg-amber-500/10 text-amber-300";
    case "pending":
      return "border-slate-600 bg-slate-800 text-slate-300";
    default: {
      const _exhaustive: never = status;
      void _exhaustive;
      return "border-rose-500/40 bg-rose-500/10 text-rose-300";
    }
  }
}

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

  const scopedComparison =
    comparison && comparison.simulation_id === results.simulation_id ? comparison : null;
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
  if (!is2D) {
    lines.push(`x_${spaceU},T_${tempU}`);
    const row = (temperature_field.data as number[][])[safeFrame];
    for (let i = 0; i < coordinates.x.length; i++) {
      lines.push(`${coordinates.x[i]},${row[i]}`);
    }
  } else {
    lines.push(`x_${spaceU},y_${spaceU},T_${tempU}`);
    const mat = (temperature_field.data as number[][][])[safeFrame];
    for (let ix = 0; ix < coordinates.x.length; ix++) {
      for (let iy = 0; iy < (coordinates.y?.length ?? 0); iy++) {
        lines.push(`${coordinates.x[ix]},${coordinates.y![iy]},${mat[ix][iy]}`);
      }
    }
  }
  return {
    filename: `thermosim_${metadata.case_id}_frame_${safeFrame}.csv`,
    content: lines.join("\n"),
  };
}

function transpose2D(mat: number[][]): number[][] {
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

function downloadBlob(filename: string, content: string, mime: string) {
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

type VizSubTab = "field" | "charts" | "compare" | "provenance";

export function VisualisationSuite({
  results,
  comparison,
  isComparing,
  onRunComparison,
}: VisualisationSuiteProps) {
  const [subTab, setSubTab] = useState<VizSubTab>("field");
  const [frameIdx, setFrameIdx] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [speedMult, setSpeedMult] = useState(1);
  const [view3D, setView3D] = useState(false);
  const [compareSolver, setCompareSolver] = useState<ReferenceSolverChoice>("auto");

  const { coordinates, temperature_field, energy_metrics, execution_timing, metadata, prediction_provenance } = results;
  const activeComparison = comparison && comparison.simulation_id === results.simulation_id ? comparison : null;
  const is2D = coordinates.y !== null;
  const nt = coordinates.t.length;
  const nx = coordinates.x.length;
  const ny = coordinates.y?.length ?? 0;

  const [ySliceIdx, setYSliceIdx] = useState(Math.floor(ny / 2));
  const [xSliceIdx, setXSliceIdx] = useState(Math.floor(nx / 2));

  useEffect(() => {
    setFrameIdx(0);
    setIsPlaying(false);
    setView3D(false);
    setYSliceIdx(Math.floor((coordinates.y?.length ?? 0) / 2));
    setXSliceIdx(Math.floor(coordinates.x.length / 2));
  }, [results.simulation_id, coordinates.x.length, coordinates.y]);

  useEffect(() => {
    if (!isPlaying || nt <= 1) return;
    const intervalMs = Math.max(40, Math.round(250 / speedMult));
    const timer = window.setInterval(() => {
      setFrameIdx((prev) => (prev + 1 >= nt ? 0 : prev + 1));
    }, intervalMs);
    return () => window.clearInterval(timer);
  }, [isPlaying, speedMult, nt]);

  const safeFrame = Math.min(frameIdx, Math.max(0, nt - 1));
  const currentTime = coordinates.t[safeFrame] ?? 0;
  const spaceU = coordinates.units.space;
  const timeU = coordinates.units.time;
  const tempU = coordinates.units.temperature;

  // Extract time-series min/center/max directly from actual backend field
  const tempEvolution = useMemo(() => {
    const mins: number[] = [];
    const maxs: number[] = [];
    const centers: number[] = [];
    const cxIdx = Math.floor(nx / 2);
    const cyIdx = Math.floor(ny / 2);
    for (let k = 0; k < nt; k++) {
      if (!is2D) {
        const row = (temperature_field.data as number[][])[k];
        let lo = Infinity;
        let hi = -Infinity;
        for (const v of row) {
          if (v < lo) lo = v;
          if (v > hi) hi = v;
        }
        mins.push(lo);
        maxs.push(hi);
        centers.push(row[cxIdx]);
      } else {
        const mat = (temperature_field.data as number[][][])[k];
        let lo = Infinity;
        let hi = -Infinity;
        for (const col of mat) {
          for (const v of col) {
            if (v < lo) lo = v;
            if (v > hi) hi = v;
          }
        }
        mins.push(lo);
        maxs.push(hi);
        centers.push(mat[cxIdx][cyIdx]);
      }
    }
    return { mins, maxs, centers };
  }, [temperature_field.data, nt, nx, ny, is2D]);

  const currentFrameStats = useMemo(() => {
    return {
      min: tempEvolution.mins[safeFrame] ?? temperature_field.temperature_min,
      max: tempEvolution.maxs[safeFrame] ?? temperature_field.temperature_max,
      center: tempEvolution.centers[safeFrame] ?? 0,
    };
  }, [tempEvolution, safeFrame, temperature_field.temperature_min, temperature_field.temperature_max]);

  const mainPlot = useMemo(() => {
    const tLabel = `t = ${currentTime.toFixed(2)} ${timeU}`;
    if (!is2D) {
      const f1d = (temperature_field.data as number[][])[safeFrame];
      const fInit = (temperature_field.data as number[][])[0];
      return {
        primaryData: [
          {
            type: "scatter",
            mode: "lines",
            name: `T(x, ${tLabel})`,
            x: coordinates.x,
            y: f1d,
            line: { color: "#38bdf8", width: 2.5 },
          },
          {
            type: "scatter",
            mode: "lines",
            name: `Initial T(x, 0 ${timeU})`,
            x: coordinates.x,
            y: fInit,
            line: { color: "#64748b", width: 1.5, dash: "dot" },
          },
        ],
        primaryLayout: {
          title: { text: `1D Spatial Temperature Profile (${tLabel})`, font: { size: 13 } },
          xaxis: { title: `x [${spaceU}]`, gridcolor: "#1e293b" },
          yaxis: {
            title: `Temperature [${tempU}]`,
            range: [temperature_field.temperature_min - 2, temperature_field.temperature_max + 2],
            gridcolor: "#1e293b",
          },
          legend: { orientation: "h", y: -0.2 },
        },
        spaceTimeData: [
          {
            type: "heatmap",
            x: coordinates.x,
            y: coordinates.t,
            z: temperature_field.data as number[][],
            colorscale: "Inferno",
            zmin: temperature_field.temperature_min,
            zmax: temperature_field.temperature_max,
            colorbar: { title: `T [${tempU}]` },
          },
        ],
        spaceTimeLayout: {
          title: { text: "Spatiotemporal Evolution T(x, t)", font: { size: 13 } },
          xaxis: { title: `x [${spaceU}]`, gridcolor: "#1e293b" },
          yaxis: { title: `t [${timeU}]`, gridcolor: "#1e293b" },
          shapes: [
            {
              type: "line",
              x0: coordinates.x[0],
              x1: coordinates.x[nx - 1],
              y0: currentTime,
              y1: currentTime,
              line: { color: "#38bdf8", width: 1.5, dash: "dash" },
            },
          ],
        },
      };
    }

    const mat2d = transpose2D((temperature_field.data as number[][][])[safeFrame]);
    if (view3D) {
      return {
        primaryData: [
          {
            type: "surface",
            x: coordinates.x,
            y: coordinates.y,
            z: mat2d,
            colorscale: "Inferno",
            cmin: temperature_field.temperature_min,
            cmax: temperature_field.temperature_max,
            colorbar: { title: `T [${tempU}]` },
          },
        ],
        primaryLayout: {
          title: { text: `3D Temperature Surface T(x, y, ${tLabel})`, font: { size: 13 } },
          scene: {
            xaxis: { title: `x [${spaceU}]`, gridcolor: "#1e293b" },
            yaxis: { title: `y [${spaceU}]`, gridcolor: "#1e293b" },
            zaxis: {
              title: `T [${tempU}]`,
              range: [temperature_field.temperature_min, temperature_field.temperature_max],
              gridcolor: "#1e293b",
            },
          },
          margin: { t: 44, r: 10, b: 10, l: 10 },
        },
        spaceTimeData: null,
        spaceTimeLayout: null,
      };
    }

    return {
      primaryData: [
        {
          type: "heatmap",
          x: coordinates.x,
          y: coordinates.y,
          z: mat2d,
          colorscale: "Inferno",
          zmin: temperature_field.temperature_min,
          zmax: temperature_field.temperature_max,
          colorbar: { title: `T [${tempU}]` },
          hovertemplate: `x=%{x:.4f} ${spaceU}<br>y=%{y:.4f} ${spaceU}<br>T=%{z:.2f} ${tempU}<extra></extra>`,
        },
      ],
      primaryLayout: {
        title: { text: `2D Temperature Heatmap (${tLabel})`, font: { size: 13 } },
        xaxis: {
          title: `x [${spaceU}]`,
          range: [coordinates.x[0], coordinates.x[nx - 1]],
          constrain: "domain",
          gridcolor: "#1e293b",
        },
        yaxis: {
          title: `y [${spaceU}]`,
          range: [coordinates.y![0], coordinates.y![ny - 1]],
          constrain: "domain",
          scaleanchor: "x",
          scaleratio: 1,
          gridcolor: "#1e293b",
        },
      },
      spaceTimeData: null,
      spaceTimeLayout: null,
    };
  }, [
    is2D,
    view3D,
    safeFrame,
    currentTime,
    coordinates,
    temperature_field,
    nx,
    spaceU,
    timeU,
    tempU,
  ]);

  const comparePlots = useMemo(() => {
    if (!activeComparison || !activeComparison.reference_temperature_field || !activeComparison.abs_error_field) return null;
    const tLabel = `t = ${currentTime.toFixed(2)} ${timeU}`;
    if (!is2D) {
      const prim = (temperature_field.data as number[][])[safeFrame];
      const ref = (activeComparison.reference_temperature_field as number[][])[safeFrame];
      const err = (activeComparison.abs_error_field as number[][])[safeFrame];
      return {
        is2D: false as const,
        overlayData: [
          { type: "scatter", mode: "lines", name: "Primary", x: coordinates.x, y: prim, line: { color: "#38bdf8", width: 2.5 } },
          { type: "scatter", mode: "lines", name: "Reference", x: coordinates.x, y: ref, line: { color: "#f59e0b", width: 2, dash: "dash" } },
        ],
        overlayLayout: {
          title: { text: `Primary vs Reference (${tLabel})`, font: { size: 13 } },
          xaxis: { title: `x [${spaceU}]`, gridcolor: "#1e293b" },
          yaxis: { title: `T [${tempU}]`, gridcolor: "#1e293b" },
          legend: { orientation: "h", y: -0.2 },
        },
        errData: [
          { type: "scatter", mode: "lines", name: "|T_pred - T_ref|", x: coordinates.x, y: err, line: { color: "#fb7185", width: 2 } },
        ],
        errLayout: {
          title: { text: `Pointwise Absolute Error (${tLabel})`, font: { size: 13 } },
          xaxis: { title: `x [${spaceU}]`, gridcolor: "#1e293b" },
          yaxis: { title: `|Error| [${tempU}]`, gridcolor: "#1e293b" },
        },
      };
    }

    const prim2d = transpose2D((temperature_field.data as number[][][])[safeFrame]);
    const ref2d = transpose2D((activeComparison.reference_temperature_field as number[][][])[safeFrame]);
    const err2d = transpose2D((activeComparison.abs_error_field as number[][][])[safeFrame]);
    return {
      is2D: true as const,
      primData: [{ type: "heatmap", x: coordinates.x, y: coordinates.y, z: prim2d, colorscale: "Inferno", zmin: temperature_field.temperature_min, zmax: temperature_field.temperature_max, colorbar: { title: tempU } }],
      refData: [{ type: "heatmap", x: coordinates.x, y: coordinates.y, z: ref2d, colorscale: "Inferno", zmin: temperature_field.temperature_min, zmax: temperature_field.temperature_max, colorbar: { title: tempU } }],
      errData: [{ type: "heatmap", x: coordinates.x, y: coordinates.y, z: err2d, colorscale: "Viridis", colorbar: { title: `|dT| [${tempU}]` } }],
      sharedLayout: (title: string) => ({
        title: { text: title, font: { size: 12 } },
        xaxis: { title: `x [${spaceU}]`, gridcolor: "#1e293b" },
        yaxis: { title: `y [${spaceU}]`, scaleanchor: "x", scaleratio: 1, gridcolor: "#1e293b" },
        margin: { t: 38, r: 14, b: 42, l: 48 },
      }),
    };
  }, [activeComparison, is2D, safeFrame, currentTime, coordinates, temperature_field, spaceU, timeU, tempU]);

  const activeAssessment = metadata.validation_assessment ?? null;
  const compareAssessment = activeComparison?.validation_assessment ?? null;

  const handleExportJson = () => {
    const exportBundle = {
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
      validation_assessment: activeAssessment,
      results,
      comparison: activeComparison,
      comparison_validation_assessment: compareAssessment,
    };
    downloadBlob(
      `thermosim_${metadata.case_id}_${results.simulation_id}.json`,
      JSON.stringify(exportBundle, null, 2),
      "application/json",
    );
  };

  const handleExportFrameCsv = () => {
    const { filename, content } = buildFrameCsvContent(results, activeComparison, safeFrame);
    downloadBlob(filename, content, "text/csv");
  };

  return (
    <div className="space-y-5">
      {/* Header Summary & Validation Banner */}
      <section className="rounded-lg border border-slate-800 bg-[#0f1726] p-4">
        <div className="flex flex-col justify-between gap-3 lg:flex-row lg:items-center">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="mono-num text-base font-semibold text-cyan-300">{metadata.case_id}</h1>
              <span className="rounded border border-slate-700 bg-slate-800 px-2 py-0.5 text-[11px] text-slate-200">
                {prediction_provenance.source_label}
              </span>
              <span
                data-testid="overall-validation-badge"
                className={`rounded border px-2 py-0.5 text-[11px] font-medium ${overallBadgeStyle(
                  activeAssessment?.overall_status ?? "insufficient_evidence",
                )}`}
              >
                {activeAssessment?.overall_label ?? metadata.validation_disclaimer ?? "Insufficient Validation Evidence"}
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-400">
              {activeAssessment?.historical_vs_live_note ?? metadata.validation_disclaimer} &bull; Sim ID:{" "}
              <span className="mono-num text-slate-300">{results.simulation_id}</span> &bull; Device:{" "}
              <span className="mono-num text-slate-300">{metadata.compute_device}</span> &bull; Elapsed:{" "}
              <span className="mono-num text-slate-300">{execution_timing.total_elapsed_s.toFixed(3)} s</span>
              {temperature_field.downsampled && temperature_field.original_shape && (
                <>
                  {" "}
                  &bull;{" "}
                  <span className="text-amber-300">
                    Preview strides (t={temperature_field.t_stride}, x={temperature_field.spatial_stride}) of{" "}
                    {temperature_field.original_shape.join("x")} full evaluation
                  </span>
                </>
              )}
            </p>
          </div>

          <div role="tablist" aria-label="Results view modes" className="flex flex-wrap gap-1.5">
            {(
              [
                ["field", "Heatmap & Animation"],
                ["charts", "Scientific Charts"],
                ["compare", "PINN vs Reference"],
                ["provenance", "Metadata & Export"],
              ] as [VizSubTab, string][]
            ).map(([id, label]) => (
              <button
                key={id}
                role="tab"
                type="button"
                aria-selected={subTab === id}
                onClick={() => setSubTab(id)}
                className={`rounded border px-3 py-1.5 text-xs font-medium transition-colors ${
                  subTab === id
                    ? "border-cyan-500/50 bg-cyan-500/15 text-cyan-200"
                    : "border-slate-700 bg-[#080d17] text-slate-300 hover:border-slate-600"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {activeAssessment && (
          <div data-testid="validation-assessment-panel" className="mt-3 border-t border-slate-800 pt-3">
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 xl:grid-cols-8">
              {(
                [
                  ["Model Validation", activeAssessment.model_validation],
                  ["Initial Condition", activeAssessment.initial_condition_compliance],
                  ["Boundary Condition", activeAssessment.boundary_condition_compliance],
                  ["PDE Residual", activeAssessment.pde_residual_compliance],
                  ["Energy Conservation", activeAssessment.energy_conservation_compliance],
                  ["Ref Comparison", activeAssessment.reference_comparison_quality],
                  ["Configuration", activeAssessment.configuration_validity],
                  ["Execution", activeAssessment.execution_status],
                ] as [string, ValidationAxisStatus][]
              ).map(([title, axis]) => (
                <div
                  key={title}
                  title={axis.summary}
                  className={`rounded border px-2.5 py-1.5 text-[11px] ${axisBadgeStyle(axis.status)}`}
                >
                  <div className="text-[10px] opacity-80">{title}</div>
                  <div className="truncate font-semibold">{axis.label}</div>
                </div>
              ))}
            </div>
            {activeAssessment.disclosed_limitations.length > 0 && (
              <ul className="mt-2 list-disc space-y-0.5 pl-4 text-[11px] text-amber-200/90">
                {activeAssessment.disclosed_limitations.map((lim) => (
                  <li key={lim}>{lim}</li>
                ))}
              </ul>
            )}
          </div>
        )}
      </section>

      {/* Shared Time Propagation Bar (visible on Field, Charts, Compare) */}
      {subTab !== "provenance" && (
        <section
          aria-label="Heat propagation animation controls"
          className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-slate-800 bg-[#0f1726] px-4 py-3"
        >
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setIsPlaying((p) => !p)}
              aria-label={isPlaying ? "Pause animation" : "Play animation"}
              className="inline-flex items-center gap-1.5 rounded border border-cyan-500/50 bg-cyan-500/15 px-3 py-1.5 text-xs font-medium text-cyan-100 hover:bg-cyan-500/25"
            >
              {isPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
              <span>{isPlaying ? "Pause" : "Play"}</span>
            </button>
            <button
              type="button"
              aria-label="Previous time frame"
              onClick={() => {
                setIsPlaying(false);
                setFrameIdx((prev) => (prev - 1 + nt) % nt);
              }}
              className="rounded border border-slate-700 bg-[#080d17] p-1.5 text-slate-300 hover:border-slate-500"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <button
              type="button"
              aria-label="Next time frame"
              onClick={() => {
                setIsPlaying(false);
                setFrameIdx((prev) => (prev + 1) % nt);
              }}
              className="rounded border border-slate-700 bg-[#080d17] p-1.5 text-slate-300 hover:border-slate-500"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
            <button
              type="button"
              aria-label="Reset timeline"
              onClick={() => {
                setIsPlaying(false);
                setFrameIdx(0);
              }}
              className="rounded border border-slate-700 bg-[#080d17] p-1.5 text-slate-300 hover:border-slate-500"
            >
              <RotateCcw className="h-4 w-4" />
            </button>
          </div>

          <div className="flex min-w-[220px] flex-1 items-center gap-3">
            <label htmlFor="timeline-slider" className="sr-only">
              Simulation time step slider
            </label>
            <input
              id="timeline-slider"
              type="range"
              min={0}
              max={Math.max(0, nt - 1)}
              value={safeFrame}
              onChange={(e) => {
                setIsPlaying(false);
                setFrameIdx(Number(e.target.value));
              }}
              className="h-1.5 w-full cursor-pointer accent-cyan-400"
            />
          </div>

          <div className="flex flex-wrap items-center gap-3 text-xs">
            <div className="mono-num text-slate-200">
              t = <span className="text-cyan-300">{currentTime.toFixed(2)}</span> / {metadata.time_interval.t_max} {timeU}{" "}
              <span className="text-slate-500">
                (frame {safeFrame + 1}/{nt})
              </span>
            </div>
            <label className="flex items-center gap-1.5 text-slate-400">
              <span>Speed:</span>
              <select
                aria-label="Animation speed"
                value={speedMult}
                onChange={(e) => setSpeedMult(Number(e.target.value))}
                className="mono-num rounded border border-slate-700 bg-[#080d17] px-2 py-1 text-xs text-slate-200"
              >
                <option value={0.5}>0.5x</option>
                <option value={1}>1x</option>
                <option value={2}>2x</option>
                <option value={4}>4x</option>
              </select>
            </label>
            {is2D && subTab === "field" && (
              <button
                type="button"
                onClick={() => setView3D((v) => !v)}
                className="rounded border border-slate-700 bg-[#080d17] px-2.5 py-1 text-xs text-slate-200 hover:border-cyan-500/50"
              >
                {view3D ? "Switch to 2D Heatmap" : "Switch to 3D Surface"}
              </button>
            )}
          </div>
        </section>
      )}

      {/* TAB 1: Field Heatmap & Animation */}
      {subTab === "field" && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded border border-slate-800 bg-[#0f1726] p-3">
              <div className="text-[11px] text-slate-400">Frame Min T</div>
              <div className="mono-num mt-1 text-sm font-semibold text-cyan-300">
                {currentFrameStats.min.toFixed(2)} {tempU}
              </div>
            </div>
            <div className="rounded border border-slate-800 bg-[#0f1726] p-3">
              <div className="text-[11px] text-slate-400">Frame Max T</div>
              <div className="mono-num mt-1 text-sm font-semibold text-amber-300">
                {currentFrameStats.max.toFixed(2)} {tempU}
              </div>
            </div>
            <div className="rounded border border-slate-800 bg-[#0f1726] p-3">
              <div className="text-[11px] text-slate-400">Center Probe T</div>
              <div className="mono-num mt-1 text-sm font-semibold text-slate-100">
                {currentFrameStats.center.toFixed(2)} {tempU}
              </div>
            </div>
            <div className="rounded border border-slate-800 bg-[#0f1726] p-3">
              <div className="text-[11px] text-slate-400">Energy Imbalance max eps_E</div>
              <div className="mono-num mt-1 text-sm font-semibold text-emerald-300">
                {(energy_metrics.max_imbalance * 100).toFixed(3)}%
              </div>
            </div>
          </div>

          <div className={`grid gap-4 ${!is2D ? "lg:grid-cols-2" : "grid-cols-1"}`}>
            <div className="rounded-lg border border-slate-800 bg-[#0f1726] p-3">
              <PlotlyChart
                testId="primary-temperature-plot"
                data={mainPlot.primaryData}
                layout={mainPlot.primaryLayout}
                className={is2D ? "h-[460px] w-full" : "h-[380px] w-full"}
              />
            </div>
            {!is2D && mainPlot.spaceTimeData && mainPlot.spaceTimeLayout && (
              <div className="rounded-lg border border-slate-800 bg-[#0f1726] p-3">
                <PlotlyChart
                  testId="spacetime-1d-heatmap"
                  data={mainPlot.spaceTimeData}
                  layout={mainPlot.spaceTimeLayout}
                  className="h-[380px] w-full"
                />
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: Scientific Charts */}
      {subTab === "charts" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {/* 1. Temperature vs Time */}
          <div className="rounded-lg border border-slate-800 bg-[#0f1726] p-3">
            <PlotlyChart
              testId="temp-vs-time-chart"
              data={[
                { type: "scatter", mode: "lines", name: "Domain Max T", x: coordinates.t, y: tempEvolution.maxs, line: { color: "#f59e0b", width: 2 } },
                { type: "scatter", mode: "lines", name: "Center Probe T", x: coordinates.t, y: tempEvolution.centers, line: { color: "#38bdf8", width: 2.2 } },
                { type: "scatter", mode: "lines", name: "Domain Min T", x: coordinates.t, y: tempEvolution.mins, line: { color: "#64748b", width: 1.8, dash: "dot" } },
              ]}
              layout={{
                title: { text: "Temperature Evolution T(t)", font: { size: 13 } },
                xaxis: { title: `t [${timeU}]`, gridcolor: "#1e293b" },
                yaxis: { title: `Temperature [${tempU}]`, gridcolor: "#1e293b" },
                legend: { orientation: "h", y: -0.2 },
                shapes: [
                  {
                    type: "line",
                    x0: currentTime,
                    x1: currentTime,
                    y0: temperature_field.temperature_min,
                    y1: temperature_field.temperature_max,
                    line: { color: "#94a3b8", width: 1, dash: "dash" },
                  },
                ],
              }}
            />
          </div>

          {/* 2. Spatial Slices */}
          <div className="rounded-lg border border-slate-800 bg-[#0f1726] p-3">
            {is2D && coordinates.y ? (
              <>
                <div className="mb-2 flex flex-wrap items-center gap-4 px-2 text-xs text-slate-300">
                  <label className="flex items-center gap-2">
                    <span>y-slice ({coordinates.y[Math.min(ySliceIdx, ny - 1)]?.toFixed(3)} {spaceU}):</span>
                    <input
                      type="range"
                      min={0}
                      max={Math.max(0, ny - 1)}
                      value={Math.min(ySliceIdx, Math.max(0, ny - 1))}
                      onChange={(e) => setYSliceIdx(Number(e.target.value))}
                      className="accent-cyan-400"
                    />
                  </label>
                  <label className="flex items-center gap-2">
                    <span>x-slice ({coordinates.x[Math.min(xSliceIdx, nx - 1)]?.toFixed(3)} {spaceU}):</span>
                    <input
                      type="range"
                      min={0}
                      max={Math.max(0, nx - 1)}
                      value={Math.min(xSliceIdx, Math.max(0, nx - 1))}
                      onChange={(e) => setXSliceIdx(Number(e.target.value))}
                      className="accent-amber-400"
                    />
                  </label>
                </div>
                <PlotlyChart
                  testId="spatial-slice-chart"
                  className="h-[325px] w-full"
                  data={[
                    {
                      type: "scatter",
                      mode: "lines",
                      name: `T(x, y=${coordinates.y[Math.min(ySliceIdx, ny - 1)]?.toFixed(3)}${spaceU})`,
                      x: coordinates.x,
                      y: (temperature_field.data as number[][][])[safeFrame].map(
                        (col) => col[Math.min(ySliceIdx, Math.max(0, ny - 1))],
                      ),
                      line: { color: "#38bdf8", width: 2.2 },
                    },
                    {
                      type: "scatter",
                      mode: "lines",
                      name: `T(x=${coordinates.x[Math.min(xSliceIdx, nx - 1)]?.toFixed(3)}${spaceU}, y)`,
                      x: coordinates.y,
                      y: (temperature_field.data as number[][][])[safeFrame][Math.min(xSliceIdx, Math.max(0, nx - 1))],
                      line: { color: "#f59e0b", width: 2 },
                    },
                  ]}
                  layout={{
                    title: { text: `2D Line-Cut Profiles (t = ${currentTime.toFixed(2)} ${timeU})`, font: { size: 13 } },
                    xaxis: { title: `Coordinate [${spaceU}]`, gridcolor: "#1e293b" },
                    yaxis: { title: `Temperature [${tempU}]`, gridcolor: "#1e293b" },
                    legend: { orientation: "h", y: -0.22 },
                  }}
                />
              </>
            ) : (
              <PlotlyChart
                testId="spatial-slice-chart"
                data={mainPlot.primaryData}
                layout={mainPlot.primaryLayout}
              />
            )}
          </div>

          {/* 3. First-Law Energy Conservation */}
          <div className="rounded-lg border border-slate-800 bg-[#0f1726] p-3">
            <PlotlyChart
              testId="energy-conservation-chart"
              data={[
                {
                  type: "scatter",
                  mode: "lines",
                  name: "Stored Energy Delta U [J]",
                  x: coordinates.t.slice(coordinates.t.length - energy_metrics.delta_U_J.length),
                  y: energy_metrics.delta_U_J,
                  line: { color: "#38bdf8", width: 2.2 },
                },
                {
                  type: "scatter",
                  mode: "lines",
                  name: "Net Boundary Heat Q_bdry [J]",
                  x: coordinates.t.slice(coordinates.t.length - energy_metrics.Q_bdry_net_J.length),
                  y: energy_metrics.Q_bdry_net_J,
                  line: { color: "#10b981", width: 2, dash: "dash" },
                },
              ]}
              layout={{
                title: { text: `First-Law Energy Balance (${energy_metrics.window_note})`, font: { size: 12 } },
                xaxis: { title: `t [${timeU}]`, gridcolor: "#1e293b" },
                yaxis: { title: "Energy [J]", gridcolor: "#1e293b" },
                legend: { orientation: "h", y: -0.22 },
              }}
            />
          </div>

          {/* 4. Energy Imbalance Ratio & Boundary Flux Mismatch */}
          <div className="rounded-lg border border-slate-800 bg-[#0f1726] p-3">
            {energy_metrics.boundary_flux_mismatch ? (
              <PlotlyChart
                testId="boundary-flux-chart"
                data={[
                  {
                    type: "bar",
                    name: "Boundary Flux RMSE",
                    x: Object.keys(energy_metrics.boundary_flux_mismatch),
                    y: Object.values(energy_metrics.boundary_flux_mismatch),
                    marker: { color: "#38bdf8" },
                  },
                ]}
                layout={{
                  title: { text: "Boundary Flux Residual RMSE by Face", font: { size: 13 } },
                  xaxis: { title: "Boundary Face", gridcolor: "#1e293b" },
                  yaxis: {
                    title: is2D ? "Flux RMSE [W/m or K/m]" : "Flux RMSE [W/m^2 or K/m]",
                    gridcolor: "#1e293b",
                  },
                }}
              />
            ) : (
              <PlotlyChart
                testId="energy-imbalance-chart"
                data={[
                  {
                    type: "scatter",
                    mode: "lines",
                    name: "Imbalance Ratio eps_E(t)",
                    x: coordinates.t.slice(coordinates.t.length - energy_metrics.imbalance_ratio.length),
                    y: energy_metrics.imbalance_ratio.map((v) => v * 100),
                    line: { color: "#10b981", width: 2 },
                  },
                ]}
                layout={{
                  title: { text: "Energy Imbalance eps_E(t) [%] (Autograd Flux N/A for Reference)", font: { size: 12 } },
                  xaxis: { title: `t [${timeU}]`, gridcolor: "#1e293b" },
                  yaxis: { title: "Imbalance [%]", gridcolor: "#1e293b" },
                }}
              />
            )}
          </div>
        </div>
      )}

      {/* TAB 3: PINN vs Reference Comparison */}
      {subTab === "compare" && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-800 bg-[#0f1726] p-4">
            <div className="text-xs text-slate-300">
              Compare current simulation against exact analytical solution (where defined) or sparse Crank&ndash;Nicolson FDM
              on the identical coordinate grid.
            </div>
            <div className="flex items-center gap-2.5">
              <label htmlFor="cmp-solver" className="text-xs text-slate-400">
                Reference Solver:
              </label>
              <select
                id="cmp-solver"
                value={compareSolver}
                onChange={(e) => setCompareSolver(e.target.value as ReferenceSolverChoice)}
                className="rounded border border-slate-700 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-100"
              >
                <option value="auto">Auto</option>
                <option value="crank_nicolson">Crank&ndash;Nicolson FDM</option>
                <option value="analytical" disabled={!metadata.is_canonical || metadata.case_id === "Case-2B"}>
                  Analytical Series
                </option>
              </select>
              <button
                type="button"
                disabled={isComparing}
                onClick={() => onRunComparison(compareSolver)}
                className="inline-flex items-center gap-2 rounded border border-cyan-500/50 bg-cyan-500/15 px-3 py-1.5 text-xs font-medium text-cyan-100 hover:bg-cyan-500/25 disabled:opacity-50"
              >
                <GitCompare className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{isComparing ? "Comparing..." : "Run Reference Comparison"}</span>
              </button>
            </div>
          </div>

          {!activeComparison ? (
            <div className="rounded-lg border border-dashed border-slate-700 bg-[#0b1220] px-4 py-10 text-center text-xs text-slate-400">
              Click <strong>Run Reference Comparison</strong> above to compute pointwise errors ($L_2$, RMSE, MAE,
              $L_\infty$), energy comparison, and side-by-side error heatmaps from the backend.
            </div>
          ) : (
            <div className="space-y-4">
              {/* Metrics Row */}
              <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
                <div className="rounded border border-slate-800 bg-[#0f1726] p-3">
                  <div className="text-[11px] text-slate-400">Relative L2 (Delta T)</div>
                  <div className="mono-num mt-1 text-sm font-semibold text-cyan-300">
                    {(activeComparison.metrics.relative_l2_delta_t * 100).toFixed(4)}%
                  </div>
                </div>
                <div className="rounded border border-slate-800 bg-[#0f1726] p-3">
                  <div className="text-[11px] text-slate-400">RMSE</div>
                  <div className="mono-num mt-1 text-sm font-semibold text-slate-100">
                    {activeComparison.metrics.rmse.toFixed(4)} {activeComparison.metrics.units}
                  </div>
                </div>
                <div className="rounded border border-slate-800 bg-[#0f1726] p-3">
                  <div className="text-[11px] text-slate-400">MAE</div>
                  <div className="mono-num mt-1 text-sm font-semibold text-slate-100">
                    {activeComparison.metrics.mae.toFixed(4)} {activeComparison.metrics.units}
                  </div>
                </div>
                <div className="rounded border border-slate-800 bg-[#0f1726] p-3">
                  <div className="text-[11px] text-slate-400">Max Abs Error L_inf</div>
                  <div className="mono-num mt-1 text-sm font-semibold text-amber-300">
                    {activeComparison.metrics.l_inf.toFixed(3)} {activeComparison.metrics.units}
                  </div>
                </div>
                <div className="rounded border border-slate-800 bg-[#0f1726] p-3">
                  <div className="text-[11px] text-slate-400">Energy Imbalance (Prim / Ref)</div>
                  <div className="mono-num mt-1 text-xs font-semibold text-emerald-300">
                    {(activeComparison.energy_comparison.primary_max_imbalance * 100).toFixed(3)}% /{" "}
                    {(activeComparison.energy_comparison.reference_max_imbalance * 100).toFixed(3)}%
                  </div>
                </div>
                <div className="rounded border border-slate-800 bg-[#0f1726] p-3">
                  <div className="text-[11px] text-slate-400">Final Delta U Rel Diff</div>
                  <div className="mono-num mt-1 text-sm font-semibold text-slate-200">
                    {activeComparison.energy_comparison.delta_u_rel_diff_at_final !== null
                      ? `${(activeComparison.energy_comparison.delta_u_rel_diff_at_final * 100).toFixed(3)}%`
                      : "N/A (Adiabatic ~0)"}
                  </div>
                </div>
              </div>

              {/* Reference Source & Limitations */}
              <div className="rounded-md border border-slate-800 bg-[#0b1220] p-3 text-xs text-slate-300 space-y-2">
                {compareAssessment && (
                  <div
                    data-testid="comparison-scope-assessment"
                    className={`rounded border px-3 py-2 text-[11px] ${axisBadgeStyle(
                      compareAssessment.reference_comparison_quality.status,
                    )}`}
                  >
                    <span className="font-semibold">
                      Comparison-Scope Assessment ({compareAssessment.reference_comparison_quality.label}):
                    </span>{" "}
                    {compareAssessment.reference_comparison_quality.summary}
                  </div>
                )}
                <div>
                  <span className="font-semibold text-cyan-300">
                    {activeComparison.reference_config.reference_kind === "coarse_on_grid_cn" ||
                    activeComparison.reference_config.reference_kind === "non_authoritative_high_nt_cn" ||
                    activeComparison.reference_config.reference_kind === "unsupported_high_nt"
                      ? "Non-Authoritative Comparison Reference:"
                      : "Authoritative Comparison Reference:"}
                  </span>{" "}
                  {activeComparison.reference_method}{" "}
                  <span className="mono-num text-slate-400">
                    (eval_grid={activeComparison.reference_config.nx}
                    {activeComparison.reference_config.ny ? `x${activeComparison.reference_config.ny}` : ""}x
                    {activeComparison.reference_config.nt}
                    {activeComparison.reference_config.ref_solve_nt
                      ? `, solve_grid=${activeComparison.reference_config.ref_solve_nx}x${
                          activeComparison.reference_config.ref_solve_ny ? `${activeComparison.reference_config.ref_solve_ny}x` : ""
                        }${activeComparison.reference_config.ref_solve_nt} dt=${activeComparison.reference_config.ref_solve_dt}s`
                      : ""}
                    , interp={activeComparison.reference_config.interpolation_method ?? "exact"}, rannacher=
                    {String(activeComparison.reference_config.rannacher_startup)})
                  </span>
                </div>

                {activeComparison.coarse_reference_comparison && (
                  <div
                    data-testid="coarse-vs-validated-panel"
                    className="rounded border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-[11px] text-amber-200"
                  >
                    <span className="font-semibold">Coarse On-Grid Reference Comparison (Discretization Warning):</span>{" "}
                    Solving CN strictly on {String(activeComparison.coarse_reference_comparison.reference_config.nx)}x
                    {String(activeComparison.coarse_reference_comparison.reference_config.ny)}x
                    {String(activeComparison.coarse_reference_comparison.reference_config.nt)} (dt=
                    {Number(activeComparison.coarse_reference_comparison.reference_config.dt).toFixed(1)}s) gives Rel L2 ={" "}
                    <span className="mono-num font-semibold">
                      {(activeComparison.coarse_reference_comparison.metrics.relative_l2_delta_t * 100).toFixed(4)}%
                    </span>{" "}
                    (L_inf={activeComparison.coarse_reference_comparison.metrics.l_inf.toFixed(3)}{" "}
                    {activeComparison.coarse_reference_comparison.metrics.units}) — differing by{" "}
                    <span className="mono-num">
                      {((activeComparison.coarse_reference_comparison.discretization_gap_rel_l2 ?? 0) * 100).toFixed(4)} pp
                    </span>{" "}
                    due to coarse CN temporal/spatial truncation error.
                  </div>
                )}

                {activeComparison.canonical_validation_baseline && (
                  <div
                    data-testid="canonical-baseline-panel"
                    className="rounded border border-slate-700 bg-[#080d17] px-3 py-2 text-[11px] text-slate-300"
                  >
                    <span className="font-semibold text-cyan-200">
                      {activeComparison.canonical_validation_baseline.label}:
                    </span>{" "}
                    grid={activeComparison.canonical_validation_baseline.validated_grid}, Rel L2=
                    {activeComparison.canonical_validation_baseline.relative_l2_delta_t !== null &&
                    activeComparison.canonical_validation_baseline.relative_l2_delta_t !== undefined
                      ? `${(activeComparison.canonical_validation_baseline.relative_l2_delta_t * 100).toFixed(4)}%`
                      : "N/A"}
                    , L_inf={activeComparison.canonical_validation_baseline.l_inf?.toFixed(3) ?? "N/A"} {tempU}, Nt=401 eps_E=
                    {activeComparison.canonical_validation_baseline.converged_eps_e_nt401 !== null &&
                    activeComparison.canonical_validation_baseline.converged_eps_e_nt401 !== undefined
                      ? `${(activeComparison.canonical_validation_baseline.converged_eps_e_nt401 * 100).toFixed(3)}%`
                      : "N/A"}
                  </div>
                )}

                {activeComparison.limitations.length > 0 && (
                  <ul className="list-disc space-y-0.5 pl-4 text-amber-200/90">
                    {activeComparison.limitations.map((lim) => (
                      <li key={lim}>{lim}</li>
                    ))}
                  </ul>
                )}
              </div>

              {/* Side-by-Side Plots */}
              {comparePlots &&
                (comparePlots.is2D ? (
                  <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
                    <div className="rounded-lg border border-slate-800 bg-[#0f1726] p-2">
                      <PlotlyChart
                        testId="compare-primary-heatmap"
                        className="h-[340px] w-full"
                        data={comparePlots.primData}
                        layout={comparePlots.sharedLayout(`Primary (t=${currentTime.toFixed(1)}${timeU})`)}
                      />
                    </div>
                    <div className="rounded-lg border border-slate-800 bg-[#0f1726] p-2">
                      <PlotlyChart
                        testId="compare-reference-heatmap"
                        className="h-[340px] w-full"
                        data={comparePlots.refData}
                        layout={comparePlots.sharedLayout(`Reference (t=${currentTime.toFixed(1)}${timeU})`)}
                      />
                    </div>
                    <div className="rounded-lg border border-slate-800 bg-[#0f1726] p-2">
                      <PlotlyChart
                        testId="compare-error-heatmap"
                        className="h-[340px] w-full"
                        data={comparePlots.errData}
                        layout={comparePlots.sharedLayout(`Absolute Error |dT| [${tempU}]`)}
                      />
                    </div>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                    <div className="rounded-lg border border-slate-800 bg-[#0f1726] p-3">
                      <PlotlyChart
                        testId="compare-1d-overlay"
                        data={comparePlots.overlayData}
                        layout={comparePlots.overlayLayout}
                      />
                    </div>
                    <div className="rounded-lg border border-slate-800 bg-[#0f1726] p-3">
                      <PlotlyChart
                        testId="compare-error-heatmap"
                        data={comparePlots.errData}
                        layout={comparePlots.errLayout}
                      />
                    </div>
                  </div>
                ))}
            </div>
          )}
        </div>
      )}

      {/* TAB 4: Metadata, Provenance & Export */}
      {subTab === "provenance" && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-800 bg-[#0f1726] p-4">
            <div className="text-xs text-slate-300">
              Export backend-verified results and exact scientific provenance metadata.
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={handleExportFrameCsv}
                className="inline-flex items-center gap-1.5 rounded border border-slate-700 bg-[#080d17] px-3 py-1.5 text-xs text-slate-200 hover:border-cyan-500/50"
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Export Frame {safeFrame + 1} CSV</span>
              </button>
              <button
                type="button"
                onClick={handleExportJson}
                className="inline-flex items-center gap-1.5 rounded border border-cyan-500/50 bg-cyan-500/15 px-3 py-1.5 text-xs font-medium text-cyan-100 hover:bg-cyan-500/25"
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Export Full JSON</span>
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-lg border border-slate-800 bg-[#0f1726] p-4">
              <h2 className="text-sm font-semibold text-slate-100">Model &amp; Compute Provenance</h2>
              <dl className="mono-num mt-3 space-y-2 text-xs">
                <div className="flex justify-between gap-4 border-b border-slate-800/80 pb-1.5">
                  <dt className="text-slate-400">Simulation ID</dt>
                  <dd className="text-cyan-300">{results.simulation_id}</dd>
                </div>
                <div className="flex justify-between gap-4 border-b border-slate-800/80 pb-1.5">
                  <dt className="text-slate-400">Execution Mode</dt>
                  <dd className="text-slate-200">{metadata.execution_mode}</dd>
                </div>
                <div className="flex justify-between gap-4 border-b border-slate-800/80 pb-1.5">
                  <dt className="text-slate-400">Model Architecture</dt>
                  <dd className="text-slate-200">{metadata.model_type ?? "N/A (Reference Solver)"}</dd>
                </div>
                <div className="flex justify-between gap-4 border-b border-slate-800/80 pb-1.5">
                  <dt className="text-slate-400">Checkpoint SHA-256</dt>
                  <dd className="truncate text-slate-200">
                    {metadata.checkpoint_identity?.checkpoint_sha256 ?? "N/A"}
                  </dd>
                </div>
                <div className="flex justify-between gap-4 border-b border-slate-800/80 pb-1.5">
                  <dt className="text-slate-400">Compute Device / TF32</dt>
                  <dd className="text-slate-200">
                    {metadata.compute_device} / allow_tf32={String(metadata.allow_tf32)}
                  </dd>
                </div>
                <div className="flex justify-between gap-4 border-b border-slate-800/80 pb-1.5">
                  <dt className="text-slate-400">Total / Solve / Load / Audit</dt>
                  <dd className="text-slate-200">
                    {execution_timing.total_elapsed_s}s / {execution_timing.inference_or_solve_elapsed_s}s /{" "}
                    {execution_timing.model_load_elapsed_s}s / {execution_timing.energy_audit_elapsed_s}s
                  </dd>
                </div>
              </dl>
            </div>

            <div className="rounded-lg border border-slate-800 bg-[#0f1726] p-4">
              <h2 className="text-sm font-semibold text-slate-100">Physical Configuration &amp; §3.5 Metadata</h2>
              <dl className="mono-num mt-3 space-y-2 text-xs">
                <div className="flex justify-between gap-4 border-b border-slate-800/80 pb-1.5">
                  <dt className="text-slate-400">Governing Equation</dt>
                  <dd className="text-slate-200">{metadata.governing_equation}</dd>
                </div>
                <div className="flex justify-between gap-4 border-b border-slate-800/80 pb-1.5">
                  <dt className="text-slate-400">Material</dt>
                  <dd className="text-slate-200">
                    {metadata.material.name} (k={metadata.material.k}, rho={metadata.material.rho}, cp=
                    {metadata.material.cp})
                  </dd>
                </div>
                <div className="flex justify-between gap-4 border-b border-slate-800/80 pb-1.5">
                  <dt className="text-slate-400">Geometry</dt>
                  <dd className="text-slate-200">
                    Lx={metadata.geometry.Lx} {metadata.geometry.units}
                    {metadata.geometry.Ly ? `, Ly=${metadata.geometry.Ly} ${metadata.geometry.units}` : ""}
                  </dd>
                </div>
                <div className="flex justify-between gap-4 border-b border-slate-800/80 pb-1.5">
                  <dt className="text-slate-400">Resolution</dt>
                  <dd className="text-slate-200">
                    nx={metadata.resolution.nx}
                    {metadata.resolution.ny ? `, ny=${metadata.resolution.ny}` : ""}, nt={metadata.resolution.nt} (
                    {metadata.resolution.total_points.toLocaleString()} pts)
                  </dd>
                </div>
                <div className="flex justify-between gap-4 border-b border-slate-800/80 pb-1.5">
                  <dt className="text-slate-400">Initial Condition Range</dt>
                  <dd className="text-slate-200">
                    [{metadata.initial_conditions.min.toFixed(2)}, {metadata.initial_conditions.max.toFixed(2)}]{" "}
                    {metadata.initial_conditions.units}
                  </dd>
                </div>
                <div className="flex justify-between gap-4 pb-1.5">
                  <dt className="text-slate-400">Validation Status</dt>
                  <dd className={metadata.scientifically_validated ? "text-cyan-300" : "text-amber-300"}>
                    {activeAssessment?.overall_label ?? String(metadata.scientifically_validated)}
                  </dd>
                </div>
              </dl>
            </div>
          </div>

          {(metadata.metric_definitions || metadata.numerical_tolerances) && (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              {metadata.metric_definitions && (
                <div className="rounded-lg border border-slate-800 bg-[#0f1726] p-4">
                  <h2 className="text-sm font-semibold text-slate-100">Evaluation Metric Definitions</h2>
                  <dl className="mt-2.5 space-y-1.5 text-xs">
                    {Object.entries(metadata.metric_definitions).map(([k, v]) => (
                      <div key={k} className="border-b border-slate-800/70 pb-1">
                        <dt className="mono-num text-cyan-300">{k}</dt>
                        <dd className="text-slate-400">{v}</dd>
                      </div>
                    ))}
                  </dl>
                </div>
              )}
              {metadata.numerical_tolerances && (
                <div className="rounded-lg border border-slate-800 bg-[#0f1726] p-4">
                  <h2 className="text-sm font-semibold text-slate-100">Canonical Acceptance Thresholds</h2>
                  <pre className="mono-num mt-2.5 overflow-x-auto rounded bg-[#080d17] p-3 text-xs text-slate-200">
                    {JSON.stringify(metadata.numerical_tolerances, null, 2)}
                  </pre>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
