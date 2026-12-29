import { Download } from "lucide-react";
import type { CompareResponse, SimulationResultsResponse } from "../types/api";
import { buildExportBundle, buildFrameCsvContent, downloadBlob } from "../utils/csvExport";
import { computeDiffusivity, deviceLabel, formatIntEn, formatScientific, getPhysicalUnitLabels } from "../utils/formatting";

interface ProvenancePanelProps {
  results: SimulationResultsResponse;
  comparison: CompareResponse | null;
  safeFrame: number;
}

export function ProvenancePanel({ results, comparison, safeFrame }: ProvenancePanelProps) {
  const { coordinates, execution_timing, metadata, prediction_provenance } = results;
  const activeComparison = comparison && comparison.simulation_id === results.simulation_id ? comparison : null;
  const activeAssessment = metadata.validation_assessment ?? null;
  const isDimless = metadata.material.units?.k === "dimensionless";
  const units = getPhysicalUnitLabels(isDimless);
  const spaceU = coordinates.units.space;
  const timeU = coordinates.units.time;
  const alpha = computeDiffusivity(metadata.material.k, metadata.material.rho, metadata.material.cp);

  const handleExportFrameCsv = () => {
    const { filename, content } = buildFrameCsvContent(results, activeComparison, safeFrame);
    downloadBlob(filename, content, "text/csv");
  };

  const handleExportJson = () => {
    const bundle = buildExportBundle(results, activeComparison);
    downloadBlob(
      `thermosim_${metadata.case_id}_${results.simulation_id}.json`,
      JSON.stringify(bundle, null, 2),
      "application/json",
    );
  };

  const cardStyle = { backgroundColor: "var(--bg-surface)", borderColor: "var(--border-subtle)" };
  const rowBorder = { borderColor: "var(--border-subtle)" };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-4" style={cardStyle}>
        <div className="text-xs" style={{ color: "var(--text-secondary)" }}>
          Download the results together with how they were made.
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={handleExportFrameCsv}
            className="inline-flex items-center gap-1.5 rounded border px-3 py-1.5 text-xs font-medium"
            style={{
              backgroundColor: "var(--bg-subtle)",
              borderColor: "var(--border-strong)",
              color: "var(--text-primary)",
            }}
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Export Frame {safeFrame + 1} CSV</span>
          </button>
          <button
            type="button"
            onClick={handleExportJson}
            className="inline-flex items-center gap-1.5 rounded border px-3 py-1.5 text-xs font-medium"
            style={{
              backgroundColor: "var(--accent-bg)",
              borderColor: "var(--accent-border)",
              color: "var(--accent-fg)",
            }}
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Export JSON</span>
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-lg border p-4" style={cardStyle}>
          <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
            Model &amp; Compute Provenance
          </h2>
          <dl className="mono-num mt-3 space-y-2 text-xs">
            <div className="flex justify-between gap-4 border-b pb-1.5" style={rowBorder}>
              <dt style={{ color: "var(--text-muted)" }}>Simulation ID</dt>
              <dd style={{ color: "var(--accent-fg)" }}>{results.simulation_id}</dd>
            </div>
            <div className="flex justify-between gap-4 border-b pb-1.5" style={rowBorder}>
              <dt style={{ color: "var(--text-muted)" }}>Data Source / Method</dt>
              <dd className="text-right" style={{ color: "var(--text-primary)" }}>
                {prediction_provenance.source_label}
              </dd>
            </div>
            <div className="flex justify-between gap-4 border-b pb-1.5" style={rowBorder}>
              <dt style={{ color: "var(--text-muted)" }}>Execution Mode</dt>
              <dd style={{ color: "var(--text-primary)" }}>{metadata.execution_mode}</dd>
            </div>
            <div className="flex justify-between gap-4 border-b pb-1.5" style={rowBorder}>
              <dt style={{ color: "var(--text-muted)" }}>Model Architecture</dt>
              <dd style={{ color: "var(--text-primary)" }}>{metadata.model_type ?? "N/A (Reference Solver)"}</dd>
            </div>
            <div className="flex justify-between gap-4 border-b pb-1.5" style={rowBorder}>
              <dt style={{ color: "var(--text-muted)" }}>Checkpoint SHA-256</dt>
              <dd className="truncate" style={{ color: "var(--text-primary)" }}>
                {metadata.checkpoint_identity?.checkpoint_sha256 ?? "N/A"}
              </dd>
            </div>
            <div className="flex justify-between gap-4 border-b pb-1.5" style={rowBorder}>
              <dt style={{ color: "var(--text-muted)" }}>Compute device</dt>
              <dd style={{ color: "var(--text-primary)" }}>
                {deviceLabel(metadata)}{metadata.allow_tf32 ? ", reduced precision (TF32)" : ", full precision"}
              </dd>
            </div>
            <div className="flex justify-between gap-4 pb-1.5">
              <dt style={{ color: "var(--text-muted)" }}>Total / Solve / Load / Audit</dt>
              <dd style={{ color: "var(--text-primary)" }}>
                {execution_timing.total_elapsed_s}s / {execution_timing.inference_or_solve_elapsed_s}s /{" "}
                {execution_timing.model_load_elapsed_s}s / {execution_timing.energy_audit_elapsed_s}s
              </dd>
            </div>
          </dl>
        </div>

        <div className="rounded-lg border p-4" style={cardStyle}>
          <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
            Physical Configuration &amp; Dataset Metadata
          </h2>
          <dl className="mono-num mt-3 space-y-2 text-xs">
            <div className="flex justify-between gap-4 border-b pb-1.5" style={rowBorder}>
              <dt style={{ color: "var(--text-muted)" }}>Governing Equation</dt>
              <dd className="text-right" style={{ color: "var(--text-primary)" }}>
                {metadata.governing_equation}
              </dd>
            </div>
            <div className="flex justify-between gap-4 border-b pb-1.5" style={rowBorder}>
              <dt style={{ color: "var(--text-muted)" }}>Material &amp; Diffusivity α</dt>
              <dd className="text-right" style={{ color: "var(--text-primary)" }}>
                {metadata.material.name} (k={metadata.material.k} {units.k}, ρ={metadata.material.rho} {units.rho},
                cₚ={metadata.material.cp} {units.cp}, α={alpha !== null ? formatScientific(alpha) : "—"} {units.alpha})
              </dd>
            </div>
            <div className="flex justify-between gap-4 border-b pb-1.5" style={rowBorder}>
              <dt style={{ color: "var(--text-muted)" }}>Geometry</dt>
              <dd style={{ color: "var(--text-primary)" }}>
                Lx={metadata.geometry.Lx} {spaceU}
                {metadata.geometry.Ly ? `, Ly=${metadata.geometry.Ly} ${spaceU}` : ""}
              </dd>
            </div>
            <div className="flex justify-between gap-4 border-b pb-1.5" style={rowBorder}>
              <dt style={{ color: "var(--text-muted)" }}>Time Horizon &amp; Unit Metadata</dt>
              <dd className="text-right" style={{ color: "var(--text-primary)" }}>
                t &isin; [{metadata.time_interval.t_min}, {metadata.time_interval.t_max}] {timeU} (geom:{" "}
                {metadata.geometry.units})
              </dd>
            </div>
            <div className="flex justify-between gap-4 border-b pb-1.5" style={rowBorder}>
              <dt style={{ color: "var(--text-muted)" }}>Resolution</dt>
              <dd style={{ color: "var(--text-primary)" }}>
                nx={metadata.resolution.nx}
                {metadata.resolution.ny ? `, ny=${metadata.resolution.ny}` : ""}, nt={metadata.resolution.nt} (
                {formatIntEn(metadata.resolution.total_points)} pts)
              </dd>
            </div>
            <div className="flex justify-between gap-4 border-b pb-1.5" style={rowBorder}>
              <dt style={{ color: "var(--text-muted)" }}>Initial Condition Range</dt>
              <dd style={{ color: "var(--text-primary)" }}>
                [{metadata.initial_conditions.min.toFixed(2)}, {metadata.initial_conditions.max.toFixed(2)}]{" "}
                {metadata.initial_conditions.units}
              </dd>
            </div>
            <div className="flex justify-between gap-4 border-b pb-1.5" style={rowBorder}>
              <dt style={{ color: "var(--text-muted)" }}>Boundary Conditions</dt>
              <dd className="text-right" style={{ color: "var(--text-primary)" }}>
                {Object.entries(metadata.boundary_conditions)
                  .map(([face, b]) =>
                    b.kind === "robin"
                      ? `${face}: Robin(h=${b.h}, T∞=${b.t_inf})`
                      : `${face}: ${b.kind}(${b.value})`,
                  )
                  .join("; ")}
              </dd>
            </div>
            <div className="flex justify-between gap-4 pb-1.5">
              <dt style={{ color: "var(--text-muted)" }}>Validation Status</dt>
              <dd style={{ color: metadata.scientifically_validated ? "var(--accent-fg)" : "var(--warn-fg)" }}>
                {activeAssessment?.overall_label ?? String(metadata.scientifically_validated)}
              </dd>
            </div>
          </dl>
        </div>
      </div>

      {(metadata.metric_definitions || metadata.numerical_tolerances) && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {metadata.metric_definitions && (
            <div className="rounded-lg border p-4" style={cardStyle}>
              <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                How the errors are calculated
              </h2>
              <dl className="mt-2.5 space-y-1.5 text-xs">
                {Object.entries(metadata.metric_definitions).map(([k, v]) => (
                  <div key={k} className="border-b pb-1" style={rowBorder}>
                    <dt className="mono-num" style={{ color: "var(--accent-fg)" }}>
                      {k}
                    </dt>
                    <dd style={{ color: "var(--text-muted)" }}>{v}</dd>
                  </div>
                ))}
              </dl>
            </div>
          )}
          {metadata.numerical_tolerances && (
            <div className="rounded-lg border p-4" style={cardStyle}>
              <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                Acceptance limits
              </h2>
              <dl className="mt-2.5 divide-y text-xs" style={{ borderColor: "var(--border-subtle)" }}>
                {Object.entries(metadata.numerical_tolerances).map(([key, limit]) => (
                  <div key={key} className="flex justify-between gap-4 py-2" style={{ borderColor: "var(--border-subtle)" }}>
                    <dt style={{ color: "var(--text-muted)" }}>{key}</dt>
                    <dd className="mono-num" style={{ color: "var(--text-primary)" }}>
                      {limit === null ? "none" : String(limit)}
                    </dd>
                  </div>
                ))}
              </dl>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
