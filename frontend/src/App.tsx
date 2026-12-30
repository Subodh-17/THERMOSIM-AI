import { AlertCircle, LogIn, RefreshCw, ShieldAlert, WifiOff, X } from "lucide-react";
import { Suspense, lazy, useCallback, useEffect, useRef, useState } from "react";
import { ApiClientError, apiClient, setAuthTokenProvider, setAuthUnauthorizedHandler } from "./api/client";
import { authManager, type AuthSession } from "./auth/pkceAuth";
import { ContextStrip } from "./components/ContextStrip";
import { Navbar, type ActiveTab } from "./components/Navbar";
import { OverviewDashboard } from "./components/OverviewDashboard";
import { PanelErrorBoundary } from "./components/PanelErrorBoundary";
import { SimulationWorkspace } from "./components/SimulationWorkspace";
import type {
  CaseDetailResponse,
  CaseSummaryResponse,
  CompareResponse,
  FieldTransportDType,
  HealthResponse,
  HistoryLoadState,
  PollingStatusState,
  RecentRunSummary,
  ReferenceSolverChoice,
  ResultsAvailabilityStatus,
  SimulationResultsResponse,
  SimulationRunRequest,
  SimulationStatusResponse,
  SystemInfoResponse,
  ThemeMode,
} from "./types/api";
import {
  isTerminalJobStatus,
  mergeHistoryWithLiveRuns,
  readStoredActiveSimulationId,
  readStoredActiveTab,
  writeStoredActiveSimulationId,
  writeStoredActiveTab,
} from "./utils/historyState";
import { compareBlockReason, runBlockReason } from "./utils/runAccess";
import { applyTheme, readInitialTheme } from "./utils/theme";

// Bounded exponential backoff: 250ms..4s cap across 11 retries (~31.75s total), spanning >=20s backend restarts.
const POLL_BACKOFF_SCHEDULE_MS = [250, 500, 1000, 2000, 4000, 4000, 4000, 4000, 4000, 4000, 4000];
const HEALTH_RECOVERY_INTERVAL_MS = 2500;
// Bounded cold-start wake schedule for free-tier API hosting (usually under a minute, 178 s measured once; 219.5 s of waiting in all).
const BOOTSTRAP_RETRY_DELAYS_MS: readonly number[] = [1500, 3000, 5000, 8000, 10000, ...Array<number>(16).fill(12000)];
const BOOTSTRAP_WAKING_AFTER_MS = 3500;

export type BackendConnectionState = "connecting" | "waking" | "ready" | "reconnecting" | "unavailable";

function isTransientBootstrapError(err: unknown): boolean {
  if (!(err instanceof ApiClientError)) return true;
  if (err.code === "request_aborted") return false;
  if (err.code === "network_unreachable" || err.code === "request_timeout") return true;
  return err.status === 502 || err.status === 503 || err.status === 504;
}
// Local runs finish in well under a second; hybrid jobs wait on the GPU worker, so poll the free-tier API gently.
const LOCAL_POLL_INTERVAL_MS = 180;
const HYBRID_POLL_INTERVAL_MS = 1000;
const HYBRID_HEALTH_EVERY_N_POLLS = 5;
const HYBRID_IDLE_HEALTH_INTERVAL_MS = 30_000;
// After this many idle checks in a row go unanswered (90 s), the last worker status is shown as unknown, not as current.
const HYBRID_HEALTH_UNKNOWN_AFTER_FAILURES = 3;
const HISTORY_PAGE_SIZE = 25;
const ALLOWED_TABS: readonly ActiveTab[] = ["overview", "workspace", "results", "benchmarks", "sample"];

const LazyVisualisationSuite = lazy(() => import("./components/VisualisationSuite"));
import type { BenchmarkJobContext } from "./components/BenchmarkLab";
const LazyBenchmarkLab = lazy(() => import("./components/BenchmarkLab"));
const LazySampleResult = lazy(() => import("./components/SampleResult"));

function upsertRecentRunFromStatus(
  prev: RecentRunSummary[],
  st: SimulationStatusResponse,
  meta: {
    caseId: string;
    executionMode: RecentRunSummary["execution_mode"];
    parallelBackend: RecentRunSummary["parallel_backend"];
    modelType: string | null;
    device: string;
    nx: number | undefined;
    ny: number | null;
    nt: number;
  },
): RecentRunSummary[] {
  const existing = prev.find((r) => r.simulation_id === st.simulation_id);
  const nextItem: RecentRunSummary = {
    ...(existing ?? {}),
    simulation_id: st.simulation_id,
    case_id: existing?.case_id ?? meta.caseId,
    execution_mode: existing?.execution_mode ?? meta.executionMode,
    parallel_backend: existing?.parallel_backend ?? meta.parallelBackend,
    status: st.status,
    stage: st.stage,
    is_interrupted: existing?.is_interrupted ?? false,
    is_canonical: st.is_canonical,
    scientifically_validated: st.scientifically_validated,
    validation_status: st.validation_status,
    validation_label: st.validation_label,
    model_type: existing?.model_type ?? meta.modelType,
    compute_device: existing?.compute_device ?? meta.device,
    execution_time_s: st.execution_time_s ?? existing?.execution_time_s ?? null,
    nx: existing?.nx ?? meta.nx,
    ny: existing?.ny ?? meta.ny,
    nt: existing?.nt ?? meta.nt,
    created_at_utc: existing?.created_at_utc ?? st.created_at_utc,
    status_unavailable: false,
    results_available: st.status === "completed",
    results_status: st.status === "completed" ? "available" : st.status === "failed" || st.status === "cancelled" ? "unavailable" : "pending",
  };
  return [nextItem, ...prev.filter((r) => r.simulation_id !== st.simulation_id)];
}

function applyResultTimingsToRecentRuns(
  prev: RecentRunSummary[],
  res: SimulationResultsResponse,
): RecentRunSummary[] {
  const metaStatus = res.metadata.validation_assessment?.overall_status ?? "insufficient_evidence";
  const metaLabel = res.metadata.validation_assessment?.overall_label ?? res.metadata.validation_disclaimer;
  return prev.map((r) =>
    r.simulation_id === res.simulation_id
      ? {
          ...r,
          status: "completed",
          status_unavailable: false,
          results_available: true,
          results_status: "available",
          scientifically_validated: res.metadata.scientifically_validated,
          validation_status: metaStatus,
          validation_label: metaLabel,
          model_type: res.metadata.model_type,
          compute_device: res.metadata.compute_device,
          execution_time_s: res.execution_timing.total_elapsed_s,
          inference_or_solve_elapsed_s: res.execution_timing.inference_or_solve_elapsed_s,
          model_load_elapsed_s: res.execution_timing.model_load_elapsed_s,
          energy_audit_elapsed_s: res.execution_timing.energy_audit_elapsed_s,
        }
      : r,
  );
}

