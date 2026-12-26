import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { OverviewDashboard } from "../components/OverviewDashboard";
import { RecordedBenchmarks } from "../components/RecordedBenchmarks";
import { SimulationWorkspace } from "../components/SimulationWorkspace";
import type { CaseSummaryResponse } from "../types/api";

const makeCase = (case_id: string): CaseSummaryResponse => ({
  case_id,
  description: "1D case",
  dimension: 1,
  units: "SI (m, s, K)",
  material_name: "Carbon Steel",
  Lx: 0.2,
  Ly: null,
  t_max: 1000,
  checkpoint_available: case_id !== "Case-1C",
  model_type: "mlp",
  supported_execution_modes: ["reference"],
  scientifically_validated: true,
  validation_summary_status: "pass",
});

describe("recorded accuracy and boundary wording", () => {
  it("shows Case-1A's largest error and when it happens beside its average error", () => {
    render(
      <OverviewDashboard
        health={null}
        systemInfo={null}
        cases={["Case-1A", "Case-1C"].map(makeCase)}
        recentRuns={[]}
        onOpenCase={vi.fn()}
        onInspectSimulation={vi.fn()}
        onGoToWorkspace={vi.fn()}
        onGoToBenchmarks={vi.fn()}
        onViewSample={vi.fn()}
      />,
    );
    const card = screen.getByRole("article", { name: "Case-1A" });
    expect(card).toHaveTextContent("0.013% relative L2");
    expect(card).toHaveTextContent("0.030 K at t = 890 s");
    expect(within(screen.getByRole("article", { name: "Case-1C" })).queryByText(/relative L2/)).toBeNull();
  });

  it("says that Case-1A was timed with its previous network", () => {
    render(<RecordedBenchmarks />);
    expect(screen.getByRole("region", { name: /^Inference/ })).toHaveTextContent("Case-1A was timed with its previous network");
  });

  it("describes a positive Neumann value as heat entering the body", () => {
    render(
      <SimulationWorkspace
        cases={[makeCase("Case-1A")]}
        selectedCaseId="Case-1A"
        caseDetail={null}
        systemInfo={null}
        activeJob={null}
        pollingState={{ phase: "idle" }}
        isSubmitting={false}
        onSelectCase={vi.fn()}
        onSubmitSimulation={vi.fn()}
        onCancelSimulation={vi.fn()}
        onResumePolling={vi.fn()}
      />,
    );
    const help = screen.getByRole("button", { name: /Help for .*boundary/i }).title;
    expect(help).toContain("+k ∂T/∂n = q''");
    expect(help).not.toContain("-k ∂T/∂n = q''");
  });
});
