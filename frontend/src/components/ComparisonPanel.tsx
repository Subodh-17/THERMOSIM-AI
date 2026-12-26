import { GitCompare } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import type {
  CompareResponse,
  ReferenceSolverChoice,
  SimulationResultsResponse,
  ThemeMode,
  ThermalColormap,
} from "../types/api";
import { get1DFrameSlice, get2DFrameTransposed } from "../utils/binaryTransport";
import { computeUnionColorRange, THERMAL_COLORSCALES } from "../utils/fieldAnalytics";
import { getPlotlyPalette } from "../utils/theme";
import { axisTone, badgeStyleForTone } from "../utils/validationStyles";
import { PanelErrorBoundary } from "./PanelErrorBoundary";
import { PlotlyChart } from "./PlotlyChart";
import { RunBlockedNotice } from "./RunBlockedNotice";

interface ComparisonPanelProps {
  results: SimulationResultsResponse;
  comparison: CompareResponse | null;
  isComparing: boolean;
  safeFrame: number;
  currentTime: number;
  colormap: ThermalColormap;
  theme: ThemeMode;
  onRunComparison: (solver: ReferenceSolverChoice) => void;
  /** Why a comparison cannot run, or null/undefined when it can. */
  compareBlocked?: string | null;
}

export function ComparisonPanel({
  results,
  comparison,
  isComparing,
  safeFrame,
  currentTime,
  colormap,
  theme,
  onRunComparison,
  compareBlocked = null,
}: ComparisonPanelProps) {
  const [compareSolver, setCompareSolver] = useState<ReferenceSolverChoice>("auto");
  useEffect(() => {
    setCompareSolver("auto");
  }, [results.simulation_id]);
  const { coordinates, temperature_field, metadata, prediction_provenance } = results;
  const primaryLabel = prediction_provenance.is_prediction ? "PINN Prediction" : "Primary Solver";
  const referenceLabel = "Reference Solution";
  const activeComparison = comparison && comparison.simulation_id === results.simulation_id ? comparison : null;
  const compareAssessment = activeComparison?.validation_assessment ?? null;
  const is2D = coordinates.y !== null;
  const spaceU = coordinates.units.space;
  const timeU = coordinates.units.time;
  const tempU = coordinates.units.temperature;
  const timeShortUnit = timeU === "dimensionless" ? "" : timeU;
  const tTitleFmt = currentTime.toFixed(Math.abs(metadata.time_interval.t_max) <= 5 ? 3 : 2);
  const palette = useMemo(() => getPlotlyPalette(theme), [theme]);

  const primSrc = temperature_field.packed ?? temperature_field.data;
  const refSrc = activeComparison?.packed_reference_field ?? activeComparison?.reference_temperature_field ?? null;
  const errSrc = activeComparison?.packed_abs_error_field ?? activeComparison?.abs_error_field ?? null;

  // Compute shared union [zmin, zmax] once per result/comparison change instead of per animation frame.
  const unionRange2D = useMemo(() => {
    if (!is2D || !refSrc) return null;
    return computeUnionColorRange(
      primSrc,
      refSrc,
      temperature_field.temperature_min,
      temperature_field.temperature_max,
    );
  }, [is2D, primSrc, refSrc, temperature_field.temperature_min, temperature_field.temperature_max]);

  const comparePlots = useMemo(() => {
    if (!activeComparison || !refSrc || !errSrc) {
      return null;
    }
    const tLabel = `t = ${currentTime.toFixed(2)} ${timeU}`;
    if (!is2D) {
      const prim = get1DFrameSlice(primSrc, safeFrame);
      const ref = get1DFrameSlice(refSrc, safeFrame);
      const err = get1DFrameSlice(errSrc, safeFrame);
      return {
        is2D: false as const,
        overlayData: [
          {
            type: "scatter",
            mode: "lines",
            name: primaryLabel,
            x: coordinates.x,
            y: prim,
            line: { color: palette.linePrimary, width: 2.5 },
          },
          {
            type: "scatter",
            mode: "lines",
            name: referenceLabel,
            x: coordinates.x,
            y: ref,
            line: { color: palette.lineRef, width: 2, dash: "dash" },
          },
        ],
        overlayLayout: {
          title: { text: `${primaryLabel} vs ${referenceLabel} (${tLabel})`, font: { size: 13 } },
          xaxis: { title: { text: `x [${spaceU}]` } },
          yaxis: { title: { text: `T [${tempU}]` } },
          legend: { orientation: "h", y: -0.2 },
        },
        errData: [
          {
            type: "scatter",
            mode: "lines",
            name: "|T_pred - T_ref|",
            x: coordinates.x,
            y: err,
            line: { color: palette.lineError, width: 2 },
          },
        ],
        errLayout: {
          title: { text: `Pointwise Absolute Error (${tLabel})`, font: { size: 13 } },
          xaxis: { title: { text: `x [${spaceU}]` } },
          yaxis: { title: { text: `|Error| [${tempU}]` } },
        },
      };
    }

    const unionRange = unionRange2D ?? {
      zmin: temperature_field.temperature_min,
      zmax: temperature_field.temperature_max,
    };
    const prim2d = get2DFrameTransposed(primSrc, safeFrame);
    const ref2d = get2DFrameTransposed(refSrc, safeFrame);
    const err2d = get2DFrameTransposed(errSrc, safeFrame);
    const lut = THERMAL_COLORSCALES[colormap];
    return {
      is2D: true as const,
      primData: [
        {
          type: "heatmap",
          x: coordinates.x,
          y: coordinates.y,
          z: prim2d,
          colorscale: lut,
          zmin: unionRange.zmin,
          zmax: unionRange.zmax,
          colorbar: { title: { text: `T [${tempU}]` } },
        },
      ],
      refData: [
        {
          type: "heatmap",
          x: coordinates.x,
          y: coordinates.y,
          z: ref2d,
          colorscale: lut,
          zmin: unionRange.zmin,
          zmax: unionRange.zmax,
          colorbar: { title: { text: `T [${tempU}]` } },
        },
      ],
      errData: [
        {
          type: "heatmap",
          x: coordinates.x,
          y: coordinates.y,
          z: err2d,
          colorscale: THERMAL_COLORSCALES.viridis,
          colorbar: { title: { text: `|ΔT| [${tempU}]` } },
        },
      ],
      sharedLayout: (title: string) => ({
        title: { text: title, font: { size: 12 } },
        // constrain:"domain" keeps the 1:1 aspect by shrinking the plot box, not by padding the axis past the plate.
        xaxis: { title: { text: `x [${spaceU}]` }, constrain: "domain" },
        yaxis: { title: { text: `y [${spaceU}]` }, scaleanchor: "x", scaleratio: 1, constrain: "domain" },
        margin: { t: 40, r: 16, b: 52, l: 56 },
      }),
    };
  }, [activeComparison, is2D, primSrc, refSrc, errSrc, unionRange2D, safeFrame, currentTime, coordinates, temperature_field.temperature_min, temperature_field.temperature_max, spaceU, timeU, tempU, colormap, palette, primaryLabel, referenceLabel]);

  const cardStyle = { backgroundColor: "var(--bg-surface)", borderColor: "var(--border-subtle)" };
  const subtleStyle = { backgroundColor: "var(--bg-subtle)", borderColor: "var(--border-subtle)" };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-4" style={cardStyle}>
        <div className="text-xs" style={{ color: "var(--text-secondary)" }}>
          Compare current simulation against exact analytical solution (where defined) or sparse Crank&ndash;Nicolson
          FDM on the identical coordinate grid.
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <label htmlFor="cmp-solver" className="text-xs" style={{ color: "var(--text-muted)" }}>
            Reference Solver:
          </label>
          <select
            id="cmp-solver"
            value={compareSolver}
            onChange={(e) => setCompareSolver(e.target.value as ReferenceSolverChoice)}
            className="rounded border px-2.5 py-1.5 text-xs"
            style={{
              backgroundColor: "var(--bg-input)",
              borderColor: "var(--border-strong)",
              color: "var(--text-primary)",
            }}
          >
            <option value="auto">Auto</option>
            <option value="crank_nicolson">Crank&ndash;Nicolson FDM</option>
            <option value="analytical" disabled={!metadata.is_canonical || metadata.case_id === "Case-2B"}>
              Analytical Series
            </option>
          </select>
          <button
            type="button"
            disabled={isComparing || compareBlocked !== null}
            aria-describedby={compareBlocked ? "compare-run-blocked" : undefined}
            onClick={() => onRunComparison(compareSolver)}
            className="btn-primary inline-flex items-center gap-2 rounded px-3 py-1.5 text-xs font-medium disabled:opacity-50"
          >
            <GitCompare className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{isComparing ? "Comparing..." : "Run Reference Comparison"}</span>
          </button>
        </div>
      </div>

      {!activeComparison && compareBlocked ? (
        <RunBlockedNotice id="compare-run-blocked" reason={compareBlocked} />
      ) : !activeComparison ? (
        <div
          className="rounded-lg border border-dashed px-4 py-10 text-center text-xs"
          style={{
            backgroundColor: "var(--bg-subtle)",
            borderColor: "var(--border-strong)",
            color: "var(--text-muted)",
          }}
        >
          Click <strong>Run Reference Comparison</strong> above to compute pointwise errors (L2, RMSE, MAE, L∞), energy
          comparison, and side-by-side error heatmaps from the backend.
        </div>
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
            <div className="rounded border p-3" style={cardStyle}>
              <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                Relative L2 (Delta T)
              </div>
              <div className="mono-num mt-1 text-sm font-semibold" style={{ color: "var(--accent-fg)" }}>
                {(activeComparison.metrics.relative_l2_delta_t * 100).toFixed(4)}%
              </div>
            </div>
            <div className="rounded border p-3" style={cardStyle}>
              <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                RMSE
              </div>
              <div className="mono-num mt-1 text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                {activeComparison.metrics.rmse.toFixed(4)} {activeComparison.metrics.units}
              </div>
            </div>
            <div className="rounded border p-3" style={cardStyle}>
              <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                MAE
              </div>
              <div className="mono-num mt-1 text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                {activeComparison.metrics.mae.toFixed(4)} {activeComparison.metrics.units}
              </div>
            </div>
            <div className="rounded border p-3" style={cardStyle}>
              <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                Max Abs Error L_inf
              </div>
              <div className="mono-num mt-1 text-sm font-semibold" style={{ color: "var(--warn-fg)" }}>
                {activeComparison.metrics.l_inf.toFixed(3)} {activeComparison.metrics.units}
              </div>
            </div>
            <div className="rounded border p-3" style={cardStyle}>
              <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                Energy Imbalance (Prim / Ref)
              </div>
              <div className="mono-num mt-1 text-xs font-semibold" style={{ color: "var(--pass-fg)" }}>
                {(activeComparison.energy_comparison.primary_max_imbalance * 100).toFixed(3)}% /{" "}
                {(activeComparison.energy_comparison.reference_max_imbalance * 100).toFixed(3)}%
              </div>
            </div>
            <div className="rounded border p-3" style={cardStyle}>
              <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                Final Delta U Rel Diff
              </div>
              <div className="mono-num mt-1 text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                {activeComparison.energy_comparison.delta_u_rel_diff_at_final !== null
                  ? `${(activeComparison.energy_comparison.delta_u_rel_diff_at_final * 100).toFixed(3)}%`
                  : "N/A (Adiabatic ~0)"}
              </div>
            </div>
          </div>

          <div className="space-y-2 rounded-md border p-3 text-xs" style={subtleStyle}>
            {compareAssessment && (
              <div
                data-testid="comparison-scope-assessment"
                className="rounded border px-3 py-2 text-[11px]"
                style={badgeStyleForTone(axisTone(compareAssessment.reference_comparison_quality.status))}
              >
                <span className="font-semibold">
                  Comparison-Scope Assessment ({compareAssessment.reference_comparison_quality.label}):
                </span>{" "}
                {compareAssessment.reference_comparison_quality.summary}
              </div>
            )}
            <div style={{ color: "var(--text-secondary)" }}>
              <span className="font-semibold" style={{ color: "var(--accent-fg)" }}>
                {activeComparison.reference_config.reference_kind === "coarse_on_grid_cn" ||
                activeComparison.reference_config.reference_kind === "non_authoritative_high_nt_cn" ||
                activeComparison.reference_config.reference_kind === "unsupported_high_nt"
                  ? "Non-Authoritative Comparison Reference:"
                  : "Authoritative Comparison Reference:"}
              </span>{" "}
              {activeComparison.reference_method}{" "}
              <span className="mono-num" style={{ color: "var(--text-muted)" }}>
                (eval_grid={activeComparison.reference_config.nx}
                {activeComparison.reference_config.ny ? `x${activeComparison.reference_config.ny}` : ""}x
                {activeComparison.reference_config.nt}
                {activeComparison.reference_config.ref_solve_nt
                  ? `, solve_grid=${activeComparison.reference_config.ref_solve_nx}x${
                      activeComparison.reference_config.ref_solve_ny
                        ? `${activeComparison.reference_config.ref_solve_ny}x`
                        : ""
                    }${activeComparison.reference_config.ref_solve_nt} dt=${activeComparison.reference_config.ref_solve_dt}${timeShortUnit}`
                  : ""}
                , interp={activeComparison.reference_config.interpolation_method ?? "exact"}, rannacher=
                {String(activeComparison.reference_config.rannacher_startup)})
              </span>
            </div>

            {activeComparison.coarse_reference_comparison && (
              <div
                data-testid="coarse-vs-validated-panel"
                className="rounded border px-3 py-2 text-[11px]"
                style={{
                  backgroundColor: "var(--warn-bg)",
                  borderColor: "var(--warn-border)",
                  color: "var(--warn-fg)",
                }}
              >
                <span className="font-semibold">Coarse On-Grid Reference Comparison (Discretization Warning):</span>{" "}
                Solving CN strictly on {String(activeComparison.coarse_reference_comparison.reference_config.nx)}x
                {String(activeComparison.coarse_reference_comparison.reference_config.ny)}x
                {String(activeComparison.coarse_reference_comparison.reference_config.nt)} (dt=
                {Number(activeComparison.coarse_reference_comparison.reference_config.dt).toFixed(
                  Math.abs(Number(activeComparison.coarse_reference_comparison.reference_config.dt)) < 0.5 ? 3 : 1,
                )}
                {timeShortUnit}) gives Rel L2 ={" "}
                <span className="mono-num font-semibold">
                  {(activeComparison.coarse_reference_comparison.metrics.relative_l2_delta_t * 100).toFixed(4)}%
                </span>{" "}
                (L_inf={activeComparison.coarse_reference_comparison.metrics.l_inf.toFixed(3)}{" "}
                {activeComparison.coarse_reference_comparison.metrics.units}) &mdash; differing by{" "}
                <span className="mono-num">
                  {((activeComparison.coarse_reference_comparison.discretization_gap_rel_l2 ?? 0) * 100).toFixed(4)} pp
                </span>{" "}
                due to coarse CN temporal/spatial truncation error.
              </div>
            )}

            {activeComparison.canonical_validation_baseline && (
              <div
                data-testid="canonical-baseline-panel"
                className="rounded border px-3 py-2 text-[11px]"
                style={{
                  backgroundColor: "var(--bg-surface)",
                  borderColor: "var(--border-subtle)",
                  color: "var(--text-secondary)",
                }}
              >
                <span className="font-semibold" style={{ color: "var(--accent-fg)" }}>
                  {activeComparison.canonical_validation_baseline.label}:
                </span>{" "}
                grid={activeComparison.canonical_validation_baseline.validated_grid}, Rel L2=
                {activeComparison.canonical_validation_baseline.relative_l2_delta_t !== null &&
                activeComparison.canonical_validation_baseline.relative_l2_delta_t !== undefined
                  ? `${(activeComparison.canonical_validation_baseline.relative_l2_delta_t * 100).toFixed(4)}%`
                  : "N/A"}
                , L_inf={activeComparison.canonical_validation_baseline.l_inf?.toFixed(3) ?? "N/A"} {tempU}, converged
                eps_E=
                {activeComparison.canonical_validation_baseline.converged_eps_e_nt401 !== null &&
                activeComparison.canonical_validation_baseline.converged_eps_e_nt401 !== undefined
                  ? `${(activeComparison.canonical_validation_baseline.converged_eps_e_nt401 * 100).toFixed(3)}%`
                  : "N/A"}
              </div>
            )}

            {activeComparison.limitations.length > 0 && (
              <ul className="list-disc space-y-0.5 pl-4" style={{ color: "var(--warn-fg)" }}>
                {activeComparison.limitations.map((lim) => (
                  <li key={lim}>{lim}</li>
                ))}
              </ul>
            )}
          </div>

          {comparePlots &&
            (comparePlots.is2D ? (
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
                <div className="rounded-lg border p-2" style={cardStyle}>
                  <PanelErrorBoundary title="Comparison Primary Heatmap" resetKey={`${results.simulation_id}-${theme}`}>
                    <PlotlyChart
                      testId="compare-primary-heatmap"
                      theme={theme}
                      className="h-[340px] w-full"
                      data={comparePlots.primData}
                      layout={comparePlots.sharedLayout(`${primaryLabel} (t=${tTitleFmt}${timeShortUnit})`)}
                    />
                  </PanelErrorBoundary>
                </div>
                <div className="rounded-lg border p-2" style={cardStyle}>
                  <PanelErrorBoundary title="Comparison Reference Heatmap" resetKey={`${results.simulation_id}-${theme}`}>
                    <PlotlyChart
                      testId="compare-reference-heatmap"
                      theme={theme}
                      className="h-[340px] w-full"
                      data={comparePlots.refData}
                      layout={comparePlots.sharedLayout(`${referenceLabel} (t=${tTitleFmt}${timeShortUnit})`)}
                    />
                  </PanelErrorBoundary>
                </div>
                <div className="rounded-lg border p-2" style={cardStyle}>
                  <PanelErrorBoundary title="Comparison Error Heatmap" resetKey={`${results.simulation_id}-${theme}`}>
                    <PlotlyChart
                      testId="compare-error-heatmap"
                      theme={theme}
                      className="h-[340px] w-full"
                      data={comparePlots.errData}
                      layout={comparePlots.sharedLayout(`Absolute Error |ΔT| [${tempU}]`)}
                    />
                  </PanelErrorBoundary>
                </div>
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <div className="rounded-lg border p-3" style={cardStyle}>
                  <PanelErrorBoundary title="1D Comparison Overlay" resetKey={`${results.simulation_id}-${theme}`}>
                    <PlotlyChart
                      testId="compare-1d-overlay"
                      theme={theme}
                      data={comparePlots.overlayData}
                      layout={comparePlots.overlayLayout}
                    />
                  </PanelErrorBoundary>
                </div>
                <div className="rounded-lg border p-3" style={cardStyle}>
                  <PanelErrorBoundary title="1D Pointwise Error" resetKey={`${results.simulation_id}-${theme}`}>
                    <PlotlyChart
                      testId="compare-error-heatmap"
                      theme={theme}
                      data={comparePlots.errData}
                      layout={comparePlots.errLayout}
                    />
                  </PanelErrorBoundary>
                </div>
              </div>
            ))}
        </div>
      )}
    </div>
  );
}
