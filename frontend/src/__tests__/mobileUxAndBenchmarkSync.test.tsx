import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { apiClient } from "../api/client";
import { Navbar } from "../components/Navbar";
import type {
  CaseDetailResponse,
  CaseSummaryResponse,
  HealthResponse,
  SimulationResultsResponse,
  SimulationStatusResponse,
  SystemInfoResponse,
} from "../types/api";

function makeSystemInfo(): SystemInfoResponse {
  return {
    app_name: "THERMOSIM AI Scientific Backend",
    app_version: "0.2.0",
    python_version: "3.11.0",
    torch_version: "2.14.0",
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
      max_spatial_dim: 401,
      max_time_steps: 401,
      max_response_points: 250000,
      max_workers: 2,
      max_queued_jobs: 16,
      max_train_adam_steps: 2000,
      max_train_collocation_points: 4096,
      job_timeout_s: 120,
    },
  };
}

function makeHealth(): HealthResponse {
  return {
    status: "ok",
    app_name: "THERMOSIM AI Scientific Backend",
    app_version: "0.2.0",
    active_jobs: 0,
    queued_jobs: 0,
    cuda_available: false,
    compares_in_flight: 0,
    store: "ok",
    recovered_interrupted_jobs: 0,
  };
}

function makeCaseSummary(): CaseSummaryResponse {
  return {
    case_id: "Case-1A",
    description: "1D Transient Rod",
    dimension: 1,
    units: "SI (m, s, K)",
    material_name: "Carbon Steel",
    Lx: 1.0,
    Ly: null,
    t_max: 2000,
    checkpoint_available: true,
    model_type: "mlp",
    supported_execution_modes: ["pinn_pretrained", "pinn_train", "reference"],
    scientifically_validated: true,
    validation_summary_status: "pass",
  };
}

function makeValidationAssessment(
  overall_status: "pass" | "pass_with_limitations",
  overall_label: string,
  is_canonical_resolution: boolean,
) {
  const okAxis = {
    status: "pass" as const,
    label: "Pass",
    summary: "Within tolerance",
    evidence_scope: "current_run" as const,
  };
  return {
    overall_status,
    overall_label,
    is_canonical_resolution,
    historical_vs_live_note: "Verified",
    disclosed_limitations: [],
    model_validation: okAxis,
    initial_condition_compliance: okAxis,
    boundary_condition_compliance: okAxis,
    pde_residual_compliance: okAxis,
    energy_conservation_compliance: okAxis,
    reference_comparison_quality: okAxis,
    configuration_validity: okAxis,
    execution_status: okAxis,
  };
}

function makeCaseDetail(): CaseDetailResponse {
  return {
    case_id: "Case-1A",
    manifest: {
      case_id: "Case-1A",
      description: "1D Transient Rod",
      governing_equation: "rho*cp*dT/dt = div(k*grad(T))",
      dimension: 1,
      geometry: { Lx: 1.0, Ly: null, units: "m" },
      t_max: 2000,
      coordinate_units: "m",
      time_units: "s",
      temperature_units: "K",
      material: {
        name: "Carbon Steel",
        k: 50,
        rho: 7850,
        cp: 460,
        units: { k: "W/(m*K)", rho: "kg/m^3", cp: "J/(kg*K)", alpha: "m^2/s" },
      },
      alpha: 50 / (7850 * 460),
      initial_temperature: {
        description: "Uniform 300 K",
        units: "K",
        is_uniform: true,
        min: 300,
        max: 300,
        mean: 300,
        sample_probes: {},
      },
      boundary_conditions: {},
      has_source: false,
      source_terms: { active: false, units: "W/m^3", max_abs_probe: 0 },
      units: "SI (m, s, K)",
      scaling: {},
      is_step_discontinuous: false,
      source_method: "none",
    },
    checkpoint_available: true,
    model_type: "mlp",
    checkpoint_sha256: null,
    pinn_config: null,
    canonical_metrics: null,
    supported_execution_modes: ["pinn_pretrained", "pinn_train", "reference"],
    scientifically_validated: true,
    validated_resolution: { nx: 101, ny: null, nt: 201, total_points: 20301 },
    validation_assessment: makeValidationAssessment("pass", "Scientifically Validated (Canonical Baseline)", true),
  };
}

