import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { apiClient, ApiClientError } from "../api/client";
import { authManager, type AuthProviderConfig, type AuthSession } from "../auth/pkceAuth";
import type { CaseDetailResponse, CaseSummaryResponse, HealthResponse, SystemInfoResponse } from "../types/api";
import { compareBlockReason, runBlockReason } from "../utils/runAccess";

const session = (role: string | null): AuthSession => ({
  accessToken: "token",
  refreshToken: null,
  expiresAtMs: Date.now() + 3_600_000,
  tokenType: "Bearer",
  subject: "user-1",
  email: null,
  role,
});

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

const hybrid = (worker_status: string) => health({ deployment_mode: "hybrid_api", worker_status });

const CASE: CaseSummaryResponse = {
  case_id: "Case-1A",
  description: "1D steel slab",
  dimension: 1,
  units: "SI (m, s, K)",
  material_name: "Carbon Steel",
  Lx: 0.2,
  Ly: null,
  t_max: 1000,
  checkpoint_available: true,
  model_type: "mlp",
  supported_execution_modes: ["pinn_pretrained", "reference"],
  scientifically_validated: true,
  validation_summary_status: "pass",
};

function renderApp(h: HealthResponse, s: AuthSession | null, history?: Error) {
  vi.spyOn(authManager, "getSession").mockReturnValue(s);
  vi.spyOn(authManager, "getConfig").mockReturnValue({ mode: "supabase" } as AuthProviderConfig);
  vi.spyOn(authManager, "subscribe").mockReturnValue(() => undefined);
  vi.spyOn(apiClient, "getHealth").mockResolvedValue(h);
  vi.spyOn(apiClient, "getSystemInfo").mockResolvedValue({
    app_version: "0.2.0",
    allow_tf32: false,
    deployment_mode: h.deployment_mode,
    supported_devices: ["cpu"],
    supported_model_types: ["mlp"],
    supported_execution_modes: ["pinn_pretrained", "reference"],
    resource_limits: {
      max_total_grid_points: 250000,
      max_canonical_2d_grid_points: 1030301,
      max_spatial_dim: 201,
      max_time_steps: 401,
      max_train_adam_steps: 2000,
      max_train_collocation_points: 4096,
    },
  } as unknown as SystemInfoResponse);
  vi.spyOn(apiClient, "listCases").mockResolvedValue([CASE]);
  vi.spyOn(apiClient, "getCaseDetail").mockRejectedValue(new Error("not needed here")) as unknown as CaseDetailResponse;
  const list = vi.spyOn(apiClient, "listSimulations");
  if (history) list.mockRejectedValue(history);
  else
    list.mockResolvedValue({ items: [], total: 0, limit: 25, offset: 0, has_more: false, store: "ok", recovered_interrupted_jobs: 0 });
  render(<App />);
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  window.sessionStorage.clear();
});

describe("runBlockReason", () => {
  const ok = { connectionFailed: false, authConfigured: true };

  it("never blocks a local install, and allows runners and admins while the worker is online or late", () => {
    expect(runBlockReason({ ...ok, health: health(), session: null })).toBeNull();
    for (const role of ["runner", "admin"]) {
      for (const status of ["online", "stale"]) {
        expect(runBlockReason({ ...ok, health: hybrid(status), session: session(role) })).toBeNull();
      }
    }
  });

  it("explains each reason a run cannot start", () => {
    expect(runBlockReason({ ...ok, health: null, session: null })).toMatch(/connecting to the server/i);
    expect(runBlockReason({ ...ok, connectionFailed: true, health: hybrid("online"), session: session("runner") })).toMatch(/server is not responding/i);
    expect(runBlockReason({ ...ok, health: hybrid("online"), session: null })).toMatch(/sign in/i);
    expect(runBlockReason({ ...ok, authConfigured: false, health: hybrid("online"), session: null })).toMatch(/not set up/i);
    for (const role of ["viewer", null]) {
      expect(runBlockReason({ ...ok, health: hybrid("online"), session: session(role) })).toMatch(/can view .* but not run/i);
    }
    expect(runBlockReason({ ...ok, health: hybrid("offline"), session: session("runner") })).toMatch(/GPU worker is offline/i);
  });
});

