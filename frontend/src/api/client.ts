import type {
  CaseDetailResponse,
  CaseSummaryResponse,
  CompareRequest,
  CompareResponse,
  ErrorResponse,
  HealthResponse,
  SimulationListResponse,
  SimulationMetadataResponse,
  SimulationResultsResponse,
  SimulationRunRequest,
  SimulationStatusResponse,
  SystemInfoResponse,
} from "../types/api";

const RAW_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
export const API_BASE_URL = RAW_BASE.replace(/\/+$/, "");

export class ApiClientError extends Error {
  status: number;
  code: string;
  details: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${API_BASE_URL}${path}`;
  let response: Response;
  try {
    response = await fetch(url, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers ?? {}),
      },
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiClientError(0, "request_aborted", "Request aborted.");
    }
    throw new ApiClientError(
      0,
      "network_unreachable",
      err instanceof Error ? `Backend unreachable (${err.message}). Verify FastAPI server on port 8000.` : "Backend unreachable.",
    );
  }

  const text = await response.text();
  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = null;
    }
  }

  if (!response.ok) {
    const errBody = parsed as ErrorResponse | null;
    if (errBody?.error) {
      throw new ApiClientError(response.status, errBody.error.code, errBody.error.message, errBody.error.details);
    }
    throw new ApiClientError(
      response.status,
      "http_error",
      `Request failed with HTTP ${response.status}`,
      parsed ?? text,
    );
  }

  return parsed as T;
}

export const apiClient = {
  getHealth(): Promise<HealthResponse> {
    return requestJson<HealthResponse>("/api/health");
  },

  getSystemInfo(): Promise<SystemInfoResponse> {
    return requestJson<SystemInfoResponse>("/api/system/info");
  },

  listCases(): Promise<CaseSummaryResponse[]> {
    return requestJson<CaseSummaryResponse[]>("/api/simulations/cases");
  },

  getCaseDetail(caseId: string): Promise<CaseDetailResponse> {
    return requestJson<CaseDetailResponse>(`/api/simulations/cases/${encodeURIComponent(caseId)}`);
  },

  listSimulations(opts?: { limit?: number; offset?: number; signal?: AbortSignal }): Promise<SimulationListResponse> {
    const params = new URLSearchParams();
    if (opts?.limit !== undefined) params.set("limit", String(opts.limit));
    if (opts?.offset !== undefined) params.set("offset", String(opts.offset));
    const q = params.toString();
    return requestJson<SimulationListResponse>(
      `/api/simulations${q ? `?${q}` : ""}`,
      opts?.signal ? { signal: opts.signal } : undefined,
    );
  },

  runSimulation(payload: SimulationRunRequest, opts?: { signal?: AbortSignal }): Promise<SimulationStatusResponse> {
    return requestJson<SimulationStatusResponse>("/api/simulations/run", {
      method: "POST",
      body: JSON.stringify(payload),
      signal: opts?.signal,
    });
  },

  getSimulationStatus(simulationId: string, opts?: { signal?: AbortSignal }): Promise<SimulationStatusResponse> {
    return requestJson<SimulationStatusResponse>(`/api/simulations/${encodeURIComponent(simulationId)}/status`, {
      signal: opts?.signal,
    });
  },

  cancelSimulation(simulationId: string): Promise<SimulationStatusResponse> {
    return requestJson<SimulationStatusResponse>(`/api/simulations/${encodeURIComponent(simulationId)}/cancel`, {
      method: "POST",
    });
  },

  getSimulationMetadata(simulationId: string): Promise<SimulationMetadataResponse> {
    return requestJson<SimulationMetadataResponse>(`/api/simulations/${encodeURIComponent(simulationId)}/metadata`);
  },

  getSimulationResults(
    simulationId: string,
    opts?: { tStride?: number; spatialStride?: number; autoDownsample?: boolean; signal?: AbortSignal },
  ): Promise<SimulationResultsResponse> {
    const params = new URLSearchParams();
    if (opts?.tStride && opts.tStride > 1) params.set("t_stride", String(opts.tStride));
    if (opts?.spatialStride && opts.spatialStride > 1) params.set("spatial_stride", String(opts.spatialStride));
    if (opts?.autoDownsample) params.set("auto_downsample", "true");
    const q = params.toString();
    return requestJson<SimulationResultsResponse>(
      `/api/simulations/${encodeURIComponent(simulationId)}/results${q ? `?${q}` : ""}`,
      opts?.signal ? { signal: opts.signal } : undefined,
    );
  },

  compareWithReference(
    simulationId: string,
    payload: CompareRequest,
    opts?: { signal?: AbortSignal },
  ): Promise<CompareResponse> {
    return requestJson<CompareResponse>(`/api/simulations/${encodeURIComponent(simulationId)}/compare`, {
      method: "POST",
      body: JSON.stringify(payload),
      signal: opts?.signal,
    });
  },
};
