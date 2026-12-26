import type {
  CaseDetailResponse,
  CaseSummaryResponse,
  CompareRequest,
  CompareResponse,
  ErrorResponse,
  FieldTransportDType,
  FieldTransportEncoding,
  HealthResponse,
  SimulationDeleteResponse,
  SimulationListResponse,
  SimulationMetadataResponse,
  SimulationResultsResponse,
  SimulationRunRequest,
  SimulationStatusResponse,
  SystemInfoResponse,
} from "../types/api";
import { decodeBinaryCompare, decodeBinaryResults } from "../utils/binaryTransport";

const RAW_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
export const API_BASE_URL = RAW_BASE.replace(/\/+$/, "");
/** Bounded per-request timeout so hung cold-start or dead sockets never spin indefinitely. */
export const DEFAULT_REQUEST_TIMEOUT_MS = 30_000;

export type AuthTokenProvider = () => Promise<string | null> | string | null;
export type AuthUnauthorizedHandler = () => Promise<string | null> | string | null;

let _authTokenProvider: AuthTokenProvider | null = null;
let _authUnauthorizedHandler: AuthUnauthorizedHandler | null = null;

/** Register optional OIDC/Supabase Bearer token provider for hybrid Cloud API mode. */
export function setAuthTokenProvider(provider: AuthTokenProvider | null): void {
  _authTokenProvider = provider;
}

/** Register optional 401 refresh/recovery handler invoked once before surfacing 401 errors. */
export function setAuthUnauthorizedHandler(handler: AuthUnauthorizedHandler | null): void {
  _authUnauthorizedHandler = handler;
}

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

async function requestPayload<T>(
  path: string,
  init?: RequestInit,
  decodeBinary?: (buffer: ArrayBuffer) => T,
  timeoutMs: number = DEFAULT_REQUEST_TIMEOUT_MS,
): Promise<T> {
  const url = `${API_BASE_URL}${path}`;
  let response: Response;
  const callerSignal = init?.signal ?? null;
  const hasBody = init?.body !== undefined && init?.body !== null;

  const execFetch = async (overrideToken?: string | null): Promise<Response> => {
    const authToken = overrideToken !== undefined ? overrideToken : _authTokenProvider ? await _authTokenProvider() : null;
    const headers: Record<string, string> = {};
    // Only send JSON Content-Type when sending a body so simple CORS GETs skip redundant OPTIONS preflights.
    if (hasBody) {
      headers["Content-Type"] = "application/json";
    }
    if (authToken) {
      headers.Authorization = `Bearer ${authToken}`;
    }
    const timeoutController = new AbortController();
    let timedOut = false;
    const onCallerAbort = () => timeoutController.abort(callerSignal?.reason);
    if (callerSignal) {
      if (callerSignal.aborted) {
        timeoutController.abort(callerSignal.reason);
      } else {
        callerSignal.addEventListener("abort", onCallerAbort, { once: true });
      }
    }
    const timer =
      timeoutMs > 0
        ? globalThis.setTimeout(() => {
            timedOut = true;
            timeoutController.abort();
          }, timeoutMs)
        : null;
    try {
      return await fetch(url, {
        ...init,
        signal: timeoutController.signal,
        headers: {
          ...headers,
          ...(init?.headers ?? {}),
        },
      });
    } catch (fetchErr) {
      if (timedOut) {
        throw new ApiClientError(
          0,
          "request_timeout",
          API_BASE_URL
            ? `Backend at ${API_BASE_URL} did not respond within ${Math.round(timeoutMs / 1000)}s.`
            : `Backend did not respond within ${Math.round(timeoutMs / 1000)}s.`,
        );
      }
      throw fetchErr;
    } finally {
      if (timer !== null) {
        globalThis.clearTimeout(timer);
      }
      if (callerSignal) {
        callerSignal.removeEventListener("abort", onCallerAbort);
      }
    }
  };

  try {
    response = await execFetch();
    if (response.status === 401 && _authUnauthorizedHandler) {
      const refreshedToken = await _authUnauthorizedHandler();
      if (refreshedToken) {
        response = await execFetch(refreshedToken);
      }
    }

    if (!response.ok) {
      const text = await response.text();
      let parsed: unknown = null;
      if (text) {
        try {
          parsed = JSON.parse(text);
        } catch {
          parsed = null;
        }
      }
      const errBody = parsed as ErrorResponse | null;
      if (errBody?.error) {
        throw new ApiClientError(response.status, errBody.error.code, errBody.error.message, errBody.error.details);
      }
      throw new ApiClientError(
        response.status,
        "http_error",
        // No THERMOSIM error body: a proxy, gateway or host answered instead of the API (R1-UI-5).
        response.status >= 500
          ? `Backend unreachable or not responding (HTTP ${response.status} without an API error body).`
          : `Request failed with HTTP ${response.status}`,
        parsed ?? text,
      );
    }

    const contentType = response.headers.get("content-type")?.toLowerCase() ?? "";
    if (decodeBinary && contentType.includes("application/octet-stream")) {
      const buf = await response.arrayBuffer();
      return decodeBinary(buf);
    }

    const text = await response.text();
    if (!text) {
      return null as T;
    }
    return JSON.parse(text) as T;
  } catch (err) {
    if (err instanceof ApiClientError) {
      throw err;
    }
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiClientError(0, "request_aborted", "Request aborted.");
    }
    throw new ApiClientError(
      0,
      "network_unreachable",
      err instanceof Error
        ? API_BASE_URL
          ? `Backend unreachable at ${API_BASE_URL} (${err.message}).`
          : `Backend unreachable (${err.message}). Verify FastAPI server is running.`
        : "Backend unreachable.",
    );
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  return requestPayload<T>(path, init);
}

