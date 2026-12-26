import { fireEvent, render, screen } from "@testing-library/react";
import Plotly from "plotly.js-dist-min";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { VisualisationSuite } from "../components/VisualisationSuite";
import type { SimulationResultsResponse } from "../types/api";

function makeSampleResults(overrides?: {
  caseId?: string;
  isDimless?: boolean;
  is2D?: boolean;
  isPrediction?: boolean;
  fluxMismatch?: Record<string, number> | null;
}): SimulationResultsResponse {
  const caseId = overrides?.caseId ?? "Case-2A";
  const isDimless = overrides?.isDimless ?? false;
  const is2D = overrides?.is2D ?? true;
  const isPrediction = overrides?.isPrediction ?? true;
  const unitSpace = isDimless ? "dimensionless" : "m";
  const unitTime = isDimless ? "dimensionless" : "s";
  const unitTemp = isDimless ? "dimensionless" : "K";

  return {
    simulation_id: `sim_${caseId}`,
    status: "completed",
    metadata: {
      simulation_id: `sim_${caseId}`,
      case_id: caseId,
      is_canonical: true,
      scientifically_validated: true,
      validation_disclaimer: "Canonical Gates Passed",
      governing_equation: "rho * cp * dT/dt = div(k * grad(T)) + q'''",
      material: {
        name: isDimless ? "Dimensionless Parity Medium (alpha=0.4)" : "Carbon Steel",
        k: isDimless ? 0.4 : 50,
        rho: isDimless ? 1 : 7850,
        cp: isDimless ? 1 : 460,
        units: {
          k: isDimless ? "dimensionless" : "W/(m*K)",
          rho: isDimless ? "dimensionless" : "kg/m^3",
          cp: isDimless ? "dimensionless" : "J/(kg*K)",
          alpha: isDimless ? "dimensionless" : "m^2/s",
        },
      },
      geometry: { Lx: is2D ? 0.4 : 1.0, Ly: is2D ? 0.3 : null, units: unitSpace },
      initial_temperature: undefined,
      initial_conditions: {
        description: "Test IC",
        units: unitTemp,
        is_uniform: false,
        min: isDimless ? 0 : 300,
        max: isDimless ? 1 : 400,
        mean: isDimless ? 0.5 : 350,
        sample_probes: {},
      },
      boundary_conditions: {},
      time_interval: { t_min: 0, t_max: isDimless ? 1 : 1000, units: unitTime },
      resolution: { nx: 2, ny: is2D ? 2 : null, nt: 2, total_points: is2D ? 8 : 4 },
      execution_mode: isPrediction ? "pinn_pretrained" : "reference",
      model_type: isPrediction ? "mlp" : null,
      checkpoint_identity: null,
      compute_device: "cpu",
      allow_tf32: false,
      reference_solver: isPrediction ? null : "analytical",
    } as SimulationResultsResponse["metadata"],
    coordinates: {
      x: is2D ? [0, 0.4] : [0, 1],
      y: is2D ? [0, 0.3] : null,
      t: [0, isDimless ? 1 : 1000],
      units: { space: unitSpace, time: unitTime, temperature: unitTemp },
    },
    temperature_field: is2D
      ? {
          data: [
            [[300, 310], [320, 330]],
            [[300, 305], [310, 315]],
          ],
          shape: [2, 2, 2],
          t_stride: 1,
          spatial_stride: 1,
          downsampled: false,
          temperature_min: 300,
          temperature_max: 330,
        }
      : {
          data: [
            [0, 1],
            [0, 0.5],
          ],
          shape: [2, 2],
          t_stride: 1,
          spatial_stride: 1,
          downsampled: false,
          temperature_min: 0,
          temperature_max: 1,
        },
    energy_metrics: {
      E_scale_J: 100,
      max_imbalance: 0.0004,
      final_imbalance: 0.0002,
      window_note: "Full interval t in [0, 1000]s",
      full_interval_max_imbalance: 0.0004,
      delta_U_J: [0, -10],
      Q_bdry_net_J: [0, -9.99],
      imbalance_ratio: [0, 0.0002],
      boundary_flux_mismatch: overrides && "fluxMismatch" in overrides ? overrides.fluxMismatch! : {},
    },
    execution_timing: {
      total_elapsed_s: 0.2,
      inference_or_solve_elapsed_s: 0.15,
      energy_audit_elapsed_s: 0.02,
      model_load_elapsed_s: 0.03,
    },
    prediction_provenance: {
      is_prediction: isPrediction,
      source_label: isPrediction ? "PINN Prediction (HeatPINN)" : "Reference Solver (analytical)",
    },
  };
}

