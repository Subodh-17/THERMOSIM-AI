import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { apiClient, ApiClientError } from "../api/client";
import { OverviewDashboard } from "../components/OverviewDashboard";
import type {
  CaseDetailResponse,
  CaseSummaryResponse,
  HealthResponse,
  RecentRunSummary,
  SimulationHistoryItem,
  SimulationListResponse,
  SimulationResultsResponse,
  SystemInfoResponse,
} from "../types/api";
import { historyItemToRecentRun, isRunInspectable, mergeHistoryWithLiveRuns } from "../utils/historyState";

function makeSystemInfo(): SystemInfoResponse {
  return {
    app_name: "ThermoSim AI",
    app_version: "0.2.0",
    python_version: "3.11.9",
    torch_version: "2.5.1",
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
      max_workers: 4,
      max_queued_jobs: 4,
      max_train_adam_steps: 2000,
      max_train_collocation_points: 4096,
      job_timeout_s: 300,
    },
  };
}

function makeHealth(): HealthResponse {
  return {
    status: "ok",
    app_name: "ThermoSim AI",
    app_version: "0.2.0",
    active_jobs: 0,
    queued_jobs: 0,
    cuda_available: false,
    compares_in_flight: 0,
    store: "ok",
    recovered_interrupted_jobs: 0,
  };
}

function makeCases(): CaseSummaryResponse[] {
  return [
    {
      case_id: "Case-1A",
      description: "1D Aluminum Rod",
      dimension: 1,
      units: "SI (m, s, K)",
      material_name: "Aluminum",
      Lx: 1.0,
      Ly: null,
      t_max: 2000,
      checkpoint_available: true,
      model_type: "mlp",
      supported_execution_modes: ["pinn_pretrained", "pinn_train", "reference"],
      scientifically_validated: true,
      validation_summary_status: "pass",
    },
  ];
}

function makeHistoryItem(overrides: Partial<SimulationHistoryItem> = {}): SimulationHistoryItem {
  return {
    simulation_id: "sim_hist_001",
    case_id: "Case-1A",
    execution_mode: "pinn_pretrained",
    parallel_backend: "auto",
    status: "completed",
    stage: "completed",
    is_interrupted: false,
    is_canonical: true,
    scientifically_validated: true,
    validation_status: "pass",
    validation_label: "Scientifically Validated (Canonical Baseline)",
    model_type: "mlp",
    compute_device: "cpu",
    nx: 101,
    ny: null,
    nt: 201,
    execution_time_s: 0.412,
    created_at_utc: "2026-12-16T04:15:30+00:00",
    started_at_utc: "2026-12-16T04:15:30+00:00",
    completed_at_utc: "2026-12-16T04:15:31+00:00",
    error: null,
    results_available: true,
    results_status: "available",
    ...overrides,
  };
}

function makeResults(simulation_id: string): SimulationResultsResponse {
  return {
    simulation_id,
    status: "completed",
    coordinates: { x: [0, 0.5, 1.0], y: null, t: [0, 1.0], units: { space: "m", time: "s", temperature: "K" } },
    temperature_field: {
      data: [
        [300, 350, 300],
        [300, 320, 300],
      ],
      shape: [2, 3],
      original_shape: [2, 3],
      t_stride: 1,
      spatial_stride: 1,
      downsampled: false,
      temperature_min: 300,
      temperature_max: 350,
    },
    energy_metrics: {
      E_scale_J: 1000,
      max_imbalance: 0.002,
      final_imbalance: 0.001,
      window_note: "full",
      full_interval_max_imbalance: 0.002,
      delta_U_J: [0, 0],
      Q_bdry_net_J: [0, 0],
      imbalance_ratio: [0, 0.001],
      boundary_flux_mismatch: null,
    },
    execution_timing: {
      total_elapsed_s: 0.412,
      inference_or_solve_elapsed_s: 0.35,
      energy_audit_elapsed_s: 0.05,
      model_load_elapsed_s: 0.012,
    },
    prediction_provenance: { is_prediction: true, source_label: "PINN Prediction" },
    metadata: {
      simulation_id,
      case_id: "Case-1A",
      is_canonical: true,
      scientifically_validated: true,
      validation_disclaimer: "Scientifically Validated (Canonical Baseline)",
      is_canonical_resolution: true,
      validated_resolution: { nx: 101, ny: null, nt: 201, total_points: 20301 },
      estimated_memory_mb: { estimated_ram_mb: 10, estimated_vram_mb: 0 },
      governing_equation: "dT/dt = alpha * d2T/dx2",
      material: {
        name: "Aluminum",
        k: 205,
        rho: 2700,
        cp: 900,
        units: { k: "W/(m*K)", rho: "kg/m^3", cp: "J/(kg*K)", alpha: "m^2/s" },
      },
      geometry: { Lx: 1.0, Ly: null, units: "SI (m, s, K)" },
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
      resolution: { nx: 101, ny: null, nt: 201, total_points: 20301 },
      execution_mode: "pinn_pretrained",
      model_type: "mlp",
      checkpoint_identity: null,
      compute_device: "cpu",
      allow_tf32: false,
      reference_solver: null,
      reference_quality_kind: null,
      metric_definitions: {},
      numerical_tolerances: {},
    },
  };
}