describe("the server's own reference solver", () => {
  const ok = { connectionFailed: false, authConfigured: true };
  const withSolver = (worker: string) => ({ ...hybrid(worker), server_solver_max_points: 100_000 });

  it("lets viewers, and runners without a worker, run references up to the size limit", () => {
    for (const [role, worker] of [["viewer", "offline"], [null, "online"], ["runner", "offline"]] as const) {
      const input = { ...ok, health: withSolver(worker), session: session(role) };
      expect(runBlockReason({ ...input, referencePoints: 100_000 })).toBeNull();
      expect(runBlockReason({ ...input, referencePoints: 100_001 })).toMatch(/up to 100,000 grid points.*100,001/i);
      expect(runBlockReason(input)).toMatch(/reference solver/i); // PINN runs stay blocked, and say what works instead
    }
    // With the workstation online a runner keeps its larger grids.
    expect(runBlockReason({ ...ok, health: withSolver("online"), session: session("runner"), referencePoints: 500_000 })).toBeNull();
  });

  it("changes nothing when the server does not offer it, and still asks for sign-in when it does", () => {
    expect(runBlockReason({ ...ok, health: hybrid("offline"), session: session("viewer"), referencePoints: 9 })).toMatch(/can view .* but not run/i);
    expect(runBlockReason({ ...ok, health: withSolver("offline"), session: null, referencePoints: 9 })).toMatch(/sign in to run the reference solver/i);
    expect(compareBlockReason({ ...ok, health: withSolver("offline"), session: session("viewer") })).toMatch(/cannot run comparisons/i);
  });

  it("a viewer with the worker offline switches to the reference solver and runs it", async () => {
    const run = vi.spyOn(apiClient, "runSimulation").mockRejectedValue(new ApiClientError(429, "user_quota_exceeded", "One at a time"));
    renderApp(withSolver("offline"), session("viewer"));
    await waitFor(() => expect(screen.getByRole("button", { name: "New Simulation" })).toBeEnabled());
    expect(screen.getByTestId("context-strip-worker-note")).toHaveTextContent("only the reference solver can run");
    fireEvent.click(screen.getByRole("button", { name: "New Simulation" }));

    const runBtn = screen.getByRole("button", { name: "Run Simulation" });
    expect(runBtn).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Use the reference solver" }));
    await waitFor(() => expect(runBtn).toBeEnabled()); // the case details may still be loading
    fireEvent.click(runBtn);
    await waitFor(() => expect(run).toHaveBeenCalledWith(expect.objectContaining({ execution_mode: "reference" })));
  });
});

describe("compareBlockReason", () => {
  const ok = { connectionFailed: false, authConfigured: true };

  it("needs run access but not the GPU worker, as on the server", () => {
    expect(compareBlockReason({ ...ok, health: hybrid("offline"), session: session("runner") })).toBeNull();
    expect(compareBlockReason({ ...ok, health: health(), session: null })).toBeNull();
    for (const role of ["viewer", null]) {
      expect(compareBlockReason({ ...ok, health: hybrid("online"), session: session(role) })).toMatch(/can view .* but not run/i);
    }
  });
});

describe("run buttons follow role and worker state", () => {
  it.each([
    ["signed out", null, "online", /sign in/i],
    ["viewer", session("viewer"), "online", /can view .* but not run/i],
    ["runner with the worker offline", session("runner"), "offline", /GPU worker is offline/i],
  ])("%s: New Simulation, Run Simulation and Run Live Benchmark are disabled with the reason", async (_name, s, worker, reason) => {
    const run = vi.spyOn(apiClient, "runSimulation");
    renderApp(hybrid(worker as string), s as AuthSession | null);
    await waitFor(() => expect(screen.getByRole("button", { name: "New Simulation" })).toHaveAccessibleDescription(reason as RegExp));
    expect(screen.getByRole("button", { name: "New Simulation" })).toBeDisabled();

    fireEvent.click(screen.getByRole("button", { name: "Simulation Workspace" }));
    const runBtn = screen.getByRole("button", { name: "Run Simulation" });
    expect(runBtn).toBeDisabled();
    expect(runBtn).toHaveAccessibleDescription(reason as RegExp);
    fireEvent.submit(runBtn.closest("form")!);
    expect(run).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Benchmarks" }));
    const benchBtn = await screen.findByRole("button", { name: "Run Live Benchmark" }, { timeout: 15000 });
    expect(benchBtn).toBeDisabled();
    expect(benchBtn).toHaveAccessibleDescription(reason as RegExp);
  }, 30000); // first use loads the lazy Benchmarks chunk, slow on a busy machine

  it("a runner with the worker online can start", async () => {
    renderApp(hybrid("online"), session("runner"));
    await waitFor(() => expect(screen.getByRole("button", { name: "New Simulation" })).toBeEnabled());
  });

  it("the workspace offers the sample when a run cannot start", async () => {
    renderApp(hybrid("offline"), session("runner"));
    await screen.findByText(/API v0\.2\.0/i);
    fireEvent.click(screen.getByRole("button", { name: "Simulation Workspace" }));
    expect(screen.getByRole("button", { name: "View sample result" })).toBeEnabled();
  });
});

describe("simulation history while signed out", () => {
  it("says sign-in is required instead of calling history unavailable", async () => {
    renderApp(hybrid("online"), null, new ApiClientError(401, "unauthorized", "Missing token"));
    expect(await screen.findByText(/Sign in to see your simulation history/i)).toBeInTheDocument();
    expect(apiClient.listSimulations).not.toHaveBeenCalled();
    expect(screen.queryByText(/temporarily unavailable/i)).toBeNull();
    expect(screen.queryByText(/backend connectivity/i)).toBeNull();
    expect(screen.queryByRole("button", { name: /Retry History/i })).toBeNull();
  });
});
