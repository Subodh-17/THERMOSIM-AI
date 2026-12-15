import { AlertCircle, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiClientError, apiClient } from "./api/client";
import { Navbar, type ActiveTab } from "./components/Navbar";
import { OverviewDashboard } from "./components/OverviewDashboard";
import { SimulationWorkspace } from "./components/SimulationWorkspace";
import { VisualisationSuite } from "./components/VisualisationSuite";
import type {
  CaseDetailResponse,
  CaseSummaryResponse,
  CompareResponse,
  HealthResponse,
  RecentRunSummary,
  ReferenceSolverChoice,
  SimulationResultsResponse,
  SimulationRunRequest,
  SimulationStatusResponse,
  SystemInfoResponse,
} from "./types/api";

export default function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("overview");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [systemInfo, setSystemInfo] = useState<SystemInfoResponse | null>(null);
  const [cases, setCases] = useState<CaseSummaryResponse[]>([]);
  const [selectedCaseId, setSelectedCaseId] = useState<string>("Case-2B");
  const [caseDetail, setCaseDetail] = useState<CaseDetailResponse | null>(null);

  const [recentRuns, setRecentRuns] = useState<RecentRunSummary[]>([]);
  const [activeJob, setActiveJob] = useState<SimulationStatusResponse | null>(null);
  const [results, setResults] = useState<SimulationResultsResponse | null>(null);
  const [comparison, setComparison] = useState<CompareResponse | null>(null);

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isComparing, setIsComparing] = useState(false);
  const [bannerError, setBannerError] = useState<string | null>(null);

  const pollTimerRef = useRef<number | null>(null);

  const stopPolling = useCallback(() => {
    if (pollTimerRef.current !== null) {
      window.clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  const loadBootstrap = useCallback(async () => {
    try {
      const [h, sys, caseList] = await Promise.all([
        apiClient.getHealth(),
        apiClient.getSystemInfo(),
        apiClient.listCases(),
      ]);
      setHealth(h);
      setSystemInfo(sys);
      setCases(caseList);
      setBannerError(null);
      if (selectedCaseId) {
        const detail = await apiClient.getCaseDetail(selectedCaseId);
        setCaseDetail(detail);
      }
    } catch (err) {
      setHealth(null);
      setBannerError(err instanceof Error ? err.message : "Failed to connect to backend.");
    }
  }, [selectedCaseId]);

  useEffect(() => {
    void loadBootstrap();
    return () => stopPolling();
  }, [loadBootstrap, stopPolling]);

  useEffect(() => {
    let cancelled = false;
    if (!selectedCaseId) return;
    apiClient
      .getCaseDetail(selectedCaseId)
      .then((detail) => {
        if (!cancelled) setCaseDetail(detail);
      })
      .catch((err) => {
        if (!cancelled) setBannerError(err instanceof Error ? err.message : "Failed to load case specification.");
      });
    return () => {
      cancelled = true;
    };
  }, [selectedCaseId]);

  const loadSimulationOutput = useCallback(async (simId: string) => {
    try {
      const res = await apiClient.getSimulationResults(simId);
      setResults(res);
      setComparison(null);
      setActiveTab("results");
      setRecentRuns((prev) =>
        prev.map((r) =>
          r.simulation_id === simId
            ? {
                ...r,
                status: "completed",
                model_type: res.metadata.model_type,
                compute_device: res.metadata.compute_device,
                execution_time_s: res.execution_timing.total_elapsed_s,
              }
            : r,
        ),
      );
    } catch (err) {
      setBannerError(err instanceof Error ? err.message : "Failed to load simulation results.");
    }
  }, []);

  const pollJobStatus = useCallback(
    (simId: string) => {
      stopPolling();
      const tick = async () => {
        try {
          const st = await apiClient.getSimulationStatus(simId);
          setActiveJob(st);
          setRecentRuns((prev) =>
            prev.map((r) =>
              r.simulation_id === simId
                ? { ...r, status: st.status, execution_time_s: st.execution_time_s }
                : r,
            ),
          );
          if (st.status === "completed") {
            await loadSimulationOutput(simId);
            void loadBootstrap();
            return;
          }
          if (st.status === "failed" || st.status === "cancelled") {
            if (st.error) setBannerError(`${st.error.code}: ${st.error.message}`);
            void loadBootstrap();
            return;
          }
          pollTimerRef.current = window.setTimeout(tick, 180);
        } catch (err) {
          setBannerError(err instanceof Error ? err.message : "Status polling failed.");
        }
      };
      pollTimerRef.current = window.setTimeout(tick, 120);
    },
    [stopPolling, loadSimulationOutput, loadBootstrap],
  );

  const handleSubmitSimulation = async (payload: SimulationRunRequest) => {
    setIsSubmitting(true);
    setBannerError(null);
    try {
      const st = await apiClient.runSimulation(payload);
      setActiveJob(st);
      setRecentRuns((prev) => [
        {
          simulation_id: st.simulation_id,
          case_id: payload.case_id ?? "custom",
          execution_mode: payload.execution_mode,
          status: st.status,
          is_canonical: st.is_canonical,
          scientifically_validated: st.scientifically_validated,
          model_type: null,
          compute_device: payload.device,
          execution_time_s: st.execution_time_s,
          created_at_utc: st.created_at_utc,
        },
        ...prev.slice(0, 14),
      ]);
      if (st.status === "completed") {
        await loadSimulationOutput(st.simulation_id);
      } else {
        pollJobStatus(st.simulation_id);
      }
    } catch (err) {
      if (err instanceof ApiClientError) {
        setBannerError(`${err.code}: ${err.message}`);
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
        prev.map((r) => (r.simulation_id === simId ? { ...r, status: st.status } : r)),
      );
      if (st.status === "cancelled" || st.status === "completed" || st.status === "failed") {
        stopPolling();
        void loadBootstrap();
      } else {
        pollJobStatus(simId);
      }
    } catch (err) {
      setBannerError(err instanceof Error ? err.message : "Failed to cancel simulation.");
    }
  };

  const handleRunComparison = async (solver: ReferenceSolverChoice) => {
    if (!results) return;
    setIsComparing(true);
    setBannerError(null);
    try {
      const cmp = await apiClient.compareWithReference(results.simulation_id, {
        reference_solver: solver,
        include_fields: true,
      });
      setComparison(cmp);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setBannerError(`${err.code}: ${err.message}`);
      } else {
        setBannerError(err instanceof Error ? err.message : "Comparison failed.");
      }
    } finally {
      setIsComparing(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#080d17] text-slate-100">
      <Navbar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        health={health}
        systemInfo={systemInfo}
        backendError={bannerError}
        onRefreshHealth={() => void loadBootstrap()}
        hasResults={results !== null}
      />

      <main className="mx-auto max-w-[1480px] px-4 py-6 sm:px-6">
        {bannerError && (
          <div
            role="alert"
            className="mb-5 flex items-start justify-between gap-3 rounded-md border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200"
          >
            <div className="flex items-start gap-2.5">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" aria-hidden="true" />
              <span>{bannerError}</span>
            </div>
            <button
              type="button"
              aria-label="Dismiss error"
              onClick={() => setBannerError(null)}
              className="text-rose-300 hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        )}

        {activeTab === "overview" && (
          <OverviewDashboard
            health={health}
            systemInfo={systemInfo}
            cases={cases}
            recentRuns={recentRuns}
            onOpenCase={(caseId) => {
              setSelectedCaseId(caseId);
              setActiveTab("workspace");
            }}
            onInspectSimulation={(simId) => void loadSimulationOutput(simId)}
            onGoToWorkspace={() => setActiveTab("workspace")}
          />
        )}

        {activeTab === "workspace" && (
          <SimulationWorkspace
            cases={cases}
            selectedCaseId={selectedCaseId}
            caseDetail={caseDetail}
            systemInfo={systemInfo}
            activeJob={activeJob}
            isSubmitting={isSubmitting}
            onSelectCase={(cid) => setSelectedCaseId(cid)}
            onSubmitSimulation={(req) => void handleSubmitSimulation(req)}
            onCancelSimulation={(sid) => void handleCancelSimulation(sid)}
          />
        )}

        {activeTab === "results" && results && (
          <VisualisationSuite
            results={results}
            comparison={comparison}
            isComparing={isComparing}
            onRunComparison={(solver) => void handleRunComparison(solver)}
          />
        )}
      </main>
    </div>
  );
}
