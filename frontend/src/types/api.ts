export type ExecutionMode = "pinn" | "pinn_pretrained" | "pinn_train" | "reference";
export type ComputeDevice = "auto" | "cpu" | "cuda";
export type ParallelBackend = "auto" | "seq_cpu" | "thread_cpu" | "cuda_gpu";
export type ReferenceSolverChoice = "auto" | "analytical" | "crank_nicolson";
export type BoundaryKind = "dirichlet" | "neumann" | "robin";
export type InitialConditionKind = "uniform" | "gaussian_hotspot" | "sine";
export type SimulationStatus = "queued" | "running" | "completed" | "failed" | "cancelled";

export interface ErrorDetail {
  code: string;
  message: string;
  details?: unknown;
}

export interface ErrorResponse {
  error: ErrorDetail;
}

export interface HealthResponse {
  status: "ok";
  app_name: string;
  app_version: string;
  active_jobs: number;
  queued_jobs: number;
  cuda_available: boolean;
}

export interface ResourceLimitsInfo {
  max_total_grid_points: number;
  max_spatial_dim: number;
  max_time_steps: number;
  max_response_points: number;
  max_workers: number;
  max_queued_jobs: number;
  max_train_adam_steps: number;
  max_train_collocation_points: number;
  job_timeout_s: number;
}

export interface SystemInfoResponse {
  app_name: string;
  app_version: string;
  python_version: string;
  torch_version: string;
  cuda_available: boolean;
  cuda_device_name: string | null;
  cpu_physical_cores: number;
  cpu_logical_cores: number;
  supported_devices: string[];
  supported_model_types: string[];
  supported_execution_modes: string[];
  allow_tf32: boolean;
  resource_limits: ResourceLimitsInfo;
}

export interface CaseSummaryResponse {
  case_id: string;
  description: string;
  dimension: 1 | 2;
  units: string;
  material_name: string;
  Lx: number;
  Ly: number | null;
  t_max: number;
  checkpoint_available: boolean;
  model_type: string | null;
  supported_execution_modes: string[];
  scientifically_validated: boolean;
}

export interface MaterialManifest {
  name: string;
  k: number;
  rho: number;
  cp: number;
  source_citation?: string;
  units: { k: string; rho: string; cp: string; alpha: string };
}

export interface BoundaryManifestItem {
  kind: BoundaryKind;
  value: number | null;
  h: number;
  t_inf: number | null;
  has_callable: boolean;
  units: Record<string, string>;
}

export interface CaseManifest {
  case_id: string;
  description: string;
  governing_equation: string;
  dimension: 1 | 2;
  geometry: { Lx: number; Ly: number | null; units: string };
  t_max: number;
  coordinate_units: string;
  time_units: string;
  temperature_units: string;
  material: MaterialManifest;
  alpha: number;
  initial_temperature: {
    description: string;
    units: string;
    is_uniform: boolean;
    min: number;
    max: number;
    mean: number;
    sample_probes: Record<string, number>;
  };
  boundary_conditions: Record<string, BoundaryManifestItem>;
  has_source: boolean;
  source_terms: { active: boolean; units: string; max_abs_probe: number };
  units: string;
  scaling: Record<string, number>;
  is_step_discontinuous: boolean;
  source_method: string;
}

export interface CaseDetailResponse {
  case_id: string;
  manifest: CaseManifest;
  checkpoint_available: boolean;
  model_type: string | null;
  checkpoint_sha256: string | null;
  pinn_config: Record<string, unknown> | null;
  canonical_metrics: Record<string, unknown> | null;
  supported_execution_modes: string[];
  scientifically_validated: boolean;
}

export interface MaterialInput {
  name: string;
  k: number;
  rho: number;
  cp: number;
}

export interface GeometryInput {
  Lx: number;
  Ly?: number | null;
}

export interface BoundaryConditionInput {
  kind: BoundaryKind;
  value?: number | null;
  h?: number;
  t_inf?: number | null;
}

export interface InitialConditionInput {
  kind: InitialConditionKind;
  t0_k: number;
  amplitude_k?: number;
  center_x_m?: number | null;
  center_y_m?: number | null;
  sigma_m?: number;
}

export interface TrainingOptionsInput {
  model_type: "mlp" | "step_lifted";
  hidden_layers: number[];
  activation: "tanh" | "silu";
  adam_steps: number;
  n_interior: number;
  n_ic: number;
  n_bc_per_face: number;
  seed: number;
}

