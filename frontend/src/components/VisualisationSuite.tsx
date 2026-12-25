import { useEffect, useMemo, useState } from "react";
import type {
  CompareResponse,
  ReferenceSolverChoice,
  SimulationResultsResponse,
  ThemeMode,
  ThermalColormap,
} from "../types/api";
import {
  get1DFrameSlice,
  get1DSpaceTimeRows,
  get2DFrameTransposed,
  get2DXRow,
  get2DYColumn,
} from "../utils/binaryTransport";
import {
  buildEnergyTimeAxis,
  classifyBoundaryFluxMismatch,
  computeFrameEvolution,
  THERMAL_COLORSCALES,
} from "../utils/fieldAnalytics";
import { deviceLabel } from "../utils/formatting";
import { getPlotlyPalette } from "../utils/theme";
import { badgeStyleForTone, overallTone } from "../utils/validationStyles";
import { ComparisonPanel } from "./ComparisonPanel";
import { PanelErrorBoundary } from "./PanelErrorBoundary";
import { PlotlyChart } from "./PlotlyChart";
import { ProvenancePanel } from "./ProvenancePanel";
import { SimulationTimelineBar } from "./SimulationTimelineBar";
import { ValidationAssessmentPanel } from "./ValidationAssessmentPanel";

interface VisualisationSuiteProps {
  results: SimulationResultsResponse;
  comparison: CompareResponse | null;
  isComparing: boolean;
  theme: ThemeMode;
  onRunComparison: (solver: ReferenceSolverChoice) => void;
  /** Why a comparison cannot run, or null/undefined when it can. */
  compareBlocked?: string | null;
  onLoadFullResolution?: (simId: string) => void;
}

type VizSubTab = "field" | "charts" | "compare" | "provenance";

