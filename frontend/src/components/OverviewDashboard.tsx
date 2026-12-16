import { ArrowRight, Cpu, Database, Gauge, PlayCircle, Server, ShieldCheck } from "lucide-react";
import type {
  CaseSummaryResponse,
  HealthResponse,
  RecentRunSummary,
  SystemInfoResponse,
} from "../types/api";
import { formatIntEn } from "../utils/formatting";
import { badgeStyleForTone, caseBadgeMeta, recentRunBadgeMeta } from "../utils/validationStyles";

interface OverviewDashboardProps {
  health: HealthResponse | null;
  systemInfo: SystemInfoResponse | null;
  cases: CaseSummaryResponse[];
  recentRuns: RecentRunSummary[];
  onOpenCase: (caseId: string) => void;
  onInspectSimulation: (simId: string) => void;
  onGoToWorkspace: () => void;
  onGoToBenchmarks: () => void;
}

export function OverviewDashboard({
  health,
  systemInfo,
  cases,
  recentRuns,
  onOpenCase,
  onInspectSimulation,
  onGoToWorkspace,
  onGoToBenchmarks,
}: OverviewDashboardProps) {
  const maxDefaultGrid = systemInfo?.resource_limits.max_total_grid_points ?? 250000;
  const maxCanon2DGrid = systemInfo?.resource_limits.max_canonical_2d_grid_points ?? 1030301;
  const maxAdamSteps = systemInfo?.resource_limits.max_train_adam_steps ?? 2000;

  return (
    <div className="space-y-6">
      {/* Asymmetric Hero Workbench + Live Telemetry Strip */}
      <section
        aria-labelledby="overview-portal-heading"
        className="rounded-lg border p-5 sm:p-6"
        style={{
          backgroundColor: "var(--bg-surface)",
          borderColor: "var(--border-subtle)",
        }}
      >
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12 lg:items-start">
          <div className="space-y-3 lg:col-span-7">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span
                className="rounded border px-2 py-0.5 font-medium"
                style={{
                  backgroundColor: "var(--accent-bg)",
                  borderColor: "var(--accent-border)",
                  color: "var(--accent-fg)",
                }}
              >
                Physics-Informed Heat Transfer Workbench
              </span>
              <span className="mono-num text-xs" style={{ color: "var(--text-muted)" }}>
                Governing PDE: ρ · cₚ · ∂T/∂t = ∇·(k ∇T) + q‴
              </span>
            </div>

            <h1
              id="overview-portal-heading"
              className="text-xl font-semibold tracking-tight sm:text-2xl"
              style={{ color: "var(--text-primary)" }}
            >
              THERMOSIM AI Scientific Simulation Portal
            </h1>

            <p className="max-w-3xl text-sm leading-relaxed" style={{ color: "var(--text-secondary)" }}>
              Run and verify 1D and 2D transient heat conduction across{" "}
              <span className="mono-num font-medium" style={{ color: "var(--text-primary)" }}>
                HeatPINN
              </span>{" "}
              and{" "}
              <span className="mono-num font-medium" style={{ color: "var(--text-primary)" }}>
                StepLiftedHeatPINN
              </span>{" "}
              checkpoints, audit composite Simpson First-Law energy balance, compare against analytical or sparse
              Crank&ndash;Nicolson solvers, and benchmark parallel grid execution.
            </p>

            <div className="flex flex-wrap items-center gap-2.5 pt-1">
              <button
                type="button"
                onClick={onGoToWorkspace}
                className="inline-flex items-center gap-2 rounded-md border px-4 py-2 text-sm font-medium transition-colors"
                style={{
                  backgroundColor: "var(--accent-bg)",
                  borderColor: "var(--accent-border)",
                  color: "var(--accent-fg)",
                }}
              >
                <PlayCircle className="h-4 w-4" aria-hidden="true" />
                <span>Open Simulation Workspace</span>
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </button>
              <button
                type="button"
                onClick={onGoToBenchmarks}
                className="inline-flex items-center gap-2 rounded-md border px-3.5 py-2 text-xs font-medium transition-colors"
                style={{
                  backgroundColor: "var(--bg-subtle)",
                  borderColor: "var(--border-subtle)",
                  color: "var(--text-secondary)",
                }}
              >
                <Gauge className="h-4 w-4" aria-hidden="true" />
                <span>Parallel Benchmark Lab</span>
              </button>
            </div>
          </div>

          {/* Right Compact Telemetry Readout Panel */}
          <div
            aria-live="polite"
            className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:col-span-5"
          >
            <div
              className="rounded-md border p-3.5"
              style={{ backgroundColor: "var(--bg-subtle)", borderColor: "var(--border-subtle)" }}
            >
              <div className="flex items-center justify-between text-xs" style={{ color: "var(--text-muted)" }}>
                <span>Backend Connection</span>
                <Server className="h-3.5 w-3.5" style={{ color: "var(--accent-fg)" }} aria-hidden="true" />
              </div>
              <div className="mt-1.5 flex items-baseline gap-2">
                <span
                  className="text-sm font-semibold"
                  style={{ color: health ? "var(--pass-fg)" : "var(--fail-fg)" }}
                >
                  {health ? "Connected" : "Unavailable"}
                </span>
                {health && (
                  <span className="mono-num text-xs" style={{ color: "var(--text-secondary)" }}>
                    active {health.active_jobs} / queued {health.queued_jobs}
                  </span>
                )}
              </div>
              {health?.store && (
                <div className="mono-num mt-1 text-[11px]" style={{ color: "var(--text-muted)" }}>
                  store: {health.store}
                  {health.recovered_interrupted_jobs ? ` (recovered ${health.recovered_interrupted_jobs})` : ""}
                </div>
              )}
            </div>

            <div
              className="rounded-md border p-3.5"
              style={{ backgroundColor: "var(--bg-subtle)", borderColor: "var(--border-subtle)" }}
            >
              <div className="flex items-center justify-between text-xs" style={{ color: "var(--text-muted)" }}>
                <span>Compute Acceleration</span>
                <Cpu className="h-3.5 w-3.5" style={{ color: "var(--accent-fg)" }} aria-hidden="true" />
              </div>
              <div className="mt-1.5 text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                {systemInfo
                  ? systemInfo.cuda_available
                    ? systemInfo.cuda_device_name ?? "CUDA GPU Ready"
                    : `${systemInfo.cpu_physical_cores}C CPU Mode`
                  : "Detecting..."}
              </div>
              <div className="mono-num mt-1 text-[11px]" style={{ color: "var(--text-muted)" }}>
                {systemInfo
                  ? `PyTorch ${systemInfo.torch_version} · ${systemInfo.cpu_physical_cores}P / ${systemInfo.cpu_logical_cores}T`
                  : "Querying hardware"}
              </div>
            </div>

            <div
              className="rounded-md border p-3.5"
              style={{ backgroundColor: "var(--bg-subtle)", borderColor: "var(--border-subtle)" }}
            >
              <div className="flex items-center justify-between text-xs" style={{ color: "var(--text-muted)" }}>
                <span>Supported Model Types</span>
                <Database className="h-3.5 w-3.5" style={{ color: "var(--accent-fg)" }} aria-hidden="true" />
              </div>
              <div className="mono-num mt-1.5 text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                {systemInfo ? systemInfo.supported_model_types.join(", ") : "—"}
              </div>
              <div className="mt-1 text-[11px]" style={{ color: "var(--text-muted)" }}>
                {systemInfo
                  ? `TF32 ${systemInfo.allow_tf32 ? "enabled" : "strictly disabled"} (allow_tf32=${String(
                      systemInfo.allow_tf32,
                    )})`
                  : "Checking numerical precision policy"}
              </div>
            </div>

            <div
              className="rounded-md border p-3.5"
              style={{ backgroundColor: "var(--bg-subtle)", borderColor: "var(--border-subtle)" }}
            >
              <div className="flex items-center justify-between text-xs" style={{ color: "var(--text-muted)" }}>
                <span>API Resource Guardrails</span>
                <ShieldCheck className="h-3.5 w-3.5" style={{ color: "var(--pass-fg)" }} aria-hidden="true" />
              </div>
              <div className="mono-num mt-1.5 text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                {formatIntEn(maxDefaultGrid)} pts max
              </div>
              <div className="mono-num mt-1 text-[11px]" style={{ color: "var(--text-muted)" }}>
                2D canonical {formatIntEn(maxCanon2DGrid)} · timeout {systemInfo?.resource_limits.job_timeout_s ?? 120}s ·
                train &le; {formatIntEn(maxAdamSteps)}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Canonical Problem Configurations */}
      <section aria-labelledby="overview-cases-heading" className="space-y-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <h2 id="overview-cases-heading" className="text-base font-semibold" style={{ color: "var(--text-primary)" }}>
              Canonical Benchmark Configurations
            </h2>
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              Validated physical presets from <span className="mono-num">thermosim.physics</span> with material
              properties, boundary conditions, and checkpoint provenance.
            </p>
          </div>
        </div>

        {cases.length === 0 ? (
          <div
            className="rounded-lg border border-dashed px-4 py-8 text-center text-xs"
            style={{
              backgroundColor: "var(--bg-surface)",
              borderColor: "var(--border-strong)",
              color: "var(--text-muted)",
            }}
          >
            {health ? "Loading canonical benchmark specifications..." : "Canonical presets unavailable while backend is offline."}
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {cases.map((c) => {
              const badge = caseBadgeMeta(c);
              return (
                <article
                  key={c.case_id}
                  aria-labelledby={`case-title-${c.case_id}`}
                  className="flex flex-col justify-between rounded-lg border p-4 transition-colors"
                  style={{
                    backgroundColor: "var(--bg-surface)",
                    borderColor: "var(--border-subtle)",
                  }}
                >
                  <div className="space-y-3">
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <h3
                          id={`case-title-${c.case_id}`}
                          className="mono-num text-sm font-semibold"
                          style={{ color: "var(--accent-fg)" }}
                        >
                          {c.case_id}
                        </h3>
                        <span
                          className="rounded border px-1.5 py-0.5 text-[10px] font-medium"
                          style={{
                            backgroundColor: "var(--bg-subtle)",
                            borderColor: "var(--border-subtle)",
                            color: "var(--text-secondary)",
                          }}
                        >
                          {c.dimension}D
                        </span>
                      </div>
                      <span
                        title={badge.title}
                        data-validation-tone={badge.tone}
                        className="rounded border px-2 py-0.5 text-[11px] font-medium"
                        style={badgeStyleForTone(badge.tone)}
                      >
                        {badge.label}
                      </span>
                    </div>

                    <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                      {c.description}
                    </p>

                    <dl
                      className="grid grid-cols-2 gap-x-3 gap-y-2 rounded border p-2.5 text-xs"
                      style={{
                        backgroundColor: "var(--bg-subtle)",
                        borderColor: "var(--border-subtle)",
                      }}
                    >
                      <div>
                        <dt className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                          Material
                        </dt>
                        <dd className="mono-num break-words" style={{ color: "var(--text-primary)" }}>
                          {c.material_name}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                          Units
                        </dt>
                        <dd className="mono-num break-words" style={{ color: "var(--text-primary)" }}>
                          {c.units}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                          Domain
                        </dt>
                        <dd className="mono-num" style={{ color: "var(--text-primary)" }}>
                          {c.dimension === 2 && c.Ly !== null ? `${c.Lx} × ${c.Ly}` : `Lx=${c.Lx}`}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                          Duration t_max
                        </dt>
                        <dd className="mono-num" style={{ color: "var(--text-primary)" }}>
                          {c.t_max}
                        </dd>
                      </div>
                    </dl>
                  </div>

                  <div
                    className="mt-4 flex items-center justify-between border-t pt-3"
                    style={{ borderColor: "var(--border-subtle)" }}
                  >
                    <span className="mono-num text-[11px]" style={{ color: "var(--text-muted)" }}>
                      Modes: {c.supported_execution_modes.join(", ")}
                    </span>
                    <button
                      type="button"
                      aria-label={`Configure ${c.case_id}`}
                      onClick={() => onOpenCase(c.case_id)}
                      className="rounded border px-2.5 py-1 text-xs font-medium transition-colors"
                      style={{
                        backgroundColor: "var(--accent-bg)",
                        borderColor: "var(--accent-border)",
                        color: "var(--accent-fg)",
                      }}
                    >
                      Configure
                    </button>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>

      {/* Session Simulation History */}
      <section
        aria-labelledby="overview-history-heading"
        className="rounded-lg border p-5"
        style={{
          backgroundColor: "var(--bg-surface)",
          borderColor: "var(--border-subtle)",
        }}
      >
        <div>
          <h2 id="overview-history-heading" className="text-base font-semibold" style={{ color: "var(--text-primary)" }}>
            Session Simulation History
          </h2>
          <p className="text-xs" style={{ color: "var(--text-muted)" }}>
            Runs submitted to the active FastAPI backend during this browser session (zero fabricated history).
          </p>
        </div>

        {recentRuns.length === 0 ? (
          <div
            className="mt-4 rounded-md border border-dashed px-4 py-6 text-center text-xs"
            style={{
              backgroundColor: "var(--bg-subtle)",
              borderColor: "var(--border-strong)",
              color: "var(--text-muted)",
            }}
          >
            No simulations executed in this session yet. Select a canonical preset above or open the Simulation
            Workspace to run a PINN or reference simulation.
          </div>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b text-[11px] uppercase tracking-wider" style={{ borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}>
                  <th className="py-2 pr-3">ID</th>
                  <th className="py-2 pr-3">Case</th>
                  <th className="py-2 pr-3">Mode</th>
                  <th className="py-2 pr-3">Architecture</th>
                  <th className="py-2 pr-3">Device / Backend</th>
                  <th className="py-2 pr-3">Validation</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Elapsed</th>
                  <th className="py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="mono-num divide-y" style={{ borderColor: "var(--border-subtle)" }}>
                {recentRuns.map((run) => {
                  const rb = recentRunBadgeMeta(run);
                  return (
                    <tr key={run.simulation_id} style={{ color: "var(--text-secondary)" }}>
                      <td className="py-2 pr-3" style={{ color: "var(--accent-fg)" }}>
                        {run.simulation_id}
                      </td>
                      <td className="py-2 pr-3">{run.case_id}</td>
                      <td className="py-2 pr-3">{run.execution_mode}</td>
                      <td className="py-2 pr-3">{run.model_type ?? "—"}</td>
                      <td className="py-2 pr-3">
                        {run.compute_device}
                        {run.parallel_backend && run.parallel_backend !== "auto" ? ` (${run.parallel_backend})` : ""}
                      </td>
                      <td className="py-2 pr-3 font-sans whitespace-nowrap">
                        <span
                          title={run.validation_label}
                          data-validation-tone={rb.tone}
                          className="inline-block rounded border px-1.5 py-0.5 text-[10px] font-medium"
                          style={badgeStyleForTone(rb.tone)}
                        >
                          {rb.label}
                        </span>
                      </td>
                      <td className="py-2 pr-3">
                        {run.status_unavailable ? `${run.status} (unavailable)` : run.status}
                      </td>
                      <td className="py-2 pr-3">
                        {run.execution_time_s !== null ? `${run.execution_time_s.toFixed(3)} s` : "—"}
                      </td>
                      <td className="py-2 text-right font-sans">
                        <button
                          type="button"
                          disabled={run.status !== "completed"}
                          onClick={() => onInspectSimulation(run.simulation_id)}
                          aria-label={`Inspect ${run.simulation_id}`}
                          className="rounded border px-2.5 py-1 text-xs font-medium disabled:cursor-not-allowed disabled:opacity-40"
                          style={{
                            backgroundColor: "var(--bg-subtle)",
                            borderColor: "var(--border-subtle)",
                            color: "var(--text-primary)",
                          }}
                        >
                          Inspect
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
