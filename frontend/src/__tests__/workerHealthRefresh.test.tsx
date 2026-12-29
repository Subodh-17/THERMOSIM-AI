import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { apiClient } from "../api/client";
import type { CaseDetailResponse, HealthResponse, SimulationStatusResponse, SystemInfoResponse } from "../types/api";

// App-level test of the 30 s idle worker-health refresh (App.tsx, HYBRID_IDLE_HEALTH_INTERVAL_MS).
// setInterval is spied rather than faked so the test drives the exact callback App registered.

const IDLE_MS = 30_000;

function health(overrides: Partial<HealthResponse> = {}): HealthResponse {
  return {
    status: "ok",
    app_name: "ThermoSim AI",
    app_version: "0.2.0",
    active_jobs: 0,
    queued_jobs: 0,
    cuda_available: false,
    ...overrides,
  };
}

function systemInfo(deployment_mode: string | undefined): SystemInfoResponse {
  return {
    app_name: "ThermoSim AI",
    app_version: "0.2.0",
    python_version: "3.11.9",
    torch_version: null,
    cuda_available: false,
    cuda_device_name: null,
    cpu_physical_cores: 2,
    cpu_logical_cores: 2,
    supported_devices: ["cpu"],
    supported_model_types: ["mlp"],
    supported_execution_modes: ["pinn_pretrained", "reference"],
    allow_tf32: false,
    deployment_mode,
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
  } as SystemInfoResponse;
}

const hybrid = (worker_status: string) => health({ deployment_mode: "hybrid_api", worker_status, active_workers: worker_status === "offline" ? 0 : 1 });

type IntervalSpy = { mock: { calls: unknown[][]; results: { value: unknown }[] } };

function idleRefreshCallbacks(spy: IntervalSpy): unknown[][] {
  return spy.mock.calls.filter((c) => c[1] === IDLE_MS);
}

beforeEach(() => {
  vi.spyOn(apiClient, "listCases").mockResolvedValue([]);
  vi.spyOn(apiClient, "getCaseDetail").mockResolvedValue({} as CaseDetailResponse);
  vi.spyOn(apiClient, "listSimulations").mockResolvedValue({
    items: [],
    total: 0,
    limit: 25,
    offset: 0,
    has_more: false,
    store: "ok",
    recovered_interrupted_jobs: 0,
  });
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  window.sessionStorage.clear();
});

