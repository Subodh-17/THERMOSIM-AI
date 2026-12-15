import { ArrowRight, CheckCircle2, Cpu, Database, FlaskConical, PlayCircle, Server, ShieldCheck } from "lucide-react";
import type { CaseSummaryResponse, HealthResponse, RecentRunSummary, SystemInfoResponse } from "../types/api";

interface OverviewDashboardProps {
  health: HealthResponse | null;
  systemInfo: SystemInfoResponse | null;
  cases: CaseSummaryResponse[];
  recentRuns: RecentRunSummary[];
  onOpenCase: (caseId: string) => void;
  onInspectSimulation: (simId: string) => void;
  onGoToWorkspace: () => void;
}

export function OverviewDashboard({
  health,
  systemInfo,
  cases,
  recentRuns,
  onOpenCase,
  onInspectSimulation,
  onGoToWorkspace,
}: OverviewDashboardProps) {
  return (
    <div className="space-y-6">
      {/* Identity & Engine Status Header */}
      <section className="rounded-lg border border-slate-800 bg-[#0f1726] p-5 sm:p-6">
        <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2 text-xs font-medium text-cyan-300">
              <span className="rounded border border-cyan-500/40 bg-cyan-500/10 px-2 py-0.5">
                Physics-Informed Heat Transfer Workbench
              </span>
              <span className="mono-num text-slate-400">Governing PDE: rho * cp * dT/dt = div(k * grad(T)) + q&apos;&apos;&apos;</span>
            </div>
            <h1 className="text-xl font-semibold tracking-tight text-slate-100 sm:text-2xl">
              THERMOSIM AI Scientific Simulation Portal
            </h1>
            <p className="max-w-3xl text-sm text-slate-400">
              Explore 1D and 2D transient heat conduction across validated{" "}
              <span className="mono-num text-slate-200">HeatPINN</span> and{" "}
              <span className="mono-num text-slate-200">StepLiftedHeatPINN</span> checkpoints, inspect First-Law
              energy conservation, run custom configurations, and compare predictions against analytical or
              Crank&ndash;Nicolson reference solvers.
            </p>
          </div>

          <button
            type="button"
            onClick={onGoToWorkspace}
            className="inline-flex shrink-0 items-center gap-2 rounded-md border border-cyan-400/50 bg-cyan-500/15 px-4 py-2.5 text-sm font-medium text-cyan-100 transition-colors hover:bg-cyan-500/25"
          >
            <PlayCircle className="h-4 w-4" aria-hidden="true" />
            <span>Open Simulation Workspace</span>
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        {/* Live System Telemetry Row */}
        <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-md border border-slate-800 bg-[#080d17] p-3.5">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>Backend Connection</span>
              <Server className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
            </div>
            <div className="mt-1.5 flex items-baseline gap-2">
              <span className={`text-sm font-semibold ${health ? "text-emerald-300" : "text-rose-300"}`}>
                {health ? "Connected" : "Unavailable"}
              </span>
              {health && (
                <span className="mono-num text-xs text-slate-400">
                  active {health.active_jobs} / queued {health.queued_jobs}
                </span>
              )}
            </div>
          </div>

          <div className="rounded-md border border-slate-800 bg-[#080d17] p-3.5">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>Compute Acceleration</span>
              <Cpu className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
            </div>
            <div className="mt-1.5 text-sm font-semibold text-slate-100">
              {systemInfo
                ? systemInfo.cuda_available
                  ? systemInfo.cuda_device_name ?? "CUDA Ready"
                  : `CPU (${systemInfo.cpu_physical_cores} Physical Cores)`
                : "Detecting..."}
            </div>
            {systemInfo && (
              <div className="mono-num mt-0.5 text-[11px] text-slate-400">
                PyTorch {systemInfo.torch_version} &bull; {systemInfo.cpu_physical_cores}P / {systemInfo.cpu_logical_cores}T
              </div>
            )}
          </div>

          <div className="rounded-md border border-slate-800 bg-[#080d17] p-3.5">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>Supported Model Types</span>
              <Database className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
            </div>
            <div className="mono-num mt-1.5 text-sm font-semibold text-slate-100">
              {systemInfo ? systemInfo.supported_model_types.join(", ") : "mlp, step_lifted"}
            </div>
            <div className="mt-0.5 text-[11px] text-slate-400">TF32 strictly disabled (allow_tf32=false)</div>
          </div>

          <div className="rounded-md border border-slate-800 bg-[#080d17] p-3.5">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>API Resource Guardrails</span>
              <ShieldCheck className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
            </div>
            <div className="mono-num mt-1.5 text-sm font-semibold text-slate-100">
              {systemInfo ? `${systemInfo.resource_limits.max_total_grid_points.toLocaleString()} pts max` : "250,000 pts"}
            </div>
            <div className="mono-num mt-0.5 text-[11px] text-slate-400">
              {systemInfo
                ? `timeout ${systemInfo.resource_limits.job_timeout_s}s • train <= ${systemInfo.resource_limits.max_train_adam_steps} steps`
                : "Bounded execution"}
            </div>
          </div>
        </div>
      </section>

      {/* Canonical Heat-Transfer Cases Grid */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-slate-100">Canonical Benchmark Configurations</h2>
            <p className="text-xs text-slate-400">
              Validated physical presets from <span className="mono-num">thermosim.physics</span> with exact material
              units, boundary specifications, and checkpoint provenance.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {cases.map((c) => (
            <article
              key={c.case_id}
              className="flex flex-col justify-between rounded-lg border border-slate-800 bg-[#0f1726] p-4 transition-colors hover:border-slate-700"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <h3 className="mono-num text-sm font-semibold text-cyan-300">{c.case_id}</h3>
                    <span className="rounded border border-slate-700 bg-slate-800/80 px-1.5 py-0.5 text-[10px] font-medium text-slate-300">
                      {c.dimension}D
                    </span>
                  </div>
                  {c.checkpoint_available ? (
                    <span className="inline-flex items-center gap-1 rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-medium text-emerald-300">
                      <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                      <span>{c.model_type === "step_lifted" ? "StepLiftedHeatPINN" : "HeatPINN"}</span>
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 rounded border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-medium text-amber-300">
                      <FlaskConical className="h-3 w-3" aria-hidden="true" />
                      <span>Reference Only</span>
                    </span>
                  )}
                </div>

                <p className="mt-2 text-xs leading-relaxed text-slate-300">{c.description}</p>

                <dl className="mono-num mt-3 grid grid-cols-2 gap-x-3 gap-y-1.5 rounded border border-slate-800/80 bg-[#080d17] p-2.5 text-[11px]">
                  <div>
                    <dt className="text-slate-500">Material</dt>
                    <dd className="truncate text-slate-200">{c.material_name}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Units</dt>
                    <dd className="truncate text-slate-200">{c.units}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Domain</dt>
                    <dd className="text-slate-200">
                      {c.dimension === 1 ? `Lx=${c.Lx}` : `${c.Lx} x ${c.Ly}`}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Duration t_max</dt>
                    <dd className="text-slate-200">{c.t_max}</dd>
                  </div>
                </dl>
              </div>

              <div className="mt-4 flex items-center justify-between border-t border-slate-800/80 pt-3">
                <span className="text-[11px] text-slate-400">
                  Modes: {c.supported_execution_modes.join(", ")}
                </span>
                <button
                  type="button"
                  onClick={() => onOpenCase(c.case_id)}
                  className="rounded border border-cyan-500/40 bg-cyan-500/10 px-2.5 py-1 text-xs font-medium text-cyan-200 transition-colors hover:bg-cyan-500/20"
                >
                  Configure
                </button>
              </div>
            </article>
          ))}
        </div>
      </section>

      {/* Recent Session Simulations */}
      <section className="rounded-lg border border-slate-800 bg-[#0f1726] p-5">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-slate-100">Session Simulation History</h2>
            <p className="text-xs text-slate-400">
              Runs submitted to the active FastAPI backend during this browser session (zero fabricated history).
            </p>
          </div>
        </div>

        {recentRuns.length === 0 ? (
          <div className="mt-4 rounded-md border border-dashed border-slate-700 bg-[#080d17] px-4 py-6 text-center text-xs text-slate-400">
            No simulations executed in this session yet. Select a canonical preset above or open the Simulation
            Workspace to run a PINN or reference simulation.
          </div>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-[11px] uppercase tracking-wider text-slate-400">
                  <th className="py-2 pr-3">ID</th>
                  <th className="py-2 pr-3">Case</th>
                  <th className="py-2 pr-3">Mode</th>
                  <th className="py-2 pr-3">Architecture</th>
                  <th className="py-2 pr-3">Device</th>
                  <th className="py-2 pr-3">Validation</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Elapsed</th>
                  <th className="py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="mono-num divide-y divide-slate-800/70">
                {recentRuns.map((run) => (
                  <tr key={run.simulation_id} className="text-slate-300">
                    <td className="py-2 pr-3 text-cyan-300">{run.simulation_id}</td>
                    <td className="py-2 pr-3">{run.case_id}</td>
                    <td className="py-2 pr-3">{run.execution_mode}</td>
                    <td className="py-2 pr-3">{run.model_type ?? "reference"}</td>
                    <td className="py-2 pr-3">{run.compute_device}</td>
                    <td className="py-2 pr-3 font-sans whitespace-nowrap">
                      {run.scientifically_validated ? (
                        <span className="inline-block rounded border border-emerald-500/30 bg-emerald-500/10 px-1.5 py-0.5 text-[10px] text-emerald-300">
                          Canonical Validated
                        </span>
                      ) : (
                        <span className="inline-block rounded border border-amber-500/30 bg-amber-500/10 px-1.5 py-0.5 text-[10px] text-amber-300">
                          Custom / Unvalidated
                        </span>
                      )}
                    </td>
                    <td className="py-2 pr-3">{run.status}</td>
                    <td className="py-2 pr-3">
                      {run.execution_time_s !== null ? `${run.execution_time_s.toFixed(3)} s` : "—"}
                    </td>
                    <td className="py-2 text-right font-sans">
                      <button
                        type="button"
                        disabled={run.status !== "completed"}
                        onClick={() => onInspectSimulation(run.simulation_id)}
                        className="rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 hover:border-cyan-500/50 hover:text-cyan-200 disabled:cursor-not-allowed disabled:opacity-40"
                      >
                        Inspect
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
