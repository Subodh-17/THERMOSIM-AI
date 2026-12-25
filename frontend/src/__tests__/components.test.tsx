import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { DomainSchematic } from "../components/DomainSchematic";
import { Navbar } from "../components/Navbar";
import { OverviewDashboard } from "../components/OverviewDashboard";
import { PanelErrorBoundary } from "../components/PanelErrorBoundary";
import { ProvenancePanel } from "../components/ProvenancePanel";
import { SimulationWorkspace } from "../components/SimulationWorkspace";
import { ValidationAssessmentPanel } from "../components/ValidationAssessmentPanel";
import type {
  CaseDetailResponse,
  CaseSummaryResponse,
  SimulationResultsResponse,
  SystemInfoResponse,
  ValidationAssessment,
} from "../types/api";
import { applyTheme, readInitialTheme } from "../utils/theme";

function makeSystemInfo(cuda = false): SystemInfoResponse {
  return {
    app_name: "ThermoSim AI",
    app_version: "0.2.0",
    python_version: "3.11.9",
    torch_version: "2.5.1",
    cuda_available: cuda,
    cuda_device_name: cuda ? "NVIDIA RTX 3050" : null,
    cpu_physical_cores: 8,
    cpu_logical_cores: 16,
    supported_devices: cuda ? ["cpu", "cuda"] : ["cpu"],
    supported_model_types: ["mlp", "step_lifted"],
    supported_execution_modes: ["pinn", "pinn_pretrained", "pinn_train", "reference"],
    allow_tf32: false,
    resource_limits: {
      max_total_grid_points: 250000,
      max_canonical_2d_grid_points: 1030301,
      max_spatial_dim: 201,
      max_time_steps: 401,
      max_response_points: 60000,
      max_workers: 8,
      max_queued_jobs: 4,
      max_train_adam_steps: 2000,
      max_train_collocation_points: 4096,
      job_timeout_s: 300,
    },
  };
}

function makeCaseDetail(): CaseDetailResponse {
  return {
    case_id: "Case-1B",
    checkpoint_available: true,
    model_type: "mlp",
    supported_execution_modes: ["pinn", "pinn_pretrained", "pinn_train", "reference"],
    scientifically_validated: true,
    validated_resolution: { nx: 101, ny: null, nt: 51, total_points: 5151 },
    checkpoint_sha256: "abc123",
    pinn_config: null,
    canonical_metrics: null,
    manifest: {
      case_id: "Case-1B",
      description: "1D Aluminum Rod — Insulated Ends (Cosine Wave)",
      governing_equation: "dT/dt = alpha * d2T/dx2",
      dimension: 1,
      geometry: { Lx: 1.0, Ly: null, units: "SI (m, s, K)" },
      t_max: 2000,
      coordinate_units: "m",
      time_units: "s",
      temperature_units: "K",
      material: { name: "Aluminum", k: 205, rho: 2700, cp: 900, units: { k: "W/(m*K)", rho: "kg/m^3", cp: "J/(kg*K)", alpha: "m^2/s" } },
      alpha: 8.4362e-5,
      initial_temperature: {
        description: "350 + 50 cos(pi x / Lx)",
        units: "K",
        is_uniform: false,
        min: 300,
        max: 400,
        mean: 350,
        sample_probes: {},
      },
      boundary_conditions: {
        left: { kind: "neumann", value: 0, h: 0, t_inf: null, has_callable: false, units: {} },
        right: { kind: "neumann", value: 0, h: 0, t_inf: null, has_callable: false, units: {} },
      },
      units: "SI (m, s, K)",
      has_source: false,
      source_terms: { active: false, units: "W/m^3", max_abs_probe: 0 },
      scaling: {},
      is_step_discontinuous: false,
      source_method: "canonical_manifest",
      checkpoint_sha256: "abc123",
    } as never,
  };
}