export function VisualisationSuite({
  results,
  comparison,
  isComparing,
  theme,
  onRunComparison,
  compareBlocked,
  onLoadFullResolution,
}: VisualisationSuiteProps) {
  const [subTab, setSubTab] = useState<VizSubTab>("field");
  const [frameIdx, setFrameIdx] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [speedMult, setSpeedMult] = useState(1);
  const [view3D, setView3D] = useState(false);
  const [colormap, setColormap] = useState<ThermalColormap>("inferno");

  const { coordinates, temperature_field, energy_metrics, execution_timing, metadata, prediction_provenance } = results;
  const activeAssessment = metadata.validation_assessment ?? null;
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
  const isDimlessResult = timeU === "dimensionless" || tempU === "dimensionless";
  const energyUnit = isDimlessResult ? "dimensionless" : "J";
  const fluxUnit = isDimlessResult ? "dimensionless" : "W/m²";
  const palette = useMemo(() => getPlotlyPalette(theme), [theme]);
  const boundaryFluxAvailability = useMemo(
    () => classifyBoundaryFluxMismatch(energy_metrics.boundary_flux_mismatch),
    [energy_metrics.boundary_flux_mismatch],
  );
  const energyFallbackTitle =
    boundaryFluxAvailability.status === "invalid"
      ? "Energy Imbalance ε_E(t) [%] (Boundary Flux Residual Non-Finite/Invalid)"
      : prediction_provenance.is_prediction
        ? "Energy Imbalance ε_E(t) [%] (No Neumann/Robin Flux Faces)"
        : "Energy Imbalance ε_E(t) [%] (Autograd Flux N/A for Reference)";

  const energyTimeAxis = useMemo(
    () =>
      buildEnergyTimeAxis(
        metadata.time_interval.t_min,
        metadata.time_interval.t_max,
        metadata.resolution.nt,
        energy_metrics.delta_U_J.length,
      ),
    [metadata.time_interval.t_min, metadata.time_interval.t_max, metadata.resolution.nt, energy_metrics.delta_U_J.length],
  );

  const fieldSrc = temperature_field.packed ?? temperature_field.data;
  const tempEvolution = useMemo(
    () => computeFrameEvolution(fieldSrc, is2D, nx, ny),
    [fieldSrc, is2D, nx, ny],
  );

  const currentFrameStats = {
    min: tempEvolution.mins[safeFrame] ?? temperature_field.temperature_min,
    max: tempEvolution.maxs[safeFrame] ?? temperature_field.temperature_max,
    center: tempEvolution.centers[safeFrame] ?? 0,
  };

  const mainPlot = useMemo(() => {
    const tLabel = `t = ${currentTime.toFixed(2)} ${timeU}`;
    const lut = THERMAL_COLORSCALES[colormap];
    if (!is2D) {
      const f1d = get1DFrameSlice(fieldSrc, safeFrame);
      const fInit = get1DFrameSlice(fieldSrc, 0);
      return {
        primaryData: [
          {
            type: "scatter",
            mode: "lines",
            name: `T(x, ${tLabel})`,
            x: coordinates.x,
            y: f1d,
            line: { color: palette.linePrimary, width: 2.5 },
          },
          {
            type: "scatter",
            mode: "lines",
            name: `Initial T(x, 0 ${timeU})`,
            x: coordinates.x,
            y: fInit,
            line: { color: palette.lineMuted, width: 1.5, dash: "dot" },
          },
        ],
        primaryLayout: {
          title: { text: `1D Spatial Temperature Profile (${tLabel})`, font: { size: 13 } },
          xaxis: { title: { text: `x [${spaceU}]` } },
          yaxis: {
            title: { text: `Temperature [${tempU}]` },
            range: (() => {
              const pad = Math.max(
                (temperature_field.temperature_max - temperature_field.temperature_min) * 0.08,
                isDimlessResult ? 0.05 : 2.0,
              );
              return [temperature_field.temperature_min - pad, temperature_field.temperature_max + pad];
            })(),
          },
          legend: { orientation: "h", y: -0.2 },
        },
        spaceTimeData: [
          {
            type: "heatmap",
            x: coordinates.x,
            y: coordinates.t,
            z: get1DSpaceTimeRows(fieldSrc),
            colorscale: lut,
            zmin: temperature_field.temperature_min,
            zmax: temperature_field.temperature_max,
            colorbar: { title: { text: `T [${tempU}]` } },
          },
        ],
        spaceTimeLayout: {
          title: { text: "Spatiotemporal Evolution T(x, t)", font: { size: 13 } },
          xaxis: { title: { text: `x [${spaceU}]` } },
          yaxis: { title: { text: `t [${timeU}]` } },
          shapes: [
            {
              type: "line",
              x0: coordinates.x[0],
              x1: coordinates.x[nx - 1],
              y0: currentTime,
              y1: currentTime,
              line: { color: palette.linePrimary, width: 1.5, dash: "dash" },
            },
          ],
        },
      };
    }

    const mat2d = get2DFrameTransposed(fieldSrc, safeFrame);
    if (view3D) {
      return {
        primaryData: [
          {
            type: "surface",
            x: coordinates.x,
            y: coordinates.y,
            z: mat2d,
            colorscale: lut,
            cmin: temperature_field.temperature_min,
            cmax: temperature_field.temperature_max,
            colorbar: { title: { text: `T [${tempU}]` } },
          },
        ],
        primaryLayout: {
          title: { text: `3D Temperature Surface T(x, y, ${tLabel})`, font: { size: 13 } },
          scene: {
            xaxis: { title: { text: `x [${spaceU}]` } },
            yaxis: { title: { text: `y [${spaceU}]` } },
            zaxis: {
              title: { text: `T [${tempU}]` },
              range: [temperature_field.temperature_min, temperature_field.temperature_max],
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
          colorscale: lut,
          zmin: temperature_field.temperature_min,
          zmax: temperature_field.temperature_max,
          colorbar: { title: { text: `T [${tempU}]` } },
          hovertemplate: `x=%{x:.4f} ${spaceU}<br>y=%{y:.4f} ${spaceU}<br>T=%{z:.2f} ${tempU}<extra></extra>`,
        },
      ],
      primaryLayout: {
        title: { text: `2D Temperature Heatmap (${tLabel})`, font: { size: 13 } },
        xaxis: {
          title: { text: `x [${spaceU}]` },
          range: [coordinates.x[0], coordinates.x[nx - 1]],
          constrain: "domain",
        },
        yaxis: {
          title: { text: `y [${spaceU}]` },
          range: [coordinates.y![0], coordinates.y![ny - 1]],
          constrain: "domain",
          scaleanchor: "x",
          scaleratio: 1,
        },
      },
    spaceTimeData: null,
      spaceTimeLayout: null,
    };
  }, [is2D, view3D, safeFrame, currentTime, coordinates, temperature_field, fieldSrc, nx, ny, spaceU, timeU, tempU, colormap, palette, isDimlessResult]);

  const cardStyle = { backgroundColor: "var(--bg-surface)", borderColor: "var(--border-subtle)" };
  const overallToneCode = overallTone(activeAssessment?.overall_status ?? "insufficient_evidence");

  return (
    <div className="space-y-5">
      {/* Header Summary & Validation Banner */}
      <section className="rounded-lg border p-4" style={cardStyle}>
        {/* Tabs sit beside the title only from 2xl: at 1440 px they wrapped to two rows (TASK 020 UI audit). */}
        <div className="flex flex-col justify-between gap-3 2xl:flex-row 2xl:items-center">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="mono-num text-base font-semibold" style={{ color: "var(--accent-fg)" }}>
                {metadata.case_id}
              </h1>
              <span
                className="rounded border px-2 py-0.5 text-[11px]"
                style={{
                  backgroundColor: "var(--bg-subtle)",
                  borderColor: "var(--border-subtle)",
                  color: "var(--text-primary)",
                }}
              >
                {prediction_provenance.source_label}
              </span>
              <span
                data-testid="overall-validation-badge"
                data-validation-tone={overallToneCode}
                className="rounded border px-2 py-0.5 text-[11px] font-medium"
                style={badgeStyleForTone(overallToneCode)}
              >
                {activeAssessment?.overall_label ?? metadata.validation_disclaimer ?? "Insufficient Validation Evidence"}
              </span>
            </div>
            <p className="mt-1 text-xs" style={{ color: "var(--text-muted)" }}>
              {activeAssessment?.historical_vs_live_note ?? metadata.validation_disclaimer} &bull; Sim ID:{" "}
              <span className="mono-num" style={{ color: "var(--text-primary)" }}>
                {results.simulation_id}
              </span>{" "}
              &bull; Device:{" "}
              <span className="mono-num" style={{ color: "var(--text-primary)" }}>
                {deviceLabel(metadata)}
              </span>{" "}
              &bull; Elapsed:{" "}
              <span className="mono-num" style={{ color: "var(--text-primary)" }}>
                {execution_timing.total_elapsed_s.toFixed(3)} s
              </span>
              {temperature_field.transport_encoding === "binary" && (
                <>
                  {" "}
                  &bull; Transport:{" "}
                  <span className="mono-num" style={{ color: "var(--text-primary)" }}>
                    binary/{temperature_field.transport_dtype ?? "float32"}
                  </span>
                </>
              )}
              {temperature_field.downsampled && temperature_field.original_shape && (
                <>
                  {" "}
                  &bull;{" "}
                  <span style={{ color: "var(--warn-fg)" }}>
                    Preview strides (t={temperature_field.t_stride}, x={temperature_field.spatial_stride}) of{" "}
                    {temperature_field.original_shape.join("x")} full evaluation
                  </span>
                  {onLoadFullResolution && (
                    <>
                      {" "}
                      <button
                        type="button"
                        onClick={() => onLoadFullResolution(results.simulation_id)}
                        className="ml-1 underline"
                        style={{ color: "var(--accent-fg)" }}
                      >
                        Load Full Resolution
                      </button>
                    </>
                  )}
                </>
              )}
              {!temperature_field.downsampled &&
                temperature_field.transport_encoding === "binary" &&
                temperature_field.transport_dtype === "float32" &&
                onLoadFullResolution && (
                  <>
                    {" "}
                    <button
                      type="button"
                      onClick={() => onLoadFullResolution(results.simulation_id)}
                      className="ml-1 underline"
                      style={{ color: "var(--accent-fg)" }}
                    >
                      Load Lossless float64
                    </button>
                  </>
                )}
            </p>
          </div>

          <div role="tablist" aria-label="Results view modes" className="flex flex-wrap gap-1.5 2xl:shrink-0">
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
                className="rounded border px-3 py-1.5 text-xs font-medium whitespace-nowrap transition-colors"
                style={
                  subTab === id
                    ? {
                        backgroundColor: "var(--accent-bg)",
                        borderColor: "var(--accent-border)",
                        color: "var(--accent-fg)",
                      }
                    : {
                        backgroundColor: "var(--bg-subtle)",
                        borderColor: "var(--border-subtle)",
                        color: "var(--text-secondary)",
                      }
                }
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {activeAssessment && <ValidationAssessmentPanel assessment={activeAssessment} />}
      </section>

      {subTab !== "provenance" && (
        <SimulationTimelineBar
          nt={nt}
          safeFrame={safeFrame}
          currentTime={currentTime}
          tMax={metadata.time_interval.t_max}
          timeUnit={timeU}
          isPlaying={isPlaying}
          speedMult={speedMult}
          colormap={colormap}
          is2D={is2D}
          show3DToggle={subTab === "field"}
          view3D={view3D}
          onTogglePlay={() => setIsPlaying((p) => !p)}
          onPrevFrame={() => {
            setIsPlaying(false);
            setFrameIdx((prev) => (prev - 1 + nt) % nt);
          }}
          onNextFrame={() => {
            setIsPlaying(false);
            setFrameIdx((prev) => (prev + 1) % nt);
          }}
          onResetTimeline={() => {
            setIsPlaying(false);
            setFrameIdx(0);
          }}
          onSeekFrame={(idx) => {
            setIsPlaying(false);
            setFrameIdx(idx);
          }}
          onChangeSpeed={setSpeedMult}
          onChangeColormap={setColormap}
          onToggleView3D={() => setView3D((v) => !v)}
        />
      )}

      {/* TAB 1: Field Heatmap & Animation */}
      {subTab === "field" && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded border p-3" style={cardStyle}>
              <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                Frame Min T
              </div>
              <div className="mono-num mt-1 text-sm font-semibold" style={{ color: "var(--accent-fg)" }}>
                {currentFrameStats.min.toFixed(2)} {tempU}
              </div>
            </div>
            <div className="rounded border p-3" style={cardStyle}>
              <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                Frame Max T
              </div>
              <div className="mono-num mt-1 text-sm font-semibold" style={{ color: "var(--warn-fg)" }}>
                {currentFrameStats.max.toFixed(2)} {tempU}
              </div>
            </div>
            <div className="rounded border p-3" style={cardStyle}>
              <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                Center Probe T
              </div>
              <div className="mono-num mt-1 text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                {currentFrameStats.center.toFixed(2)} {tempU}
              </div>
            </div>
            <div className="rounded border p-3" style={cardStyle}>
              <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                Energy Imbalance max ε_E
              </div>
              <div className="mono-num mt-1 text-sm font-semibold" style={{ color: "var(--pass-fg)" }}>
                {(energy_metrics.max_imbalance * 100).toFixed(3)}%
              </div>
            </div>
          </div>

          <div className={`grid gap-4 ${!is2D ? "lg:grid-cols-2" : "grid-cols-1"}`}>
            <div className="rounded-lg border p-3" style={cardStyle}>
              <PanelErrorBoundary title="Primary Temperature Plot" resetKey={`${results.simulation_id}-${theme}`}>
                <PlotlyChart
                  testId="primary-temperature-plot"
                  theme={theme}
                  data={mainPlot.primaryData}
                  layout={mainPlot.primaryLayout}
                  // Equal-aspect 2D maps: cap the width so the colorbar sits beside the field instead of across empty margin.
                  className={is2D && !view3D ? "mx-auto h-[460px] w-full max-w-[780px]" : is2D ? "h-[460px] w-full" : "h-[380px] w-full"}
                />
              </PanelErrorBoundary>
            </div>
            {!is2D && mainPlot.spaceTimeData && mainPlot.spaceTimeLayout && (
              <div className="rounded-lg border p-3" style={cardStyle}>
                <PanelErrorBoundary title="Spatiotemporal Evolution Heatmap" resetKey={`${results.simulation_id}-${theme}`}>
                  <PlotlyChart
                    testId="spacetime-1d-heatmap"
                    theme={theme}
                    data={mainPlot.spaceTimeData}
                    layout={mainPlot.spaceTimeLayout}
                    className="h-[380px] w-full"
                  />
                </PanelErrorBoundary>
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: Scientific Charts */}
      {subTab === "charts" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div className="rounded-lg border p-3" style={cardStyle}>
            <PanelErrorBoundary title="Temperature Evolution Chart" resetKey={`${results.simulation_id}-${theme}`}>
              <PlotlyChart
                testId="temp-vs-time-chart"
                theme={theme}
                data={[
                  { type: "scatter", mode: "lines", name: "Domain Max T", x: coordinates.t, y: tempEvolution.maxs, line: { color: palette.lineRef, width: 2 } },
                  { type: "scatter", mode: "lines", name: "Center Probe T", x: coordinates.t, y: tempEvolution.centers, line: { color: palette.linePrimary, width: 2.2 } },
                  { type: "scatter", mode: "lines", name: "Domain Min T", x: coordinates.t, y: tempEvolution.mins, line: { color: palette.lineMuted, width: 1.8, dash: "dot" } },
                ]}
                layout={{
                  title: { text: "Temperature Evolution T(t)", font: { size: 13 } },
                  xaxis: { title: { text: `t [${timeU}]` } },
                  yaxis: { title: { text: `Temperature [${tempU}]` } },
                  legend: { orientation: "h", y: -0.2 },
                  shapes: [
                    {
                      type: "line",
                      x0: currentTime,
                      x1: currentTime,
                      y0: temperature_field.temperature_min,
                      y1: temperature_field.temperature_max,
                      line: { color: palette.lineMuted, width: 1, dash: "dash" },
                    },
                  ],
                }}
              />
            </PanelErrorBoundary>
          </div>

          <div className="rounded-lg border p-3" style={cardStyle}>
            <PanelErrorBoundary title="Spatial Slice Chart" resetKey={`${results.simulation_id}-${theme}`}>
              {is2D && coordinates.y ? (
                <>
                  <div className="mb-2 flex flex-wrap items-center gap-4 px-2 text-xs" style={{ color: "var(--text-secondary)" }}>
                    <label className="flex items-center gap-2">
                      <span className="mono-num">
                        y-slice ({coordinates.y[Math.min(ySliceIdx, ny - 1)]?.toFixed(3)} {spaceU}):
                      </span>
                      <input
                        type="range"
                        min={0}
                        max={Math.max(0, ny - 1)}
                        value={Math.min(ySliceIdx, Math.max(0, ny - 1))}
                        onChange={(e) => setYSliceIdx(Number(e.target.value))}
                        className="accent-[var(--accent-solid)]"
                      />
                    </label>
                    <label className="flex items-center gap-2">
                      <span className="mono-num">
                        x-slice ({coordinates.x[Math.min(xSliceIdx, nx - 1)]?.toFixed(3)} {spaceU}):
                      </span>
                      <input
                        type="range"
                        min={0}
                        max={Math.max(0, nx - 1)}
                        value={Math.min(xSliceIdx, Math.max(0, nx - 1))}
                        onChange={(e) => setXSliceIdx(Number(e.target.value))}
                        className="accent-[var(--chart-line-ref)]"
                      />
                    </label>
                  </div>
                  <PlotlyChart
                    testId="spatial-slice-chart"
                    theme={theme}
                    className="h-[325px] w-full"
                    data={[
                      {
                        type: "scatter",
                        mode: "lines",
                        name: `T(x, y=${coordinates.y[Math.min(ySliceIdx, ny - 1)]?.toFixed(3)}${spaceU})`,
                        x: coordinates.x,
                        y: get2DYColumn(fieldSrc, safeFrame, Math.min(ySliceIdx, Math.max(0, ny - 1))),
                        line: { color: palette.linePrimary, width: 2.2 },
                      },
                      {
                        type: "scatter",
                        mode: "lines",
                        name: `T(x=${coordinates.x[Math.min(xSliceIdx, nx - 1)]?.toFixed(3)}${spaceU}, y)`,
                        x: coordinates.y,
                        y: get2DXRow(fieldSrc, safeFrame, Math.min(xSliceIdx, Math.max(0, nx - 1))),
                        line: { color: palette.lineRef, width: 2 },
                      },
                    ]}
                    layout={{
                      title: { text: `2D Line-Cut Profiles (t = ${currentTime.toFixed(2)} ${timeU})`, font: { size: 13 } },
                      xaxis: { title: { text: `Coordinate [${spaceU}]` } },
                      yaxis: { title: { text: `Temperature [${tempU}]` } },
                      legend: { orientation: "h", y: -0.22 },
                    }}
                  />
                </>
              ) : (
                <PlotlyChart
                  testId="spatial-slice-chart"
                  theme={theme}
                  data={mainPlot.primaryData}
                  layout={mainPlot.primaryLayout}
                />
              )}
            </PanelErrorBoundary>
          </div>

          <div className="rounded-lg border p-3" style={cardStyle}>
            <PanelErrorBoundary title="Energy Balance Chart" resetKey={`${results.simulation_id}-${theme}`}>
              <PlotlyChart
                testId="energy-conservation-chart"
                theme={theme}
                data={[
                  {
                    type: "scatter",
                    mode: "lines",
                    name: `Stored Energy ΔU [${energyUnit}]`,
                    x: energyTimeAxis,
                    y: energy_metrics.delta_U_J,
                    line: { color: palette.linePrimary, width: 2.2 },
                  },
                  {
                    type: "scatter",
                    mode: "lines",
                    name: `Net Boundary Heat Q_bdry [${energyUnit}]`,
                    x: energyTimeAxis,
                    y: energy_metrics.Q_bdry_net_J,
                    line: { color: palette.lineEnergy, width: 2, dash: "dash" },
                  },
                ]}
                layout={{
                  title: { text: `First-Law Energy Balance (${energy_metrics.window_note})`, font: { size: 12 } },
                  xaxis: { title: { text: `t [${timeU}]` } },
                  yaxis: { title: { text: `Energy [${energyUnit}]` } },
                  legend: { orientation: "h", y: -0.22 },
                }}
              />
            </PanelErrorBoundary>
          </div>

          <div className="rounded-lg border p-3" style={cardStyle}>
            <PanelErrorBoundary title="Boundary Flux & Imbalance Chart" resetKey={`${results.simulation_id}-${theme}`}>
              {boundaryFluxAvailability.status === "available" ? (
                <PlotlyChart
                  testId="boundary-flux-chart"
                  theme={theme}
                  data={[
                    {
                      type: "bar",
                      name: "Boundary Flux RMSE",
                      x: boundaryFluxAvailability.faces,
                      y: boundaryFluxAvailability.values,
                      marker: { color: palette.linePrimary },
                    },
                  ]}
                  layout={{
                    title: { text: "Boundary Flux Residual RMSE by Face", font: { size: 13 } },
                    xaxis: { title: { text: "Boundary Face" } },
                    yaxis: {
                      title: { text: `Flux RMSE [${fluxUnit}]` },
                      rangemode: "nonnegative",
                      ...(boundaryFluxAvailability.hasZeroOnly ? { range: [0, 1] } : {}),
                    },
                  }}
                />
              ) : (
                <PlotlyChart
                  testId="energy-imbalance-chart"
                  theme={theme}
                  data={[
                    {
                      type: "scatter",
                      mode: "lines",
                      name: "Imbalance Ratio ε_E(t)",
                      x: energyTimeAxis,
                      y: energy_metrics.imbalance_ratio.map((v) => v * 100),
                      line: { color: palette.lineEnergy, width: 2 },
                    },
                  ]}
                  layout={{
                    title: { text: energyFallbackTitle, font: { size: 12 } },
                    xaxis: { title: { text: `t [${timeU}]` } },
                    yaxis: { title: { text: "Imbalance [%]" } },
                  }}
                />
              )}
            </PanelErrorBoundary>
          </div>
        </div>
      )}

      {/* TAB 3: PINN vs Reference Comparison */}
      {subTab === "compare" && (
        <ComparisonPanel
          results={results}
          comparison={comparison}
          isComparing={isComparing}
          safeFrame={safeFrame}
          currentTime={currentTime}
          colormap={colormap}
          theme={theme}
          onRunComparison={onRunComparison}
          compareBlocked={compareBlocked}
        />
      )}

      {/* TAB 4: Metadata, Provenance & Export */}
      {subTab === "provenance" && (
        <ProvenancePanel results={results} comparison={comparison} safeFrame={safeFrame} />
      )}
    </div>
  );
}

export default VisualisationSuite;
