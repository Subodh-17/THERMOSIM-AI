import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiClientError, apiClient } from "../api/client";
import App from "../App";
import { Navbar } from "../components/Navbar";
import type { CaseSummaryResponse, HealthResponse, SystemInfoResponse } from "../types/api";

const HEALTH_OK: HealthResponse = {
  status: "ok",
  app_name: "THERMOSIM AI Scientific Backend",
  app_version: "0.2.0",
  active_jobs: 0,
  queued_jobs: 0,
  cuda_available: false,
  store: "ok",
  deployment_mode: "hybrid_api",
  worker_status: "offline",
  active_workers: 0,
  worker_cuda_available: false,
  server_solver_max_points: 100000,
};

const SYSINFO_OK: SystemInfoResponse = {
  app_name: "THERMOSIM AI Scientific Backend",
  app_version: "0.2.0",
  python_version: "3.11.18",
  torch_version: null,
  cuda_available: false,
  cuda_device_name: null,
  cpu_physical_cores: 4,
  cpu_logical_cores: 8,
  supported_devices: ["cpu"],
  supported_model_types: ["mlp", "step_lifted"],
  supported_execution_modes: ["pinn", "pinn_pretrained", "pinn_train", "reference"],
  allow_tf32: false,
  deployment_mode: "hybrid_api",
  worker_status: "offline",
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
    max_estimated_ram_mb: 512,
    max_estimated_vram_mb: 1024,
    max_storage_bytes: 891289600,
    job_timeout_s: 120,
  },
};

const CASES_OK: CaseSummaryResponse[] = [
  {
    case_id: "Case-2B",
    description: "2D Carbon Steel plate",
    dimension: 2,
    units: "SI (m, s, K, W, kg, J)",
    material_name: "Carbon Steel",
    Lx: 0.4,
    Ly: 0.3,
    t_max: 1000,
    checkpoint_available: true,
    model_type: "step_lifted",
    supported_execution_modes: ["pinn_pretrained", "pinn_train", "reference"],
    scientifically_validated: true,
    validated_resolution: { nx: 101, ny: 101, nt: 101, total_points: 1030301 },
    validation_summary_status: "pass_with_limitations",
  },
];

describe("apiClient cold-start transport hardening", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.useRealTimers();
  });

  it("omits Content-Type header on body-less GET requests to avoid CORS preflight", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify(HEALTH_OK), { status: 200, headers: { "content-type": "application/json" } }),
    );
    await apiClient.getHealth();
    const init = fetchSpy.mock.calls[0][1] as RequestInit;
    const headers = (init.headers ?? {}) as Record<string, string>;
    expect(headers["Content-Type"]).toBeUndefined();
    expect(init.signal).toBeInstanceOf(AbortSignal);
  });

  it("maps timed-out requests to ApiClientError with code request_timeout", async () => {
    vi.useFakeTimers();
    vi.spyOn(globalThis, "fetch").mockImplementationOnce((_url, init) => {
      return new Promise((_resolve, reject) => {
        init?.signal?.addEventListener("abort", () => {
          reject(new DOMException("aborted", "AbortError"));
        });
      });
    });

    const promise = apiClient.getHealth({ timeoutMs: 250 });
    const assertion = expect(promise).rejects.toMatchObject({
      code: "request_timeout",
      status: 0,
    });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(260);
    });
    await assertion;
  });
});

describe("App cold-start recovery UX", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.useRealTimers();
  });

  it("retries transient cold-start failure with bounded backoff and keeps GPU worker offline distinct from API connected", async () => {
    const healthSpy = vi
      .spyOn(apiClient, "getHealth")
      .mockRejectedValueOnce(new ApiClientError(0, "network_unreachable", "Failed to fetch"))
      .mockResolvedValueOnce(HEALTH_OK);
    vi.spyOn(apiClient, "getSystemInfo").mockResolvedValue(SYSINFO_OK);
    vi.spyOn(apiClient, "listCases").mockResolvedValue(CASES_OK);
    const detailSpy = vi.spyOn(apiClient, "getCaseDetail").mockResolvedValue({
      case_id: "Case-2B",
      manifest: {},
      supported_execution_modes: ["reference"],
      scientifically_validated: true,
      validated_resolution: { nx: 101, ny: 101, nt: 101, total_points: 1030301 },
    } as never);

    render(<App />);

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });

    // While waking, shows honest waking banner and does NOT prematurely call getCaseDetail.
    expect(screen.getByTestId("backend-waking-banner")).toBeInTheDocument();
    expect(screen.getAllByText(/Waking server…/i).length).toBeGreaterThanOrEqual(2);
    expect(detailSpy).not.toHaveBeenCalled();

    // Advance past first retry delay (1500 ms); recovers automatically.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1600);
    });
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(healthSpy).toHaveBeenCalledTimes(2);
    expect(screen.queryByTestId("backend-waking-banner")).not.toBeInTheDocument();
    expect(screen.getByText("API v0.2.0")).toBeInTheDocument();
    expect(screen.getByText(/GPU worker offline/i)).toBeInTheDocument();
    expect(detailSpy).toHaveBeenCalledWith("Case-2B");
  });

  it("stops retrying after bounded attempts and shows manual Retry connection button", async () => {
    const healthSpy = vi
      .spyOn(apiClient, "getHealth")
      .mockRejectedValue(new ApiClientError(0, "network_unreachable", "Failed to fetch"));
    vi.spyOn(apiClient, "getSystemInfo").mockResolvedValue(SYSINFO_OK);
    vi.spyOn(apiClient, "listCases").mockResolvedValue(CASES_OK);

    render(<App />);

    // A server that needs three minutes is still waited for.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(180_000);
    });
    expect(screen.getByTestId("backend-waking-banner")).toBeInTheDocument();

    // Flush the rest of the 21 retry delays (219.5 s).
    for (let i = 0; i < 5; i++) {
      await act(async () => {
        await vi.advanceTimersByTimeAsync(13_000);
      });
    }

    expect(healthSpy).toHaveBeenCalledTimes(22);
    expect(screen.queryByTestId("backend-waking-banner")).not.toBeInTheDocument();
    expect(screen.getByTestId("backend-retry-button")).toBeInTheDocument();
    expect(screen.getByText("Server offline")).toBeInTheDocument();

    // Manual retry triggers a fresh attempt sequence.
    healthSpy.mockResolvedValueOnce(HEALTH_OK);
    await act(async () => {
      fireEvent.click(screen.getByTestId("backend-retry-button"));
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(screen.getByText("API v0.2.0")).toBeInTheDocument();
  });

  it("renders transitional status labels cleanly in Navbar", () => {
    const { rerender } = render(
      <Navbar
        activeTab="overview"
        onSelectTab={vi.fn()}
        health={null}
        systemInfo={null}
        backendError={null}
        connectionState="connecting"
        onRefreshHealth={vi.fn()}
        hasResults={false}
        theme="dark"
        onToggleTheme={vi.fn()}
      />,
    );
    expect(screen.getByText("Connecting…")).toBeInTheDocument();

    rerender(
      <Navbar
        activeTab="overview"
        onSelectTab={vi.fn()}
        health={null}
        systemInfo={null}
        backendError={null}
        connectionState="waking"
        onRefreshHealth={vi.fn()}
        hasResults={false}
        theme="dark"
        onToggleTheme={vi.fn()}
      />,
    );
    expect(screen.getByText("Waking server…")).toBeInTheDocument();
  });
});
