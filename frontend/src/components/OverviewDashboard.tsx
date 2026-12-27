import { useState } from "react";
import { ArrowRight, Cpu, Database, Gauge, PlayCircle, RefreshCw, Server, ShieldCheck } from "lucide-react";
import type {
  CaseSummaryResponse,
  HealthResponse,
  HistoryLoadState,
  RecentRunSummary,
  SystemInfoResponse,
} from "../types/api";
import { RECORDED_ACCURACY } from "../data/recordedAccuracy";
import { executionModeLabel, formatIntEn, formatLargestError } from "../utils/formatting";
import { formatUtcTimestamp, isRunInspectable } from "../utils/historyState";
import { badgeStyleForTone, caseBadgeMeta, recentRunBadgeMeta } from "../utils/validationStyles";
import { RunBlockedNotice } from "./RunBlockedNotice";

interface OverviewDashboardProps {
  health: HealthResponse | null;
  connectionState?: "connecting" | "waking" | "ready" | "reconnecting" | "unavailable";
  systemInfo: SystemInfoResponse | null;
  cases: CaseSummaryResponse[];
  recentRuns: RecentRunSummary[];
  historyTotal?: number;
  historyLimit?: number;
  historyOffset?: number;
  historyHasMore?: boolean;
  historyState?: HistoryLoadState;
  historyStore?: "ok" | "disabled" | null;
  onPageChange?: (nextOffset: number) => void;
  onRetryHistory?: () => void;
  onOpenCase: (caseId: string) => void;
  onInspectSimulation: (simId: string) => void;
  onDeleteSimulation?: (simId: string) => void;
  onGoToWorkspace: () => void;
  onGoToBenchmarks: () => void;
  onViewSample: () => void;
  /** Why a new run cannot start, or null/undefined when it can. */
  runBlocked?: string | null;
}