function makeBenchResults(simulationId: string, elapsedS: number): SimulationResultsResponse {
  return {
    simulation_id: simulationId,
    status: "completed",
    coordinates: {
      x: [0, 0.5, 1.0],
      y: null,
      t: [0, 1000],
      units: { space: "m", time: "s", temperature: "K" },
    },
    temperature_field: {
      data: [
        [300, 300, 300],
        [500, 350, 305],
      ],
      shape: [2, 3],
      original_shape: [2, 3],
      t_stride: 1,
      spatial_stride: 1,
      downsampled: false,
      temperature_min: 300,
      temperature_max: 500,
    },
    energy_metrics: {
      E_scale_J: 1000,
      max_imbalance: 0.004,
      final_imbalance: 0.003,
      window_note: "full",
      full_interval_max_imbalance: 0.004,
      delta_U_J: [0, 10],
      Q_bdry_net_J: [0, 10],
      imbalance_ratio: [0, 0.003],
      boundary_flux_mismatch: { left: 0.2, right: 0.1 },
    },
    execution_timing: {
      total_elapsed_s: elapsedS,
      inference_or_solve_elapsed_s: elapsedS * 0.8,
      energy_audit_elapsed_s: elapsedS * 0.1,
      model_load_elapsed_s: 0.005,
    },
    prediction_provenance: {
      is_prediction: true,
      source_label: "PINN Prediction (HeatPINN)",
    },
    metadata: {
      simulation_id: simulationId,
      case_id: "Case-1A",
      is_canonical: true,
      scientifically_validated: true,
      validation_disclaimer: "Canonical Gates Passed",
      is_canonical_resolution: false,
      validated_resolution: { nx: 101, ny: null, nt: 201, total_points: 20301 },
      governing_equation: "rho*cp*dT/dt = div(k*grad(T))",
      material: {
        name: "Carbon Steel",
        k: 50,
        rho: 7850,
        cp: 460,
        units: { k: "W/(m*K)", rho: "kg/m^3", cp: "J/(kg*K)", alpha: "m^2/s" },
      },
      geometry: { Lx: 1.0, Ly: null, units: "m" },
      initial_conditions: {
        description: "Uniform 300 K",
        units: "K",
        is_uniform: true,
        min: 300,
        max: 300,
        mean: 300,
        sample_probes: {},
      },
      boundary_conditions: {},
      time_interval: { t_min: 0, t_max: 2000, units: "s" },
      resolution: { nx: 101, ny: null, nt: 101, total_points: 10201 },
      execution_mode: "pinn_pretrained",
      model_type: "mlp",
      checkpoint_identity: null,
      compute_device: "cpu",
      allow_tf32: false,
      reference_solver: null,
      metric_definitions: {},
      numerical_tolerances: {},
      validation_assessment: makeValidationAssessment("pass_with_limitations", "Validated (Preview Grid)", false),
    },
  };
}

