import type {
  BoundaryConditionInput,
  BoundaryKind,
  ComputeDevice,
  ExecutionMode,
  InitialConditionKind,
  ParallelBackend,
  ReferenceSolverChoice,
  SimulationRunRequest,
  SystemInfoResponse,
} from "../types/api";
import { formatIntEn } from "./formatting";

export interface BcDraft {
  kind: BoundaryKind;
  value: string;
  h: string;
  t_inf: string;
}

export interface SimulationDraft {
  selectedCaseId: string;
  dim: 1 | 2;
  customMode: boolean;
  isDimensionless: boolean;
  validatedResolution: { nx: number; ny: number | null; nt: number; total_points: number } | null;
  executionMode: ExecutionMode;
  device: ComputeDevice;
  parallelBackend: ParallelBackend;
  referenceSolver: ReferenceSolverChoice;
  nxStr: string;
  nyStr: string;
  ntStr: string;
  tMaxStr: string;
  matName: string;
  kStr: string;
  rhoStr: string;
  cpStr: string;
  lxStr: string;
  lyStr: string;
  icKind: InitialConditionKind;
  t0Str: string;
  ampStr: string;
  cxStr: string;
  cyStr: string;
  sigmaStr: string;
  bcs: Record<string, BcDraft>;
  trainModelType: "mlp" | "step_lifted";
  adamStepsStr: string;
  nInteriorStr: string;
  seedStr: string;
}

export function computeDraftEvaluationPoints(draft: Pick<SimulationDraft, "dim" | "nxStr" | "nyStr" | "ntStr">): number {
  const nxNum = Number(draft.nxStr) || 0;
  const nyNum = draft.dim === 2 ? Number(draft.nyStr) || 0 : 1;
  const ntNum = Number(draft.ntStr) || 0;
  return nxNum * nyNum * ntNum;
}

export function computeAllowedGridBudget(
  draft: Pick<SimulationDraft, "dim" | "customMode" | "executionMode" | "validatedResolution" | "nxStr" | "nyStr" | "ntStr">,
  systemInfo: SystemInfoResponse | null,
): { maxTotal: number; isCanonical2DValidated: boolean } {
  const maxDefaultTotal = systemInfo?.resource_limits.max_total_grid_points ?? 250000;
  const maxCanon2DTotal = systemInfo?.resource_limits.max_canonical_2d_grid_points ?? 1030301;
  const nxNum = Number(draft.nxStr);
  const nyNum = Number(draft.nyStr);
  const ntNum = Number(draft.ntStr);
  const perAxisWithinCanonical =
    Number.isInteger(nxNum) &&
    nxNum <= 101 &&
    Number.isInteger(nyNum) &&
    nyNum <= 101 &&
    Number.isInteger(ntNum) &&
    ntNum <= 101;
  const isCanonical2DValidated =
    !draft.customMode &&
    draft.dim === 2 &&
    draft.executionMode !== "pinn_train" &&
    draft.validatedResolution !== null &&
    perAxisWithinCanonical;
  return {
    maxTotal: isCanonical2DValidated ? Math.max(maxDefaultTotal, maxCanon2DTotal) : maxDefaultTotal,
    isCanonical2DValidated,
  };
}

