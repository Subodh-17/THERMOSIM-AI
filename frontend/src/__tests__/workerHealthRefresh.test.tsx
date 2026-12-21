import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { apiClient } from "../api/client";
import type { CaseDetailResponse, HealthResponse, SystemInfoResponse } from "../types/api";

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
