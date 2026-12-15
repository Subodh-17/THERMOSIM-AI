import { AlertTriangle, Info, Lock, Play, RefreshCw, RotateCcw, Square, Unlock, WifiOff } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import type {
  BoundaryConditionInput,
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

interface SimulationWorkspaceProps {
  cases: CaseSummaryResponse[];
  selectedCaseId: string;
  caseDetail: CaseDetailResponse | null;
  systemInfo: SystemInfoResponse | null;
  activeJob: SimulationStatusResponse | null;
  pollingState: PollingStatusState;
  isSubmitting: boolean;
  onSelectCase: (caseId: string) => void;
  onSubmitSimulation: (req: SimulationRunRequest) => void;
  onCancelSimulation: (simId: string) => void;
  onResumePolling: (simId: string) => void;
}

interface BcDraft {
  kind: BoundaryKind;
  value: string;
  h: string;
  t_inf: string;
}

function makeDefaultBcDraft(kind: BoundaryKind = "neumann", value = 0, h = 0, t_inf = 300): BcDraft {
  return {
    kind,
    value: String(value),
    h: String(h),
    t_inf: String(t_inf),
  };
}

function ParamTooltip({ text }: { text: string }) {
  return (
    <span className="group relative inline-flex cursor-help items-center text-slate-500 hover:text-cyan-300" title={text}>
      <Info className="h-3.5 w-3.5" aria-hidden="true" />
      <span className="sr-only">{text}</span>
    </span>
  );
}

export function SimulationWorkspace({
  cases,
  selectedCaseId,
  caseDetail,
  systemInfo,
  activeJob,
  pollingState,
  isSubmitting,
  onSelectCase,
  onSubmitSimulation,
  onCancelSimulation,
  onResumePolling,
}: SimulationWorkspaceProps) {
  const [customMode, setCustomMode] = useState(false);
  const [executionMode, setExecutionMode] = useState<ExecutionMode>("pinn_pretrained");
  const [device, setDevice] = useState<ComputeDevice>("auto");
  const [parallelBackend, setParallelBackend] = useState<ParallelBackend>("auto");
  const [referenceSolver, setReferenceSolver] = useState<ReferenceSolverChoice>("auto");

  // Grid & Duration
  const [nxStr, setNxStr] = useState("51");
  const [nyStr, setNyStr] = useState("51");
  const [ntStr, setNtStr] = useState("21");
  const [tMaxStr, setTMaxStr] = useState("1000");

  // Material & Geometry
  const [matName, setMatName] = useState("Carbon Steel");
  const [kStr, setKStr] = useState("50");
  const [rhoStr, setRhoStr] = useState("7850");
  const [cpStr, setCpStr] = useState("460");
  const [lxStr, setLxStr] = useState("0.4");
  const [lyStr, setLyStr] = useState("0.3");

  // Initial Condition
  const [icKind, setIcKind] = useState<InitialConditionKind>("gaussian_hotspot");
  const [t0Str, setT0Str] = useState("300");
  const [ampStr, setAmpStr] = useState("100");
  const [cxStr, setCxStr] = useState("0.2");
  const [cyStr, setCyStr] = useState("0.15");
  const [sigmaStr, setSigmaStr] = useState("0.05");

  // Boundary Conditions
  const [bcs, setBcs] = useState<Record<string, BcDraft>>({
    left: makeDefaultBcDraft("dirichlet", 350, 0, 300),
    right: makeDefaultBcDraft("robin", 0, 250, 300),
    bottom: makeDefaultBcDraft("neumann", 0, 0, 300),
    top: makeDefaultBcDraft("neumann", 0, 0, 300),
  });

  // On-demand training bounds (used when executionMode === "pinn_train")
  const [trainModelType, setTrainModelType] = useState<"mlp" | "step_lifted">("mlp");
  const [adamStepsStr, setAdamStepsStr] = useState("200");
  const [nInteriorStr, setNInteriorStr] = useState("1024");
  const [seedStr, setSeedStr] = useState("42");

  // Synchronize workspace fields from backend CaseDetailResponse
  const syncFromCaseDetail = (detail: CaseDetailResponse) => {
    const m = detail.manifest;
    setCustomMode(false);
    setExecutionMode(detail.checkpoint_available ? "pinn_pretrained" : "reference");
    setDevice("auto");
    setParallelBackend("auto");
    setReferenceSolver("auto");
    setNxStr(m.dimension === 1 ? "101" : "51");
    setNyStr("51");
    setNtStr("21");
    setTMaxStr(String(m.t_max));
    setMatName(m.material.name);
    setKStr(String(m.material.k));
    setRhoStr(String(m.material.rho));
    setCpStr(String(m.material.cp));
    setLxStr(String(m.geometry.Lx));
    setLyStr(m.geometry.Ly !== null ? String(m.geometry.Ly) : "");

    if (detail.case_id === "Case-0") {
      setIcKind("sine");
      setT0Str("0");
      setAmpStr("1");
    } else if (detail.case_id === "Case-2B") {
      setIcKind("gaussian_hotspot");
      setT0Str("300");
      setAmpStr("100");
      setCxStr(String(m.geometry.Lx * 0.5));
      setCyStr(String((m.geometry.Ly ?? 0.3) * 0.5));
      setSigmaStr("0.05");
    } else if (detail.case_id === "Case-2A") {
      setIcKind("sine");
      setT0Str("300");
      setAmpStr("100");
    } else if (detail.case_id === "Case-1B") {
      setIcKind("uniform");
      setT0Str("350");
      setAmpStr("50");
    } else {
      setIcKind("uniform");
      setT0Str(String(m.initial_temperature.min));
      setAmpStr("0");
    }

    const nextBcs: Record<string, BcDraft> = {};
    for (const [face, bc] of Object.entries(m.boundary_conditions)) {
      nextBcs[face] = makeDefaultBcDraft(
        bc.kind,
        bc.value ?? 0,
        bc.h ?? 0,
        bc.t_inf ?? 300,
      );
    }
    setBcs(nextBcs);
    setTrainModelType(detail.model_type === "step_lifted" ? "step_lifted" : "mlp");
  };

  useEffect(() => {
    if (caseDetail && caseDetail.case_id === selectedCaseId) {
      syncFromCaseDetail(caseDetail);
    }
  }, [caseDetail, selectedCaseId]);

  const dim = caseDetail?.manifest.dimension ?? 2;
  const isDimless = caseDetail?.manifest.units.includes("Dimensionless") ?? false;
  const tempUnit = caseDetail?.manifest.temperature_units ?? "K";
  const coordUnit = caseDetail?.manifest.coordinate_units ?? "m";
  const timeUnit = caseDetail?.manifest.time_units ?? "s";
  const kUnit = caseDetail?.manifest.material.units.k ?? "W/(m*K)";
  const rhoUnit = caseDetail?.manifest.material.units.rho ?? "kg/m^3";
  const cpUnit = caseDetail?.manifest.material.units.cp ?? "J/(kg*K)";
  const fluxUnit = isDimless ? "dimensionless" : "W/m^2";
  const hUnit = isDimless ? "dimensionless" : "W/(m^2*K)";

  const maxPts = systemInfo?.resource_limits.max_total_grid_points ?? 250_000;
  const maxCanon2D = systemInfo?.resource_limits.max_canonical_2d_grid_points ?? 1_030_301;
  const maxSpatial = systemInfo?.resource_limits.max_spatial_dim ?? 401;
  const maxTime = systemInfo?.resource_limits.max_time_steps ?? 401;
  const maxAdam = systemInfo?.resource_limits.max_train_adam_steps ?? 2000;

  const nxVal = Number(nxStr);
  const nyVal = Number(nyStr);
  const ntVal = Number(ntStr);
  const totalGridPts =
    Number.isFinite(nxVal) && Number.isFinite(ntVal) && (dim === 1 || Number.isFinite(nyVal))
      ? ntVal * nxVal * (dim === 2 ? nyVal : 1)
      : NaN;

  const canonical2DAdmissible =
    !customMode &&
    dim === 2 &&
    (executionMode === "pinn_pretrained" || executionMode === "pinn" || executionMode === "reference") &&
    nxVal <= 101 &&
    nyVal <= 101 &&
    ntVal <= 101 &&
    maxPts >= 250_000;
  const effectiveBudgetPts = canonical2DAdmissible ? maxCanon2D : maxPts;

  const alphaComputed = useMemo(() => {
    const k = Number(kStr);
    const rho = Number(rhoStr);
    const cp = Number(cpStr);
    if (k > 0 && rho > 0 && cp > 0) return k / (rho * cp);
    return null;
  }, [kStr, rhoStr, cpStr]);

  const validationErrors = useMemo(() => {
    const errs: string[] = [];
    if (!Number.isInteger(nxVal) || nxVal < 3 || nxVal % 2 === 0 || nxVal > maxSpatial) {
      errs.push(`nx must be an odd integer in [3, ${maxSpatial}].`);
    }
    if (dim === 2 && (!Number.isInteger(nyVal) || nyVal < 3 || nyVal % 2 === 0 || nyVal > maxSpatial)) {
      errs.push(`ny must be an odd integer in [3, ${maxSpatial}].`);
    }
    if (!Number.isInteger(ntVal) || ntVal < 3 || ntVal % 2 === 0 || ntVal > maxTime) {
      errs.push(`nt must be an odd integer in [3, ${maxTime}].`);
    }
    if (Number.isFinite(totalGridPts) && totalGridPts > effectiveBudgetPts) {
      errs.push(
        `Total grid points (${totalGridPts.toLocaleString()}) exceeds ${canonical2DAdmissible ? "canonical 2D" : "custom/general"} limit (${effectiveBudgetPts.toLocaleString()}).`,
      );
    }

    if (customMode) {
      if (executionMode === "pinn_pretrained" || executionMode === "pinn") {
        errs.push("Canonical pretrained weights cannot run on modified custom inputs. Switch execution mode to Reference Solver or On-Demand PINN Train.");
      }
      const k = Number(kStr);
      const rho = Number(rhoStr);
      const cp = Number(cpStr);
      const lx = Number(lxStr);
      const ly = Number(lyStr);
      const tMax = Number(tMaxStr);
      if (!(k > 0 && rho > 0 && cp > 0)) errs.push("Material properties k, rho, cp must all be strictly > 0.");
      if (!(lx > 0) || (dim === 2 && !(ly > 0))) errs.push("Domain dimensions Lx (and Ly for 2D) must be > 0.");
      if (!(tMax > 0)) errs.push("Simulation duration t_max must be > 0.");
      if (!isDimless && Number(t0Str) <= 0) errs.push("Initial baseline temperature must be > 0 K in SI units.");
      for (const [face, bc] of Object.entries(bcs)) {
        if (bc.kind === "dirichlet" && !isDimless && Number(bc.value) <= 0) {
          errs.push(`Boundary '${face}' Dirichlet temperature must be > 0 K.`);
        }
        if (bc.kind === "robin") {
          if (Number(bc.h) < 0) errs.push(`Boundary '${face}' Robin h must be >= 0.`);
          if (!isDimless && Number(bc.t_inf) <= 0) errs.push(`Boundary '${face}' Robin T_inf must be > 0 K.`);
        }
      }
    } else if ((executionMode === "pinn_pretrained" || executionMode === "pinn") && caseDetail && !caseDetail.checkpoint_available) {
      errs.push(`No canonical PINN checkpoint exists for ${caseDetail.case_id}; choose Reference Solver or On-Demand PINN Train.`);
    }

    if (device === "cuda" && systemInfo && !systemInfo.cuda_available) {
      errs.push("CUDA selected, but backend reports CUDA is unavailable.");
    }
    if (parallelBackend === "cuda_gpu" && device === "cpu") {
      errs.push("Cannot combine CPU device with cuda_gpu parallel backend.");
    }
    if (executionMode === "pinn_train") {
      const steps = Number(adamStepsStr);
      if (!Number.isInteger(steps) || steps < 10 || steps > maxAdam) {
        errs.push(`Training Adam steps must be an integer in [10, ${maxAdam}].`);
      }
    }
    return errs;
  }, [
    nxVal,
    nyVal,
    ntVal,
    dim,
    maxSpatial,
    maxTime,
    totalGridPts,
    effectiveBudgetPts,
    canonical2DAdmissible,
    maxPts,
    customMode,
    executionMode,
    kStr,
    rhoStr,
    cpStr,
    lxStr,
    lyStr,
    tMaxStr,
    t0Str,
    isDimless,
    bcs,
    caseDetail,
    device,
    systemInfo,
    parallelBackend,
    adamStepsStr,
    maxAdam,
  ]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (validationErrors.length > 0) return;

    const payload: SimulationRunRequest = {
      case_id: selectedCaseId,
      execution_mode: executionMode,
      device,
      parallel_backend: parallelBackend,
      reference_solver: referenceSolver,
      nx: nxVal,
      ny: dim === 2 ? nyVal : null,
      nt: ntVal,
      wait_for_completion: false,
    };

    if (customMode) {
      payload.dimension = dim;
      payload.geometry = { Lx: Number(lxStr), Ly: dim === 2 ? Number(lyStr) : null };
      payload.t_max = Number(tMaxStr);
      payload.material = {
        name: matName.trim() || "Custom Solid",
        k: Number(kStr),
        rho: Number(rhoStr),
        cp: Number(cpStr),
      };
      payload.initial_temperature = {
        kind: icKind,
        t0_k: Number(t0Str),
        amplitude_k: Number(ampStr),
        center_x_m: icKind === "gaussian_hotspot" ? Number(cxStr) : null,
        center_y_m: icKind === "gaussian_hotspot" && dim === 2 ? Number(cyStr) : null,
        sigma_m: Number(sigmaStr) || 0.05,
      };
      const outBcs: Record<string, BoundaryConditionInput> = {};
      for (const [face, draft] of Object.entries(bcs)) {
        outBcs[face] =
          draft.kind === "robin"
            ? { kind: "robin", h: Number(draft.h), t_inf: Number(draft.t_inf) }
            : { kind: draft.kind, value: Number(draft.value) };
      }
      payload.boundary_conditions = outBcs;
    }

    if (executionMode === "pinn_train") {
      payload.training_options = {
        model_type: trainModelType,
        hidden_layers: [32, 32],
        activation: "tanh",
        adam_steps: Number(adamStepsStr),
        n_interior: Number(nInteriorStr),
        n_ic: 128,
        n_bc_per_face: 128,
        seed: Number(seedStr),
      };
    }

    onSubmitSimulation(payload);
  };

  const matchesActivePoll =
    activeJob !== null && "simulationId" in pollingState && pollingState.simulationId === activeJob.simulation_id;
  const isReconnecting = Boolean(matchesActivePoll && pollingState.phase === "reconnecting");
  const isStatusUnavailable = Boolean(matchesActivePoll && pollingState.phase === "unavailable");
  const isRunning = Boolean(
    activeJob && (activeJob.status === "queued" || activeJob.status === "running") && !isStatusUnavailable,
  );

  return (
    <form onSubmit={handleSubmit} className="space-y-5">
      {/* Top Preset & Canonical vs Custom Guard Bar */}
      <div className="flex flex-col justify-between gap-4 rounded-lg border border-slate-800 bg-[#0f1726] p-4 sm:flex-row sm:items-center">
        <div className="flex flex-wrap items-center gap-3">
          <div>
            <label htmlFor="case-select" className="block text-[11px] font-medium text-slate-400">
              Canonical Benchmark Preset
            </label>
            <select
              id="case-select"
              value={selectedCaseId}
              onChange={(e) => onSelectCase(e.target.value)}
              className="mono-num mt-1 rounded border border-slate-700 bg-[#080d17] px-3 py-1.5 text-sm text-slate-100"
            >
              {cases.map((c) => (
                <option key={c.case_id} value={c.case_id}>
                  {c.case_id} ({c.dimension}D &bull; {c.material_name})
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-2 pt-4">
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
                }
              }}
              className={`inline-flex items-center gap-2 rounded border px-3 py-1.5 text-xs font-medium transition-colors ${
                customMode
                  ? "border-amber-500/50 bg-amber-500/15 text-amber-200 hover:bg-amber-500/25"
                  : "border-emerald-500/40 bg-emerald-500/10 text-emerald-200 hover:bg-emerald-500/20"
              }`}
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
                className="inline-flex items-center gap-1.5 rounded border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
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
              className={`rounded border px-2.5 py-1.5 text-xs font-medium ${
                activeJob.status === "cancelled"
                  ? "border-amber-500/40 bg-amber-500/10 text-amber-200"
                  : "border-rose-500/40 bg-rose-500/10 text-rose-200"
              }`}
            >
              Job {activeJob.simulation_id}: {activeJob.status}
            </span>
          )}
          {activeJob && isReconnecting && pollingState.phase === "reconnecting" && (
            <span
              role="status"
              data-testid="workspace-polling-status"
              className="inline-flex items-center gap-1.5 rounded border border-amber-500/40 bg-amber-500/10 px-2.5 py-1.5 text-xs font-medium text-amber-200"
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
                className="inline-flex items-center gap-1.5 rounded border border-slate-600/70 bg-slate-800/80 px-2.5 py-1.5 text-xs font-medium text-slate-200"
              >
                <WifiOff className="h-3.5 w-3.5 text-amber-300" aria-hidden="true" />
                <span>
                  Job {activeJob.simulation_id}: status unavailable (last confirmed: {activeJob.status}/
                  {activeJob.stage})
                </span>
              </span>
              {pollingState.canResume && (
                <button
                  type="button"
                  onClick={() => onResumePolling(activeJob.simulation_id)}
                  className="inline-flex items-center gap-1.5 rounded border border-cyan-500/40 bg-cyan-500/15 px-3 py-2 text-xs font-medium text-cyan-200 hover:bg-cyan-500/25"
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
              className="inline-flex items-center gap-1.5 rounded border border-rose-500/50 bg-rose-500/15 px-3 py-2 text-xs font-medium text-rose-200 hover:bg-rose-500/25"
            >
              <Square className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Cancel ({activeJob.stage})</span>
            </button>
          )}
          <button
            type="submit"
            disabled={validationErrors.length > 0 || isSubmitting || Boolean(isRunning)}
            className="inline-flex items-center gap-2 rounded border border-cyan-400/50 bg-cyan-500/20 px-4 py-2 text-sm font-medium text-cyan-100 transition-colors hover:bg-cyan-500/30 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <Play className="h-4 w-4" aria-hidden="true" />
            <span>{isRunning ? `Running (${activeJob?.stage})...` : isSubmitting ? "Submitting..." : "Run Simulation"}</span>
          </button>
        </div>
      </div>

      {customMode ? (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-md border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-xs text-amber-200"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" aria-hidden="true" />
          <div>
            <strong>Custom Configuration Warning:</strong> Modifying material properties, geometry, initial temperature, or
            boundary conditions isolates a custom <span className="mono-num">ProblemSpec</span> without altering canonical
            checkpoints. Custom simulations are marked <span className="mono-num">scientifically_validated: false</span>.
          </div>
        </div>
      ) : (
        caseDetail && (
          <div className="rounded-md border border-slate-800 bg-[#0b1220] px-4 py-2.5 text-xs text-slate-300">
            <span className="font-semibold text-cyan-300">{caseDetail.case_id}:</span> {caseDetail.manifest.description} &bull;{" "}
            <span className="text-slate-400">Model:</span>{" "}
            <span className="mono-num text-slate-200">{caseDetail.model_type ?? "reference-only"}</span>
            {caseDetail.checkpoint_sha256 && (
              <>
                {" "}
                &bull; <span className="text-slate-400">SHA-256:</span>{" "}
                <span className="mono-num text-slate-300">{caseDetail.checkpoint_sha256.slice(0, 12)}</span>
              </>
            )}
          </div>
        )
      )}

      {/* Main 3-Column Parameter Workbench */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        {/* Panel 1: Execution, Device & Grid Resolution */}
        <section className="space-y-4 rounded-lg border border-slate-800 bg-[#0f1726] p-4">
          <h2 className="text-sm font-semibold text-slate-100">1. Solver, Device &amp; Grid Resolution</h2>

          <div>
            <label htmlFor="exec-mode" className="flex items-center gap-1.5 text-xs text-slate-300">
              <span>Execution Mode</span>
              <ParamTooltip text="Canonical pretrained PINN uses validated checkpoints; Reference runs closed-form analytical or Crank-Nicolson; On-Demand PINN trains a fresh model within resource limits." />
            </label>
            <select
              id="exec-mode"
              value={executionMode}
              onChange={(e) => setExecutionMode(e.target.value as ExecutionMode)}
              className="mt-1 w-full rounded border border-slate-700 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-100"
            >
              <option value="pinn_pretrained" disabled={customMode || (caseDetail !== null && !caseDetail.checkpoint_available)}>
                Canonical Pretrained PINN {caseDetail?.model_type === "step_lifted" ? "(StepLiftedHeatPINN)" : "(HeatPINN)"}
              </option>
              <option value="reference">Reference Solver (Analytical / Crank&ndash;Nicolson)</option>
              <option value="pinn_train">On-Demand PINN Training (Bounded)</option>
            </select>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="compute-device" className="block text-xs text-slate-300">
                Compute Device
              </label>
              <select
                id="compute-device"
                value={device}
                onChange={(e) => setDevice(e.target.value as ComputeDevice)}
                className="mt-1 w-full rounded border border-slate-700 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-100"
              >
                <option value="auto">Auto ({systemInfo?.cuda_available ? "CUDA" : "CPU"})</option>
                <option value="cpu">CPU</option>
                <option value="cuda" disabled={Boolean(systemInfo && !systemInfo.cuda_available)}>
                  CUDA GPU
                </option>
              </select>
            </div>

            <div>
              <label htmlFor="parallel-backend" className="block text-xs text-slate-300">
                Parallel Backend
              </label>
              <select
                id="parallel-backend"
                value={parallelBackend}
                onChange={(e) => setParallelBackend(e.target.value as ParallelBackend)}
                disabled={executionMode === "reference"}
                className="mt-1 w-full rounded border border-slate-700 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-100 disabled:opacity-50"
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
              <label htmlFor="ref-solver-select" className="block text-xs text-slate-300">
                Reference Solver Method
              </label>
              <select
                id="ref-solver-select"
                value={referenceSolver}
                onChange={(e) => setReferenceSolver(e.target.value as ReferenceSolverChoice)}
                className="mt-1 w-full rounded border border-slate-700 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-100"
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
            <div className="space-y-2.5 rounded border border-cyan-500/30 bg-[#080d17] p-3">
              <div className="text-[11px] font-semibold text-cyan-300">On-Demand PINN Training Options</div>
              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label htmlFor="train-arch" className="block text-[11px] text-slate-400">
                    Architecture
                  </label>
                  <select
                    id="train-arch"
                    value={trainModelType}
                    onChange={(e) => setTrainModelType(e.target.value as "mlp" | "step_lifted")}
                    className="mt-1 w-full rounded border border-slate-700 bg-[#0f1726] px-2 py-1 text-xs text-slate-100"
                  >
                    <option value="mlp">HeatPINN (MLP)</option>
                    <option value="step_lifted">StepLiftedHeatPINN</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="train-steps" className="block text-[11px] text-slate-400">
                    Adam Steps
                  </label>
                  <input
                    id="train-steps"
                    type="number"
                    min={10}
                    max={maxAdam}
                    value={adamStepsStr}
                    onChange={(e) => setAdamStepsStr(e.target.value)}
                    className="mono-num mt-1 w-full rounded border border-slate-700 bg-[#0f1726] px-2 py-1 text-xs text-slate-100"
                  />
                </div>
                <div>
                  <label htmlFor="train-nint" className="block text-[11px] text-slate-400">
                    Interior Points
                  </label>
                  <input
                    id="train-nint"
                    type="number"
                    min={64}
                    max={4096}
                    value={nInteriorStr}
                    onChange={(e) => setNInteriorStr(e.target.value)}
                    className="mono-num mt-1 w-full rounded border border-slate-700 bg-[#0f1726] px-2 py-1 text-xs text-slate-100"
                  />
                </div>
                <div>
                  <label htmlFor="train-seed" className="block text-[11px] text-slate-400">
                    PRNG Seed
                  </label>
                  <input
                    id="train-seed"
                    type="number"
                    min={0}
                    value={seedStr}
                    onChange={(e) => setSeedStr(e.target.value)}
                    className="mono-num mt-1 w-full rounded border border-slate-700 bg-[#0f1726] px-2 py-1 text-xs text-slate-100"
                  />
                </div>
              </div>
            </div>
          )}

          <div className="border-t border-slate-800 pt-3">
            <div className="mb-2 flex items-center justify-between text-xs text-slate-300">
              <span>Discretization &amp; Time Horizon</span>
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
                    className="rounded border border-cyan-500/40 bg-cyan-500/10 px-2 py-0.5 text-[10px] font-medium text-cyan-200 hover:bg-cyan-500/20"
                  >
                    Use Validated Grid ({caseDetail.validated_resolution.nx}
                    {caseDetail.validated_resolution.ny ? `x${caseDetail.validated_resolution.ny}` : ""}x
                    {caseDetail.validated_resolution.nt})
                  </button>
                )}
                <ParamTooltip text="Odd grid sizes >= 3 are required by composite Simpson First-Law energy quadrature." />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="grid-nx" className="block text-[11px] text-slate-400">
                  Spatial nx (odd)
                </label>
                <input
                  id="grid-nx"
                  type="number"
                  step={2}
                  min={3}
                  max={maxSpatial}
                  value={nxStr}
                  onChange={(e) => setNxStr(e.target.value)}
                  className="mono-num mt-1 w-full rounded border border-slate-700 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-100"
                />
              </div>
              {dim === 2 && (
                <div>
                  <label htmlFor="grid-ny" className="block text-[11px] text-slate-400">
                    Spatial ny (odd)
                  </label>
                  <input
                    id="grid-ny"
                    type="number"
                    step={2}
                    min={3}
                    max={maxSpatial}
                    value={nyStr}
                    onChange={(e) => setNyStr(e.target.value)}
                    className="mono-num mt-1 w-full rounded border border-slate-700 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-100"
                  />
                </div>
              )}
              <div>
                <label htmlFor="grid-nt" className="block text-[11px] text-slate-400">
                  Time steps nt (odd)
                </label>
                <input
                  id="grid-nt"
                  type="number"
                  step={2}
                  min={3}
                  max={maxTime}
                  value={ntStr}
                  onChange={(e) => setNtStr(e.target.value)}
                  className="mono-num mt-1 w-full rounded border border-slate-700 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-100"
                />
              </div>
              <div>
                <label htmlFor="param-tmax" className="block text-[11px] text-slate-400">
                  Duration [{timeUnit}]
                </label>
                <input
                  id="param-tmax"
                  type="number"
                  step="any"
                  disabled={!customMode}
                  value={tMaxStr}
                  onChange={(e) => setTMaxStr(e.target.value)}
                  className="mono-num mt-1 w-full rounded border border-slate-700 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-100 disabled:opacity-60"
                />
              </div>
            </div>
            <div className="mono-num mt-2 text-[11px] text-slate-400">
              Evaluation budget:{" "}
              <span className={totalGridPts > effectiveBudgetPts ? "text-rose-400" : "text-cyan-300"}>
                {Number.isFinite(totalGridPts) ? totalGridPts.toLocaleString() : "—"}
              </span>{" "}
              / {effectiveBudgetPts.toLocaleString()} pts
              {canonical2DAdmissible && totalGridPts > maxPts && (
                <span className="ml-1.5 text-cyan-300">(canonical 2D validated grid allowance)</span>
              )}
            </div>
          </div>
        </section>

        {/* Panel 2: Material Properties & Geometry & Initial Temperature */}
        <section className="space-y-4 rounded-lg border border-slate-800 bg-[#0f1726] p-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-100">2. Material, Geometry &amp; Initial Field</h2>
            {!customMode && <span className="text-[10px] text-slate-500">Locked to preset</span>}
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="col-span-2">
              <label htmlFor="mat-name" className="block text-[11px] text-slate-400">
                Material Identifier
              </label>
              <input
                id="mat-name"
                type="text"
                disabled={!customMode}
                value={matName}
                onChange={(e) => setMatName(e.target.value)}
                className="mt-1 w-full rounded border border-slate-700 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-100 disabled:opacity-60"
              />
            </div>

            <div>
              <label htmlFor="mat-k" className="flex items-center justify-between text-[11px] text-slate-400">
                <span>Thermal cond. k</span>
                <span className="mono-num text-slate-500">{kUnit}</span>
              </label>
              <input
                id="mat-k"
                type="number"
                step="any"
                disabled={!customMode}
                value={kStr}
                onChange={(e) => setKStr(e.target.value)}
                className="mono-num mt-1 w-full rounded border border-slate-700 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-100 disabled:opacity-60"
              />
            </div>

            <div>
              <label htmlFor="mat-rho" className="flex items-center justify-between text-[11px] text-slate-400">
                <span>Density rho</span>
                <span className="mono-num text-slate-500">{rhoUnit}</span>
              </label>
              <input
                id="mat-rho"
                type="number"
                step="any"
                disabled={!customMode}
                value={rhoStr}
                onChange={(e) => setRhoStr(e.target.value)}
                className="mono-num mt-1 w-full rounded border border-slate-700 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-100 disabled:opacity-60"
              />
            </div>

            <div>
              <label htmlFor="mat-cp" className="flex items-center justify-between text-[11px] text-slate-400">
                <span>Specific heat cp</span>
                <span className="mono-num text-slate-500">{cpUnit}</span>
              </label>
              <input
                id="mat-cp"
                type="number"
                step="any"
                disabled={!customMode}
                value={cpStr}
                onChange={(e) => setCpStr(e.target.value)}
                className="mono-num mt-1 w-full rounded border border-slate-700 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-100 disabled:opacity-60"
              />
            </div>

            <div className="rounded border border-slate-800 bg-[#080d17] px-2.5 py-1.5">
              <div className="text-[10px] text-slate-500">Diffusivity alpha = k/(rho*cp)</div>
              <div className="mono-num mt-0.5 text-xs text-cyan-300">
                {alphaComputed !== null ? alphaComputed.toExponential(4) : "—"} {isDimless ? "" : "m^2/s"}
              </div>
            </div>

            <div>
              <label htmlFor="geom-lx" className="flex items-center justify-between text-[11px] text-slate-400">
                <span>Length Lx</span>
                <span className="mono-num text-slate-500">{coordUnit}</span>
              </label>
              <input
                id="geom-lx"
                type="number"
                step="any"
                disabled={!customMode}
                value={lxStr}
                onChange={(e) => setLxStr(e.target.value)}
                className="mono-num mt-1 w-full rounded border border-slate-700 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-100 disabled:opacity-60"
              />
            </div>

            {dim === 2 && (
              <div>
                <label htmlFor="geom-ly" className="flex items-center justify-between text-[11px] text-slate-400">
                  <span>Height Ly</span>
                  <span className="mono-num text-slate-500">{coordUnit}</span>
                </label>
                <input
                  id="geom-ly"
                  type="number"
                  step="any"
                  disabled={!customMode}
                  value={lyStr}
                  onChange={(e) => setLyStr(e.target.value)}
                  className="mono-num mt-1 w-full rounded border border-slate-700 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-100 disabled:opacity-60"
                />
              </div>
            )}
          </div>

          <div className="space-y-2.5 border-t border-slate-800 pt-3">
            <div className="text-xs font-medium text-slate-300">Initial Temperature Distribution T_0(x{dim === 2 ? ", y" : ""})</div>
            <div className="grid grid-cols-2 gap-2.5">
              <div className="col-span-2">
                <label htmlFor="ic-kind" className="block text-[11px] text-slate-400">
                  Profile Form
                </label>
                <select
                  id="ic-kind"
                  disabled={!customMode}
                  value={icKind}
                  onChange={(e) => setIcKind(e.target.value as InitialConditionKind)}
                  className="mt-1 w-full rounded border border-slate-700 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-100 disabled:opacity-60"
                >
                  <option value="uniform">Uniform T_0</option>
                  <option value="gaussian_hotspot">Gaussian Hotspot</option>
                  <option value="sine">Sinusoidal Mode</option>
                </select>
              </div>
              <div>
                <label htmlFor="ic-t0" className="flex items-center justify-between text-[11px] text-slate-400">
                  <span>Baseline T_0</span>
                  <span className="mono-num text-slate-500">{tempUnit}</span>
                </label>
                <input
                  id="ic-t0"
                  type="number"
                  step="any"
                  disabled={!customMode}
                  value={t0Str}
                  onChange={(e) => setT0Str(e.target.value)}
                  className="mono-num mt-1 w-full rounded border border-slate-700 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-100 disabled:opacity-60"
                />
              </div>
              {icKind !== "uniform" && (
                <div>
                  <label htmlFor="ic-amp" className="flex items-center justify-between text-[11px] text-slate-400">
                    <span>Amplitude</span>
                    <span className="mono-num text-slate-500">{tempUnit}</span>
                  </label>
                  <input
                    id="ic-amp"
                    type="number"
                    step="any"
                    disabled={!customMode}
                    value={ampStr}
                    onChange={(e) => setAmpStr(e.target.value)}
                    className="mono-num mt-1 w-full rounded border border-slate-700 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-100 disabled:opacity-60"
                  />
                </div>
              )}
              {icKind === "gaussian_hotspot" && customMode && (
                <>
                  <div>
                    <label htmlFor="ic-cx" className="block text-[11px] text-slate-400">
                      Center x [{coordUnit}]
                    </label>
                    <input
                      id="ic-cx"
                      type="number"
                      step="any"
                      value={cxStr}
                      onChange={(e) => setCxStr(e.target.value)}
                      className="mono-num mt-1 w-full rounded border border-slate-700 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-100"
                    />
                  </div>
                  {dim === 2 && (
                    <div>
                      <label htmlFor="ic-cy" className="block text-[11px] text-slate-400">
                        Center y [{coordUnit}]
                      </label>
                      <input
                        id="ic-cy"
                        type="number"
                        step="any"
                        value={cyStr}
                        onChange={(e) => setCyStr(e.target.value)}
                        className="mono-num mt-1 w-full rounded border border-slate-700 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-100"
                      />
                    </div>
                  )}
                  <div>
                    <label htmlFor="ic-sigma" className="block text-[11px] text-slate-400">
                      Width sigma [{coordUnit}]
                    </label>
                    <input
                      id="ic-sigma"
                      type="number"
                      step="any"
                      value={sigmaStr}
                      onChange={(e) => setSigmaStr(e.target.value)}
                      className="mono-num mt-1 w-full rounded border border-slate-700 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-100"
                    />
                  </div>
                </>
              )}
            </div>
          </div>
        </section>

        {/* Panel 3: Thermal Boundary Conditions */}
        <section className="space-y-3 rounded-lg border border-slate-800 bg-[#0f1726] p-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-100">3. Thermal Boundary Conditions</h2>
            <ParamTooltip text="Dirichlet prescribes wall temperature; Neumann prescribes inward heat flux (0 = adiabatic); Robin enforces convective cooling -k dT/dn = h(T - T_inf)." />
          </div>

          <div className="space-y-3">
            {Object.entries(bcs).map(([face, draft]) => (
              <div key={face} className="rounded border border-slate-800 bg-[#080d17] p-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="mono-num text-xs font-semibold uppercase tracking-wide text-cyan-300">{face}</span>
                  <select
                    aria-label={`${face} boundary condition type`}
                    disabled={!customMode}
                    value={draft.kind}
                    onChange={(e) =>
                      setBcs((prev) => ({
                        ...prev,
                        [face]: { ...prev[face], kind: e.target.value as BoundaryKind },
                      }))
                    }
                    className="rounded border border-slate-700 bg-[#0f1726] px-2 py-1 text-xs text-slate-100 disabled:opacity-60"
                  >
                    <option value="dirichlet">Dirichlet (Fixed T)</option>
                    <option value="neumann">Neumann (Inward Flux q&apos;&apos;)</option>
                    <option value="robin">Robin (Convection h, T_inf)</option>
                  </select>
                </div>

                {draft.kind === "robin" ? (
                  <div className="mt-2.5 grid grid-cols-2 gap-2.5">
                    <div>
                      <label className="flex items-center justify-between text-[11px] text-slate-400">
                        <span>h</span>
                        <span className="mono-num text-slate-500">{hUnit}</span>
                      </label>
                      <input
                        aria-label={`${face} Robin h`}
                        type="number"
                        step="any"
                        disabled={!customMode}
                        value={draft.h}
                        onChange={(e) =>
                          setBcs((prev) => ({ ...prev, [face]: { ...prev[face], h: e.target.value } }))
                        }
                        className="mono-num mt-1 w-full rounded border border-slate-700 bg-[#0f1726] px-2 py-1 text-xs text-slate-100 disabled:opacity-60"
                      />
                    </div>
                    <div>
                      <label className="flex items-center justify-between text-[11px] text-slate-400">
                        <span>T_inf</span>
                        <span className="mono-num text-slate-500">{tempUnit}</span>
                      </label>
                      <input
                        aria-label={`${face} Robin T_inf`}
                        type="number"
                        step="any"
                        disabled={!customMode}
                        value={draft.t_inf}
                        onChange={(e) =>
                          setBcs((prev) => ({ ...prev, [face]: { ...prev[face], t_inf: e.target.value } }))
                        }
                        className="mono-num mt-1 w-full rounded border border-slate-700 bg-[#0f1726] px-2 py-1 text-xs text-slate-100 disabled:opacity-60"
                      />
                    </div>
                  </div>
                ) : (
                  <div className="mt-2.5">
                    <label className="flex items-center justify-between text-[11px] text-slate-400">
                      <span>{draft.kind === "dirichlet" ? "Prescribed T_b" : "Inward Heat Flux q''_in"}</span>
                      <span className="mono-num text-slate-500">
                        {draft.kind === "dirichlet" ? tempUnit : fluxUnit}
                      </span>
                    </label>
                    <input
                      aria-label={`${face} boundary value`}
                      type="number"
                      step="any"
                      disabled={!customMode}
                      value={draft.value}
                      onChange={(e) =>
                        setBcs((prev) => ({ ...prev, [face]: { ...prev[face], value: e.target.value } }))
                      }
                      className="mono-num mt-1 w-full rounded border border-slate-700 bg-[#0f1726] px-2 py-1 text-xs text-slate-100 disabled:opacity-60"
                    />
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>
      </div>

      {/* Inline Input Validation Alert */}
      {validationErrors.length > 0 && (
        <div
          role="alert"
          className="rounded-md border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200"
        >
          <div className="font-semibold">Input Validation Issues:</div>
          <ul className="mt-1 list-disc space-y-0.5 pl-4">
            {validationErrors.map((err) => (
              <li key={err}>{err}</li>
            ))}
          </ul>
        </div>
      )}
    </form>
  );
}
