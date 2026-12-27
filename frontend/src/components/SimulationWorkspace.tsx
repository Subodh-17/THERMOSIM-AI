import { AlertTriangle, Info, Lock, Play, RefreshCw, RotateCcw, Square, Unlock, WifiOff } from "lucide-react";
import { useCallback, useEffect, useId, useMemo, useState } from "react";
import type {
  BoundaryKind,
  CaseDetailResponse,
  CaseSummaryResponse,
  ComputeDevice,
  ExecutionMode,
  InitialConditionKind,
  ParallelBackend,
  PollingStatusState,
  ReferenceSolverChoice,
  SimulationRunRequest,
  SimulationStatusResponse,
  SystemInfoResponse,
} from "../types/api";
import { computeDiffusivity, formatIntEn, formatScientific, getPhysicalUnitLabels, isCaseDimensionless } from "../utils/formatting";
import {
  type BcDraft,
  type SimulationDraft,
  buildSimulationRequest,
  computeAllowedGridBudget,
  computeDraftEvaluationPoints,
  validateSimulationDraft,
} from "../utils/simulationRequest";
import { DomainSchematic } from "./DomainSchematic";
import { RunBlockedNotice } from "./RunBlockedNotice";

interface SimulationWorkspaceProps {
  cases: CaseSummaryResponse[];
  selectedCaseId: string;
  caseDetail: CaseDetailResponse | null;
  isLoadingCaseDetail?: boolean;
  systemInfo: SystemInfoResponse | null;
  activeJob: SimulationStatusResponse | null;
  pollingState: PollingStatusState;
  isSubmitting: boolean;
  onSelectCase: (caseId: string) => void;
  onSubmitSimulation: (req: SimulationRunRequest) => void;
  onCancelSimulation: (simId: string) => void;
  onResumePolling: (simId: string) => void;
  /** Why a new run cannot start, or null/undefined when it can. */
  /** Why a PINN run cannot start, or null. */
  pinnBlocked?: string | null;
  /** The same for a reference run of this many grid points, which the server may solve without the GPU worker. */
  referenceBlocked?: (points: number) => string | null;
  onViewSample?: () => void;
}

function makeDefaultBcDraft(kind: BoundaryKind = "neumann", value = 0, h = 0, t_inf = 300): BcDraft {
  return { kind, value: String(value), h: String(h), t_inf: String(t_inf) };
}

/** Accessible keyboard/click tooltip trigger rendered OUTSIDE <label> to avoid nested interactive elements. */
function ParamHelpButton({ text, topic }: { text: string; topic: string }) {
  const [open, setOpen] = useState(false);
  const tipId = useId();
  return (
    <span className="relative inline-flex items-center">
      <button
        type="button"
        aria-label={`Help for ${topic}`}
        aria-expanded={open}
        aria-describedby={open ? tipId : undefined}
        title={text}
        onClick={() => setOpen((v) => !v)}
        onBlur={() => setOpen(false)}
        className="inline-flex h-4 w-4 items-center justify-center rounded-full text-xs"
        style={{ color: "var(--text-muted)" }}
      >
        <Info className="h-3.5 w-3.5" aria-hidden="true" />
      </button>
      {open && (
        <span
          id={tipId}
          role="tooltip"
          className="absolute left-0 top-5 z-20 w-64 rounded-md border p-2 text-[11px] leading-snug shadow-md"
          style={{
            backgroundColor: "var(--bg-elevated)",
            borderColor: "var(--border-strong)",
            color: "var(--text-primary)",
          }}
        >
          {text}
        </span>
      )}
    </span>
  );
}