describe("Package E F-UX-01: Mobile Navbar & BenchmarkLab -> ContextStrip Sync", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it("shows discoverable scroll affordances when mobile nav overflows and supports ArrowLeft/ArrowRight/Home/End keys", () => {
    const onSelect = vi.fn();
    render(
      <Navbar
        activeTab="overview"
        onSelectTab={onSelect}
        health={makeHealth()}
        systemInfo={makeSystemInfo()}
        backendError={null}
        onRefreshHealth={() => undefined}
        hasResults={false}
        theme="dark"
        onToggleTheme={() => undefined}
      />,
    );

    const nav = screen.getByRole("navigation", { name: "Main navigation" });
    let currentScroll = 0;
    Object.defineProperty(nav, "clientWidth", { configurable: true, value: 260 });
    Object.defineProperty(nav, "scrollWidth", { configurable: true, value: 480 });
    Object.defineProperty(nav, "scrollLeft", {
      configurable: true,
      get: () => currentScroll,
      set: (v: number) => {
        currentScroll = v;
      },
    });
    const scrollByMock = vi.fn((opts?: ScrollToOptions | number) => {
      const left = typeof opts === "object" && opts !== null ? (opts.left ?? 0) : 0;
      currentScroll = Math.max(0, Math.min(220, currentScroll + left));
      fireEvent.scroll(nav);
    });
    nav.scrollBy = scrollByMock as unknown as HTMLElement["scrollBy"];

    fireEvent(window, new Event("resize"));
    expect(screen.getByTestId("nav-scroll-right")).toBeInTheDocument();
    expect(screen.queryByTestId("nav-scroll-left")).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId("nav-scroll-right"));
    expect(nav.scrollBy).toHaveBeenCalledWith({ left: 160, behavior: "smooth" });
    expect(screen.getByTestId("nav-scroll-left")).toBeInTheDocument();

    // Keyboard roving focus skips disabled Results tab and reaches Benchmarks cleanly
    const overviewBtn = screen.getByRole("button", { name: /Overview/i });
    const workspaceBtn = screen.getByRole("button", { name: /Simulation Workspace/i });
    const benchmarksBtn = screen.getByRole("button", { name: /Benchmarks/i });
    overviewBtn.focus();
    fireEvent.keyDown(nav, { key: "ArrowRight" });
    expect(document.activeElement).toBe(workspaceBtn);
    fireEvent.keyDown(nav, { key: "ArrowRight" });
    expect(document.activeElement).toBe(benchmarksBtn);
    fireEvent.keyDown(nav, { key: "ArrowLeft" });
    expect(document.activeElement).toBe(workspaceBtn);
    fireEvent.keyDown(nav, { key: "Home" });
    expect(document.activeElement).toBe(overviewBtn);
    fireEvent.keyDown(nav, { key: "End" });
    expect(document.activeElement).toBe(benchmarksBtn);
  });

  it("synchronizes BenchmarkLab submissions, completion, and stop cancellation with ContextStrip and recentRuns", async () => {
    vi.spyOn(apiClient, "getHealth").mockResolvedValue(makeHealth());
    vi.spyOn(apiClient, "getSystemInfo").mockResolvedValue(makeSystemInfo());
    vi.spyOn(apiClient, "listCases").mockResolvedValue([makeCaseSummary()]);
    vi.spyOn(apiClient, "getCaseDetail").mockResolvedValue(makeCaseDetail());
    vi.spyOn(apiClient, "listSimulations").mockResolvedValue({
      items: [],
      total: 0,
      limit: 25,
      offset: 0,
      has_more: false,
      store: "ok",
      recovered_interrupted_jobs: 0,
    });

    const ids = ["bench_seq_001", "bench_thr_002"];
    let runCall = 0;
    vi.spyOn(apiClient, "runSimulation").mockImplementation(async () => {
      const id = ids[runCall++];
      return {
        simulation_id: id,
        status: "queued",
        stage: "queued",
        created_at_utc: "2026-12-16T12:00:00+00:00",
        started_at_utc: null,
        completed_at_utc: null,
        execution_time_s: null,
        error: null,
        is_canonical: true,
        scientifically_validated: false,
        validation_status: "pending",
        validation_label: "Pending Execution Completion",
      } satisfies SimulationStatusResponse;
    });

    vi.spyOn(apiClient, "getSimulationStatus").mockImplementation(async (simId: string) => ({
      simulation_id: simId,
      status: "completed",
      stage: "completed",
      created_at_utc: "2026-12-16T12:00:00+00:00",
      started_at_utc: "2026-12-16T12:00:00+00:00",
      completed_at_utc: "2026-12-16T12:00:01+00:00",
      execution_time_s: simId === "bench_seq_001" ? 0.42 : 0.21,
      error: null,
      is_canonical: true,
      scientifically_validated: true,
      validation_status: "pass_with_limitations",
      validation_label: "Validated (Preview Grid)",
    }));

    vi.spyOn(apiClient, "getSimulationResults").mockImplementation(async (simId: string) =>
      makeBenchResults(simId, simId === "bench_seq_001" ? 0.42 : 0.21),
    );

    render(<App />);
    await screen.findByText(/API v0\.2\.0/i);

    fireEvent.click(screen.getByRole("button", { name: /^Benchmarks$/i }));
    const runBtn = await screen.findByRole("button", { name: /Run Live Benchmark/i }, { timeout: 5000 });
    fireEvent.click(runBtn);

    await waitFor(() => {
      const strip = screen.getByTestId("context-strip");
      expect(strip).toHaveTextContent("bench_th");
      expect(strip).toHaveTextContent("Case-1A");
      expect(strip).toHaveTextContent("completed");
      expect(strip).toHaveTextContent("Validated, with limitations");
    });

    // Switch back to Overview and confirm both benchmark runs are synced in Recent Runs immediately
    fireEvent.click(screen.getByRole("button", { name: /^Overview$/i }));
    expect(screen.getByLabelText(/Inspect bench_seq_001/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Inspect bench_thr_002/i)).toBeInTheDocument();
  }, 15000); // full App + BenchmarkLab render incl. recorded-evidence tables; jsdom role queries scale with DOM size

  it("reflects BenchmarkLab cancellation immediately in ContextStrip when Stop is clicked", async () => {
    vi.spyOn(apiClient, "getHealth").mockResolvedValue(makeHealth());
    vi.spyOn(apiClient, "getSystemInfo").mockResolvedValue(makeSystemInfo());
    vi.spyOn(apiClient, "listCases").mockResolvedValue([makeCaseSummary()]);
    vi.spyOn(apiClient, "getCaseDetail").mockResolvedValue(makeCaseDetail());
    vi.spyOn(apiClient, "listSimulations").mockResolvedValue({
      items: [],
      total: 0,
      limit: 25,
      offset: 0,
      has_more: false,
      store: "ok",
      recovered_interrupted_jobs: 0,
    });

    vi.spyOn(apiClient, "runSimulation").mockResolvedValue({
      simulation_id: "bench_stop_999",
      status: "running",
      stage: "running_inference",
      created_at_utc: "2026-12-16T12:00:00+00:00",
      started_at_utc: "2026-12-16T12:00:00+00:00",
      completed_at_utc: null,
      execution_time_s: null,
      error: null,
      is_canonical: true,
      scientifically_validated: false,
      validation_status: "pending",
      validation_label: "Pending Execution Completion",
    });

    vi.spyOn(apiClient, "getSimulationStatus").mockResolvedValue({
      simulation_id: "bench_stop_999",
      status: "running",
      stage: "running_inference",
      created_at_utc: "2026-12-16T12:00:00+00:00",
      started_at_utc: "2026-12-16T12:00:00+00:00",
      completed_at_utc: null,
      execution_time_s: null,
      error: null,
      is_canonical: true,
      scientifically_validated: false,
      validation_status: "pending",
      validation_label: "Pending Execution Completion",
    });

    vi.spyOn(apiClient, "cancelSimulation").mockResolvedValue({
      simulation_id: "bench_stop_999",
      status: "cancelled",
      stage: "cancelled",
      created_at_utc: "2026-12-16T12:00:00+00:00",
      started_at_utc: "2026-12-16T12:00:00+00:00",
      completed_at_utc: "2026-12-16T12:00:01+00:00",
      execution_time_s: 0.3,
      error: { code: "simulation_cancelled", message: "Cancelled." },
      is_canonical: true,
      scientifically_validated: false,
      validation_status: "fail",
      validation_label: "Not Validated (Execution Cancelled)",
    });

    render(<App />);
    await screen.findByText(/API v0\.2\.0/i);
    fireEvent.click(screen.getByRole("button", { name: /^Benchmarks$/i }));
    fireEvent.click(await screen.findByRole("button", { name: /Run Live Benchmark/i }, { timeout: 5000 }));

    await waitFor(() => {
      const strip = screen.getByTestId("context-strip");
      expect(strip).toHaveTextContent("bench_st");
      expect(strip).toHaveTextContent("running · running_inference");
    });

    fireEvent.click(screen.getByRole("button", { name: /Stop Benchmark/i }));
    await waitFor(() => {
      const strip = screen.getByTestId("context-strip");
      expect(strip).toHaveTextContent("cancelled");
      expect(strip).toHaveTextContent("Gates failed");
    });
  });

  it("cancels active benchmark cleanly on unmount and protects restarted runs from stale finally cleanup", async () => {
    vi.spyOn(apiClient, "getHealth").mockResolvedValue(makeHealth());
    vi.spyOn(apiClient, "getSystemInfo").mockResolvedValue(makeSystemInfo());
    vi.spyOn(apiClient, "listCases").mockResolvedValue([makeCaseSummary()]);
    vi.spyOn(apiClient, "getCaseDetail").mockResolvedValue(makeCaseDetail());
    vi.spyOn(apiClient, "listSimulations").mockResolvedValue({
      items: [],
      total: 0,
      limit: 25,
      offset: 0,
      has_more: false,
      store: "ok",
      recovered_interrupted_jobs: 0,
    });

    const runSpy = vi
      .spyOn(apiClient, "runSimulation")
      .mockResolvedValueOnce({
        simulation_id: "bench_first_111",
        status: "running",
        stage: "running_inference",
        created_at_utc: "2026-12-16T12:00:00+00:00",
        started_at_utc: "2026-12-16T12:00:00+00:00",
        completed_at_utc: null,
        execution_time_s: null,
        error: null,
        is_canonical: true,
        scientifically_validated: false,
        validation_status: "pending",
        validation_label: "Pending Execution Completion",
      })
      .mockResolvedValueOnce({
        simulation_id: "bench_second_222",
        status: "running",
        stage: "running_inference",
        created_at_utc: "2026-12-16T12:00:01+00:00",
        started_at_utc: "2026-12-16T12:00:01+00:00",
        completed_at_utc: null,
        execution_time_s: null,
        error: null,
        is_canonical: true,
        scientifically_validated: false,
        validation_status: "pending",
        validation_label: "Pending Execution Completion",
      });

    vi.spyOn(apiClient, "getSimulationStatus").mockImplementation(async (simId: string) => ({
      simulation_id: simId,
      status: "running",
      stage: "running_inference",
      created_at_utc: "2026-12-16T12:00:00+00:00",
      started_at_utc: "2026-12-16T12:00:00+00:00",
      completed_at_utc: null,
      execution_time_s: null,
      error: null,
      is_canonical: true,
      scientifically_validated: false,
      validation_status: "pending",
      validation_label: "Pending Execution Completion",
    }));

    const cancelSpy = vi.spyOn(apiClient, "cancelSimulation").mockImplementation(async (simId: string) => ({
      simulation_id: simId,
      status: "cancelled",
      stage: "cancelled",
      created_at_utc: "2026-12-16T12:00:00+00:00",
      started_at_utc: "2026-12-16T12:00:00+00:00",
      completed_at_utc: "2026-12-16T12:00:01+00:00",
      execution_time_s: 0.2,
      error: { code: "simulation_cancelled", message: "Cancelled." },
      is_canonical: true,
      scientifically_validated: false,
      validation_status: "fail",
      validation_label: "Not Validated (Execution Cancelled)",
    }));

    const { unmount } = render(<App />);
    await screen.findByText(/API v0\.2\.0/i);
    fireEvent.click(screen.getByRole("button", { name: /^Benchmarks$/i }));
    fireEvent.click(await screen.findByRole("button", { name: /Run Live Benchmark/i }, { timeout: 5000 }));
    await waitFor(() => expect(screen.getByTestId("context-strip")).toHaveTextContent("bench_fi"));

    // Rapid Stop -> immediately restart before old 150ms timer resolves
    fireEvent.click(screen.getByRole("button", { name: /Stop Benchmark/i }));
    fireEvent.click(screen.getByRole("button", { name: /Run Live Benchmark/i }));
    await waitFor(() => expect(runSpy).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(screen.getByTestId("context-strip")).toHaveTextContent("bench_se"));

    // Switch tab away -> unmounting BenchmarkLab MUST cancel bench_second_222 (not wiped by Run 1's finally)
    fireEvent.click(screen.getByRole("button", { name: /^Overview$/i }));
    await waitFor(() => {
      expect(cancelSpy).toHaveBeenCalledWith("bench_second_222");
    });
    unmount();
  });
});
