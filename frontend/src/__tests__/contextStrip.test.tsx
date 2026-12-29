import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ContextStrip } from "../components/ContextStrip";
import type { SimulationStatusResponse } from "../types/api";

const job: SimulationStatusResponse = {
  simulation_id: "sim_abc123",
  status: "running",
  stage: "inference",
  created_at_utc: "2026-12-16T00:00:00Z",
  started_at_utc: "2026-12-16T00:00:01Z",
  completed_at_utc: null,
  execution_time_s: null,
  error: null,
  is_canonical: true,
  scientifically_validated: false,
  validation_status: "unvalidated",
  validation_label: "Unvalidated / Unknown",
};

describe("ContextStrip (TASK 011 A-L-4)", () => {
  it("shows the selected case and no active run when idle", () => {
    render(<ContextStrip selectedCaseId="Case-2B" activeJob={null} activeJobCaseId={null} activeJobMode={null} pollingState={{ phase: "idle" }} />);
    expect(screen.getByTestId("context-strip")).toHaveTextContent("Case-2B");
    expect(screen.getByText("No active run")).toBeInTheDocument();
  });

  it("leaves the selected case out when none applies (sample page)", () => {
    render(<ContextStrip selectedCaseId={null} activeJob={null} activeJobCaseId={null} activeJobMode={null} pollingState={{ phase: "idle" }} />);
    expect(screen.getByTestId("context-strip")).not.toHaveTextContent("Selected case");
    expect(screen.getByText("No active run")).toBeInTheDocument();
  });

  it("shows a short run id, case, readable mode, stage and a compact validation label", () => {
    render(
      <ContextStrip selectedCaseId="Case-2B" activeJob={job} activeJobCaseId="Case-2A" activeJobMode="pinn_pretrained" pollingState={{ phase: "polling", simulationId: "sim_abc123" }} />,
    );
    const strip = screen.getByTestId("context-strip");
    expect(strip).toHaveTextContent("sim_abc1…");
    expect(screen.getByTitle("sim_abc123")).toBeInTheDocument();
    expect(strip).toHaveTextContent("Case-2A · Pretrained PINN");
    expect(strip).toHaveTextContent("running · inference");
    expect(strip).toHaveTextContent("Not validated");
    // Full id and full label must not be duplicated as visible text (E2E tests locate them uniquely elsewhere).
    expect(strip).not.toHaveTextContent("sim_abc123");
    expect(strip).not.toHaveTextContent("Unvalidated / Unknown");
    expect(strip).not.toHaveTextContent("reconnecting");
  });

  it("marks status as last-confirmed while reconnecting", () => {
    render(
      <ContextStrip selectedCaseId="Case-2B" activeJob={job} activeJobCaseId={null} activeJobMode={null} pollingState={{ phase: "reconnecting", simulationId: "sim_abc123", attempt: 1, maxAttempts: 5, nextRetryMs: 1000, message: "x" }} />,
    );
    expect(screen.getByTestId("context-strip")).toHaveTextContent("(last confirmed, reconnecting)");
  });

  it("says status unavailable, not reconnecting, once polling has given up", () => {
    render(
      <ContextStrip selectedCaseId="Case-2B" activeJob={job} activeJobCaseId={null} activeJobMode={null} pollingState={{ phase: "unavailable", simulationId: "sim_abc123", reasonCode: "simulation_not_found", message: "x", canResume: true }} />,
    );
    const strip = screen.getByTestId("context-strip");
    expect(strip).toHaveTextContent("(last confirmed; status unavailable)");
    expect(strip).not.toHaveTextContent("reconnecting");
    // Page-level E2E locator `get_by_text("running (unavailable)")` must keep matching only the history table.
    expect(strip).not.toHaveTextContent("running (unavailable)");
  });
});

describe("ContextStrip results note (TASK 020 R1-UI-8)", () => {
  const done = {
    simulation_id: "sim_done01",
    status: "completed",
    stage: "completed",
    validation_status: "pass",
    validation_label: "Canonical Gates Passed",
  } as unknown as SimulationStatusResponse;

  it("explains a disabled Results tab only when a completed run's results are not loaded", () => {
    const { rerender } = render(
      <ContextStrip selectedCaseId="Case-1A" activeJob={done} activeJobCaseId="Case-1A" activeJobMode="pinn_pretrained" pollingState={{ phase: "idle" }} resultsLoaded={false} />,
    );
    expect(screen.getByTestId("context-strip-results-note")).toHaveTextContent("Results not loaded");
    rerender(
      <ContextStrip selectedCaseId="Case-1A" activeJob={done} activeJobCaseId="Case-1A" activeJobMode="pinn_pretrained" pollingState={{ phase: "idle" }} resultsLoaded />,
    );
    expect(screen.queryByTestId("context-strip-results-note")).toBeNull();
  });

  it("explains a hybrid GPU worker that is offline or stale, and stays quiet when online or local", () => {
    const base = { selectedCaseId: "Case-2B", activeJobCaseId: null, activeJobMode: null } as const;
    const { rerender } = render(<ContextStrip {...base} activeJob={{ ...job, status: "queued", stage: "queued" }} pollingState={{ phase: "polling", simulationId: "sim_abc123" }} workerStatus="offline" />);
    expect(screen.getByTestId("context-strip-worker-note")).toHaveTextContent("GPU worker offline · this run continues when it reconnects");
    rerender(<ContextStrip {...base} activeJob={{ ...job, status: "queued", stage: "queued", executed_on: "server" }} pollingState={{ phase: "polling", simulationId: "sim_abc123" }} workerStatus="offline" />);
    expect(screen.getByTestId("context-strip-worker-note")).toHaveTextContent("Runs on the server, one at a time");
    rerender(<ContextStrip {...base} activeJob={null} pollingState={{ phase: "idle" }} workerStatus="offline" />);
    expect(screen.getByTestId("context-strip-worker-note")).toHaveTextContent("new runs unavailable");
    rerender(<ContextStrip {...base} activeJob={null} pollingState={{ phase: "idle" }} workerStatus="stale" />);
    expect(screen.getByTestId("context-strip-worker-note")).toHaveTextContent("heartbeat delayed");
    rerender(<ContextStrip {...base} activeJob={null} pollingState={{ phase: "idle" }} workerStatus="online" />);
    expect(screen.queryByTestId("context-strip-worker-note")).toBeNull();
    rerender(<ContextStrip {...base} activeJob={null} pollingState={{ phase: "idle" }} />);
    expect(screen.queryByTestId("context-strip-worker-note")).toBeNull();
  });
});