export function OverviewDashboard({
  health,
  connectionState,
  systemInfo,
  cases,
  recentRuns,
  historyTotal,
  historyLimit = 25,
  historyOffset = 0,
  historyHasMore = false,
  historyState,
  historyStore,
  onPageChange,
  onRetryHistory,
  onOpenCase,
  onInspectSimulation,
  onDeleteSimulation,
  onGoToWorkspace,
  onGoToBenchmarks,
  onViewSample,
  runBlocked = null,
}: OverviewDashboardProps) {
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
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
          <div className="space-y-3.5 lg:col-span-7">
            <h1
              id="overview-portal-heading"
              className="text-2xl font-semibold tracking-tight sm:text-3xl"
              style={{ color: "var(--text-primary)" }}
            >
              THERMOSIM AI
            </h1>

            <p className="text-base font-medium leading-snug" style={{ color: "var(--accent-fg)" }}>
              Physics-informed temperature prediction and heat-transfer simulation.
            </p>

            <p className="max-w-3xl text-sm leading-relaxed" style={{ color: "var(--text-secondary)" }}>
              Simulate transient heat conduction, predict temperature distributions and evaluate physical consistency
              using PINNs and numerical reference solvers.
            </p>

            <div className="mono-num text-xs" style={{ color: "var(--text-muted)" }}>
              Governing equation: ρ · cₚ · ∂T/∂t = ∇·(k ∇T) + q‴
            </div>

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <button
                type="button"
                onClick={onViewSample}
                className="btn-primary inline-flex items-center gap-2 rounded-md px-4 py-2 text-sm font-medium"
              >
                <PlayCircle className="h-4 w-4" aria-hidden="true" />
                <span>View sample result</span>
              </button>
              <button
                type="button"
                onClick={onGoToWorkspace}
                disabled={runBlocked !== null}
                aria-describedby={runBlocked ? "overview-run-blocked" : undefined}
                className="inline-flex items-center gap-2 rounded-md border px-3.5 py-2 text-xs font-medium transition-colors disabled:opacity-60"
                style={{
                  backgroundColor: "var(--bg-subtle)",
                  borderColor: "var(--border-subtle)",
                  color: "var(--text-secondary)",
                }}
              >
                <span>New Simulation</span>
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
                <span>Performance Benchmarks</span>
              </button>
            </div>
            {runBlocked && <RunBlockedNotice id="overview-run-blocked" reason={runBlocked} />}
          </div>

          {/* Right Compact System & Compute Details Panel */}
          <aside
            aria-label="System and compute details"
            aria-live="polite"
            className="space-y-2.5 lg:col-span-5"
          >
            <div className="flex items-center justify-between text-xs font-medium" style={{ color: "var(--text-muted)" }}>
              <span>System &amp; Compute Details</span>
            </div>
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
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
                    style={{
                      color: health
                        ? "var(--pass-fg)"
                        : connectionState === "connecting" || connectionState === "waking" || connectionState === "reconnecting"
                          ? "var(--warn-fg)"
                          : "var(--fail-fg)",
                    }}
                  >
                    {health
                      ? "Connected"
                      : connectionState === "waking"
                        ? "Waking server…"
                        : connectionState === "connecting"
                          ? "Connecting…"
                          : connectionState === "reconnecting"
                            ? "Reconnecting…"
                            : "Unavailable"}
                  </span>
                  {health && (
                    <span className="mono-num text-xs" style={{ color: "var(--text-secondary)" }}>
                      {health.active_jobs} active · {health.queued_jobs} queued
                    </span>
                  )}
                </div>
                {health?.store && (
                  <div className="mono-num mt-1 text-[11px]" style={{ color: "var(--text-muted)" }}>
                    {health.deployment_mode === "hybrid_api"
                      ? `API live · worker ${health.worker_status ?? "offline"} · store ${health.store}`
                      : `Store: ${health.store}`}
                    {health.recovered_interrupted_jobs ? ` (recovered ${health.recovered_interrupted_jobs})` : ""}
                  </div>
                )}
              </div>

              <div
                className="rounded-md border p-3.5"
                style={{ backgroundColor: "var(--bg-subtle)", borderColor: "var(--border-subtle)" }}
              >
                <div className="flex items-center justify-between text-xs" style={{ color: "var(--text-muted)" }}>
                  <span>Compute Device</span>
                  <Cpu className="h-3.5 w-3.5" style={{ color: "var(--accent-fg)" }} aria-hidden="true" />
                </div>
                <div className="mt-1.5 text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                  {systemInfo
                    ? systemInfo.cuda_available
                      ? systemInfo.cuda_device_name ?? "CUDA GPU Ready"
                      : systemInfo.deployment_mode === "hybrid_api"
                        ? "CPU Ref Only (No GPU)"
                        : `${systemInfo.cpu_physical_cores}C CPU Mode`
                    : health
                      ? "Detecting..."
                      : "—"}
                </div>
                <div className="mono-num mt-1 text-[11px]" style={{ color: "var(--text-muted)" }}>
                  {systemInfo
                    ? `${systemInfo.torch_version ? `PyTorch ${systemInfo.torch_version}` : "Control Plane"} · ${systemInfo.cpu_physical_cores}P / ${systemInfo.cpu_logical_cores}T`
                    : health
                      ? "Querying hardware"
                      : connectionState === "connecting" || connectionState === "waking" || connectionState === "reconnecting"
                        ? "Waiting for backend to wake"
                        : "Not reported (backend unavailable)"}
                </div>
              </div>

              <div
                className="rounded-md border p-3.5"
                style={{ backgroundColor: "var(--bg-subtle)", borderColor: "var(--border-subtle)" }}
              >
                <div className="flex items-center justify-between text-xs" style={{ color: "var(--text-muted)" }}>
                  <span>Model Architectures</span>
                  <Database className="h-3.5 w-3.5" style={{ color: "var(--accent-fg)" }} aria-hidden="true" />
                </div>
                <div className="mono-num mt-1.5 text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                  {systemInfo ? systemInfo.supported_model_types.join(", ") : "—"}
                </div>
                <div className="mt-1 text-[11px]" style={{ color: "var(--text-muted)" }}>
                  {systemInfo
                    ? `FP32 precision (allow_tf32=${String(systemInfo.allow_tf32)})`
                    : "Precision policy unavailable"}
                </div>
              </div>

              <div
                className="rounded-md border p-3.5"
                style={{ backgroundColor: "var(--bg-subtle)", borderColor: "var(--border-subtle)" }}
              >
                <div className="flex items-center justify-between text-xs" style={{ color: "var(--text-muted)" }}>
                  <span>Grid &amp; Resource Limits</span>
                  <ShieldCheck className="h-3.5 w-3.5" style={{ color: "var(--pass-fg)" }} aria-hidden="true" />
                </div>
                {/* Limits come from the live backend only: offline, show nothing rather than defaults that look live. */}
                <div className="mono-num mt-1.5 text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                  {systemInfo ? `${formatIntEn(maxDefaultGrid)} pts max` : "—"}
                </div>
                <div className="mono-num mt-1 text-[11px]" style={{ color: "var(--text-muted)" }}>
                  {systemInfo ? (
                    <>
                      2D preset {formatIntEn(maxCanon2DGrid)} · timeout {systemInfo.resource_limits.job_timeout_s}s · train
                      &le; {formatIntEn(maxAdamSteps)}
                    </>
                  ) : (
                    "Not reported (backend unavailable)"
                  )}
                </div>
              </div>
            </div>
          </aside>
        </div>
      </section>

      {/* Canonical Problem Configurations */}
      <section aria-labelledby="overview-cases-heading" className="space-y-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <h2 id="overview-cases-heading" className="text-base font-semibold" style={{ color: "var(--text-primary)" }}>
              Physical Benchmark Configurations
            </h2>
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              Validated transient heat-conduction setups with material properties, boundary conditions, and checkpoint
              provenance.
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
            {health
              ? "Loading canonical benchmark specifications..."
              : connectionState === "waking" || connectionState === "connecting" || connectionState === "reconnecting"
                ? "Connecting to backend to load canonical benchmark specifications (free-tier servers can take ~30–60s to wake)."
                : "Canonical presets unavailable while backend is offline."}
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {cases.map((c) => {
              const badge = caseBadgeMeta(c);
              // Dimensionless parity case (Case-0) has no physical units; every SI case is in m and s.
              const isSI = c.units.startsWith("SI");
              const lenU = isSI ? " m" : "";
              const timeU = isSI ? " s" : "";
              const accuracy = RECORDED_ACCURACY[c.case_id];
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
                          {c.dimension === 2 && c.Ly !== null
                            ? `${c.Lx}${lenU} × ${c.Ly}${lenU}`
                            : `${c.Lx}${lenU}`}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                          Duration t_max
                        </dt>
                        <dd className="mono-num" style={{ color: "var(--text-primary)" }}>
                          {c.t_max}
                          {timeU}
                        </dd>
                      </div>
                      {accuracy && (
                        <div className="col-span-2">
                          <dt className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                            Recorded PINN error
                          </dt>
                          <dd className="mono-num" style={{ color: "var(--text-primary)" }}>
                            {(accuracy.relative_l2_delta_t * 100).toFixed(3)}% relative L2; largest {formatLargestError(c.case_id)}
                          </dd>
                        </div>
                      )}
                    </dl>
                  </div>

                  <div
                    className="mt-4 flex items-center justify-between gap-3 border-t pt-3"
                    style={{ borderColor: "var(--border-subtle)" }}
                  >
                    <span className="mono-num min-w-0 text-[11px]" style={{ color: "var(--text-muted)" }}>
                      Modes: {c.supported_execution_modes.map(executionModeLabel).join(" · ")}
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
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 id="overview-history-heading" className="text-base font-semibold" style={{ color: "var(--text-primary)" }}>
              Session Simulation History
            </h2>
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              {historyStore === "disabled"
                ? "Runs from this session only, held in memory (persistent storage is disabled)."
                : "Simulation runs recorded and persisted by the backend."}
            </p>
          </div>
          {typeof historyTotal === "number" && historyTotal > 0 && (
            <span className="mono-num text-[11px]" style={{ color: "var(--text-muted)" }}>
              Showing {historyOffset + 1}–{Math.min(historyOffset + recentRuns.length, historyTotal)} of {formatIntEn(historyTotal)}
            </span>
          )}
        </div>

        {historyState && (historyState.phase === "reconnecting" || historyState.phase === "unavailable" || historyState.phase === "error") && (
          <div
            role="status"
            aria-live="polite"
            className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-md border px-3 py-2 text-xs"
            style={{
              backgroundColor: historyState.phase === "error" ? "var(--fail-bg)" : "var(--warn-bg)",
              borderColor: historyState.phase === "error" ? "var(--fail-border)" : "var(--warn-border)",
              color: historyState.phase === "error" ? "var(--fail-fg)" : "var(--warn-fg)",
            }}
          >
            <span>
              {historyState.phase === "reconnecting"
                ? `Reconnecting to backend history store: ${historyState.message}`
                : historyState.phase === "unavailable"
                  ? `Simulation history temporarily unavailable: ${historyState.message}`
                  : `Unable to load simulation history: ${historyState.message}`}
            </span>
            {onRetryHistory && (
              <button
                type="button"
                onClick={onRetryHistory}
                className="inline-flex items-center gap-1 rounded border px-2 py-1 text-[11px] font-medium"
                style={{
                  backgroundColor: "var(--bg-surface)",
                  borderColor: "var(--border-subtle)",
                  color: "var(--text-primary)",
                }}
              >
                <RefreshCw className="h-3 w-3" aria-hidden="true" />
                Retry History
              </button>
            )}
          </div>
        )}

        {historyState?.phase === "loading" && recentRuns.length === 0 ? (
          <div
            role="status"
            aria-live="polite"
            className="mt-4 rounded-md border border-dashed px-4 py-6 text-center text-xs"
            style={{
              backgroundColor: "var(--bg-subtle)",
              borderColor: "var(--border-strong)",
              color: "var(--text-muted)",
            }}
          >
            Loading persistent simulation history...
          </div>
        ) : recentRuns.length === 0 ? (
          <div
            className="mt-4 rounded-md border border-dashed px-4 py-6 text-center text-xs"
            style={{
              backgroundColor: "var(--bg-subtle)",
              borderColor: "var(--border-strong)",
              color: "var(--text-muted)",
            }}
          >
            {historyState?.phase === "sign_in_required"
              ? "Sign in to see your simulation history. Runs are private to each account."
              : historyState && historyState.phase !== "ready"
              ? "No cached simulation runs loaded yet. Retry once backend connectivity is restored."
              : "No simulations executed yet. Select a canonical preset above or open the Simulation Workspace to run a PINN or reference simulation."}
          </div>
        ) : (
          <div className="mt-4 overflow-x-auto" tabIndex={0} role="region" aria-label="Simulation history table (scrolls horizontally)">
            <table className="w-full min-w-[860px] whitespace-nowrap text-left text-xs">
              <thead>
                <tr className="border-b text-[11px] uppercase tracking-wider" style={{ borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}>
                  <th className="py-2 pr-3">ID</th>
                  <th className="py-2 pr-3">Case</th>
                  <th className="py-2 pr-3">Mode</th>
                  <th className="py-2 pr-3">Architecture</th>
                  <th className="py-2 pr-3">Device / Backend</th>
                  <th className="py-2 pr-3">Validation</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Submitted</th>
                  <th className="py-2 pr-3">Elapsed</th>
                  <th className="py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="mono-num divide-y" style={{ borderColor: "var(--border-subtle)" }}>
                {recentRuns.map((run) => {
                  const rb = recentRunBadgeMeta(run);
                  const canInspect = isRunInspectable(run);
                  const statusSummary = run.status_unavailable
                    ? `${run.status} (unavailable)`
                    : run.is_interrupted
                      ? "failed (interrupted)"
                      : run.status === "completed" && run.results_status && run.results_status !== "available"
                        ? `completed (${run.results_status})`
                        : run.status;
                  const actionText =
                    run.results_status === "expired"
                      ? "Expired"
                      : run.results_status === "corrupt"
                        ? "Corrupt"
                        : run.is_interrupted
                          ? "Interrupted"
                          : run.status === "completed" && !canInspect
                            ? "Unavailable"
                            : "Inspect";
                  const actionAriaLabel = canInspect
                    ? `Inspect ${run.simulation_id}`
                    : `Inspect ${run.simulation_id} unavailable (${actionText.toLowerCase()})`;
                  return (
                    <tr key={run.simulation_id} style={{ color: "var(--text-secondary)" }}>
                      <td className="py-2 pr-3" style={{ color: "var(--accent-fg)" }}>
                        {run.simulation_id}
                      </td>
                      <td className="py-2 pr-3">{run.case_id}</td>
                      <td className="py-2 pr-3" title={run.execution_mode}>{executionModeLabel(run.execution_mode)}</td>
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
                      <td className="py-2 pr-3 whitespace-nowrap" title={run.error?.message ?? run.stage ?? run.status}>
                        {statusSummary}
                      </td>
                      <td className="py-2 pr-3 whitespace-nowrap" title={run.created_at_utc}>
                        {formatUtcTimestamp(run.created_at_utc)}
                      </td>
                      <td className="py-2 pr-3 whitespace-nowrap">
                        {run.execution_time_s !== null ? `${run.execution_time_s.toFixed(3)} s` : "—"}
                      </td>
                      <td className="py-2 text-right font-sans">
                        <div className="inline-flex items-center justify-end gap-1.5">
                          <button
                            type="button"
                            disabled={!canInspect}
                            onClick={() => onInspectSimulation(run.simulation_id)}
                            aria-label={actionAriaLabel}
                            title={
                              canInspect
                                ? `Load results for ${run.simulation_id}`
                                : run.error?.message ?? `Results ${run.results_status ?? run.status}`
                            }
                            className="rounded border px-2.5 py-1 text-xs font-medium disabled:cursor-not-allowed disabled:opacity-40"
                            style={{
                              backgroundColor: "var(--bg-subtle)",
                              borderColor: "var(--border-subtle)",
                              color: "var(--text-primary)",
                            }}
                          >
                            {actionText}
                          </button>
                          {onDeleteSimulation && (run.status === "completed" || run.status === "failed" || run.status === "cancelled") && (
                            confirmDeleteId === run.simulation_id ? (
                              <>
                                <button
                                  type="button"
                                  aria-label={`Confirm delete ${run.simulation_id}`}
                                  onClick={() => {
                                    setConfirmDeleteId(null);
                                    onDeleteSimulation(run.simulation_id);
                                  }}
                                  className="rounded border px-2 py-1 text-xs font-medium"
                                  style={{
                                    backgroundColor: "rgba(239, 68, 68, 0.16)",
                                    borderColor: "rgba(239, 68, 68, 0.45)",
                                    color: "var(--status-error-fg, #f87171)",
                                  }}
                                >
                                  Confirm
                                </button>
                                <button
                                  type="button"
                                  aria-label={`Cancel delete ${run.simulation_id}`}
                                  onClick={() => setConfirmDeleteId(null)}
                                  className="rounded border px-2 py-1 text-xs font-medium"
                                  style={{
                                    backgroundColor: "var(--bg-subtle)",
                                    borderColor: "var(--border-subtle)",
                                    color: "var(--text-secondary)",
                                  }}
                                >
                                  Cancel
                                </button>
                              </>
                            ) : (
                              <button
                                type="button"
                                aria-label={run.deletion_pending ? `Retry deleting ${run.simulation_id}` : `Delete ${run.simulation_id}`}
                                title={
                                  run.deletion_pending
                                    ? "Deletion pending: the stored result could not be removed yet. Retrying is safe."
                                    : undefined
                                }
                                onClick={() => setConfirmDeleteId(run.simulation_id)}
                                className="rounded border px-2 py-1 text-xs font-medium"
                                style={{
                                  backgroundColor: "var(--bg-subtle)",
                                  borderColor: run.deletion_pending ? "var(--warn-border, rgba(245, 158, 11, 0.45))" : "var(--border-subtle)",
                                  color: run.deletion_pending ? "var(--warn-fg)" : "var(--text-secondary)",
                                }}
                              >
                                {run.deletion_pending ? "Retry delete" : "Delete"}
                              </button>
                            )
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>

            {onPageChange && (historyOffset > 0 || historyHasMore) && (
              <div className="mt-3 flex items-center justify-end gap-2 text-xs">
                <button
                  type="button"
                  disabled={historyOffset <= 0}
                  onClick={() => onPageChange(Math.max(0, historyOffset - historyLimit))}
                  className="rounded border px-2.5 py-1 font-medium disabled:cursor-not-allowed disabled:opacity-40"
                  style={{
                    backgroundColor: "var(--bg-subtle)",
                    borderColor: "var(--border-subtle)",
                    color: "var(--text-primary)",
                  }}
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={!historyHasMore}
                  onClick={() => onPageChange(historyOffset + historyLimit)}
                  className="rounded border px-2.5 py-1 font-medium disabled:cursor-not-allowed disabled:opacity-40"
                  style={{
                    backgroundColor: "var(--bg-subtle)",
                    borderColor: "var(--border-subtle)",
                    color: "var(--text-primary)",
                  }}
                >
                  Next
                </button>
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