describe("Package 5 history helpers & UI hydration", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    window.sessionStorage.clear();
  });

  it("deduplicates and preserves newer terminal state without stale regression", () => {
    const existing: RecentRunSummary[] = [
      {
        ...historyItemToRecentRun(
          makeHistoryItem({
            simulation_id: "sim_done",
            status: "completed",
            execution_time_s: 0.45,
          }),
        ),
        inference_or_solve_elapsed_s: 0.33,
      },
    ];
    const staleServer: SimulationHistoryItem[] = [
      makeHistoryItem({
        simulation_id: "sim_done",
        status: "running",
        stage: "running_inference",
        results_available: false,
        results_status: "pending",
      }),
      makeHistoryItem({
        simulation_id: "sim_done",
        status: "running",
      }),
      makeHistoryItem({
        simulation_id: "sim_second",
        status: "completed",
      }),
    ];

    const merged = mergeHistoryWithLiveRuns({ serverItems: staleServer, currentRuns: existing });
    expect(merged.map((m) => m.simulation_id)).toEqual(["sim_done", "sim_second"]);
    expect(merged[0].status).toBe("completed");
    expect(merged[0].inference_or_solve_elapsed_s).toBe(0.33);

    const sessionIds = new Set(["sim_session_only"]);
    const withSession = mergeHistoryWithLiveRuns({
      serverItems: staleServer,
      currentRuns: [
        { ...existing[0], simulation_id: "sim_session_only" },
        ...existing,
      ],
      offset: 0,
      preserveSessionIds: sessionIds,
    });
    expect(withSession[0].simulation_id).toBe("sim_session_only");
  });

  it("enforces retrievability gating and renders loading, error, interrupted, expired, corrupt, and pagination states", () => {
    const expiredRun = historyItemToRecentRun(
      makeHistoryItem({
        simulation_id: "sim_expired",
        results_available: false,
        results_status: "expired",
      }),
    );
    const corruptRun = historyItemToRecentRun(
      makeHistoryItem({
        simulation_id: "sim_corrupt",
        results_available: false,
        results_status: "corrupt",
      }),
    );
    const interruptedRun = historyItemToRecentRun(
      makeHistoryItem({
        simulation_id: "sim_interrupted",
        status: "failed",
        stage: "interrupted",
        is_interrupted: true,
        scientifically_validated: false,
        validation_status: "fail",
        results_available: false,
        results_status: "unavailable",
      }),
    );
    const okRun = historyItemToRecentRun(makeHistoryItem({ simulation_id: "sim_ok" }));

    expect(isRunInspectable(okRun)).toBe(true);
    expect(isRunInspectable(expiredRun)).toBe(false);
    expect(isRunInspectable(corruptRun)).toBe(false);
    expect(isRunInspectable(interruptedRun)).toBe(false);

    const onPageChange = vi.fn();
    const onRetryHistory = vi.fn();
    const onInspectSimulation = vi.fn();

    const { rerender } = render(
      <OverviewDashboard
        health={makeHealth()}
        systemInfo={makeSystemInfo()}
        cases={makeCases()}
        recentRuns={[]}
        historyState={{ phase: "loading" }}
        onOpenCase={vi.fn()}
        onInspectSimulation={onInspectSimulation}
        onGoToWorkspace={vi.fn()}
        onGoToBenchmarks={vi.fn()}
        onViewSample={vi.fn()}
      />,
    );
    expect(screen.getByText(/Loading persistent simulation history/i)).toBeInTheDocument();

    rerender(
      <OverviewDashboard
        health={makeHealth()}
        systemInfo={makeSystemInfo()}
        cases={makeCases()}
        recentRuns={[okRun, expiredRun, corruptRun, interruptedRun]}
        historyTotal={10}
        historyLimit={4}
        historyOffset={0}
        historyHasMore={true}
        historyStore="ok"
        historyState={{ phase: "reconnecting", message: "Backend unreachable" }}
        onPageChange={onPageChange}
        onRetryHistory={onRetryHistory}
        onOpenCase={vi.fn()}
        onInspectSimulation={onInspectSimulation}
        onGoToWorkspace={vi.fn()}
        onGoToBenchmarks={vi.fn()}
        onViewSample={vi.fn()}
      />,
    );

    expect(screen.getByText(/Reconnecting to backend history store/i)).toBeInTheDocument();
    expect(screen.getAllByText("2026-12-16 04:15:30Z", { exact: false })).toHaveLength(4);
    expect(screen.getByText("Interrupted (Not Validated)")).toBeInTheDocument();
    expect(screen.getByLabelText("Inspect sim_ok")).toBeEnabled();
    expect(screen.getByLabelText(/sim_expired unavailable/i)).toBeDisabled();
    expect(screen.getByLabelText(/sim_corrupt unavailable/i)).toBeDisabled();
    expect(screen.getByLabelText(/sim_interrupted unavailable/i)).toBeDisabled();

    fireEvent.click(screen.getByRole("button", { name: /Retry History/i }));
    expect(onRetryHistory).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(onPageChange).toHaveBeenCalledWith(4);
  });

  it("hydrates history on mount, rejects stale superseded responses, and restores active run across simulated reload", async () => {
    vi.spyOn(apiClient, "getHealth").mockResolvedValue(makeHealth());
    vi.spyOn(apiClient, "getSystemInfo").mockResolvedValue(makeSystemInfo());
    vi.spyOn(apiClient, "listCases").mockResolvedValue(makeCases());
    vi.spyOn(apiClient, "getCaseDetail").mockResolvedValue({} as CaseDetailResponse);

    let resolveFirst!: (val: SimulationListResponse) => void;
    const firstSlowPromise = new Promise<SimulationListResponse>((res) => {
      resolveFirst = res;
    });

    const listSpy = vi
      .spyOn(apiClient, "listSimulations")
      .mockReturnValueOnce(firstSlowPromise)
      .mockResolvedValueOnce({
        items: [makeHistoryItem({ simulation_id: "fresh_sim_01" })],
        total: 1,
        limit: 25,
        offset: 0,
        has_more: false,
        store: "ok",
        recovered_interrupted_jobs: 0,
      });

    const { unmount } = render(<App />);
    // Trigger manual refresh before the slow first history request resolves -> must ignore slow stale response
    fireEvent.click(screen.getByTitle("Refresh backend connectivity status"));

    resolveFirst({
      items: [makeHistoryItem({ simulation_id: "stale_sim_old" })],
      total: 1,
      limit: 25,
      offset: 0,
      has_more: false,
      store: "ok",
      recovered_interrupted_jobs: 0,
    });

    await waitFor(() => {
      expect(screen.getByText("fresh_sim_01")).toBeInTheDocument();
    });
    expect(screen.queryByText("stale_sim_old")).not.toBeInTheDocument();
    expect(listSpy).toHaveBeenCalledTimes(2);

    // Inspect loads results & stores active simulation ID across simulated browser reload
    vi.spyOn(apiClient, "getSimulationStatus").mockResolvedValue({
      simulation_id: "fresh_sim_01",
      status: "completed",
      stage: "completed",
      created_at_utc: "2026-12-16T04:15:30+00:00",
      started_at_utc: "2026-12-16T04:15:30+00:00",
      completed_at_utc: "2026-12-16T04:15:31+00:00",
      execution_time_s: 0.412,
      error: null,
      is_canonical: true,
      scientifically_validated: true,
      validation_status: "pass",
      validation_label: "Scientifically Validated (Canonical Baseline)",
    });
    const resSpy = vi.spyOn(apiClient, "getSimulationResults").mockResolvedValue(makeResults("fresh_sim_01"));

    fireEvent.click(screen.getByLabelText("Inspect fresh_sim_01"));
    await waitFor(() => {
      expect(resSpy).toHaveBeenCalledWith("fresh_sim_01", expect.objectContaining({ autoDownsample: true }));
    });
    expect(window.sessionStorage.getItem("thermosim.activeSimulationId")).toBe("fresh_sim_01");

    // Simulate full browser reload: unmount & remount App cleanly
    unmount();
    listSpy.mockResolvedValueOnce({
      items: [makeHistoryItem({ simulation_id: "fresh_sim_01" })],
      total: 1,
      limit: 25,
      offset: 0,
      has_more: false,
      store: "ok",
      recovered_interrupted_jobs: 0,
    });

    render(<App />);
    await waitFor(() => {
      expect(resSpy).toHaveBeenCalledTimes(2);
    });
  });

  it("recovers history after backend outage on refresh without duplicate rows", async () => {
    vi.spyOn(apiClient, "getHealth")
      .mockRejectedValueOnce(new ApiClientError(0, "network_unreachable", "Backend offline"))
      .mockResolvedValue(makeHealth());
    vi.spyOn(apiClient, "getSystemInfo").mockResolvedValue(makeSystemInfo());
    vi.spyOn(apiClient, "listCases").mockResolvedValue(makeCases());
    vi.spyOn(apiClient, "getCaseDetail").mockResolvedValue({} as CaseDetailResponse);
    vi.spyOn(apiClient, "listSimulations")
      .mockRejectedValueOnce(new ApiClientError(0, "network_unreachable", "Backend offline"))
      .mockResolvedValue({
        items: [makeHistoryItem({ simulation_id: "reconnected_01" })],
        total: 1,
        limit: 25,
        offset: 0,
        has_more: false,
        store: "ok",
        recovered_interrupted_jobs: 0,
      });

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText(/Reconnecting to backend history store/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTitle("Refresh backend connectivity status"));
    await waitFor(() => {
      expect(screen.getByText("reconnected_01")).toBeInTheDocument();
    });
  });

  it("keeps 409 corrupt status sticky across refreshHistory and prevents Page-2 session bleed on Next/Previous", async () => {
    vi.spyOn(apiClient, "getHealth").mockResolvedValue(makeHealth());
    vi.spyOn(apiClient, "getSystemInfo").mockResolvedValue(makeSystemInfo());
    vi.spyOn(apiClient, "listCases").mockResolvedValue(makeCases());
    vi.spyOn(apiClient, "getCaseDetail").mockResolvedValue({} as CaseDetailResponse);

    const page1Run = makeHistoryItem({ simulation_id: "page1_corrupt_check" });
    const page2SessionRun = makeHistoryItem({ simulation_id: "page2_session_run" });

    vi.spyOn(apiClient, "listSimulations").mockImplementation(async (opts) => {
      if (opts?.offset === 25) {
        return {
          items: [page2SessionRun],
          total: 26,
          limit: 25,
          offset: 25,
          has_more: false,
          store: "ok",
          recovered_interrupted_jobs: 0,
        };
      }
      return {
        items: [page1Run],
        total: 26,
        limit: 25,
        offset: 0,
        has_more: true,
        store: "ok",
        recovered_interrupted_jobs: 0,
      };
    });

    // Simulate reload with an expired saved simulation ID on sessionStorage -> clears silently without alert crash
    window.sessionStorage.setItem("thermosim.activeSimulationId", "expired_saved_sim");
    vi.spyOn(apiClient, "getSimulationStatus").mockResolvedValue({
      simulation_id: "expired_saved_sim",
      status: "completed",
      stage: "completed",
      created_at_utc: "2026-12-16T04:15:30+00:00",
      started_at_utc: "2026-12-16T04:15:30+00:00",
      completed_at_utc: "2026-12-16T04:15:31+00:00",
      execution_time_s: 0.4,
      error: null,
      is_canonical: true,
      scientifically_validated: true,
      validation_status: "pass",
      validation_label: "Pass",
    });

    vi.spyOn(apiClient, "getSimulationResults")
      .mockRejectedValueOnce(new ApiClientError(410, "simulation_results_expired", "Expired saved run"))
      .mockRejectedValueOnce(new ApiClientError(409, "simulation_results_corrupt", "Corrupt SHA-256 mismatch"));

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText("page1_corrupt_check")).toBeInTheDocument();
    });
    expect(window.sessionStorage.getItem("thermosim.activeSimulationId")).toBeNull();

    // Clicking Inspect on row whose lightweight list said available, but /results returns 409 -> sticky Corrupt disabled button
    fireEvent.click(screen.getByLabelText("Inspect page1_corrupt_check"));
    await waitFor(() => {
      expect(screen.getByLabelText(/page1_corrupt_check unavailable \(corrupt\)/i)).toBeDisabled();
    });

    // Refresh history -> server still reports available without hashing, yet UI preserves Corrupt sticky state
    fireEvent.click(screen.getByTitle("Refresh backend connectivity status"));
    await waitFor(() => {
      expect(screen.getByLabelText(/page1_corrupt_check unavailable \(corrupt\)/i)).toBeDisabled();
    });

    // Pagination Next -> Page 2 -> Previous -> Page 2 run does NOT bleed onto Page 1
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => {
      expect(screen.getByText("page2_session_run")).toBeInTheDocument();
    });
    expect(screen.queryByText("page1_corrupt_check")).not.toBeInTheDocument();

    // Verify knownUnretrievable + confirmed server page-2 session ID never bleeds back to offset 0
    const bleedCheck = mergeHistoryWithLiveRuns({
      serverItems: [page1Run],
      currentRuns: [historyItemToRecentRun(page2SessionRun)],
      offset: 0,
      preserveSessionIds: new Set(),
      knownUnretrievable: new Map([["page1_corrupt_check", "corrupt"]]),
    });
    expect(bleedCheck.map((r) => r.simulation_id)).toEqual(["page1_corrupt_check"]);
    expect(bleedCheck[0].results_status).toBe("corrupt");
    expect(bleedCheck[0].results_available).toBe(false);
  });
});