describe("VisualisationSuite Scientific Charts boundary-flux vs ε_E(t) fallback (F-UI-01)", () => {
  beforeEach(() => {
    if (typeof globalThis.ResizeObserver === "undefined") {
      globalThis.ResizeObserver = class {
        observe() {}
        unobserve() {}
        disconnect() {}
      } as unknown as typeof ResizeObserver;
    }
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  function openScientificCharts(results: SimulationResultsResponse) {
    const reactSpy = vi.spyOn(Plotly, "react").mockResolvedValue({} as never);
    vi.spyOn(Plotly.Plots, "resize").mockImplementation(() => undefined);
    vi.spyOn(Plotly, "purge").mockImplementation(() => undefined);

    render(
      <VisualisationSuite
        results={results}
        comparison={null}
        isComparing={false}
        theme="dark"
        onRunComparison={vi.fn()}
      />,
    );
    fireEvent.click(screen.getByRole("tab", { name: "Scientific Charts" }));
    return reactSpy;
  }

  it("disables the reference comparison and says why when the account cannot run it", () => {
    vi.spyOn(Plotly, "react").mockResolvedValue({} as never);
    vi.spyOn(Plotly, "purge").mockImplementation(() => undefined);
    render(
      <VisualisationSuite
        results={makeSampleResults({ caseId: "Case-0", isDimless: true, is2D: false, isPrediction: true, fluxMismatch: {} })}
        comparison={null}
        isComparing={false}
        theme="dark"
        onRunComparison={vi.fn()}
        compareBlocked="This account can view results."
      />,
    );
    fireEvent.click(screen.getByRole("tab", { name: "PINN vs Reference" }));
    const button = screen.getByRole("button", { name: "Run Reference Comparison" });
    expect(button).toBeDisabled();
    expect(button).toHaveAccessibleDescription("This account can view results.");
    expect(screen.queryByText(/above to compute pointwise errors/)).not.toBeInTheDocument();
  });

  it("falls back cleanly to ε_E(t) chart for Case-0 (1D Dirichlet with empty {} flux map)", () => {
    const spy = openScientificCharts(
      makeSampleResults({ caseId: "Case-0", isDimless: true, is2D: false, isPrediction: true, fluxMismatch: {} }),
    );
    expect(screen.queryByTestId("boundary-flux-chart")).not.toBeInTheDocument();
    expect(screen.getByTestId("energy-imbalance-chart")).toBeInTheDocument();
    const titles = spy.mock.calls.map((c) => (c[2] as { title?: { text?: string } })?.title?.text ?? "");
    expect(titles).toContain("Energy Imbalance ε_E(t) [%] (No Neumann/Robin Flux Faces)");
  });

  it("falls back cleanly to ε_E(t) chart for Case-2A (2D Dirichlet with empty {} flux map)", () => {
    const spy = openScientificCharts(
      makeSampleResults({ caseId: "Case-2A", isDimless: false, is2D: true, isPrediction: true, fluxMismatch: {} }),
    );
    expect(screen.queryByTestId("boundary-flux-chart")).not.toBeInTheDocument();
    expect(screen.getByTestId("energy-imbalance-chart")).toBeInTheDocument();
    const titles = spy.mock.calls.map((c) => (c[2] as { title?: { text?: string } })?.title?.text ?? "");
    expect(titles).toContain("Energy Imbalance ε_E(t) [%] (No Neumann/Robin Flux Faces)");
  });

  it("falls back cleanly when boundary_flux_mismatch is null/missing (reference solver)", () => {
    const spy = openScientificCharts(
      makeSampleResults({ caseId: "Case-1C", is2D: false, isPrediction: false, fluxMismatch: null }),
    );
    expect(screen.queryByTestId("boundary-flux-chart")).not.toBeInTheDocument();
    expect(screen.getByTestId("energy-imbalance-chart")).toBeInTheDocument();
    const titles = spy.mock.calls.map((c) => (c[2] as { title?: { text?: string } })?.title?.text ?? "");
    expect(titles).toContain("Energy Imbalance ε_E(t) [%] (Autograd Flux N/A for Reference)");
  });

  it("renders boundary-flux-chart bar plot for non-empty valid measurements (e.g. Case-1A/1B)", () => {
    const spy = openScientificCharts(
      makeSampleResults({
        caseId: "Case-1B",
        is2D: false,
        isPrediction: true,
        fluxMismatch: { left: 0.41, right: 0.39 },
      }),
    );
    expect(screen.getByTestId("boundary-flux-chart")).toBeInTheDocument();
    expect(screen.queryByTestId("energy-imbalance-chart")).not.toBeInTheDocument();
    const fluxCall = spy.mock.calls.find(
      (c) => (c[0] as HTMLElement)?.dataset?.testid === "boundary-flux-chart",
    );
    expect(fluxCall).toBeDefined();
    expect((fluxCall![1] as { x: string[]; y: number[] }[])[0].x).toEqual(["left", "right"]);
    expect((fluxCall![1] as { x: string[]; y: number[] }[])[0].y).toEqual([0.41, 0.39]);
    expect((fluxCall![2] as { yaxis?: { title?: { text?: string } } }).yaxis?.title?.text).toBe("Flux RMSE [W/m²]");
  });

  it("preserves boundary-flux-chart for genuine zero-valued measurements with [0, 1] baseline range", () => {
    const spy = openScientificCharts(
      makeSampleResults({
        caseId: "Case-1B",
        is2D: false,
        isPrediction: true,
        fluxMismatch: { left: 0, right: 0 },
      }),
    );
    expect(screen.getByTestId("boundary-flux-chart")).toBeInTheDocument();
    expect(screen.queryByTestId("energy-imbalance-chart")).not.toBeInTheDocument();
    const fluxCall = spy.mock.calls.find(
      (c) => (c[0] as HTMLElement)?.dataset?.testid === "boundary-flux-chart",
    );
    expect(fluxCall).toBeDefined();
    expect((fluxCall![1] as { y: number[] }[])[0].y).toEqual([0, 0]);
    expect((fluxCall![2] as { yaxis?: { range?: number[]; rangemode?: string } }).yaxis?.range).toEqual([0, 1]);
  });

  it("falls back safely instead of breaking Plotly when flux data is NaN/Infinity/invalid", () => {
    const spy = openScientificCharts(
      makeSampleResults({
        caseId: "Case-1A",
        is2D: false,
        isPrediction: true,
        fluxMismatch: { left: 0.5, right: Number.NaN },
      }),
    );
    expect(screen.queryByTestId("boundary-flux-chart")).not.toBeInTheDocument();
    expect(screen.getByTestId("energy-imbalance-chart")).toBeInTheDocument();
    const titles = spy.mock.calls.map((c) => (c[2] as { title?: { text?: string } })?.title?.text ?? "");
    expect(titles).toContain("Energy Imbalance ε_E(t) [%] (Boundary Flux Residual Non-Finite/Invalid)");
  });
});