describe("Package 4 core React components", () => {
  it("recovers cleanly via PanelErrorBoundary without crashing outer page (G-13)", () => {
    let shouldCrash = true;
    function BuggyChart() {
      if (shouldCrash) throw new Error("Simulated WebGL failure");
      return <div>Recovered Canvas</div>;
    }

    render(
      <PanelErrorBoundary title="Field Heatmap">
        <BuggyChart />
      </PanelErrorBoundary>,
    );

    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Field Heatmap failed to render");
    expect(alert).toHaveTextContent("Simulated WebGL failure");

    shouldCrash = false;
    fireEvent.click(screen.getByRole("button", { name: /Retry Panel/i }));
    expect(screen.getByText("Recovered Canvas")).toBeInTheDocument();
  });

  it("toggles Light/Dark theme and persists to localStorage & document attribute (G-14)", () => {
    expect(readInitialTheme()).toBe("dark");
    applyTheme("light");
    expect(document.documentElement.getAttribute("data-theme")).toBe("light");
    expect(window.localStorage.getItem("thermosim-theme")).toBe("light");

    const onToggle = vi.fn();
    render(
      <Navbar
        activeTab="overview"
        onSelectTab={vi.fn()}
        health={null}
        systemInfo={null}
        backendError={null}
        onRefreshHealth={vi.fn()}
        hasResults={false}
        theme="light"
        onToggleTheme={onToggle}
      />,
    );
    const btn = screen.getByTestId("theme-toggle-button");
    expect(btn).toHaveAttribute("aria-label", "Switch to dark theme");
    fireEvent.click(btn);
    expect(onToggle).toHaveBeenCalledTimes(1);
  });

  it("shows — placeholders when system telemetry is offline and uses en-US commas (L-3, G-27)", () => {
    const cases: CaseSummaryResponse[] = [
      {
        case_id: "Case-1A",
        description: "1D Copper Rod",
        dimension: 1,
        units: "SI (m, s, K)",
        material_name: "Copper",
        Lx: 1.0,
        Ly: null,
        t_max: 2000,
        checkpoint_available: true,
        model_type: "mlp",
        supported_execution_modes: ["pinn_pretrained", "reference"],
        scientifically_validated: true,
        validation_summary_status: "pass",
      },
    ];

    const { container } = render(
      <OverviewDashboard
        health={null}
        systemInfo={null}
        cases={cases}
        recentRuns={[]}
        onOpenCase={vi.fn()}
        onInspectSimulation={vi.fn()}
        onGoToWorkspace={vi.fn()}
        onGoToBenchmarks={vi.fn()}
        onViewSample={vi.fn()}
      />,
    );

    expect(screen.getByText("Unavailable")).toBeInTheDocument();
    // TASK 020 R1-UI-5: offline, no hard-coded limits or endless "Detecting..." that read as live telemetry.
    expect(screen.getAllByText("—")).toHaveLength(3);
    expect(screen.getAllByText("Not reported (backend unavailable)")).toHaveLength(2);
    expect(screen.queryByText(/pts max/)).toBeNull();
    expect(screen.queryByText(/Detecting|Querying hardware/)).toBeNull();
    expect(container.innerHTML).not.toContain("emerald");
    // R1-UI-6: SI case cards carry units on domain and duration.
    expect(screen.getByText("1 m")).toBeInTheDocument();
    expect(screen.getByText("2000 s")).toBeInTheDocument();
  });

  it("renders Case-1B cosine IC truthfully from manifest when in canonical mode", () => {
    const detail = makeCaseDetail();
    render(
      <DomainSchematic
        dim={1}
        customMode={false}
        isDimensionless={false}
        caseDetail={detail}
        lx={1.0}
        ly={0.3}
        k={205}
        rho={2700}
        cp={900}
        icKind="sine"
        t0={300}
        amp={100}
        cx={0.5}
        cy={0.15}
        sigma={0.05}
        bcs={{
          left: { kind: "neumann", value: "0", h: "0", t_inf: "300" },
          right: { kind: "neumann", value: "0", h: "0", t_inf: "300" },
        }}
      />,
    );

    expect(screen.getByText(/350 \+ 50 cos\(pi x \/ Lx\) \[300\.\.400 K\]/)).toBeInTheDocument();
    expect(screen.getByText(/m²\/s/)).toBeInTheDocument();
  });

  it("expands 8-axis ValidationAssessmentPanel diagnostics on demand", () => {
    const assessment: ValidationAssessment = {
      overall_status: "pass",
      overall_label: "Scientifically Validated (Canonical Pass)",
      is_canonical_resolution: true,
      historical_vs_live_note: "Live check passed",
      disclosed_limitations: [],
      model_validation: { status: "pass", label: "Pass", summary: "L2 = 0.04%", evidence_scope: "current_run" },
      initial_condition_compliance: { status: "pass", label: "Pass", summary: "IC ok", evidence_scope: "current_run" },
      boundary_condition_compliance: { status: "pass", label: "Pass", summary: "BC ok", evidence_scope: "current_run" },
      pde_residual_compliance: { status: "pass", label: "Pass", summary: "PDE ok", evidence_scope: "current_run" },
      energy_conservation_compliance: { status: "pass", label: "Pass", summary: "Energy ok", evidence_scope: "current_run" },
      reference_comparison_quality: { status: "pass", label: "Pass", summary: "Ref ok", evidence_scope: "current_run" },
      configuration_validity: { status: "pass", label: "Pass", summary: "Cfg ok", evidence_scope: "current_run" },
      execution_status: { status: "pass", label: "Pass", summary: "Exec ok", evidence_scope: "current_run" },
    };

    render(<ValidationAssessmentPanel assessment={assessment} />);
    const toggleBtn = screen.getByRole("button", { name: /Inspect Axis Details/i });
    expect(toggleBtn).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("L2 = 0.04%")).not.toBeInTheDocument();

    fireEvent.click(toggleBtn);
    expect(screen.getByRole("button", { name: /Compact View/i })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("L2 = 0.04%")).toBeInTheDocument();
  });

  it("validates odd grid sizes and supports accessible help popovers in SimulationWorkspace", () => {
    const cases: CaseSummaryResponse[] = [
      {
        case_id: "Case-1B",
        description: "1D Aluminum Rod",
        dimension: 1,
        units: "SI (m, s, K)",
        material_name: "Aluminum",
        Lx: 1.0,
        Ly: null,
        t_max: 2000,
        checkpoint_available: true,
        model_type: "mlp",
        supported_execution_modes: ["pinn_pretrained", "reference"],
        scientifically_validated: true,
        validation_summary_status: "pass",
      },
    ];

    render(
      <SimulationWorkspace
        cases={cases}
        selectedCaseId="Case-1B"
        caseDetail={makeCaseDetail()}
        systemInfo={makeSystemInfo(false)}
        activeJob={null}
        pollingState={{ phase: "idle" }}
        isSubmitting={false}
        onSelectCase={vi.fn()}
        onSubmitSimulation={vi.fn()}
        onCancelSimulation={vi.fn()}
        onResumePolling={vi.fn()}
      />,
    );

    const nxInput = screen.getByLabelText("Spatial nx (odd)");
    fireEvent.change(nxInput, { target: { value: "100" } });
    expect(screen.getByText(/nx must be an odd integer in \[3, 201\]\./)).toBeInTheDocument();

    const helpBtn = screen.getByRole("button", { name: /Help for Grid resolution/i });
    expect(helpBtn).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(helpBtn);
    expect(helpBtn).toHaveAttribute("aria-expanded", "true");
  });

  it("renders concise coordinates.units.space in ProvenancePanel Geometry row while preserving full geometry metadata (L-P4-01)", () => {
    const res: SimulationResultsResponse = {
      simulation_id: "sim_prov_1",
      status: "completed",
      metadata: {
        simulation_id: "sim_prov_1",
        case_id: "Case-1A",
        is_canonical: true,
        scientifically_validated: true,
        validation_disclaimer: "Pass",
        governing_equation: "rho * cp * dT/dt = div(k * grad(T)) + q'''",
        material: {
          name: "Carbon Steel",
          k: 50,
          rho: 7850,
          cp: 460,
          units: { k: "W/(m*K)", rho: "kg/m^3", cp: "J/(kg*K)", alpha: "m^2/s" },
        },
        geometry: { Lx: 0.4, Ly: 0.3, units: "SI (m, s, K, W, kg, J)" },
        initial_conditions: {
          description: "Uniform 300 K",
          units: "K",
          is_uniform: true,
          min: 300,
          max: 300,
          mean: 300,
          sample_probes: {},
        },
        boundary_conditions: {
          left: { kind: "dirichlet", value: 350, h: 0, t_inf: null, has_callable: false, units: {} },
        },
        time_interval: { t_min: 0, t_max: 1000, units: "s" },
        resolution: { nx: 51, ny: 51, nt: 21, total_points: 54621 },
        execution_mode: "pinn_pretrained",
        model_type: "mlp",
        checkpoint_identity: null,
        compute_device: "cpu",
        allow_tf32: false,
        reference_solver: "analytical",
      },
      coordinates: {
        x: [0, 0.4],
        y: [0, 0.3],
        t: [0, 1000],
        units: { space: "m", time: "s", temperature: "K" },
      },
      temperature_field: {
        data: [[[300, 300], [300, 300]], [[300, 300], [300, 300]]],
        shape: [2, 2, 2],
        t_stride: 1,
        spatial_stride: 1,
        downsampled: false,
        temperature_min: 300,
        temperature_max: 300,
      },
      energy_metrics: {
        E_scale_J: 1,
        max_imbalance: 0,
        final_imbalance: 0,
        window_note: "full",
        full_interval_max_imbalance: 0,
        delta_U_J: [0, 0],
        Q_bdry_net_J: [0, 0],
        imbalance_ratio: [0, 0],
        boundary_flux_mismatch: null,
      },
      execution_timing: {
        total_elapsed_s: 0.1,
        inference_or_solve_elapsed_s: 0.08,
        energy_audit_elapsed_s: 0.01,
        model_load_elapsed_s: 0.01,
      },
      prediction_provenance: { is_prediction: true, source_label: "HeatPINN" },
    };

    render(<ProvenancePanel results={res} comparison={null} safeFrame={0} />);
    expect(screen.getByText("Lx=0.4 m, Ly=0.3 m")).toBeInTheDocument();
    expect(screen.getByText(/t ∈ \[0, 1000\] s \(geom: SI \(m, s, K, W, kg, J\)\)/)).toBeInTheDocument();
  });
});