export function validateSimulationDraft(draft: SimulationDraft, systemInfo: SystemInfoResponse | null): string[] {
  const errs: string[] = [];
  const maxSpatial = systemInfo?.resource_limits.max_spatial_dim ?? 201;
  const maxTime = systemInfo?.resource_limits.max_time_steps ?? 401;
  const maxAdam = systemInfo?.resource_limits.max_train_adam_steps ?? 2000;

  const nxNum = Number(draft.nxStr);
  const nyNum = Number(draft.nyStr);
  const ntNum = Number(draft.ntStr);
  const totalEvalPoints = computeDraftEvaluationPoints(draft);
  const { maxTotal, isCanonical2DValidated } = computeAllowedGridBudget(draft, systemInfo);

  if (!Number.isInteger(nxNum) || nxNum < 3 || nxNum % 2 === 0 || nxNum > maxSpatial) {
    errs.push(`nx must be an odd integer in [3, ${maxSpatial}].`);
  }
  if (draft.dim === 2 && (!Number.isInteger(nyNum) || nyNum < 3 || nyNum % 2 === 0 || nyNum > maxSpatial)) {
    errs.push(`ny must be an odd integer in [3, ${maxSpatial}].`);
  }
  if (!Number.isInteger(ntNum) || ntNum < 3 || ntNum % 2 === 0 || ntNum > maxTime) {
    errs.push(`nt must be an odd integer in [3, ${maxTime}].`);
  }
  if (totalEvalPoints > maxTotal) {
    errs.push(
      `Total points (${formatIntEn(totalEvalPoints)}) exceeds ${
        isCanonical2DValidated ? "canonical 2D limit" : "limit"
      } (${formatIntEn(maxTotal)}).`,
    );
  }

  if (draft.device === "cuda" && (draft.parallelBackend === "seq_cpu" || draft.parallelBackend === "thread_cpu")) {
    errs.push("Cannot combine device='cuda' with a CPU parallel backend.");
  }
  if (draft.device === "cpu" && draft.parallelBackend === "cuda_gpu") {
    errs.push("Cannot combine device='cpu' with parallel_backend='cuda_gpu'.");
  }

  if (draft.customMode) {
    if (!draft.matName.trim()) errs.push("Material name is required.");
    const isNum = (s: string) => s.trim() !== "" && Number.isFinite(Number(s));
    const k = Number(draft.kStr);
    const rho = Number(draft.rhoStr);
    const cp = Number(draft.cpStr);
    const lx = Number(draft.lxStr);
    const tmax = Number(draft.tMaxStr);
    const t0 = Number(draft.t0Str);
    const amp = Number(draft.ampStr);
    const sigma = Number(draft.sigmaStr);

    if (!isNum(draft.kStr) || !isNum(draft.rhoStr) || !isNum(draft.cpStr) || !(k > 0) || !(rho > 0) || !(cp > 0)) {
      errs.push("Material k, rho, and cp must be > 0.");
    }
    if (!isNum(draft.lxStr) || !(lx > 0)) errs.push("Geometry Lx must be > 0.");
    if (draft.dim === 2 && (!isNum(draft.lyStr) || !(Number(draft.lyStr) > 0))) errs.push("Geometry Ly must be > 0.");
    if (!isNum(draft.tMaxStr) || !(tmax > 0)) errs.push("Duration t_max must be > 0.");

    if (!isNum(draft.t0Str) || !isNum(draft.ampStr)) {
      errs.push("Initial condition T0 and amplitude must be finite numbers.");
    } else if (!draft.isDimensionless) {
      if (!(t0 > 0)) errs.push("SI initial baseline temperature T0 must be > 0 K.");
      if (draft.icKind !== "uniform" && t0 + Math.min(0, amp) <= 0) {
        errs.push("SI minimum initial temperature (T0 + min(0, amplitude)) must stay > 0 K.");
      }
    }
    if (draft.icKind === "gaussian_hotspot") {
      if (!isNum(draft.sigmaStr) || !(sigma > 0)) {
        errs.push("Gaussian hotspot width sigma must be > 0.");
      }
      if (!isNum(draft.cxStr) || (draft.dim === 2 && !isNum(draft.cyStr))) {
        errs.push("Gaussian hotspot coordinates must be finite numbers.");
      }
    }

    for (const [face, bc] of Object.entries(draft.bcs)) {
      if (bc.kind === "robin") {
        if (!isNum(bc.h) || Number(bc.h) < 0) errs.push(`Boundary '${face}' Robin coefficient h must be >= 0.`);
        if (!isNum(bc.t_inf) || (!draft.isDimensionless && !(Number(bc.t_inf) > 0))) {
          errs.push(`Boundary '${face}' ambient T∞ must be > 0 K.`);
        }
      } else {
        if (!isNum(bc.value)) {
          errs.push(`Boundary '${face}' value must be a finite number.`);
        } else if (bc.kind === "dirichlet" && !draft.isDimensionless && !(Number(bc.value) > 0)) {
          errs.push(`Boundary '${face}' Dirichlet temperature must be > 0 K.`);
        }
      }
    }
  }

  if (draft.executionMode === "pinn_train") {
    const steps = Number(draft.adamStepsStr);
    const nInt = Number(draft.nInteriorStr);
    const seedOk = draft.seedStr.trim() !== "";
    const seed = Number(draft.seedStr);
    if (!Number.isInteger(steps) || steps < 10 || steps > maxAdam) {
      errs.push(`Adam steps must be an integer in [10, ${maxAdam}].`);
    }
    if (!Number.isInteger(nInt) || nInt < 64 || nInt > 4096) {
      errs.push("Interior collocation points must be an integer in [64, 4096].");
    }
    if (!seedOk || !Number.isInteger(seed) || seed < 0 || seed > 100000) {
      errs.push("PRNG seed must be an integer in [0, 100000].");
    }
  }
  return errs;
}

export function buildSimulationRequest(draft: SimulationDraft): SimulationRunRequest {
  const payload: SimulationRunRequest = {
    case_id: draft.customMode ? null : draft.selectedCaseId,
    execution_mode: draft.executionMode,
    device: draft.device,
    parallel_backend: draft.executionMode === "reference" ? "auto" : draft.parallelBackend,
    reference_solver: draft.referenceSolver,
    nx: Number(draft.nxStr),
    ny: draft.dim === 2 ? Number(draft.nyStr) : null,
    nt: Number(draft.ntStr),
    wait_for_completion: false,
  };

  if (draft.customMode) {
    payload.dimension = draft.dim;
    payload.t_max = Number(draft.tMaxStr);
    payload.geometry = {
      Lx: Number(draft.lxStr),
      Ly: draft.dim === 2 ? Number(draft.lyStr) : null,
    };
    payload.material = {
      name: draft.matName.trim(),
      k: Number(draft.kStr),
      rho: Number(draft.rhoStr),
      cp: Number(draft.cpStr),
    };
    payload.initial_temperature = {
      kind: draft.icKind,
      t0_k: Number(draft.t0Str),
      amplitude_k: Number(draft.ampStr),
      center_x_m: draft.icKind === "gaussian_hotspot" ? Number(draft.cxStr) : null,
      center_y_m: draft.icKind === "gaussian_hotspot" && draft.dim === 2 ? Number(draft.cyStr) : null,
      sigma_m: Number(draft.sigmaStr),
    };
    const outBcs: Record<string, BoundaryConditionInput> = {};
    for (const [face, bc] of Object.entries(draft.bcs)) {
      outBcs[face] =
        bc.kind === "robin"
          ? { kind: "robin", h: Number(bc.h), t_inf: Number(bc.t_inf) }
          : { kind: bc.kind, value: Number(bc.value) };
    }
    payload.boundary_conditions = outBcs;
  }

  if (draft.executionMode === "pinn_train") {
    payload.training_options = {
      model_type: draft.trainModelType,
      hidden_layers: [32, 32],
      activation: "tanh",
      adam_steps: Number(draft.adamStepsStr),
      n_interior: Number(draft.nInteriorStr),
      n_ic: 128,
      n_bc_per_face: 128,
      seed: Number(draft.seedStr),
    };
  }

  return payload;
}