export function SimulationWorkspace({
  cases,
  selectedCaseId,
  caseDetail,
  isLoadingCaseDetail = false,
  systemInfo,
  activeJob,
  pollingState,
  isSubmitting,
  onSelectCase,
  onSubmitSimulation,
  onCancelSimulation,
  onResumePolling,
  pinnBlocked = null,
  referenceBlocked,
  onViewSample,
}: SimulationWorkspaceProps) {
  const [customMode, setCustomMode] = useState(false);
  const [executionMode, setExecutionMode] = useState<ExecutionMode>("pinn_pretrained");
  const [device, setDevice] = useState<ComputeDevice>("auto");
  const [parallelBackend, setParallelBackend] = useState<ParallelBackend>("auto");
  const [referenceSolver, setReferenceSolver] = useState<ReferenceSolverChoice>("auto");

  const [nxStr, setNxStr] = useState("101");
  const [nyStr, setNyStr] = useState("101");
  const [ntStr, setNtStr] = useState("21");
  const [tMaxStr, setTMaxStr] = useState("1000");

  const [matName, setMatName] = useState("Carbon Steel");
  const [kStr, setKStr] = useState("50");
  const [rhoStr, setRhoStr] = useState("7850");
  const [cpStr, setCpStr] = useState("460");
  const [lxStr, setLxStr] = useState("0.2");
  const [lyStr, setLyStr] = useState("0.3");

  const [icKind, setIcKind] = useState<InitialConditionKind>("uniform");
  const [t0Str, setT0Str] = useState("300");
  const [ampStr, setAmpStr] = useState("0");
  const [cxStr, setCxStr] = useState("0.2");
  const [cyStr, setCyStr] = useState("0.15");
  const [sigmaStr, setSigmaStr] = useState("0.05");

  const [bcs, setBcs] = useState<Record<string, BcDraft>>({
    left: makeDefaultBcDraft("dirichlet", 350),
    right: makeDefaultBcDraft("robin", 0, 250, 300),
  });

  const [trainModelType, setTrainModelType] = useState<"mlp" | "step_lifted">("mlp");
  const [adamStepsStr, setAdamStepsStr] = useState("300");
  const [nInteriorStr, setNInteriorStr] = useState("1024");
  const [seedStr, setSeedStr] = useState("42");

  const syncFromCaseDetail = useCallback((detail: CaseDetailResponse) => {
    const m = detail.manifest;
    setCustomMode(false);
    setExecutionMode(detail.checkpoint_available ? "pinn_pretrained" : "reference");
    setReferenceSolver(detail.case_id === "Case-2B" ? "crank_nicolson" : "auto");

    if (m.dimension === 2) {
      setNxStr("51");
      setNyStr("51");
      setNtStr("21");
    } else {
      setNxStr("101");
      setNyStr("51");
      setNtStr("21");
    }
    setTMaxStr(String(m.t_max));
    setMatName(m.material.name);
    setKStr(String(m.material.k));
    setRhoStr(String(m.material.rho));
    setCpStr(String(m.material.cp));
    setLxStr(String(m.geometry.Lx));
    setLyStr(m.geometry.Ly !== null ? String(m.geometry.Ly) : "0.3");

    const icDesc = m.initial_temperature.description.toLowerCase();
    // min/max are sampled on a grid (a Gaussian tail never reaches its baseline exactly), so round at
    // 1e-4 of the range, like the backend's .4g summary: Case-2B reads 300 K + 100 K, not 300.00037 + 99.99963.
    const icRange = m.initial_temperature.max - m.initial_temperature.min;
    const icStep = icRange > 0 ? 10 ** (Math.round(Math.log10(icRange)) - 4) : 1;
    const snapIc = (v: number): number => Number((Math.round(v / icStep) * icStep).toPrecision(12));
    const icMin = snapIc(m.initial_temperature.min);
    const icAmp = snapIc(icRange);
    if (m.initial_temperature.is_uniform) {
      setIcKind("uniform");
      setT0Str(String(m.initial_temperature.min));
      setAmpStr("0");
    } else if (icDesc.includes("gaussian")) {
      setIcKind("gaussian_hotspot");
      setT0Str(String(icMin));
      setAmpStr(String(icAmp));
      setCxStr(String(m.geometry.Lx / 2));
      setCyStr(String((m.geometry.Ly ?? 0.3) / 2));
      setSigmaStr("0.05");
    } else {
      setIcKind("sine");
      setT0Str(String(icMin));
      setAmpStr(String(icAmp));
    }

    const nextBcs: Record<string, BcDraft> = {};
    for (const [face, item] of Object.entries(m.boundary_conditions)) {
      if (item.kind === "robin") {
        nextBcs[face] = makeDefaultBcDraft("robin", 0, item.h ?? 250, item.t_inf ?? 300);
      } else {
        nextBcs[face] = makeDefaultBcDraft(item.kind, item.value ?? 0);
      }
    }
    setBcs(nextBcs);
    setTrainModelType(detail.model_type === "step_lifted" ? "step_lifted" : "mlp");
  }, []);

  useEffect(() => {
    if (caseDetail && caseDetail.case_id === selectedCaseId) {
      syncFromCaseDetail(caseDetail);
    }
  }, [caseDetail, selectedCaseId, syncFromCaseDetail]);

  const dim: 1 | 2 = caseDetail?.manifest.dimension ?? 1;
  // Backend treats custom overrides (case_id: null) strictly in SI units.
  const isDimless = !customMode && isCaseDimensionless(caseDetail?.manifest.units);
  const unitLabels = getPhysicalUnitLabels(isDimless);
  const maxSpatial = systemInfo?.resource_limits.max_spatial_dim ?? 201;
  const maxTime = systemInfo?.resource_limits.max_time_steps ?? 401;
  const maxAdam = systemInfo?.resource_limits.max_train_adam_steps ?? 2000;

  const currentAlpha = computeDiffusivity(Number(kStr), Number(rhoStr), Number(cpStr));
  const draft: SimulationDraft = useMemo(
    () => ({
      selectedCaseId,
      dim,
      customMode,
      isDimensionless: isDimless,
      validatedResolution: caseDetail?.validated_resolution ?? null,
      executionMode,
      device,
      parallelBackend,
      referenceSolver,
      nxStr,
      nyStr,
      ntStr,
      tMaxStr,
      matName,
      kStr,
      rhoStr,
      cpStr,
      lxStr,
      lyStr,
      icKind,
      t0Str,
      ampStr,
      cxStr,
      cyStr,
      sigmaStr,
      bcs,
      trainModelType,
      adamStepsStr,
      nInteriorStr,
      seedStr,
    }),
    [
      selectedCaseId,
      dim,
      customMode,
      isDimless,
      caseDetail,
      executionMode,
      device,
      parallelBackend,
      referenceSolver,
      nxStr,
      nyStr,
      ntStr,
      tMaxStr,
      matName,
      kStr,
      rhoStr,
      cpStr,
      lxStr,
      lyStr,
      icKind,
      t0Str,
      ampStr,
      cxStr,
      cyStr,
      sigmaStr,
      bcs,
      trainModelType,
      adamStepsStr,
      nInteriorStr,
      seedStr,
    ],
  );

  const totalEvalPoints = computeDraftEvaluationPoints(draft);
  const runBlocked = executionMode === "reference" && referenceBlocked ? referenceBlocked(totalEvalPoints) : pinnBlocked;
  const canUseReference = executionMode !== "reference" && pinnBlocked !== null && referenceBlocked?.(0) === null;
  const { maxTotal } = computeAllowedGridBudget(draft, systemInfo);
  const validationErrors = useMemo(() => validateSimulationDraft(draft, systemInfo), [draft, systemInfo]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (validationErrors.length > 0 || runBlocked) return;
    onSubmitSimulation(buildSimulationRequest(draft));
  };

  const matchesActivePoll =
    activeJob !== null && "simulationId" in pollingState && pollingState.simulationId === activeJob.simulation_id;
  const isReconnecting = Boolean(matchesActivePoll && pollingState.phase === "reconnecting");
  const isStatusUnavailable = Boolean(matchesActivePoll && pollingState.phase === "unavailable");
  const isRunning = Boolean(
    activeJob && (activeJob.status === "queued" || activeJob.status === "running") && !isStatusUnavailable,
  );

  const errorBoxId = "workspace-validation-errors";
  const nxInvalid = validationErrors.some((msg) => msg.startsWith("nx "));
  const nyInvalid = validationErrors.some((msg) => msg.startsWith("ny "));
  const ntInvalid = validationErrors.some((msg) => msg.startsWith("nt "));

  const surfaceStyle = {
    backgroundColor: "var(--bg-surface)",
    borderColor: "var(--border-subtle)",
  };
  const inputStyle = {
    backgroundColor: "var(--bg-input)",
    borderColor: "var(--border-strong)",
    color: "var(--text-primary)",
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-5">
      {/* Top Preset & Canonical vs Custom Guard Bar */}
      <div
        className="flex flex-col justify-between gap-4 rounded-lg border p-4 sm:flex-row sm:items-center"
        style={surfaceStyle}
      >
        <div className="flex min-w-0 flex-wrap items-center gap-3">
          <div className="min-w-0 max-w-full">
            {/* Page heading for the view (axe page-has-heading-one; R1-UI-7). */}
            <h1 className="mb-2 text-base font-semibold" style={{ color: "var(--text-primary)" }}>
              Configure Simulation
            </h1>
            <label htmlFor="case-select" className="block text-[11px] font-medium" style={{ color: "var(--text-muted)" }}>
              Canonical Benchmark Preset
            </label>
            <select
              id="case-select"
              value={selectedCaseId}
              onChange={(e) => onSelectCase(e.target.value)}
              className="mono-num mt-1 max-w-full min-w-0 rounded border px-3 py-1.5 text-sm"
              style={inputStyle}
            >
              {cases.map((c) => (
                <option key={c.case_id} value={c.case_id}>
                  {c.case_id} ({c.dimension}D &bull; {c.material_name})
                </option>
              ))}
            </select>
          </div>

          <div className="flex flex-wrap items-center gap-2 pt-4">
            <button
              type="button"
              onClick={() => {
                if (customMode && caseDetail) {
                  syncFromCaseDetail(caseDetail);
                } else {
                  setCustomMode(true);
                  if (executionMode === "pinn_pretrained" || executionMode === "pinn") {
                    setExecutionMode("reference");
                  }
                  if (referenceSolver === "analytical") {
                    setReferenceSolver("auto");
                  }
                }
              }}
              className="inline-flex items-center gap-2 rounded border px-3 py-1.5 text-xs font-medium transition-colors"
              style={
                customMode
                  ? {
                      backgroundColor: "var(--warn-bg)",
                      borderColor: "var(--warn-border)",
                      color: "var(--warn-fg)",
                    }
                  : {
                      backgroundColor: "var(--pass-bg)",
                      borderColor: "var(--pass-border)",
                      color: "var(--pass-fg)",
                    }
              }
            >
              {customMode ? (
                <>
                  <Unlock className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Custom Overrides Active (Unvalidated)</span>
                </>
              ) : (
                <>
                  <Lock className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Canonical Configuration (Locked)</span>
                </>
              )}
            </button>

            {customMode && caseDetail && (
              <button
                type="button"
                onClick={() => syncFromCaseDetail(caseDetail)}
                className="inline-flex items-center gap-1.5 rounded border px-2.5 py-1.5 text-xs font-medium"
                style={inputStyle}
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Reset to Canonical</span>
              </button>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {activeJob && (activeJob.status === "cancelled" || activeJob.status === "failed") && (
            <span
              role="status"
              data-testid="workspace-terminal-status"
              className="rounded border px-2.5 py-1.5 text-xs font-medium"
              style={
                activeJob.status === "cancelled"
                  ? { backgroundColor: "var(--warn-bg)", borderColor: "var(--warn-border)", color: "var(--warn-fg)" }
                  : { backgroundColor: "var(--fail-bg)", borderColor: "var(--fail-border)", color: "var(--fail-fg)" }
              }
            >
              Job {activeJob.simulation_id}: {activeJob.status}
            </span>
          )}
          {activeJob && isReconnecting && pollingState.phase === "reconnecting" && (
            <span
              role="status"
              data-testid="workspace-polling-status"
              className="inline-flex items-center gap-1.5 rounded border px-2.5 py-1.5 text-xs font-medium"
              style={{
                backgroundColor: "var(--warn-bg)",
                borderColor: "var(--warn-border)",
                color: "var(--warn-fg)",
              }}
            >
              <WifiOff className="h-3.5 w-3.5" aria-hidden="true" />
              <span>
                Job {activeJob.simulation_id}: reconnecting ({pollingState.attempt}/{pollingState.maxAttempts}, last
                confirmed: {activeJob.status}/{activeJob.stage})
              </span>
            </span>
          )}
          {activeJob && isStatusUnavailable && pollingState.phase === "unavailable" && (
            <>
              <span
                role="status"
                data-testid="workspace-polling-status"
                className="inline-flex items-center gap-1.5 rounded border px-2.5 py-1.5 text-xs font-medium"
                style={{
                  backgroundColor: "var(--neutral-bg)",
                  borderColor: "var(--neutral-border)",
                  color: "var(--neutral-fg)",
                }}
              >
                <WifiOff className="h-3.5 w-3.5" style={{ color: "var(--warn-fg)" }} aria-hidden="true" />
                <span>
                  Job {activeJob.simulation_id}: status unavailable (last confirmed: {activeJob.status}/
                  {activeJob.stage})
                </span>
              </span>
              {pollingState.canResume && (
                <button
                  type="button"
                  onClick={() => onResumePolling(activeJob.simulation_id)}
                  className="inline-flex items-center gap-1.5 rounded border px-3 py-2 text-xs font-medium"
                  style={{
                    backgroundColor: "var(--accent-bg)",
                    borderColor: "var(--accent-border)",
                    color: "var(--accent-fg)",
                  }}
                >
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Check status</span>
                </button>
              )}
            </>
          )}
          {isRunning && activeJob && (
            <button
              type="button"
              onClick={() => onCancelSimulation(activeJob.simulation_id)}
              className="inline-flex items-center gap-1.5 rounded border px-3 py-2 text-xs font-medium"
              style={{
                backgroundColor: "var(--fail-bg)",
                borderColor: "var(--fail-border)",
                color: "var(--fail-fg)",
              }}
            >
              <Square className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Cancel ({activeJob.stage})</span>
            </button>
          )}
          <button
            type="submit"
            disabled={validationErrors.length > 0 || isSubmitting || isLoadingCaseDetail || Boolean(isRunning) || Boolean(runBlocked)}
            aria-describedby={runBlocked ? "workspace-run-blocked" : undefined}
            className="btn-primary inline-flex items-center gap-2 rounded px-4 py-2 text-sm font-medium disabled:cursor-not-allowed"
          >
            <Play className="h-4 w-4" aria-hidden="true" />
            <span>{isRunning ? `Running (${activeJob?.stage})...` : isSubmitting ? "Submitting..." : "Run Simulation"}</span>
          </button>
        </div>
      </div>

      {runBlocked && (
        <RunBlockedNotice
          id="workspace-run-blocked"
          reason={runBlocked}
          onViewSample={onViewSample}
          onUseReference={canUseReference ? () => setExecutionMode("reference") : undefined}
        />
      )}

      {customMode ? (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-md border px-4 py-3 text-xs"
          style={{
            backgroundColor: "var(--warn-bg)",
            borderColor: "var(--warn-border)",
            color: "var(--warn-fg)",
          }}
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <div>
            <strong>Custom Configuration Warning:</strong> Modifying material properties, geometry, initial temperature,
            or boundary conditions isolates a custom <span className="mono-num">ProblemSpec</span> without altering
            canonical checkpoints. Custom simulations are marked{" "}
            <span className="mono-num">scientifically_validated: false</span>.
          </div>
        </div>
      ) : isLoadingCaseDetail ? (
        <div
          role="status"
          aria-live="polite"
          className="rounded-md border px-4 py-2.5 text-xs"
          style={{
            backgroundColor: "var(--bg-subtle)",
            borderColor: "var(--border-subtle)",
            color: "var(--text-muted)",
          }}
        >
          Loading specification for {selectedCaseId}...
        </div>
      ) : (
        caseDetail && (
          <div
            className="rounded-md border px-4 py-2.5 text-xs"
            style={{
              backgroundColor: "var(--bg-subtle)",
              borderColor: "var(--border-subtle)",
              color: "var(--text-secondary)",
            }}
          >
            <span className="font-semibold" style={{ color: "var(--accent-fg)" }}>
              {caseDetail.case_id}:
            </span>{" "}
            {caseDetail.manifest.description} &bull;{" "}
            <span style={{ color: "var(--text-muted)" }}>Model:</span>{" "}
            <span className="mono-num" style={{ color: "var(--text-primary)" }}>
              {caseDetail.model_type ?? "reference-only (no PINN checkpoint)"}
            </span>
            {caseDetail.case_id === "Case-2B" && (
              <>
                {" "}
                &bull;{" "}
                <span style={{ color: "var(--text-muted)" }}>
                  Mixed BC: Dirichlet step takes precedence; no closed-form solution
                </span>
              </>
            )}
            {caseDetail.checkpoint_sha256 && (
              <>
                {" "}
                &bull; <span style={{ color: "var(--text-muted)" }}>SHA-256:</span>{" "}
                <span className="mono-num" style={{ color: "var(--text-primary)" }}>
                  {caseDetail.checkpoint_sha256.slice(0, 12)}
                </span>
              </>
            )}
          </div>
        )
      )}

      {/* Main 3-Column Parameter Workbench + Live Physical Schematic */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Panel 1: Execution, Device & Grid Resolution */}
        <section
          aria-labelledby="ws-panel-1"
          className="min-w-0 space-y-4 rounded-lg border p-4 lg:col-span-6"
          style={surfaceStyle}
        >
          <h2 id="ws-panel-1" className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
            1. Solver, Device &amp; Grid Resolution
          </h2>

          <div>
            <div className="flex items-center gap-1.5">
              <label htmlFor="exec-mode" className="text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                Execution Mode
              </label>
              <ParamHelpButton
                topic="Execution Mode"
                text="Canonical pretrained PINN uses validated checkpoints; Reference runs closed-form analytical or Crank-Nicolson; On-Demand PINN trains a fresh model within resource limits. For a single problem the Reference solver is the more accurate choice and needs no training; the Benchmarks page shows the comparison."
              />
            </div>
            <select
              id="exec-mode"
              value={executionMode}
              onChange={(e) => setExecutionMode(e.target.value as ExecutionMode)}
              className="mt-1 w-full rounded border px-2.5 py-1.5 text-xs"
              style={inputStyle}
            >
              <option
                value="pinn_pretrained"
                disabled={customMode || (caseDetail !== null && !caseDetail.checkpoint_available)}
              >
                Canonical Pretrained PINN{" "}
                {caseDetail?.model_type === "step_lifted" ? "(StepLiftedHeatPINN)" : "(HeatPINN)"}
              </option>
              <option value="reference">Reference Solver (Analytical / Crank&ndash;Nicolson)</option>
              <option value="pinn_train">On-Demand PINN Training (Bounded)</option>
            </select>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="min-w-0">
              <label htmlFor="compute-device" className="block text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                Compute Device
              </label>
              <select
                id="compute-device"
                value={executionMode === "reference" ? "cpu" : device}
                disabled={executionMode === "reference"}
                onChange={(e) => setDevice(e.target.value as ComputeDevice)}
                className="mt-1 w-full max-w-full min-w-0 rounded border px-2.5 py-1.5 text-xs disabled:opacity-60"
                style={inputStyle}
              >
                <option value="auto">Auto ({systemInfo?.cuda_available ? "CUDA" : "CPU"})</option>
                <option value="cpu">CPU{executionMode === "reference" ? " (Reference Solvers)" : ""}</option>
                <option value="cuda" disabled={Boolean(systemInfo && !systemInfo.cuda_available)}>
                  CUDA GPU
                </option>
              </select>
            </div>

            <div className="min-w-0">
              <label htmlFor="parallel-backend" className="block text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                Parallel Backend
              </label>
              <select
                id="parallel-backend"
                value={parallelBackend}
                onChange={(e) => setParallelBackend(e.target.value as ParallelBackend)}
                disabled={executionMode === "reference"}
                className="mt-1 w-full max-w-full min-w-0 rounded border px-2.5 py-1.5 text-xs disabled:opacity-50"
                style={inputStyle}
              >
                <option value="auto">Engine Native (Exact Dtype)</option>
                <option value="seq_cpu">Sequential CPU (seq_cpu)</option>
                <option value="thread_cpu">Multi-Threaded CPU (thread_cpu)</option>
                <option value="cuda_gpu" disabled={Boolean(systemInfo && !systemInfo.cuda_available)}>
                  CUDA Batch GPU (cuda_gpu)
                </option>
              </select>
            </div>
          </div>

          {executionMode === "reference" && (
            <div>
              <label htmlFor="ref-solver-select" className="block text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                Reference Solver Method
              </label>
              <select
                id="ref-solver-select"
                value={referenceSolver}
                onChange={(e) => setReferenceSolver(e.target.value as ReferenceSolverChoice)}
                className="mt-1 w-full rounded border px-2.5 py-1.5 text-xs"
                style={inputStyle}
              >
                <option value="auto">Auto (Analytical if available, else Crank&ndash;Nicolson)</option>
                <option value="crank_nicolson">Sparse Crank&ndash;Nicolson (FDM)</option>
                <option value="analytical" disabled={customMode || selectedCaseId === "Case-2B"}>
                  Closed-Form Analytical Series
                </option>
              </select>
            </div>
          )}

          {executionMode === "pinn_train" && (
            <div
              className="space-y-2.5 rounded border p-3"
              style={{ backgroundColor: "var(--bg-subtle)", borderColor: "var(--accent-border)" }}
            >
              <div className="text-[11px] font-semibold" style={{ color: "var(--accent-fg)" }}>
                On-Demand PINN Training Options
              </div>
              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label htmlFor="train-arch" className="block text-[11px]" style={{ color: "var(--text-muted)" }}>
                    Architecture
                  </label>
                  <select
                    id="train-arch"
                    value={trainModelType}
                    onChange={(e) => setTrainModelType(e.target.value as "mlp" | "step_lifted")}
                    className="mt-1 w-full rounded border px-2 py-1 text-xs"
                    style={inputStyle}
                  >
                    <option value="mlp">HeatPINN (MLP)</option>
                    <option value="step_lifted">StepLiftedHeatPINN</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="train-steps" className="block text-[11px]" style={{ color: "var(--text-muted)" }}>
                    Adam Steps
                  </label>
                  <input
                    id="train-steps"
                    type="number"
                    min={10}
                    max={maxAdam}
                    value={adamStepsStr}
                    onChange={(e) => setAdamStepsStr(e.target.value)}
                    aria-describedby={validationErrors.length > 0 ? errorBoxId : undefined}
                    className="mono-num mt-1 w-full rounded border px-2 py-1 text-xs"
                    style={inputStyle}
                  />
                </div>
                <div>
                  <label htmlFor="train-nint" className="block text-[11px]" style={{ color: "var(--text-muted)" }}>
                    Interior Points
                  </label>
                  <input
                    id="train-nint"
                    type="number"
                    min={64}
                    max={4096}
                    value={nInteriorStr}
                    onChange={(e) => setNInteriorStr(e.target.value)}
                    aria-describedby={validationErrors.length > 0 ? errorBoxId : undefined}
                    className="mono-num mt-1 w-full rounded border px-2 py-1 text-xs"
                    style={inputStyle}
                  />
                </div>
                <div>
                  <label htmlFor="train-seed" className="block text-[11px]" style={{ color: "var(--text-muted)" }}>
                    PRNG Seed
                  </label>
                  <input
                    id="train-seed"
                    type="number"
                    min={0}
                    max={100000}
                    value={seedStr}
                    onChange={(e) => setSeedStr(e.target.value)}
                    aria-describedby={validationErrors.length > 0 ? errorBoxId : undefined}
                    className="mono-num mt-1 w-full rounded border px-2 py-1 text-xs"
                    style={inputStyle}
                  />
                </div>
              </div>
            </div>
          )}

          <div className="border-t pt-3" style={{ borderColor: "var(--border-subtle)" }}>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-medium" style={{ color: "var(--text-secondary)" }}>
                Discretization &amp; Time Horizon
              </span>
              <div className="flex items-center gap-2">
                {!customMode && caseDetail?.validated_resolution && (
                  <button
                    type="button"
                    onClick={() => {
                      const vr = caseDetail.validated_resolution!;
                      setNxStr(String(vr.nx));
                      if (vr.ny !== null) setNyStr(String(vr.ny));
                      setNtStr(String(vr.nt));
                    }}
                    className="rounded border px-2 py-0.5 text-[10px] font-medium"
                    style={{
                      backgroundColor: "var(--accent-bg)",
                      borderColor: "var(--accent-border)",
                      color: "var(--accent-fg)",
                    }}
                  >
                    Use Validated Grid ({caseDetail.validated_resolution.nx}
                    {caseDetail.validated_resolution.ny ? `x${caseDetail.validated_resolution.ny}` : ""}x
                    {caseDetail.validated_resolution.nt})
                  </button>
                )}
                <ParamHelpButton
                  topic="Grid resolution"
                  text="Odd grid sizes >= 3 are required by composite Simpson First-Law energy quadrature."
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="grid-nx" className="block text-[11px]" style={{ color: "var(--text-muted)" }}>
                  Spatial nx (odd)
                </label>
                <input
                  id="grid-nx"
                  type="number"
                  step={2}
                  min={3}
                  max={maxSpatial}
                  value={nxStr}
                  aria-invalid={nxInvalid}
                  aria-describedby={nxInvalid ? errorBoxId : undefined}
                  onChange={(e) => setNxStr(e.target.value)}
                  className="mono-num mt-1 w-full rounded border px-2.5 py-1.5 text-xs"
                  style={inputStyle}
                />
                {nxInvalid && (
                  <p className="mt-1 text-[11px]" style={{ color: "var(--fail-fg)" }}>
                    Enter an odd integer in [3, {maxSpatial}].
                  </p>
                )}
              </div>
              {dim === 2 && (
                <div>
                  <label htmlFor="grid-ny" className="block text-[11px]" style={{ color: "var(--text-muted)" }}>
                    Spatial ny (odd)
                  </label>
                  <input
                    id="grid-ny"
                    type="number"
                    step={2}
                    min={3}
                    max={maxSpatial}
                    value={nyStr}
                    aria-invalid={nyInvalid}
                    aria-describedby={nyInvalid ? errorBoxId : undefined}
                    onChange={(e) => setNyStr(e.target.value)}
                    className="mono-num mt-1 w-full rounded border px-2.5 py-1.5 text-xs"
                    style={inputStyle}
                  />
                  {nyInvalid && (
                    <p className="mt-1 text-[11px]" style={{ color: "var(--fail-fg)" }}>
                      Enter an odd integer in [3, {maxSpatial}].
                    </p>
                  )}
                </div>
              )}
              <div>
                <label htmlFor="grid-nt" className="block text-[11px]" style={{ color: "var(--text-muted)" }}>
                  Time steps nt (odd)
                </label>
                <input
                  id="grid-nt"
                  type="number"
                  step={2}
                  min={3}
                  max={maxTime}
                  value={ntStr}
                  aria-invalid={ntInvalid}
                  aria-describedby={ntInvalid ? errorBoxId : undefined}
                  onChange={(e) => setNtStr(e.target.value)}
                  className="mono-num mt-1 w-full rounded border px-2.5 py-1.5 text-xs"
                  style={inputStyle}
                />
                {ntInvalid && (
                  <p className="mt-1 text-[11px]" style={{ color: "var(--fail-fg)" }}>
                    Enter an odd integer in [3, {maxTime}].
                  </p>
                )}
              </div>
              <div>
                <label htmlFor="param-tmax" className="block text-[11px]" style={{ color: "var(--text-muted)" }}>
                  Duration [{unitLabels.time}]
                </label>
                <input
                  id="param-tmax"
                  type="number"
                  step="any"
                  disabled={!customMode}
                  value={tMaxStr}
                  onChange={(e) => setTMaxStr(e.target.value)}
                  className="mono-num mt-1 w-full rounded border px-2.5 py-1.5 text-xs disabled:opacity-60"
                  style={inputStyle}
                />
              </div>
            </div>
            <div aria-live="polite" className="mono-num mt-2 text-[11px]" style={{ color: "var(--text-muted)" }}>
              Evaluation budget:{" "}
              <span style={{ color: totalEvalPoints > maxTotal ? "var(--fail-fg)" : "var(--accent-fg)" }}>
                {formatIntEn(totalEvalPoints)}
              </span>{" "}
              / {formatIntEn(maxTotal)} pts
            </div>
          </div>
        </section>

        {/* Panel 2: Material, Geometry & Initial Conditions */}
        <section
          aria-labelledby="ws-panel-2"
          className="min-w-0 space-y-4 rounded-lg border p-4 lg:col-span-6"
          style={surfaceStyle}
        >
          <div className="flex items-center justify-between">
            <h2 id="ws-panel-2" className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
              2. Material, Geometry &amp; Initial Field
            </h2>
            {!customMode && (
              <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                Locked to preset
              </span>
            )}
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="col-span-2">
              <label htmlFor="mat-name" className="block text-[11px]" style={{ color: "var(--text-muted)" }}>
                Material Identifier
              </label>
              <input
                id="mat-name"
                type="text"
                disabled={!customMode}
                value={matName}
                onChange={(e) => setMatName(e.target.value)}
                className="mt-1 w-full rounded border px-2.5 py-1.5 text-xs disabled:opacity-60"
                style={inputStyle}
              />
            </div>
            <div>
              <label htmlFor="mat-k" className="flex justify-between text-[11px]" style={{ color: "var(--text-muted)" }}>
                <span>Thermal cond. k</span>
                <span className="mono-num">{unitLabels.k}</span>
              </label>
              <input
                id="mat-k"
                type="number"
                step="any"
                disabled={!customMode}
                value={kStr}
                onChange={(e) => setKStr(e.target.value)}
                className="mono-num mt-1 w-full rounded border px-2.5 py-1.5 text-xs disabled:opacity-60"
                style={inputStyle}
              />
            </div>
            <div>
              <label htmlFor="mat-rho" className="flex justify-between text-[11px]" style={{ color: "var(--text-muted)" }}>
                <span>Density ρ</span>
                <span className="mono-num">{unitLabels.rho}</span>
              </label>
              <input
                id="mat-rho"
                type="number"
                step="any"
                disabled={!customMode}
                value={rhoStr}
                onChange={(e) => setRhoStr(e.target.value)}
                className="mono-num mt-1 w-full rounded border px-2.5 py-1.5 text-xs disabled:opacity-60"
                style={inputStyle}
              />
            </div>
            <div>
              <label htmlFor="mat-cp" className="flex justify-between text-[11px]" style={{ color: "var(--text-muted)" }}>
                <span>Specific heat cₚ</span>
                <span className="mono-num">{unitLabels.cp}</span>
              </label>
              <input
                id="mat-cp"
                type="number"
                step="any"
                disabled={!customMode}
                value={cpStr}
                onChange={(e) => setCpStr(e.target.value)}
                className="mono-num mt-1 w-full rounded border px-2.5 py-1.5 text-xs disabled:opacity-60"
                style={inputStyle}
              />
            </div>
            <div
              className="flex flex-col justify-center rounded border px-2.5 py-1.5"
              style={{ backgroundColor: "var(--bg-subtle)", borderColor: "var(--border-subtle)" }}
            >
              <span className="text-[10px]" style={{ color: "var(--text-muted)" }}>
                Diffusivity α = k/(ρ·cₚ)
              </span>
              <span className="mono-num text-xs font-medium" style={{ color: "var(--accent-fg)" }}>
                {currentAlpha !== null ? `${formatScientific(currentAlpha)} ${unitLabels.alpha}` : "—"}
              </span>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 border-t pt-3" style={{ borderColor: "var(--border-subtle)" }}>
            <div>
              <label htmlFor="geom-lx" className="flex justify-between text-[11px]" style={{ color: "var(--text-muted)" }}>
                <span>Length Lₓ</span>
                <span className="mono-num">{unitLabels.length}</span>
              </label>
              <input
                id="geom-lx"
                type="number"
                step="any"
                disabled={!customMode}
                value={lxStr}
                onChange={(e) => setLxStr(e.target.value)}
                className="mono-num mt-1 w-full rounded border px-2.5 py-1.5 text-xs disabled:opacity-60"
                style={inputStyle}
              />
            </div>
            {dim === 2 && (
              <div>
                <label htmlFor="geom-ly" className="flex justify-between text-[11px]" style={{ color: "var(--text-muted)" }}>
                  <span>Height L_y</span>
                  <span className="mono-num">{unitLabels.length}</span>
                </label>
                <input
                  id="geom-ly"
                  type="number"
                  step="any"
                  disabled={!customMode}
                  value={lyStr}
                  onChange={(e) => setLyStr(e.target.value)}
                  className="mono-num mt-1 w-full rounded border px-2.5 py-1.5 text-xs disabled:opacity-60"
                  style={inputStyle}
                />
              </div>
            )}
          </div>

          <div className="space-y-3 border-t pt-3" style={{ borderColor: "var(--border-subtle)" }}>
            <div className="text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
              Initial Temperature Distribution T₀(x{dim === 2 ? ", y" : ""})
            </div>
            <div>
              <label htmlFor="ic-kind" className="sr-only">
                Initial condition profile
              </label>
              <select
                id="ic-kind"
                disabled={!customMode}
                value={icKind}
                onChange={(e) => setIcKind(e.target.value as InitialConditionKind)}
                className="w-full rounded border px-2.5 py-1.5 text-xs disabled:opacity-60"
                style={inputStyle}
              >
                <option value="uniform">Uniform Baseline Temperature</option>
                <option value="gaussian_hotspot">Gaussian Hotspot</option>
                <option value="sine">Sinusoidal Mode</option>
              </select>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="ic-t0" className="flex justify-between text-[11px]" style={{ color: "var(--text-muted)" }}>
                  <span>Baseline T₀</span>
                  <span className="mono-num">{unitLabels.temperature}</span>
                </label>
                <input
                  id="ic-t0"
                  type="number"
                  step="any"
                  disabled={!customMode}
                  value={t0Str}
                  onChange={(e) => setT0Str(e.target.value)}
                  className="mono-num mt-1 w-full rounded border px-2.5 py-1.5 text-xs disabled:opacity-60"
                  style={inputStyle}
                />
              </div>
              {icKind !== "uniform" && (
                <div>
                  <label htmlFor="ic-amp" className="flex justify-between text-[11px]" style={{ color: "var(--text-muted)" }}>
                    <span>Amplitude ΔT</span>
                    <span className="mono-num">{unitLabels.temperature}</span>
                  </label>
                  <input
                    id="ic-amp"
                    type="number"
                    step="any"
                    disabled={!customMode}
                    value={ampStr}
                    onChange={(e) => setAmpStr(e.target.value)}
                    className="mono-num mt-1 w-full rounded border px-2.5 py-1.5 text-xs disabled:opacity-60"
                    style={inputStyle}
                  />
                </div>
              )}
              {icKind === "gaussian_hotspot" && customMode && (
                <>
                  <div>
                    <label htmlFor="ic-cx" className="block text-[11px]" style={{ color: "var(--text-muted)" }}>
                      Center x [{unitLabels.length}]
                    </label>
                    <input
                      id="ic-cx"
                      type="number"
                      step="any"
                      value={cxStr}
                      onChange={(e) => setCxStr(e.target.value)}
                      className="mono-num mt-1 w-full rounded border px-2.5 py-1.5 text-xs"
                      style={inputStyle}
                    />
                  </div>
                  {dim === 2 && (
                    <div>
                      <label htmlFor="ic-cy" className="block text-[11px]" style={{ color: "var(--text-muted)" }}>
                        Center y [{unitLabels.length}]
                      </label>
                      <input
                        id="ic-cy"
                        type="number"
                        step="any"
                        value={cyStr}
                        onChange={(e) => setCyStr(e.target.value)}
                        className="mono-num mt-1 w-full rounded border px-2.5 py-1.5 text-xs"
                        style={inputStyle}
                      />
                    </div>
                  )}
                  <div className="col-span-2">
                    <label htmlFor="ic-sigma" className="block text-[11px]" style={{ color: "var(--text-muted)" }}>
                      Width σ [{unitLabels.length}]
                    </label>
                    <input
                      id="ic-sigma"
                      type="number"
                      step="any"
                      value={sigmaStr}
                      onChange={(e) => setSigmaStr(e.target.value)}
                      className="mono-num mt-1 w-full rounded border px-2.5 py-1.5 text-xs"
                      style={inputStyle}
                    />
                  </div>
                </>
              )}
            </div>
          </div>
        </section>

        {/* Panel 3: Thermal Boundary Conditions & Live Domain Schematic */}
        <section
          aria-labelledby="ws-panel-3"
          className="min-w-0 space-y-3 rounded-lg border p-4 lg:col-span-12"
          style={surfaceStyle}
        >
          <div className="flex items-center justify-between">
            <h2 id="ws-panel-3" className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
              3. Thermal Boundary Conditions
            </h2>
            <ParamHelpButton
              topic="Boundary conditions"
              text="Dirichlet prescribes T; Neumann prescribes heat flux into the body (+k ∂T/∂n = q'', 0 = adiabatic); Robin models convection -k ∂T/∂n = h(T - T∞). n points out of the body."
            />
          </div>

          {/* Full-width boundary row: schematic beside a 2x2 grid of face cards (was one tall column). */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12 lg:items-start">
            <div className="min-w-0 lg:col-span-5">
              <DomainSchematic
                dim={dim}
                customMode={customMode}
                isDimensionless={isDimless}
                caseDetail={caseDetail}
                lx={Number(lxStr) || 0}
                ly={Number(lyStr) || 0}
                k={Number(kStr) || 0}
                rho={Number(rhoStr) || 0}
                cp={Number(cpStr) || 0}
                icKind={icKind}
                t0={Number(t0Str) || 0}
                amp={Number(ampStr) || 0}
                cx={Number(cxStr) || 0}
                cy={Number(cyStr) || 0}
                sigma={Number(sigmaStr) || 0.05}
                bcs={bcs}
              />
            </div>

            <div className="grid min-w-0 grid-cols-1 gap-3 sm:grid-cols-2 lg:col-span-7">
              {Object.entries(bcs).map(([face, bc]) => {
                const kindId = `bc-${face}-kind`;
                const hId = `bc-${face}-h`;
                const tinfId = `bc-${face}-tinf`;
                const valId = `bc-${face}-val`;
                return (
                  <div
                    key={face}
                    className="rounded border p-3"
                    style={{ backgroundColor: "var(--bg-subtle)", borderColor: "var(--border-subtle)" }}
                  >
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                      <label
                        htmlFor={kindId}
                        className="mono-num text-xs font-semibold uppercase"
                        style={{ color: "var(--accent-fg)" }}
                      >
                        {face}
                      </label>
                      <select
                        id={kindId}
                        aria-label={`${face} boundary condition type`}
                        disabled={!customMode}
                        value={bc.kind}
                        onChange={(e) => {
                          const kind = e.target.value as BoundaryKind;
                          setBcs((prev) => ({
                            ...prev,
                            [face]: { ...prev[face], kind },
                          }));
                        }}
                        className="max-w-full min-w-0 rounded border px-2 py-1 text-xs disabled:opacity-60"
                        style={inputStyle}
                      >
                        <option value="dirichlet">Dirichlet (Fixed T)</option>
                        <option value="neumann">Neumann (Inward Flux q&apos;&apos;)</option>
                        <option value="robin">Robin (Convection h, T∞)</option>
                      </select>
                    </div>

                    {bc.kind === "robin" ? (
                      <div className="grid grid-cols-2 gap-2.5">
                        <div>
                          <label htmlFor={hId} className="flex justify-between text-[11px]" style={{ color: "var(--text-muted)" }}>
                            <span>h</span>
                            <span className="mono-num">{unitLabels.h}</span>
                          </label>
                          <input
                            id={hId}
                            type="number"
                            step="any"
                            aria-label={`${face} Robin h`}
                            disabled={!customMode}
                            value={bc.h}
                            onChange={(e) =>
                              setBcs((prev) => ({ ...prev, [face]: { ...prev[face], h: e.target.value } }))
                            }
                            className="mono-num mt-1 w-full rounded border px-2 py-1 text-xs disabled:opacity-60"
                            style={inputStyle}
                          />
                        </div>
                        <div>
                          <label htmlFor={tinfId} className="flex justify-between text-[11px]" style={{ color: "var(--text-muted)" }}>
                            <span>T∞</span>
                            <span className="mono-num">{unitLabels.temperature}</span>
                          </label>
                          <input
                            id={tinfId}
                            type="number"
                            step="any"
                            aria-label={`${face} Robin T_inf`}
                            disabled={!customMode}
                            value={bc.t_inf}
                            onChange={(e) =>
                              setBcs((prev) => ({ ...prev, [face]: { ...prev[face], t_inf: e.target.value } }))
                            }
                            className="mono-num mt-1 w-full rounded border px-2 py-1 text-xs disabled:opacity-60"
                            style={inputStyle}
                          />
                        </div>
                      </div>
                    ) : (
                      <div>
                        <label htmlFor={valId} className="flex justify-between text-[11px]" style={{ color: "var(--text-muted)" }}>
                          <span>{bc.kind === "dirichlet" ? "Prescribed T_b" : "Inward Heat Flux q''_in"}</span>
                          <span className="mono-num">
                            {bc.kind === "dirichlet" ? unitLabels.temperature : unitLabels.flux}
                          </span>
                        </label>
                        <input
                          id={valId}
                          type="number"
                          step="any"
                          aria-label={`${face} boundary value`}
                          disabled={!customMode}
                          value={bc.value}
                          onChange={(e) =>
                            setBcs((prev) => ({ ...prev, [face]: { ...prev[face], value: e.target.value } }))
                          }
                          className="mono-num mt-1 w-full rounded border px-2 py-1 text-xs disabled:opacity-60"
                          style={inputStyle}
                        />
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        </section>
      </div>

      {validationErrors.length > 0 && (
        <div
          id={errorBoxId}
          role="alert"
          className="rounded-md border px-4 py-3 text-xs"
          style={{
            backgroundColor: "var(--fail-bg)",
            borderColor: "var(--fail-border)",
            color: "var(--fail-fg)",
          }}
        >
          <div className="font-semibold">Input Validation Issues (submission blocked):</div>
          <ul className="mt-1 list-disc pl-4">
            {validationErrors.map((err) => (
              <li key={err}>{err}</li>
            ))}
          </ul>
        </div>
      )}
    </form>
  );
}