export const apiClient = {
  getHealth(opts?: { signal?: AbortSignal; timeoutMs?: number }): Promise<HealthResponse> {
    return requestPayload<HealthResponse>(
      "/api/health",
      opts?.signal ? { signal: opts.signal } : undefined,
      undefined,
      opts?.timeoutMs ?? DEFAULT_REQUEST_TIMEOUT_MS,
    );
  },

  getSystemInfo(opts?: { signal?: AbortSignal; timeoutMs?: number }): Promise<SystemInfoResponse> {
    return requestPayload<SystemInfoResponse>(
      "/api/system/info",
      opts?.signal ? { signal: opts.signal } : undefined,
      undefined,
      opts?.timeoutMs ?? DEFAULT_REQUEST_TIMEOUT_MS,
    );
  },

  listCases(opts?: { signal?: AbortSignal; timeoutMs?: number }): Promise<CaseSummaryResponse[]> {
    return requestPayload<CaseSummaryResponse[]>(
      "/api/simulations/cases",
      opts?.signal ? { signal: opts.signal } : undefined,
      undefined,
      opts?.timeoutMs ?? DEFAULT_REQUEST_TIMEOUT_MS,
    );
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

  deleteSimulation(simulationId: string): Promise<SimulationDeleteResponse> {
    return requestJson<SimulationDeleteResponse>(`/api/simulations/${encodeURIComponent(simulationId)}`, {
      method: "DELETE",
    });
  },

  getSimulationMetadata(simulationId: string): Promise<SimulationMetadataResponse> {
    return requestJson<SimulationMetadataResponse>(`/api/simulations/${encodeURIComponent(simulationId)}/metadata`);
  },

  getSimulationResults(
    simulationId: string,
    opts?: {
      tStride?: number;
      spatialStride?: number;
      autoDownsample?: boolean;
      encoding?: FieldTransportEncoding;
      dtype?: FieldTransportDType;
      signal?: AbortSignal;
    },
  ): Promise<SimulationResultsResponse> {
    const params = new URLSearchParams();
    if (opts?.tStride && opts.tStride > 1) params.set("t_stride", String(opts.tStride));
    if (opts?.spatialStride && opts.spatialStride > 1) params.set("spatial_stride", String(opts.spatialStride));
    if (opts?.autoDownsample) params.set("auto_downsample", "true");
    const encoding = opts?.encoding ?? "binary";
    const dtype = opts?.dtype ?? "float32";
    params.set("encoding", encoding);
    if (encoding === "binary") {
      params.set("dtype", dtype);
    }
    const q = params.toString();
    return requestPayload<SimulationResultsResponse>(
      `/api/simulations/${encodeURIComponent(simulationId)}/results${q ? `?${q}` : ""}`,
      opts?.signal ? { signal: opts.signal } : undefined,
      encoding === "binary" ? decodeBinaryResults : undefined,
    );
  },

  compareWithReference(
    simulationId: string,
    payload: CompareRequest,
    opts?: {
      signal?: AbortSignal;
      encoding?: FieldTransportEncoding;
      dtype?: FieldTransportDType;
    },
  ): Promise<CompareResponse> {
    const encoding = opts?.encoding ?? "binary";
    const dtype = opts?.dtype ?? "float32";
    const params = new URLSearchParams();
    params.set("encoding", encoding);
    if (encoding === "binary") {
      params.set("dtype", dtype);
    }
    return requestPayload<CompareResponse>(
      `/api/simulations/${encodeURIComponent(simulationId)}/compare?${params.toString()}`,
      {
        method: "POST",
        body: JSON.stringify(payload),
        signal: opts?.signal,
      },
      encoding === "binary" ? decodeBinaryCompare : undefined,
    );
  },
};