export interface SimulationRunRequest {
  case_id: string | null;
  execution_mode: ExecutionMode;
  device: ComputeDevice;
  parallel_backend: ParallelBackend;
  reference_solver: ReferenceSolverChoice;
  nx?: number | null;
  ny?: number | null;
  nt: number;
  dimension?: 1 | 2 | null;
  geometry?: GeometryInput | null;
  t_max?: number | null;
  material?: MaterialInput | null;
  initial_temperature?: InitialConditionInput | null;
  boundary_conditions?: Record<string, BoundaryConditionInput> | null;
  training_options?: TrainingOptionsInput | null;
  wait_for_completion?: boolean;
}

export interface SimulationStatusResponse {
  simulation_id: string;
  status: SimulationStatus;
  stage: string;
  created_at_utc: string;
  started_at_utc: string | null;
  completed_at_utc: string | null;
  execution_time_s: number | null;
  error: ErrorDetail | null;
  is_canonical: boolean;
  scientifically_validated: boolean;
}

export interface SimulationMetadataResponse {
  simulation_id: string;
  case_id: string;
  is_canonical: boolean;
  scientifically_validated: boolean;
  validation_disclaimer: string;
  governing_equation: string;
  material: MaterialManifest;
  geometry: { Lx: number; Ly: number | null; units: string };
  initial_conditions: CaseManifest["initial_temperature"];
  boundary_conditions: Record<string, BoundaryManifestItem>;
  time_interval: { t_min: number; t_max: number; units: string };
  resolution: { nx: number; ny: number | null; nt: number; total_points: number };
  execution_mode: string;
  model_type: string | null;
  checkpoint_identity: {
    checkpoint_sha256: string | null;
    init_weights_sha256: string | null;
    checkpoint_source: string | null;
    step_lift_params: Record<string, unknown> | null;
    final_model_dtype: string | null;
  } | null;
  compute_device: string;
  allow_tf32: boolean;
  reference_solver: string | null;
}

export interface SimulationResultsResponse {
  simulation_id: string;
  status: "completed";
  metadata: SimulationMetadataResponse;
  coordinates: {
    x: number[];
    y: number[] | null;
    t: number[];
    units: { space: string; time: string; temperature: string };
  };
  temperature_field: {
    data: number[][] | number[][][];
    shape: number[];
    t_stride: number;
    spatial_stride: number;
    downsampled: boolean;
    temperature_min: number;
    temperature_max: number;
  };
  energy_metrics: {
    E_scale_J: number;
    max_imbalance: number;
    final_imbalance: number;
    window_note: string;
    full_interval_max_imbalance: number | null;
    delta_U_J: number[];
    Q_bdry_net_J: number[];
    imbalance_ratio: number[];
    boundary_flux_mismatch: Record<string, number> | null;
  };
  execution_timing: {
    total_elapsed_s: number;
    inference_or_solve_elapsed_s: number;
    energy_audit_elapsed_s: number;
    model_load_elapsed_s: number;
  };
  prediction_provenance: {
    is_prediction: boolean;
    source_label: string;
  };
}

export interface CompareRequest {
  reference_solver: ReferenceSolverChoice;
  include_fields: boolean;
}

export interface CompareResponse {
  simulation_id: string;
  primary_source: string;
  reference_method: string;
  reference_config: {
    nx: number;
    ny: number | null;
    nt: number;
    dx: number;
    dy: number | null;
    dt: number;
    rannacher_startup: boolean;
  };
  metrics: {
    relative_l2_delta_t: number;
    relative_l2_abs: number;
    mae: number;
    rmse: number;
    l_inf: number;
    units: string;
  };
  energy_comparison: {
    primary_max_imbalance: number;
    reference_max_imbalance: number;
    delta_u_final_primary_J: number;
    delta_u_final_reference_J: number;
    delta_u_rel_diff_at_final: number | null;
  };
  rmse_vs_time: number[];
  l_inf_vs_time: number[];
  reference_temperature_field: number[][] | number[][][] | null;
  abs_error_field: number[][] | number[][][] | null;
  limitations: string[];
}

export interface RecentRunSummary {
  simulation_id: string;
  case_id: string;
  execution_mode: string;
  status: SimulationStatus;
  is_canonical: boolean;
  scientifically_validated: boolean;
  model_type: string | null;
  compute_device: string;
  execution_time_s: number | null;
  created_at_utc: string;
}