function PanelLoadingFallback({ label }: { label: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="rounded-lg border px-6 py-12 text-center text-xs"
      style={{
        backgroundColor: "var(--bg-surface)",
        borderColor: "var(--border-subtle)",
        color: "var(--text-muted)",
      }}
    >
      Loading {label}...
    </div>
  );
}

export default function App() {
  const [theme, setTheme] = useState<ThemeMode>(() => readInitialTheme());
  const [activeTab, setActiveTab] = useState<ActiveTab>(
    () => readStoredActiveTab(ALLOWED_TABS) ?? "overview",
  );
  // A new view starts at its top, not at the scroll position of the old one.
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [activeTab]);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [systemInfo, setSystemInfo] = useState<SystemInfoResponse | null>(null);
  const [cases, setCases] = useState<CaseSummaryResponse[]>([]);
  const [selectedCaseId, setSelectedCaseId] = useState<string>("Case-2B");
  const [caseDetail, setCaseDetail] = useState<CaseDetailResponse | null>(null);
  const [isLoadingCaseDetail, setIsLoadingCaseDetail] = useState(false);

  const [recentRuns, setRecentRuns] = useState<RecentRunSummary[]>([]);
  const [historyTotal, setHistoryTotal] = useState<number>(0);
  const [historyOffset, setHistoryOffset] = useState<number>(0);
  const [historyHasMore, setHistoryHasMore] = useState<boolean>(false);
  const [historyStore, setHistoryStore] = useState<"ok" | "disabled" | null>(null);
  const [historyState, setHistoryState] = useState<HistoryLoadState>({ phase: "loading" });
  const [activeJob, setActiveJob] = useState<SimulationStatusResponse | null>(null);
  const [results, setResults] = useState<SimulationResultsResponse | null>(null);
  const [comparison, setComparison] = useState<CompareResponse | null>(null);

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isComparing, setIsComparing] = useState(false);
  const [bannerError, setBannerError] = useState<string | null>(null);
  const [connectionError, setConnectionError] = useState<string | null>(null);
  const [connectionState, setConnectionState] = useState<BackendConnectionState>("connecting");
  const [bootstrapAttempt, setBootstrapAttempt] = useState<number>(1);
  const [authSession, setAuthSession] = useState<AuthSession | null>(() => authManager.getSession());
  const [authError, setAuthError] = useState<string | null>(null);
  const authConfig = authManager.getConfig();
  const authConfigured = authConfig.mode !== "unconfigured";
  const [pollingState, setPollingState] = useState<PollingStatusState>({ phase: "idle" });

  const pollTimerRef = useRef<number | null>(null);
  const recoveryTimerRef = useRef<number | null>(null);
  const pollGenRef = useRef<number>(0);
  const activePollIdRef = useRef<string | null>(null);
  const isHybridRef = useRef(false);
  const pollAbortRef = useRef<AbortController | null>(null);
  const pollingStateRef = useRef<PollingStatusState>({ phase: "idle" });
  pollingStateRef.current = pollingState;
  const resumePollRef = useRef<((simId: string) => void) | null>(null);

  const activeTabRef = useRef<ActiveTab>(activeTab);
  activeTabRef.current = activeTab;
  const recentRunsRef = useRef<RecentRunSummary[]>([]);
  recentRunsRef.current = recentRuns;
  const historyOffsetRef = useRef<number>(0);
  const historyGenRef = useRef<number>(0);
  const historyAbortRef = useRef<AbortController | null>(null);
  const restoredSessionRef = useRef<boolean>(false);
  const sessionSubmittedIdsRef = useRef<Set<string>>(new Set());
  const knownUnretrievableRef = useRef<Map<string, Extract<ResultsAvailabilityStatus, "corrupt" | "expired">>>(new Map());

  const activeResultSimIdRef = useRef<string | null>(null);
  const bootstrapGenRef = useRef<number>(0);
  const bootstrapTimerRef = useRef<number | null>(null);
  const bootstrapWakingTimerRef = useRef<number | null>(null);
  const hasConnectedOnceRef = useRef<boolean>(false);
  const loadGenRef = useRef<number>(0);
  const activeLoadIdRef = useRef<string | null>(null);
  const resultsAbortRef = useRef<AbortController | null>(null);
  const compareGenRef = useRef<number>(0);
  const compareRunIdRef = useRef<string | null>(null);
  const compareAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    applyTheme(theme);
  }, [theme]);

  useEffect(() => {
    writeStoredActiveTab(activeTab);
  }, [activeTab]);

  useEffect(() => {
    isHybridRef.current = systemInfo?.deployment_mode === "hybrid_api";
  }, [systemInfo]);

  // The GPU worker can connect or drop after the page loaded; the device options come from systemInfo, so read it again then.
  useEffect(() => {
    if (systemInfo?.deployment_mode !== "hybrid_api" || typeof health?.worker_cuda_available !== "boolean") return;
    if (health.worker_cuda_available === systemInfo.cuda_available) return;
    // A failed read changes nothing on screen; the next health answer tries again.
    apiClient.getSystemInfo().then(setSystemInfo, () => undefined);
    // Only on a new health answer: also depending on systemInfo would loop if the two endpoints disagreed.
  }, [health]);

  // Hybrid only: the GPU worker can come and go while no job is polling, so keep its status in the strip current.
  const hybridHealth = health?.deployment_mode === "hybrid_api";
  const [healthUnreachable, setHealthUnreachable] = useState(false);
  const idleHealthFailuresRef = useRef(0);
  useEffect(() => {
    // Any fresh answer (idle check, job polling, bootstrap) makes the shown status current again.
    idleHealthFailuresRef.current = 0;
    setHealthUnreachable(false);
  }, [health]);
  useEffect(() => {
    if (!hybridHealth) return;
    let alive = true;
    let inFlight = false;
    const id = window.setInterval(() => {
      // Never stack a check on an unanswered one; a polled job already refreshes health every few polls.
      // A forgotten background tab must not keep the free server awake: all projects share one monthly allowance of hours.
      if (inFlight || activePollIdRef.current || document.hidden) return;
      inFlight = true;
      apiClient
        .getHealth()
        .then(
          (h) => {
            if (alive) setHealth(h);
          },
          () => {
            if (!alive) return;
            idleHealthFailuresRef.current += 1;
            if (idleHealthFailuresRef.current >= HYBRID_HEALTH_UNKNOWN_AFTER_FAILURES) setHealthUnreachable(true);
          },
        )
        .finally(() => {
          inFlight = false;
        });
    }, HYBRID_IDLE_HEALTH_INTERVAL_MS);
    return () => {
      alive = false;
      window.clearInterval(id);
    };
  }, [hybridHealth]);

  const toggleTheme = () => {
    setTheme((prev) => (prev === "dark" ? "light" : "dark"));
  };

  const isTerminalStatus = (st: SimulationStatusResponse["status"]): boolean =>
    st === "completed" || st === "failed" || st === "cancelled";

  const invalidateComparison = useCallback(() => {
    compareGenRef.current += 1;
    compareRunIdRef.current = null;
    if (compareAbortRef.current) {
      compareAbortRef.current.abort();
      compareAbortRef.current = null;
    }
    setIsComparing(false);
    setComparison(null);
  }, []);

  const stopPolling = useCallback((nextState: PollingStatusState = { phase: "idle" }) => {
    pollGenRef.current += 1;
    activePollIdRef.current = null;
    if (pollAbortRef.current) {
      pollAbortRef.current.abort();
      pollAbortRef.current = null;
    }
    if (pollTimerRef.current !== null) {
      window.clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
    if (recoveryTimerRef.current !== null) {
      window.clearTimeout(recoveryTimerRef.current);
      recoveryTimerRef.current = null;
    }
    setPollingState(nextState);
  }, []);

  const refreshHistory = useCallback(
    async (opts?: { offset?: number; showLoading?: boolean }) => {
      const targetOffset = Math.max(0, opts?.offset ?? historyOffsetRef.current);
      historyOffsetRef.current = targetOffset;
      const myHistoryGen = ++historyGenRef.current;
      if (historyAbortRef.current) {
        historyAbortRef.current.abort();
      }
      if (authManager.getConfig().mode !== "unconfigured" && !authManager.getSession()) {
        setHistoryState({ phase: "sign_in_required" }); // the server would only answer 401
        return;
      }
      const controller = new AbortController();
      historyAbortRef.current = controller;
      if (opts?.showLoading || recentRunsRef.current.length === 0) {
        setHistoryState({ phase: "loading" });
      }
      try {
        const resp = await apiClient.listSimulations({
          limit: HISTORY_PAGE_SIZE,
          offset: targetOffset,
          signal: controller.signal,
        });
        if (historyGenRef.current !== myHistoryGen) {
          return;
        }
        // Any ID returned by backend history is confirmed server-persisted; stop holding it in session fallback.
        for (const item of resp.items) {
          sessionSubmittedIdsRef.current.delete(item.simulation_id);
        }
        setRecentRuns((prev) =>
          mergeHistoryWithLiveRuns({
            serverItems: resp.items,
            currentRuns: prev,
            offset: resp.offset,
            preserveSessionIds: sessionSubmittedIdsRef.current,
            knownUnretrievable: knownUnretrievableRef.current,
          }),
        );
        setHistoryTotal(resp.total);
        setHistoryOffset(resp.offset);
        historyOffsetRef.current = resp.offset;
        setHistoryHasMore(resp.has_more);
        setHistoryStore(resp.store);
        setHistoryState({ phase: "ready" });
      } catch (err) {
        if (err instanceof ApiClientError && err.code === "request_aborted") {
          return;
        }
        if (historyGenRef.current !== myHistoryGen) {
          return;
        }
        const msg = err instanceof Error ? err.message : "Failed to load simulation history.";
        if (err instanceof ApiClientError && err.status === 401) {
          authManager.clearSession();
          setHistoryState({ phase: "sign_in_required" });
        } else if (err instanceof ApiClientError && err.code === "network_unreachable") {
          setHistoryState({ phase: "reconnecting", message: msg });
        } else if (err instanceof ApiClientError && err.status >= 500) {
          setHistoryState({ phase: "unavailable", message: msg });
        } else {
          setHistoryState({ phase: "error", message: msg });
        }
      }
    },
    [],
  );

  const loadSimulationOutput = useCallback(
    async (
      simId: string,
      opts?: { autoDownsample?: boolean; dtype?: FieldTransportDType; switchTab?: boolean; silentOnUnavailable?: boolean },
    ) => {
      const myLoadGen = ++loadGenRef.current;
      activeLoadIdRef.current = simId;
      if (resultsAbortRef.current) {
        resultsAbortRef.current.abort();
      }
      const controller = new AbortController();
      resultsAbortRef.current = controller;
      invalidateComparison();
      try {
        const knownRun = recentRunsRef.current.find((r) => r.simulation_id === simId);
        const estGridPts =
          knownRun?.nx && knownRun?.nt ? knownRun.nx * (knownRun.ny ?? 1) * knownRun.nt : null;
        const resolvedDtype: FieldTransportDType | undefined =
          opts?.dtype ?? (estGridPts !== null && estGridPts <= 60_000 ? "float64" : undefined);
        const res = await apiClient.getSimulationResults(simId, {
          autoDownsample: opts?.autoDownsample ?? true,
          ...(resolvedDtype ? { dtype: resolvedDtype } : {}),
          signal: controller.signal,
        });
        if (
          loadGenRef.current !== myLoadGen ||
          activeLoadIdRef.current !== simId ||
          res.simulation_id !== simId
        ) {
          return;
        }
        activeResultSimIdRef.current = res.simulation_id;
        writeStoredActiveSimulationId(res.simulation_id);
        invalidateComparison();
        setResults(res);
        if (opts?.switchTab !== false) {
          setActiveTab("results");
        }
        setRecentRuns((prev) => applyResultTimingsToRecentRuns(prev, res));
      } catch (err) {
        if (err instanceof ApiClientError && err.code === "request_aborted") {
          return;
        }
        if (loadGenRef.current !== myLoadGen || activeLoadIdRef.current !== simId) {
          return;
        }
        if (
          err instanceof ApiClientError &&
          (err.status === 410 || err.status === 409 || err.status === 404)
        ) {
          const nextResStatus =
            err.status === 410 || err.code === "simulation_results_expired"
              ? "expired"
              : err.status === 404
                ? "unavailable"
                : "corrupt";
          if (nextResStatus === "expired" || nextResStatus === "corrupt") {
            knownUnretrievableRef.current.set(simId, nextResStatus);
          }
          setRecentRuns((prev) =>
            prev.map((r) =>
              r.simulation_id === simId
                ? {
                    ...r,
                    results_available: false,
                    results_status: nextResStatus,
                  }
                : r,
            ),
          );
          writeStoredActiveSimulationId(null);
          if ((err.status === 404 || opts?.silentOnUnavailable) && activeTabRef.current === "results" && !activeResultSimIdRef.current) {
            setActiveTab("overview");
          }
          if (err.status !== 409) {
            void refreshHistory();
          }
          if (opts?.silentOnUnavailable) {
            return;
          }
        }
        setBannerError(err instanceof Error ? err.message : "Failed to load simulation results.");
      }
    },
    [invalidateComparison, refreshHistory],
  );

  const clearBootstrapTimers = useCallback(() => {
    if (bootstrapTimerRef.current !== null) {
      window.clearTimeout(bootstrapTimerRef.current);
      bootstrapTimerRef.current = null;
    }
    if (bootstrapWakingTimerRef.current !== null) {
      window.clearTimeout(bootstrapWakingTimerRef.current);
      bootstrapWakingTimerRef.current = null;
    }
  }, []);

  const loadBootstrap = useCallback(
    async (clearBanner = true, attemptIndex = 0) => {
      const myBootGen = ++bootstrapGenRef.current;
      clearBootstrapTimers();
      setBootstrapAttempt(attemptIndex + 1);
      if (attemptIndex === 0) {
        setConnectionState(hasConnectedOnceRef.current ? "reconnecting" : "connecting");
        setConnectionError(null);
        if (clearBanner) {
          setBannerError(null);
        }
        void refreshHistory({
          offset: historyOffsetRef.current,
          showLoading: recentRunsRef.current.length === 0,
        });
      }
      bootstrapWakingTimerRef.current = window.setTimeout(() => {
        if (bootstrapGenRef.current === myBootGen) {
          setConnectionState(hasConnectedOnceRef.current ? "reconnecting" : "waking");
        }
      }, BOOTSTRAP_WAKING_AFTER_MS);
      try {
        // Probe health first (fast, wakes sleeping free-tier API) before fanning out metadata requests.
        const h = await apiClient.getHealth();
        if (bootstrapGenRef.current !== myBootGen) return;
        const [sys, caseList] = await Promise.all([
          apiClient.getSystemInfo(),
          apiClient.listCases(),
        ]);
        if (bootstrapGenRef.current !== myBootGen) return;
        clearBootstrapTimers();
        hasConnectedOnceRef.current = true;
        setHealth(h);
        setSystemInfo(sys);
        setCases(caseList);
        setConnectionState("ready");
        setConnectionError(null);
        if (clearBanner) {
          setBannerError(null);
        }
        if (attemptIndex > 0) {
          void refreshHistory({
            offset: historyOffsetRef.current,
            showLoading: recentRunsRef.current.length === 0,
          });
        }
        if (pollingStateRef.current.phase === "unavailable" && pollingStateRef.current.canResume) {
          resumePollRef.current?.(pollingStateRef.current.simulationId);
        } else if (!restoredSessionRef.current) {
          restoredSessionRef.current = true;
          const savedSimId = readStoredActiveSimulationId();
          if (savedSimId && !activeLoadIdRef.current && !activePollIdRef.current) {
            void (async () => {
              try {
                const st = await apiClient.getSimulationStatus(savedSimId);
                if (
                  bootstrapGenRef.current !== myBootGen ||
                  activePollIdRef.current ||
                  activeLoadIdRef.current
                ) {
                  return;
                }
                setActiveJob(st);
                if (!isTerminalJobStatus(st.status)) {
                  resumePollRef.current?.(savedSimId);
                } else if (st.status === "completed") {
                  await loadSimulationOutput(savedSimId, {
                    switchTab: activeTabRef.current === "results",
                    silentOnUnavailable: true,
                  });
                } else {
                  writeStoredActiveSimulationId(null);
                  if (activeTabRef.current === "results") {
                    setActiveTab("overview");
                  }
                }
              } catch {
                if (
                  bootstrapGenRef.current !== myBootGen ||
                  activePollIdRef.current ||
                  activeLoadIdRef.current
                ) {
                  return;
                }
                writeStoredActiveSimulationId(null);
                if (activeTabRef.current === "results" && !activeResultSimIdRef.current) {
                  setActiveTab("overview");
                }
              }
            })();
          } else if (activeTabRef.current === "results" && !activeResultSimIdRef.current) {
            setActiveTab("overview");
          }
        }
      } catch (err) {
        if (bootstrapGenRef.current !== myBootGen) return;
        clearBootstrapTimers();
        if (err instanceof ApiClientError && err.code === "request_aborted") return;
        const msg = err instanceof Error ? err.message : "Failed to connect to backend.";
        setHealth(null);
        setCases([]);
        setCaseDetail(null);
        if (isTransientBootstrapError(err) && attemptIndex < BOOTSTRAP_RETRY_DELAYS_MS.length) {
          const delayMs = BOOTSTRAP_RETRY_DELAYS_MS[attemptIndex];
          setConnectionState(hasConnectedOnceRef.current ? "reconnecting" : "waking");
          setConnectionError(null);
          setHistoryState((prev) =>
            prev.phase === "loading" || prev.phase === "ready" || prev.phase === "reconnecting"
              ? { phase: "reconnecting", message: "Waiting for backend to wake…" }
              : prev,
          );
          bootstrapTimerRef.current = window.setTimeout(() => {
            if (bootstrapGenRef.current === myBootGen) {
              void loadBootstrap(clearBanner, attemptIndex + 1);
            }
          }, delayMs);
          return;
        }
        setConnectionState("unavailable");
        setConnectionError(msg);
        setBannerError(msg);
        setHistoryState((prev) =>
          prev.phase === "loading" || prev.phase === "ready" || prev.phase === "reconnecting"
            ? { phase: "reconnecting", message: msg }
            : prev,
        );
      }
    },
    [clearBootstrapTimers, refreshHistory, loadSimulationOutput],
  );

  const handleSignIn = useCallback(async () => {
    setAuthError(null);
    try {
      const targetUrl = await authManager.createAuthorizeRedirectUrl();
      window.location.assign(targetUrl);
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Unable to start OAuth sign-in.");
    }
  }, []);

  const handleSignOut = useCallback(async () => {
    stopPolling();
    invalidateComparison();
    resultsAbortRef.current?.abort();
    historyAbortRef.current?.abort();
    await authManager.logout();
    sessionSubmittedIdsRef.current.clear();
    knownUnretrievableRef.current.clear();
    writeStoredActiveSimulationId(null);
    activeResultSimIdRef.current = null;
    setActiveJob(null);
    setResults(null);
    setComparison(null);
    setRecentRuns([]);
    setHistoryTotal(0);
    setHistoryHasMore(false);
    setAuthError(null);
    if (activeTabRef.current === "results") {
      setActiveTab("overview");
    }
    setHistoryState({ phase: "sign_in_required" });
  }, [stopPolling, invalidateComparison]);

  useEffect(() => {
    const unsub = authManager.subscribe(setAuthSession);
    setAuthTokenProvider(() => authManager.getValidAccessToken());
    setAuthUnauthorizedHandler(async () => {
      const hadSession = Boolean(authManager.getSession());
      if (!hadSession) {
        return null;
      }
      const refreshed = await authManager.refreshSession();
      if (refreshed?.accessToken) {
        return refreshed.accessToken;
      }
      authManager.clearSession();
      setAuthError("Session expired or unauthorized (HTTP 401). Please sign in again.");
      return null;
    });
    let cancelled = false;
    void (async () => {
      const cb = await authManager.handleRedirectCallbackIfPresent();
      if (cancelled) return;
      if (cb.error) {
        setAuthError(cb.error);
      }
      await loadBootstrap();
    })();
    return () => {
      cancelled = true;
      unsub();
      setAuthTokenProvider(null);
      setAuthUnauthorizedHandler(null);
      stopPolling();
      invalidateComparison();
      clearBootstrapTimers();
      resultsAbortRef.current?.abort();
      historyAbortRef.current?.abort();
    };
  }, [clearBootstrapTimers, loadBootstrap, stopPolling, invalidateComparison]);

  // Only whether the server answered matters here: each health refresh is a new object, and loading the case again resets the form.
  const serverAnswered = health !== null;
  useEffect(() => {
    let cancelled = false;
    if (!selectedCaseId || !serverAnswered) {
      setCaseDetail(null);
      setIsLoadingCaseDetail(false);
      return;
    }
    // L-2 fix: clear stale previous case detail cleanly during switch or on failure
    setCaseDetail(null);
    setIsLoadingCaseDetail(true);
    apiClient
      .getCaseDetail(selectedCaseId)
      .then((detail) => {
        if (!cancelled) {
          setCaseDetail(detail);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setCaseDetail(null);
          setBannerError(err instanceof Error ? err.message : "Failed to load case specification.");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setIsLoadingCaseDetail(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [selectedCaseId, serverAnswered]);

  const pollJobStatus = useCallback(
    (simId: string) => {
      stopPolling({ phase: "polling", simulationId: simId });
      const myGen = pollGenRef.current;
      activePollIdRef.current = simId;
      let consecutiveFailures = 0;
      let pollCount = 0;
      const maxTransientFailures = POLL_BACKOFF_SCHEDULE_MS.length;

      const isTransientPollError = (err: unknown): boolean =>
        err instanceof ApiClientError && (err.code === "network_unreachable" || err.status >= 500);

      const scheduleReconnectHealthProbe = () => {
        const probeGen = pollGenRef.current;
        if (recoveryTimerRef.current !== null) {
          window.clearTimeout(recoveryTimerRef.current);
          recoveryTimerRef.current = null;
        }
        const probeHealth = async () => {
          if (pollGenRef.current !== probeGen) return;
          try {
            const h = await apiClient.getHealth();
            if (pollGenRef.current !== probeGen) return;
            setHealth(h);
            setConnectionError(null);
            void refreshHistory({ offset: historyOffsetRef.current });
            pollJobStatus(simId);
          } catch {
            if (pollGenRef.current !== probeGen) return;
            recoveryTimerRef.current = window.setTimeout(probeHealth, HEALTH_RECOVERY_INTERVAL_MS);
          }
        };
        recoveryTimerRef.current = window.setTimeout(probeHealth, HEALTH_RECOVERY_INTERVAL_MS);
      };

      const tick = async () => {
        if (pollGenRef.current !== myGen || activePollIdRef.current !== simId) {
          return;
        }
        const controller = new AbortController();
        pollAbortRef.current = controller;
        try {
          const st = await apiClient.getSimulationStatus(simId, { signal: controller.signal });
          if (pollGenRef.current !== myGen || activePollIdRef.current !== simId || st.simulation_id !== simId) {
            return;
          }
          consecutiveFailures = 0;
          setConnectionError(null);
          setActiveJob(st);
          setRecentRuns((prev) =>
            prev.map((r) => {
              if (r.simulation_id !== simId) return r;
              if (isTerminalStatus(r.status) && !isTerminalStatus(st.status)) {
                return r;
              }
              return {
                ...r,
                status: st.status,
                status_unavailable: false,
                scientifically_validated: st.scientifically_validated,
                validation_status: st.validation_status,
                validation_label: st.validation_label,
                execution_time_s: st.execution_time_s,
              };
            }),
          );
          if (st.status === "completed") {
            stopPolling();
            await loadSimulationOutput(simId);
            void loadBootstrap(false);
            return;
          }
          if (st.status === "failed" || st.status === "cancelled") {
            stopPolling();
            if (st.error) setBannerError(`${st.error.code}: ${st.error.message}`);
            void loadBootstrap(false);
            return;
          }
          setPollingState({ phase: "polling", simulationId: simId });
          pollCount += 1;
          // Keep worker_status current while a hybrid job waits, so a worker dropping out is shown, not silent.
          if (isHybridRef.current && pollCount % HYBRID_HEALTH_EVERY_N_POLLS === 0) {
            void apiClient
              .getHealth()
              .then((h) => {
                if (pollGenRef.current === myGen) setHealth(h);
              })
              .catch(() => undefined);
          }
          if (pollGenRef.current === myGen && activePollIdRef.current === simId) {
            pollTimerRef.current = window.setTimeout(tick, isHybridRef.current ? HYBRID_POLL_INTERVAL_MS : LOCAL_POLL_INTERVAL_MS);
          }
        } catch (err) {
          if (err instanceof ApiClientError && err.code === "request_aborted") {
            return;
          }
          if (pollGenRef.current !== myGen || activePollIdRef.current !== simId) {
            return;
          }
          const isTransient = isTransientPollError(err);
          const errMsg = err instanceof Error ? err.message : "Status polling failed.";
          if (isTransient && consecutiveFailures < maxTransientFailures) {
            consecutiveFailures += 1;
            const delayMs =
              POLL_BACKOFF_SCHEDULE_MS[Math.min(consecutiveFailures - 1, POLL_BACKOFF_SCHEDULE_MS.length - 1)];
            setConnectionError(errMsg);
            setPollingState({
              phase: "reconnecting",
              simulationId: simId,
              attempt: consecutiveFailures,
              maxAttempts: maxTransientFailures,
              nextRetryMs: delayMs,
              message: errMsg,
            });
            setRecentRuns((prev) =>
              prev.map((r) =>
                r.simulation_id === simId && !isTerminalStatus(r.status)
                  ? {
                      ...r,
                      status_unavailable: true,
                      scientifically_validated: false,
                      validation_status: "unknown",
                      validation_label: "Status Unavailable (Reconnecting)",
                    }
                  : r,
              ),
            );
            pollTimerRef.current = window.setTimeout(tick, delayMs);
            return;
          }
          const reasonCode = err instanceof ApiClientError ? err.code : "status_unavailable";
          const canResume = isTransient;
          if (canResume) {
            setConnectionError(errMsg);
          }
          stopPolling({
            phase: "unavailable",
            simulationId: simId,
            reasonCode,
            message: errMsg,
            canResume,
          });
          setRecentRuns((prev) =>
            prev.map((r) =>
              r.simulation_id === simId && !isTerminalStatus(r.status)
                ? {
                    ...r,
                    status_unavailable: true,
                    scientifically_validated: false,
                    validation_status: "unknown",
                    validation_label: canResume
                      ? "Status Unavailable (Connection Lost)"
                      : "Status Unavailable (Not Found on Backend)",
                  }
                : r,
            ),
          );
          if (canResume) {
            scheduleReconnectHealthProbe();
          }
        }
      };
      pollTimerRef.current = window.setTimeout(tick, 120);
    },
    [stopPolling, loadSimulationOutput, loadBootstrap, refreshHistory],
  );
  resumePollRef.current = pollJobStatus;

  const handleSubmitSimulation = async (payload: SimulationRunRequest) => {
    stopPolling();
    invalidateComparison();
    setIsSubmitting(true);
    setBannerError(null);
    try {
      const st = await apiClient.runSimulation(payload);
      setActiveJob(st);
      writeStoredActiveSimulationId(st.simulation_id);
      sessionSubmittedIdsRef.current.add(st.simulation_id);
      if (historyOffsetRef.current === 0) {
        setRecentRuns((prev) =>
          upsertRecentRunFromStatus(prev, st, {
            caseId: payload.case_id ?? "custom-problem",
            executionMode: payload.execution_mode,
            parallelBackend: payload.parallel_backend,
            modelType:
              payload.execution_mode === "pinn_train"
                ? (payload.training_options?.model_type ?? null)
                : null,
            device: payload.device,
            nx: payload.nx ?? undefined,
            ny: payload.ny ?? null,
            nt: payload.nt,
          }),
        );
      }
      if (st.status === "completed") {
        await loadSimulationOutput(st.simulation_id);
        void refreshHistory({ offset: 0 });
      } else {
        pollJobStatus(st.simulation_id);
        void refreshHistory({ offset: 0 });
      }
    } catch (err) {
      if (err instanceof ApiClientError) {
        if (err.status === 401) {
          authManager.clearSession();
          setAuthError("Authentication expired or required (401). Please sign in before submitting compute jobs.");
        }
        if (err.status === 507 || err.code === "storage_quota_exceeded") {
          setBannerError(
            `${err.code}: ${err.message} Existing completed results are preserved and never auto-deleted. Delete old simulations you no longer need to free space.`,
          );
        } else {
          setBannerError(`${err.code}: ${err.message}`);
        }
      } else {
        setBannerError(err instanceof Error ? err.message : "Simulation submission failed.");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleCancelSimulation = async (simId: string) => {
    try {
      const st = await apiClient.cancelSimulation(simId);
      setActiveJob(st);
      setRecentRuns((prev) =>
        prev.map((r) =>
          r.simulation_id === simId
            ? {
                ...r,
                status: st.status,
                status_unavailable: false,
                scientifically_validated: st.scientifically_validated,
                validation_status: st.validation_status,
                validation_label: st.validation_label,
                execution_time_s: st.execution_time_s,
              }
            : r,
        ),
      );
      if (st.status === "cancelled" || st.status === "completed" || st.status === "failed") {
        stopPolling();
        void loadBootstrap(false);
      } else {
        pollJobStatus(simId);
      }
    } catch (err) {
      setBannerError(err instanceof Error ? err.message : "Failed to cancel simulation.");
    }
  };

  const handleDeleteSimulation = async (simId: string) => {
    setBannerError(null);
    try {
      await apiClient.deleteSimulation(simId);
      setRecentRuns((prev) => prev.filter((r) => r.simulation_id !== simId));
      if (results?.simulation_id === simId) {
        setResults(null);
        invalidateComparison();
        if (activeTab === "results") {
          setActiveTab("overview");
        }
      }
      if (activeJob?.simulation_id === simId) {
        stopPolling();
        setActiveJob(null);
      }
      void refreshHistory({ offset: historyOffset });
    } catch (err) {
      if (err instanceof ApiClientError) {
        if (err.status === 401) {
          authManager.clearSession();
          setAuthError("Authentication expired or required (401). Please sign in before deleting simulations.");
        }
        setBannerError(`${err.code}: ${err.message}`);
        if (err.code === "deletion_retry_required" || err.code === "deletion_blocked_storage_access") {
          // The run is now marked deletion-pending server-side; refresh so its row offers "Retry delete"
          // (for a storage-access block, the banner says a retry only helps once the operator fixes storage).
          void refreshHistory({ offset: historyOffset });
        }
      } else {
        setBannerError(err instanceof Error ? err.message : "Failed to delete simulation.");
      }
    }
  };

  const handleRunComparison = async (solver: ReferenceSolverChoice) => {
    if (!results) return;
    const simId = results.simulation_id;
    const myCompareGen = ++compareGenRef.current;
    compareRunIdRef.current = simId;
    if (compareAbortRef.current) {
      compareAbortRef.current.abort();
    }
    const controller = new AbortController();
    compareAbortRef.current = controller;

    const isStaleCompare = (respSimId?: string): boolean =>
      compareGenRef.current !== myCompareGen ||
      compareRunIdRef.current !== simId ||
      activeResultSimIdRef.current !== simId ||
      (respSimId !== undefined && respSimId !== simId);

    setIsComparing(true);
    setBannerError(null);
    try {
      const cmp = await apiClient.compareWithReference(
        simId,
        {
          reference_solver: solver,
          expected_simulation_id: simId,
          include_fields: true,
          t_stride: results.temperature_field.t_stride,
          spatial_stride: results.temperature_field.spatial_stride,
          auto_downsample: results.temperature_field.downsampled,
        },
        {
          signal: controller.signal,
          ...(results.temperature_field.transport_dtype
            ? { dtype: results.temperature_field.transport_dtype }
            : {}),
        },
      );
      if (isStaleCompare(cmp.simulation_id)) {
        return;
      }
      setComparison((prev) => {
        if (isStaleCompare(cmp.simulation_id)) return prev;
        return cmp;
      });
      if (cmp.job_validation_status && cmp.job_validation_label !== undefined) {
        const storedStatus = cmp.job_validation_status;
        const storedLabel = cmp.job_validation_label;
        const storedSci = Boolean(cmp.job_scientifically_validated);
        const storedAssess = cmp.job_validation_assessment ?? null;
        setRecentRuns((prev) =>
          isStaleCompare(cmp.simulation_id)
            ? prev
            : prev.map((r) =>
                r.simulation_id === simId
                  ? {
                      ...r,
                      scientifically_validated: storedSci,
                      validation_status: storedStatus,
                      validation_label: storedLabel,
                    }
                  : r,
              ),
        );
        setResults((prev) =>
          prev && prev.simulation_id === simId && !isStaleCompare(cmp.simulation_id)
            ? {
                ...prev,
                metadata: {
                  ...prev.metadata,
                  scientifically_validated: storedSci,
                  validation_disclaimer: storedLabel,
                  validation_assessment: storedAssess ?? prev.metadata.validation_assessment,
                },
              }
            : prev,
        );
      }
    } catch (err) {
      if (err instanceof ApiClientError && err.code === "request_aborted") {
        return;
      }
      if (isStaleCompare()) {
        return;
      }
      if (err instanceof ApiClientError) {
        setBannerError(`${err.code}: ${err.message}`);
      } else {
        setBannerError(err instanceof Error ? err.message : "Comparison failed.");
      }
    } finally {
      if (compareGenRef.current === myCompareGen && compareRunIdRef.current === simId && activeResultSimIdRef.current === simId) {
        setIsComparing(false);
      }
    }
  };

  const access = {
    health,
    connectionFailed: connectionError !== null || healthUnreachable,
    session: authSession,
    authConfigured,
  };
  const runBlocked = runBlockReason(access);
  const referenceBlocked = (points: number) => runBlockReason({ ...access, referencePoints: points });

  const activeRun = activeJob ? recentRuns.find((r) => r.simulation_id === activeJob.simulation_id) ?? null : null;

  return (
    <div className="min-h-screen" style={{ backgroundColor: "var(--bg-canvas)", color: "var(--text-primary)" }}>
      <Navbar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        health={health}
        systemInfo={systemInfo}
        backendError={connectionError}
        connectionState={connectionState}
        onRefreshHealth={() => void loadBootstrap(true, 0)}
        hasResults={results !== null}
        theme={theme}
        onToggleTheme={toggleTheme}
        authSession={authSession}
        authConfigured={authConfigured}
        onSignIn={() => void handleSignIn()}
        onSignOut={() => void handleSignOut()}
      />
      <ContextStrip
        selectedCaseId={activeTab === "sample" ? null : selectedCaseId}
        activeJob={activeJob}
        activeJobCaseId={activeRun?.case_id ?? null}
        activeJobMode={activeRun?.execution_mode ?? null}
        pollingState={pollingState}
        resultsLoaded={results !== null}
        workerStatus={health?.deployment_mode === "hybrid_api" ? (healthUnreachable ? "unknown" : health.worker_status) : undefined}
        referenceOnServer={(health?.server_solver_max_points ?? 0) > 0}
      />

      <main className="mx-auto max-w-[1480px] px-4 py-6 sm:px-6">
        {pollingState.phase === "reconnecting" && (
          <div
            role="status"
            data-testid="polling-status-banner"
            className="mb-5 flex items-start justify-between gap-3 rounded-md border px-4 py-3 text-xs"
            style={{
              backgroundColor: "var(--warn-bg)",
              borderColor: "var(--warn-border)",
              color: "var(--warn-fg)",
            }}
          >
            <div className="flex items-start gap-2.5">
              <WifiOff className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                Backend connection lost while polling job {pollingState.simulationId}. Reconnecting (attempt{" "}
                {pollingState.attempt}/{pollingState.maxAttempts}, retrying in{" "}
                {(pollingState.nextRetryMs / 1000).toFixed(2)} s) &mdash; retaining last confirmed status.
              </span>
            </div>
          </div>
        )}

        {pollingState.phase === "unavailable" && (
          <div
            role="status"
            data-testid="polling-status-banner"
            className="mb-5 flex items-center justify-between gap-3 rounded-md border px-4 py-3 text-xs"
            style={{
              backgroundColor: "var(--neutral-bg)",
              borderColor: "var(--neutral-border)",
              color: "var(--neutral-fg)",
            }}
          >
            <div className="flex items-start gap-2.5">
              <WifiOff className="mt-0.5 h-4 w-4 shrink-0" style={{ color: "var(--warn-fg)" }} aria-hidden="true" />
              <span>
                Status unavailable for job {pollingState.simulationId} ({pollingState.reasonCode}):{" "}
                {pollingState.message}. Last confirmed server state has been preserved without assuming failure.
              </span>
            </div>
            {pollingState.canResume && (
              <button
                type="button"
                onClick={() => pollJobStatus(pollingState.simulationId)}
                className="inline-flex shrink-0 items-center gap-1.5 rounded border px-2.5 py-1 text-xs font-medium"
                style={{
                  backgroundColor: "var(--accent-bg)",
                  borderColor: "var(--accent-border)",
                  color: "var(--accent-fg)",
                }}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Check status</span>
              </button>
            )}
          </div>
        )}

        {authError && (
          <div
            role="alert"
            data-testid="auth-error-banner"
            className="mb-5 flex items-center justify-between gap-3 rounded-md border px-4 py-3 text-xs"
            style={{
              backgroundColor: "var(--fail-bg)",
              borderColor: "var(--fail-border)",
              color: "var(--fail-fg)",
            }}
          >
            <div className="flex items-center gap-2.5">
              <ShieldAlert className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{authError}</span>
            </div>
            <div className="flex items-center gap-2">
              {authConfigured && (
                <button
                  type="button"
                  onClick={() => void handleSignIn()}
                  className="inline-flex items-center gap-1 rounded border px-2 py-1 text-xs font-medium"
                  style={{
                    backgroundColor: "var(--accent-bg)",
                    borderColor: "var(--accent-border)",
                    color: "var(--accent-fg)",
                  }}
                >
                  <LogIn className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Sign in</span>
                </button>
              )}
              <button
                type="button"
                aria-label="Dismiss auth error"
                onClick={() => setAuthError(null)}
                style={{ color: "var(--fail-fg)" }}
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          </div>
        )}

        {systemInfo?.deployment_mode === "hybrid_api" && !authSession && (
          <div
            role="region"
            aria-label="Authentication required for hybrid execution"
            data-testid="hybrid-auth-prompt"
            className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-md border px-4 py-3 text-xs"
            style={{
              backgroundColor: "var(--neutral-bg)",
              borderColor: "var(--border-strong)",
              color: "var(--text-primary)",
            }}
          >
            <div className="space-y-0.5">
              <div className="font-semibold">View only until you sign in</div>
              <div style={{ color: "var(--text-secondary)" }}>
                The test problems and a recorded sample result are open to everyone.{" "}
                {authConfigured
                  ? "Sign in to start simulations and see your own history."
                  : "Configure VITE_SUPABASE_URL + VITE_SUPABASE_ANON_KEY (or VITE_OIDC_* PKCE settings) to enable browser sign-in."}
              </div>
            </div>
            {authConfigured && (
              <button
                type="button"
                data-testid="hybrid-prompt-signin"
                onClick={() => void handleSignIn()}
                className="inline-flex items-center gap-1.5 rounded border px-3 py-1.5 text-xs font-medium"
                style={{
                  backgroundColor: "var(--accent-bg)",
                  borderColor: "var(--accent-border)",
                  color: "var(--accent-fg)",
                }}
              >
                <LogIn className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Sign in with OAuth</span>
              </button>
            )}
          </div>
        )}

        {!health && (connectionState === "waking" || connectionState === "reconnecting") && (
          <div
            role="status"
            aria-live="polite"
            data-testid="backend-waking-banner"
            className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-md border px-4 py-3 text-xs"
            style={{
              backgroundColor: "var(--warn-bg)",
              borderColor: "var(--warn-border)",
              color: "var(--warn-fg)",
            }}
          >
            <div className="flex items-start gap-2.5">
              <RefreshCw className="mt-0.5 h-4 w-4 shrink-0 animate-spin" aria-hidden="true" />
              <span>
                {connectionState === "waking"
                  ? `Backend server is waking up (attempt ${bootstrapAttempt}/${BOOTSTRAP_RETRY_DELAYS_MS.length + 1}). Free-tier hosting sleeps when idle and usually takes 30–60 seconds to start, sometimes about three minutes. This page will connect automatically — the sample result is available right now.`
                  : `Reconnecting to backend server (attempt ${bootstrapAttempt}/${BOOTSTRAP_RETRY_DELAYS_MS.length + 1})…`}
              </span>
            </div>
            <button
              type="button"
              onClick={() => setActiveTab("sample")}
              className="inline-flex shrink-0 items-center gap-1 rounded border px-2.5 py-1 text-xs font-medium"
              style={{
                backgroundColor: "var(--bg-surface)",
                borderColor: "var(--warn-border)",
                color: "var(--text-primary)",
              }}
            >
              View sample result
            </button>
          </div>
        )}

        {bannerError && (
          <div
            role="alert"
            className="mb-5 flex items-start justify-between gap-3 rounded-md border px-4 py-3 text-xs"
            style={{
              backgroundColor: "var(--fail-bg)",
              borderColor: "var(--fail-border)",
              color: "var(--fail-fg)",
            }}
          >
            <div className="flex items-start gap-2.5">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{bannerError}</span>
            </div>
            <div className="flex shrink-0 items-center gap-2">
              {connectionState === "unavailable" && (
                <button
                  type="button"
                  data-testid="backend-retry-button"
                  onClick={() => void loadBootstrap(true, 0)}
                  className="inline-flex items-center gap-1 rounded border px-2.5 py-1 text-xs font-medium"
                  style={{
                    backgroundColor: "var(--bg-surface)",
                    borderColor: "var(--fail-border)",
                    color: "var(--fail-fg)",
                  }}
                >
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Retry connection</span>
                </button>
              )}
              <button
                type="button"
                aria-label="Dismiss error"
                onClick={() => setBannerError(null)}
                style={{ color: "var(--fail-fg)" }}
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          </div>
        )}

        {activeTab === "overview" && (
          <PanelErrorBoundary title="Overview Dashboard" resetKey={activeTab}>
            <OverviewDashboard
              health={health}
              connectionState={connectionState}
              systemInfo={systemInfo}
              cases={cases}
              recentRuns={recentRuns}
              historyTotal={historyTotal}
              historyLimit={HISTORY_PAGE_SIZE}
              historyOffset={historyOffset}
              historyHasMore={historyHasMore}
              historyState={historyState}
              historyStore={historyStore}
              onPageChange={(nextOffset) => void refreshHistory({ offset: nextOffset, showLoading: true })}
              onRetryHistory={() => void refreshHistory({ offset: historyOffset, showLoading: true })}
              onOpenCase={(caseId) => {
                setSelectedCaseId(caseId);
                setActiveTab("workspace");
              }}
              onInspectSimulation={(simId) => {
                writeStoredActiveSimulationId(simId);
                void apiClient
                  .getSimulationStatus(simId)
                  .then((st) => {
                    if (activeLoadIdRef.current === simId) {
                      setActiveJob(st);
                    }
                  })
                  .catch(() => {});
                void loadSimulationOutput(simId);
              }}
              onDeleteSimulation={
                systemInfo?.deployment_mode === "hybrid_api" ? (sid) => void handleDeleteSimulation(sid) : undefined
              }
              onGoToWorkspace={() => setActiveTab("workspace")}
              onGoToBenchmarks={() => setActiveTab("benchmarks")}
              onViewSample={() => setActiveTab("sample")}
              runBlocked={runBlocked && referenceBlocked(0)}
            />
          </PanelErrorBoundary>
        )}

        {activeTab === "sample" && (
          <PanelErrorBoundary title="Sample result" resetKey={`${activeTab}-${theme}`}>
            <Suspense fallback={<PanelLoadingFallback label="sample result" />}>
              <LazySampleResult theme={theme} />
            </Suspense>
          </PanelErrorBoundary>
        )}

        {activeTab === "workspace" && (
          <PanelErrorBoundary title="Simulation Workspace" resetKey={`${activeTab}-${selectedCaseId}`}>
            <SimulationWorkspace
              cases={cases}
              selectedCaseId={selectedCaseId}
              caseDetail={caseDetail}
              isLoadingCaseDetail={isLoadingCaseDetail}
              systemInfo={systemInfo}
              activeJob={activeJob}
              pollingState={pollingState}
              isSubmitting={isSubmitting}
              onSelectCase={(cid) => setSelectedCaseId(cid)}
              onSubmitSimulation={(req) => void handleSubmitSimulation(req)}
              onCancelSimulation={(sid) => void handleCancelSimulation(sid)}
              onResumePolling={(sid) => pollJobStatus(sid)}
              pinnBlocked={runBlocked}
              referenceBlocked={referenceBlocked}
              onViewSample={() => setActiveTab("sample")}
            />
          </PanelErrorBoundary>
        )}

        {activeTab === "results" && results && (
          <PanelErrorBoundary title="Results" resetKey={`${results.simulation_id}-${theme}`}>
            <Suspense fallback={<PanelLoadingFallback label="results" />}>
              <LazyVisualisationSuite
                results={results}
                comparison={comparison}
                isComparing={isComparing}
                theme={theme}
                onRunComparison={(solver) => void handleRunComparison(solver)}
                compareBlocked={compareBlockReason(access)}
                onLoadFullResolution={(sid) => void loadSimulationOutput(sid, { autoDownsample: false, dtype: "float64" })}
              />
            </Suspense>
          </PanelErrorBoundary>
        )}

        {activeTab === "benchmarks" && (
          <PanelErrorBoundary title="Benchmarks" resetKey={`${activeTab}-${theme}`}>
            <Suspense fallback={<PanelLoadingFallback label="benchmarks" />}>
              <LazyBenchmarkLab
                cases={cases}
                health={health}
                systemInfo={systemInfo}
                recentRuns={recentRuns}
                theme={theme}
                runBlocked={runBlocked}
                onBenchmarkStart={() => {
                  stopPolling();
                  invalidateComparison();
                  setBannerError(null);
                }}
                onBenchmarkJobUpdate={(st: SimulationStatusResponse, ctx: BenchmarkJobContext) => {
                  setActiveJob(st);
                  writeStoredActiveSimulationId(st.simulation_id);
                  sessionSubmittedIdsRef.current.add(st.simulation_id);
                  if (historyOffsetRef.current === 0) {
                    setRecentRuns((prev) =>
                      upsertRecentRunFromStatus(prev, st, {
                        caseId: ctx.caseId,
                        executionMode: "pinn_pretrained",
                        parallelBackend: ctx.parallelBackend,
                        modelType: null,
                        device: ctx.device,
                        nx: ctx.nx,
                        ny: ctx.ny,
                        nt: ctx.nt,
                      }),
                    );
                  }
                }}
                onBenchmarkJobResult={(res: SimulationResultsResponse) => {
                  setRecentRuns((prev) => applyResultTimingsToRecentRuns(prev, res));
                }}
                onBenchmarkSuiteDone={() => {
                  void refreshHistory({ offset: historyOffsetRef.current });
                  void apiClient.getHealth().then(setHealth).catch(() => undefined);
                }}
              />
            </Suspense>
          </PanelErrorBoundary>
        )}
      </main>
    </div>
  );
}