describe("App 30 s worker-health refresh", () => {
  it("tracks the worker going offline and back online, and stops on unmount", async () => {
    const setIntervalSpy = vi.spyOn(window, "setInterval");
    const clearIntervalSpy = vi.spyOn(window, "clearInterval");
    vi.spyOn(apiClient, "getSystemInfo").mockResolvedValue(systemInfo("hybrid_api"));
    const healthSpy = vi
      .spyOn(apiClient, "getHealth")
      .mockResolvedValueOnce(hybrid("online")) // bootstrap
      .mockResolvedValueOnce(hybrid("offline")) // 1st idle tick
      .mockResolvedValueOnce(hybrid("online")) // 2nd idle tick
      .mockRejectedValueOnce(new Error("network")); // 3rd idle tick fails

    const { unmount } = render(<App />);

    // Initial status: online -> no warning, exactly one 30 s refresh registered.
    await waitFor(() => expect(idleRefreshCallbacks(setIntervalSpy)).toHaveLength(1));
    expect(healthSpy).toHaveBeenCalledTimes(1);
    expect(screen.queryByTestId("context-strip-worker-note")).toBeNull();
    const tick = idleRefreshCallbacks(setIntervalSpy)[0][0] as () => void;

    // Worker goes offline.
    await act(async () => tick());
    expect(healthSpy).toHaveBeenCalledTimes(2);
    expect(await screen.findByTestId("context-strip-worker-note")).toHaveTextContent(
      "GPU worker offline · new runs unavailable",
    );

    // Worker comes back: the offline note must disappear, not linger.
    await act(async () => tick());
    expect(healthSpy).toHaveBeenCalledTimes(3);
    await waitFor(() => expect(screen.queryByTestId("context-strip-worker-note")).toBeNull());

    // A failed refresh is swallowed and does not invent a status.
    await act(async () => tick());
    expect(healthSpy).toHaveBeenCalledTimes(4);
    expect(screen.queryByTestId("context-strip-worker-note")).toBeNull();

    // Status changes alone never re-register the interval (no duplicate timers).
    expect(idleRefreshCallbacks(setIntervalSpy)).toHaveLength(1);

    const id = setIntervalSpy.mock.results[setIntervalSpy.mock.calls.findIndex((c) => c[1] === IDLE_MS)].value;
    unmount();
    expect(clearIntervalSpy).toHaveBeenCalledWith(id);
  });

  it("keeps the GPU option selectable while the GPU is offline, and updates it when the GPU connects", async () => {
    const setIntervalSpy = vi.spyOn(window, "setInterval");
    const gpu = (on: boolean) => ({ ...systemInfo("hybrid_api"), cuda_available: on });
    const infoSpy = vi.spyOn(apiClient, "getSystemInfo").mockResolvedValueOnce(gpu(false)).mockResolvedValue(gpu(true));
    vi.spyOn(apiClient, "getHealth")
      .mockResolvedValueOnce({ ...hybrid("offline"), worker_cuda_available: false })
      .mockResolvedValue({ ...hybrid("online"), worker_cuda_available: true });
    vi.spyOn(apiClient, "getCaseDetail").mockRejectedValue(new Error("not needed here"));
    render(<App />);
    await waitFor(() => expect(idleRefreshCallbacks(setIntervalSpy)).toHaveLength(1));
    fireEvent.click(screen.getAllByRole("button", { name: /^Simulation/ })[0]);

    const offline = await screen.findByRole("option", { name: "CUDA GPU (offline)" });
    expect(offline).toBeEnabled();
    expect(screen.getByRole("button", { name: /Run simulation/ })).toBeDisabled();

    const tick = idleRefreshCallbacks(setIntervalSpy)[0][0] as () => void;
    await act(async () => tick());
    expect(await screen.findByRole("option", { name: "CUDA GPU" })).toBeEnabled();
    expect(screen.getByRole("option", { name: "Auto (CUDA)" })).toBeInTheDocument();
    await act(async () => tick());
    expect(infoSpy).toHaveBeenCalledTimes(2); // page load and the change, not every health answer
  });

  it("IR-LOW-05: shows the status as unknown after 3 unanswered checks in a row, and recovers", async () => {
    const setIntervalSpy = vi.spyOn(window, "setInterval");
    vi.spyOn(apiClient, "getSystemInfo").mockResolvedValue(systemInfo("hybrid_api"));
    const healthSpy = vi
      .spyOn(apiClient, "getHealth")
      .mockResolvedValueOnce(hybrid("online")) // bootstrap
      .mockRejectedValueOnce(new Error("network"))
      .mockRejectedValueOnce(new Error("network"))
      .mockRejectedValueOnce(new Error("network"))
      .mockResolvedValueOnce(hybrid("online"));

    render(<App />);
    await waitFor(() => expect(idleRefreshCallbacks(setIntervalSpy)).toHaveLength(1));
    const tick = idleRefreshCallbacks(setIntervalSpy)[0][0] as () => void;

    await act(async () => tick());
    await act(async () => tick());
    expect(healthSpy).toHaveBeenCalledTimes(3);
    expect(screen.queryByTestId("context-strip-worker-note")).toBeNull(); // two misses: still trusted

    await act(async () => tick());
    expect(await screen.findByTestId("context-strip-worker-note")).toHaveTextContent("GPU worker status unknown");

    await act(async () => tick()); // the API answers again: the shown status is current, the note goes
    expect(healthSpy).toHaveBeenCalledTimes(5);
    await waitFor(() => expect(screen.queryByTestId("context-strip-worker-note")).toBeNull());
    expect(idleRefreshCallbacks(setIntervalSpy)).toHaveLength(1);
  });

  it("asks nothing while the tab is hidden, and goes on when it is shown again", async () => {
    const setIntervalSpy = vi.spyOn(window, "setInterval");
    vi.spyOn(apiClient, "getSystemInfo").mockResolvedValue(systemInfo("hybrid_api"));
    const healthSpy = vi.spyOn(apiClient, "getHealth").mockResolvedValue(hybrid("online"));
    render(<App />);
    await waitFor(() => expect(idleRefreshCallbacks(setIntervalSpy)).toHaveLength(1));
    const tick = idleRefreshCallbacks(setIntervalSpy)[0][0] as () => void;
    const hidden = vi.spyOn(document, "hidden", "get").mockReturnValue(true);

    await act(async () => tick());
    expect(healthSpy).toHaveBeenCalledTimes(1);

    hidden.mockReturnValue(false);
    await act(async () => tick());
    expect(healthSpy).toHaveBeenCalledTimes(2);
  });

  it("IR-LOW-05: never stacks a check on an unanswered one, and ignores an answer that arrives after unmount", async () => {
    const setIntervalSpy = vi.spyOn(window, "setInterval");
    const consoleErr = vi.spyOn(console, "error");
    vi.spyOn(apiClient, "getSystemInfo").mockResolvedValue(systemInfo("hybrid_api"));
    let release: (h: HealthResponse) => void = () => undefined;
    const healthSpy = vi
      .spyOn(apiClient, "getHealth")
      .mockResolvedValueOnce(hybrid("online"))
      .mockImplementationOnce(() => new Promise<HealthResponse>((r) => (release = r)))
      .mockImplementationOnce(() => new Promise<HealthResponse>((r) => (release = r)));

    const { unmount } = render(<App />);
    await waitFor(() => expect(idleRefreshCallbacks(setIntervalSpy)).toHaveLength(1));
    const tick = idleRefreshCallbacks(setIntervalSpy)[0][0] as () => void;

    await act(async () => tick());
    await act(async () => tick()); // the first check is still open: skipped
    await act(async () => tick());
    expect(healthSpy).toHaveBeenCalledTimes(2);

    await act(async () => release(hybrid("online")));
    await act(async () => tick()); // answered: the next tick checks again
    expect(healthSpy).toHaveBeenCalledTimes(3);

    unmount();
    await act(async () => release(hybrid("offline"))); // late answer after unmount: dropped
    expect(consoleErr).not.toHaveBeenCalled();
  });

  it("IR-LOW-05: makes no idle check while a job is being polled (polling refreshes health itself)", async () => {
    window.sessionStorage.setItem("thermosim.activeSimulationId", "sim_polling_01");
    const setIntervalSpy = vi.spyOn(window, "setInterval");
    vi.spyOn(apiClient, "getSystemInfo").mockResolvedValue(systemInfo("hybrid_api"));
    const statusSpy = vi.spyOn(apiClient, "getSimulationStatus").mockResolvedValue({
      simulation_id: "sim_polling_01",
      status: "queued",
      stage: "queued",
      created_at_utc: "2026-12-21T00:00:00Z",
      started_at_utc: null,
      completed_at_utc: null,
      execution_time_s: null,
      error: null,
      is_canonical: true,
      scientifically_validated: false,
      validation_status: "not_evaluated",
      validation_label: "Not evaluated",
    } as unknown as SimulationStatusResponse);
    const healthSpy = vi.spyOn(apiClient, "getHealth").mockResolvedValue(hybrid("online"));
    try {
      render(<App />);
      await waitFor(() => expect(idleRefreshCallbacks(setIntervalSpy)).toHaveLength(1));
      await waitFor(() => expect(statusSpy.mock.calls.length).toBeGreaterThanOrEqual(2)); // polling is running
      const before = healthSpy.mock.calls.length;
      const tick = idleRefreshCallbacks(setIntervalSpy)[0][0] as () => void;
      await act(async () => tick());
      expect(healthSpy).toHaveBeenCalledTimes(before);
    } finally {
      window.sessionStorage.removeItem("thermosim.activeSimulationId");
    }
  });

  it("does not load the case again on a refresh, which would reset what the user typed in the form", async () => {
    const setIntervalSpy = vi.spyOn(window, "setInterval");
    vi.spyOn(apiClient, "getSystemInfo").mockResolvedValue(systemInfo("hybrid_api"));
    vi.spyOn(apiClient, "getHealth").mockImplementation(async () => hybrid("online"));

    render(<App />);
    await waitFor(() => expect(idleRefreshCallbacks(setIntervalSpy)).toHaveLength(1));
    await waitFor(() => expect(apiClient.getCaseDetail).toHaveBeenCalledTimes(1));
    const tick = idleRefreshCallbacks(setIntervalSpy)[0][0] as () => void;
    await act(async () => tick());
    await act(async () => tick());
    expect(apiClient.getCaseDetail).toHaveBeenCalledTimes(1);
  });

  it("registers no idle refresh and makes no extra health requests in local mode", async () => {
    const setIntervalSpy = vi.spyOn(window, "setInterval");
    vi.spyOn(apiClient, "getSystemInfo").mockResolvedValue(systemInfo("local"));
    const healthSpy = vi.spyOn(apiClient, "getHealth").mockResolvedValue(health());

    render(<App />);
    await waitFor(() => expect(healthSpy).toHaveBeenCalledTimes(1));
    await act(async () => new Promise((r) => setTimeout(r, 50)));

    expect(idleRefreshCallbacks(setIntervalSpy)).toHaveLength(0);
    expect(healthSpy).toHaveBeenCalledTimes(1);
    expect(screen.queryByTestId("context-strip-worker-note")).toBeNull();
  });
});
