import { describe, expect, it } from "vitest";
import {
  buildSimulationRequest,
  computeAllowedGridBudget,
  validateSimulationDraft,
  type SimulationDraft,
} from "../utils/simulationRequest";
import type { SystemInfoResponse } from "../types/api";

function makeBaseDraft(overrides: Partial<SimulationDraft> = {}): SimulationDraft {
  return {
    selectedCaseId: "Case-1A",
    dim: 1,
    customMode: false,
    isDimensionless: false,
    validatedResolution: { nx: 101, ny: null, nt: 51, total_points: 5151 },
    executionMode: "pinn_pretrained",
    device: "cpu",
    parallelBackend: "thread_cpu",
    referenceSolver: "auto",
    nxStr: "101",
    nyStr: "51",
    ntStr: "21",
    tMaxStr: "10",
    matName: "Copper",
    kStr: "385",
    rhoStr: "8960",
    cpStr: "385",
    lxStr: "1",
    lyStr: "0.3",
    icKind: "uniform",
    t0Str: "300",
    ampStr: "0",
    cxStr: "0.5",
    cyStr: "0.15",
    sigmaStr: "0.05",
    bcs: {
      left: { kind: "dirichlet", value: "300", h: "0", t_inf: "300" },
      right: { kind: "dirichlet", value: "300", h: "0", t_inf: "300" },
    },
    trainModelType: "mlp",
    adamStepsStr: "300",
    nInteriorStr: "1024",
    seedStr: "42",
    ...overrides,
  };
}

const mockSysInfo: SystemInfoResponse = {
  app_name: "ThermoSim",
  app_version: "0.2.0",
  python_version: "3.11",
  torch_version: "2.5",
  cuda_available: false,
  cuda_device_name: null,
  cpu_physical_cores: 8,
  cpu_logical_cores: 16,
  supported_devices: ["cpu"],
  supported_model_types: ["mlp", "step_lifted"],
  supported_execution_modes: ["pinn", "pinn_pretrained", "pinn_train", "reference"],
  allow_tf32: false,
  resource_limits: {
    max_total_grid_points: 250000,
    max_canonical_2d_grid_points: 1030301,
    max_spatial_dim: 201,
    max_time_steps: 401,
    max_response_points: 60000,
    max_workers: 8,
    max_queued_jobs: 4,
    max_train_adam_steps: 2000,
    max_train_collocation_points: 4096,
    job_timeout_s: 300,
  },
};

describe("simulationRequest validation & builder", () => {
  it("enforces odd integers in range for nx, ny, nt", () => {
    const errs = validateSimulationDraft(makeBaseDraft({ nxStr: "100", ntStr: "20" }), mockSysInfo);
    expect(errs).toContain("nx must be an odd integer in [3, 201].");
    expect(errs).toContain("nt must be an odd integer in [3, 401].");
  });

  it("blocks incompatible device and parallel backend pairs", () => {
    const cudaSeq = validateSimulationDraft(
      makeBaseDraft({ device: "cuda", parallelBackend: "seq_cpu" }),
      mockSysInfo,
    );
    expect(cudaSeq).toContain("Cannot combine device='cuda' with a CPU parallel backend.");

    const cpuCuda = validateSimulationDraft(
      makeBaseDraft({ device: "cpu", parallelBackend: "cuda_gpu" }),
      mockSysInfo,
    );
    expect(cpuCuda).toContain("Cannot combine device='cpu' with parallel_backend='cuda_gpu'.");
  });

  it("guards SI initial temperatures from dropping <= 0 K while allowing custom dimensionless fields", () => {
    const siErrs = validateSimulationDraft(
      makeBaseDraft({ customMode: true, isDimensionless: false, icKind: "sine", t0Str: "20", ampStr: "-25" }),
      mockSysInfo,
    );
    expect(siErrs).toContain("SI minimum initial temperature (T0 + min(0, amplitude)) must stay > 0 K.");

    const dimlessOk = validateSimulationDraft(
      makeBaseDraft({ customMode: true, isDimensionless: true, icKind: "sine", t0Str: "0", ampStr: "1" }),
      mockSysInfo,
    );
    expect(dimlessOk).toHaveLength(0);

    const badBc = validateSimulationDraft(
      makeBaseDraft({
        customMode: true,
        isDimensionless: false,
        bcs: {
          left: { kind: "dirichlet", value: "-5", h: "0", t_inf: "300" },
          right: { kind: "robin", value: "0", h: "-10", t_inf: "0" },
        },
      }),
      mockSysInfo,
    );
    expect(badBc).toContain("Boundary 'left' Dirichlet temperature must be > 0 K.");
    expect(badBc).toContain("Boundary 'right' Robin coefficient h must be >= 0.");
    expect(badBc).toContain("Boundary 'right' ambient T∞ must be > 0 K.");
  });

  it("allows 1,030,301 canonical 2D validated budget within 101x101x101 and rejects wider axes or custom 2D", () => {
    const canon2D = computeAllowedGridBudget(
      {
        dim: 2,
        customMode: false,
        executionMode: "pinn_pretrained",
        validatedResolution: { nx: 101, ny: 101, nt: 101, total_points: 1030301 },
        nxStr: "101",
        nyStr: "101",
        ntStr: "101",
      },
      mockSysInfo,
    );
    expect(canon2D).toEqual({ maxTotal: 1030301, isCanonical2DValidated: true });

    const nt201Budget = computeAllowedGridBudget(
      {
        dim: 2,
        customMode: false,
        executionMode: "pinn_pretrained",
        validatedResolution: { nx: 101, ny: 101, nt: 101, total_points: 1030301 },
        nxStr: "51",
        nyStr: "51",
        ntStr: "201",
      },
      mockSysInfo,
    );
    expect(nt201Budget).toEqual({ maxTotal: 250000, isCanonical2DValidated: false });

    const custom2D = computeAllowedGridBudget(
      {
        dim: 2,
        customMode: true,
        executionMode: "pinn_pretrained",
        validatedResolution: { nx: 101, ny: 101, nt: 101, total_points: 1030301 },
        nxStr: "101",
        nyStr: "101",
        ntStr: "101",
      },
      mockSysInfo,
    );
    expect(custom2D).toEqual({ maxTotal: 250000, isCanonical2DValidated: false });
  });

  it("builds a canonical simulation payload with wait_for_completion=false", () => {
    const req = buildSimulationRequest(makeBaseDraft());
    expect(req.case_id).toBe("Case-1A");
    expect(req.execution_mode).toBe("pinn_pretrained");
    expect(req.ny).toBeNull();
    expect(req.wait_for_completion).toBe(false);
    expect(req.parallel_backend).toBe("thread_cpu");
  });
});
