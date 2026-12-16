import { describe, expect, it } from "vitest";
import { buildExportBundle, buildFrameCsvContent } from "../utils/csvExport";
import type { CompareResponse, SimulationResultsResponse } from "../types/api";

function makeMockResults(): SimulationResultsResponse {
  return {
    simulation_id: "sim_test_123",
    status: "completed",
    metadata: {
      simulation_id: "sim_test_123",
      case_id: "Case-1A",
      is_canonical: true,
      is_canonical_resolution: true,
      execution_mode: "pinn_pretrained",
      model_type: "mlp",
      checkpoint_identity: {
        checkpoint_sha256: "abc123def456",
        init_weights_sha256: null,
        checkpoint_source: "canonical",
        step_lift_params: null,
        final_model_dtype: "float32",
      },
      compute_device: "cpu",
      allow_tf32: false,
      governing_equation: "dT/dt = alpha * d2T/dx2",
      time_interval: { t_min: 0, t_max: 1.0, units: "s" },
      resolution: { nx: 5, ny: null, nt: 3, total_points: 15 },
      material: {
        name: "Copper",
        k: 385,
        rho: 8960,
        cp: 385,
        units: { k: "W/(m*K)", rho: "kg/m^3", cp: "J/(kg*K)", alpha: "m^2/s" },
      },
      geometry: { Lx: 1.0, Ly: null, units: "SI (m, s, K)" },
      initial_conditions: {
        description: "Uniform 300 K",
        min: 300,
        max: 300,
        mean: 300,
        units: "K",
        is_uniform: true,
        sample_probes: {},
      },
      boundary_conditions: {
        left: { kind: "dirichlet", value: 300, h: 0, t_inf: null, has_callable: false, units: {} },
        right: { kind: "dirichlet", value: 300, h: 0, t_inf: null, has_callable: false, units: {} },
      },
      reference_solver: "analytical",
      scientifically_validated: true,
      validation_disclaimer: "Canonical pass",
      validation_assessment: {
        overall_status: "pass",
        overall_label: 'Validated "Canonical"',
        is_canonical_resolution: true,
        historical_vs_live_note: "Live check passed",
        disclosed_limitations: [],
        model_validation: { status: "pass", label: "Pass", summary: "ok", evidence_scope: "current_run" },
        initial_condition_compliance: { status: "pass", label: "Pass", summary: "ok", evidence_scope: "current_run" },
        boundary_condition_compliance: { status: "pass", label: "Pass", summary: "ok", evidence_scope: "current_run" },
        pde_residual_compliance: { status: "pass", label: "Pass", summary: "ok", evidence_scope: "current_run" },
        energy_conservation_compliance: { status: "pass", label: "Pass", summary: "ok", evidence_scope: "current_run" },
        reference_comparison_quality: { status: "pass", label: "Pass", summary: "ok", evidence_scope: "current_run" },
        configuration_validity: { status: "pass", label: "Pass", summary: "ok", evidence_scope: "current_run" },
        execution_status: { status: "pass", label: "Pass", summary: "ok", evidence_scope: "current_run" },
      },
    },
    coordinates: {
      x: [0, 0.25, 0.5, 0.75, 1.0],
      y: null,
      t: [0, 0.5, 1.0],
      units: { space: "m", time: "s", temperature: "K" },
    },
    temperature_field: {
      data: [
        [300, 300, 300, 300, 300],
        [300, 305, 310, 305, 300],
        [300, 302, 304, 302, 300],
      ],
      shape: [3, 5],
      original_shape: [3, 5],
      downsampled: false,
      t_stride: 1,
      spatial_stride: 1,
      temperature_min: 300,
      temperature_max: 310,
    },
    energy_metrics: {
      E_scale_J: 100,
      max_imbalance: 1e-6,
      final_imbalance: 1e-6,
      window_note: "Full interval",
      full_interval_max_imbalance: 1e-6,
      delta_U_J: [0, 1, 2],
      Q_bdry_net_J: [0, 1, 2],
      imbalance_ratio: [0, 1e-6, 1e-6],
      boundary_flux_mismatch: null,
    },
    execution_timing: {
      total_elapsed_s: 0.0125,
      inference_or_solve_elapsed_s: 0.008,
      energy_audit_elapsed_s: 0.003,
      model_load_elapsed_s: 0.0015,
    },
    prediction_provenance: {
      is_prediction: true,
      source_label: "HeatPINN checkpoint",
    },
  };
}

describe("csvExport utilities", () => {
  it("escapes CSV provenance header comments and exports exact spatial row coordinates", () => {
    const res = makeMockResults();
    const { filename, content } = buildFrameCsvContent(res, null, 1);
    expect(filename).toBe("thermosim_Case-1A_frame_1.csv");
    expect(content).toContain('# validation_status=pass, validation_label="Validated ""Canonical"""');
    expect(content).toContain("x_m,T_K\n0,300\n0.25,305\n0.5,310\n0.75,305\n1,300");
  });

  it("excludes mismatched-simulation comparison from exported provenance JSON bundles", () => {
    const res = makeMockResults();
    const staleCompare = { simulation_id: "other_sim_999" } as CompareResponse;
    const bundle = buildExportBundle(res, staleCompare);
    expect(bundle.provenance.simulation_id).toBe("sim_test_123");
    expect(bundle.comparison).toBeNull();
  });
});
