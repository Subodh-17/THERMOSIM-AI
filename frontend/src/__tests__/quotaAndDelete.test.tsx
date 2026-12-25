import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { apiClient, ApiClientError } from "../api/client";
import { OverviewDashboard } from "../components/OverviewDashboard";
import type { RecentRunSummary } from "../types/api";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const SAMPLE_RUN: RecentRunSummary = {
  simulation_id: "sim_del_01",
  case_id: "Case-0",
  execution_mode: "reference",
  parallel_backend: "auto",
  status: "completed",
  stage: "completed",
  is_canonical: true,
  scientifically_validated: false,
  validation_status: "reference_only",
  validation_label: "Reference Only",
  model_type: null,
  compute_device: "cpu",
  execution_time_s: 0.123,
  created_at_utc: "2026-12-20T12:00:00Z",
  results_available: true,
  results_status: "available",
};

describe("Phase G storage quota & explicit owner deletion", () => {
  it("calls DELETE /api/simulations/{id} and preserves 507 storage_quota_exceeded envelopes", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            simulation_id: "sim_del_01",
            deleted: true,
            already_deleted: false,
            artifact_deleted: true,
            freed_bytes: 1024,
            status: "deleted",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            error: {
              code: "storage_quota_exceeded",
              message: "Application storage quota (891289600 bytes) reached.",
            },
          }),
          { status: 507, headers: { "Content-Type": "application/json" } },
        ),
      );

    const del = await apiClient.deleteSimulation("sim_del_01");
    expect(del.deleted).toBe(true);
    expect(del.freed_bytes).toBe(1024);
    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      expect.stringContaining("/api/simulations/sim_del_01"),
      expect.objectContaining({ method: "DELETE" }),
    );

    await expect(
      apiClient.runSimulation({
        case_id: "Case-0",
        execution_mode: "reference",
        device: "cpu",
        parallel_backend: "auto",
        reference_solver: "auto",
        nt: 11,
      }),
    ).rejects.toMatchObject<Partial<ApiClientError>>({
      status: 507,
      code: "storage_quota_exceeded",
    });
  });

  it("requires explicit two-step inline confirmation before deleting a completed simulation", async () => {
    const onDelete = vi.fn();
    render(
      <OverviewDashboard
        health={null}
        systemInfo={null}
        cases={[]}
        recentRuns={[SAMPLE_RUN]}
        onOpenCase={vi.fn()}
        onInspectSimulation={vi.fn()}
        onDeleteSimulation={onDelete}
        onGoToWorkspace={vi.fn()}
        onGoToBenchmarks={vi.fn()}
        onViewSample={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Delete sim_del_01" }));
    expect(onDelete).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Cancel delete sim_del_01" }));
    expect(onDelete).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Delete sim_del_01" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm delete sim_del_01" }));
    await waitFor(() => expect(onDelete).toHaveBeenCalledWith("sim_del_01"));
  });

  it("L3: a deletion-pending run offers a confirmed retry instead of a plain delete", async () => {
    const onDelete = vi.fn();
    const pending: RecentRunSummary = {
      ...SAMPLE_RUN,
      results_available: false,
      results_status: "unavailable",
      deletion_pending: true,
    };
    render(
      <OverviewDashboard
        health={null}
        systemInfo={null}
        cases={[]}
        recentRuns={[pending]}
        onOpenCase={vi.fn()}
        onInspectSimulation={vi.fn()}
        onDeleteSimulation={onDelete}
        onGoToWorkspace={vi.fn()}
        onGoToBenchmarks={vi.fn()}
        onViewSample={vi.fn()}
      />,
    );

    expect(screen.queryByRole("button", { name: "Delete sim_del_01" })).toBeNull();
    const retry = screen.getByRole("button", { name: "Retry deleting sim_del_01" });
    expect(retry).toHaveTextContent("Retry delete");
    expect(retry.getAttribute("title")).toMatch(/Retrying is safe/);

    fireEvent.click(retry);
    expect(onDelete).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Confirm delete sim_del_01" }));
    await waitFor(() => expect(onDelete).toHaveBeenCalledWith("sim_del_01"));
  });

  it("L3: surfaces deletion_retry_required as a structured, retryable error", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          error: {
            code: "deletion_retry_required",
            message: "The run is marked for deletion but its stored result could not be removed yet.",
            details: { deletion_pending: true, retry_safe: true, cause: "artifact_store_error" },
          },
        }),
        { status: 502, headers: { "Content-Type": "application/json" } },
      ),
    );
    await expect(apiClient.deleteSimulation("sim_del_01")).rejects.toMatchObject<Partial<ApiClientError>>({
      status: 502,
      code: "deletion_retry_required",
    });
  });

  it("IR-LOW-02: a storage credentials block is not presented as a plain retry", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          error: {
            code: "deletion_blocked_storage_access",
            message: "The run is marked for deletion, but storage refused to remove its result. Retrying will not help until the operator fixes storage access.",
            details: { deletion_pending: true, retry_safe: false, operator_action_required: true, cause: "artifact_store_auth_error" },
          },
        }),
        { status: 503, headers: { "Content-Type": "application/json" } },
      ),
    );
    const err = await apiClient.deleteSimulation("sim_del_01").catch((e: unknown) => e);
    expect(err).toMatchObject<Partial<ApiClientError>>({ status: 503, code: "deletion_blocked_storage_access" });
    expect((err as ApiClientError).message).toMatch(/operator fixes storage access/);
  });
});
