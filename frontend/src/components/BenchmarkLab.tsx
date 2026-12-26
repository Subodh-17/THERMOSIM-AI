import { Download, Gauge, Play, Square } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { ApiClientError, apiClient } from "../api/client";
import type {
  CaseSummaryResponse,
  HealthResponse,
  ParallelBackend,
  RecentRunSummary,
  SimulationResultsResponse,
  SimulationStatusResponse,
  SystemInfoResponse,
  ThemeMode,
} from "../types/api";
import { downloadBlob } from "../utils/csvExport";
import { computePairwiseParity } from "../utils/fieldAnalytics";
import { executionModeLabel, formatIntEn, formatScientific } from "../utils/formatting";
import { getPlotlyPalette } from "../utils/theme";
import { PanelErrorBoundary } from "./PanelErrorBoundary";
import { PlotlyChart } from "./PlotlyChart";
import { RecordedBenchmarks } from "./RecordedBenchmarks";
import { RunBlockedNotice } from "./RunBlockedNotice";

export interface BenchmarkJobContext {
  caseId: string;
  parallelBackend: ParallelBackend;
  device: "cpu" | "cuda";
  nx: number;
  ny: number | null;
  nt: number;
}

interface BenchmarkLabProps {
  cases: CaseSummaryResponse[];
  health: HealthResponse | null;
  systemInfo: SystemInfoResponse | null;
  recentRuns: RecentRunSummary[];
  theme: ThemeMode;
  /** Why a new run cannot start, or null/undefined when it can. */
  runBlocked?: string | null;
  onBenchmarkStart?: () => void;
  onBenchmarkJobUpdate?: (status: SimulationStatusResponse, context: BenchmarkJobContext) => void;
  onBenchmarkJobResult?: (result: SimulationResultsResponse) => void;
  onBenchmarkSuiteDone?: () => void;
}

interface BenchmarkMeasurement {
  backend: ParallelBackend;
  label: string;
  device: string;
  simulation_id: string;
  total_elapsed_s: number;
  inference_compute_s: number;
  model_load_elapsed_s: number;
  energy_audit_elapsed_s: number;
  speedup_vs_seq: number | null;
  rel_l2_vs_seq: number | null;
  l_inf_vs_seq: number | null;
  temp_unit: string;
}

interface BenchRunSnapshot {
  caseId: string;
  gridSpec: { nx: number; ny: number | null; nt: number };
  totalPoints: number;
  measurements: BenchmarkMeasurement[];
}

export function BenchmarkLab({
  cases,
  health,
  systemInfo,
  recentRuns,
  theme,
  runBlocked = null,
  onBenchmarkStart,
  onBenchmarkJobUpdate,
  onBenchmarkJobResult,
  onBenchmarkSuiteDone,
}: BenchmarkLabProps) {
  const pinnCases = useMemo(() => cases.filter((c) => c.checkpoint_available), [cases]);
  const [selectedCaseId, setSelectedCaseId] = useState<string>("Case-1A");
  const [gridPreset, setGridPreset] = useState<"standard" | "dense">("standard");
  const [isRunning, setIsRunning] = useState(false);
  const [progressText, setProgressText] = useState<string | null>(null);
  const [errorText, setErrorText] = useState<string | null>(null);
  const [benchRun, setBenchRun] = useState<BenchRunSnapshot | null>(null);

  const genRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);
  const activeSimRef = useRef<string | null>(null);
  const activeContextRef = useRef<BenchmarkJobContext | null>(null);
  const onJobUpdateRef = useRef(onBenchmarkJobUpdate);
  onJobUpdateRef.current = onBenchmarkJobUpdate;
  const onSuiteDoneRef = useRef(onBenchmarkSuiteDone);
  onSuiteDoneRef.current = onBenchmarkSuiteDone;

  useEffect(() => {
    if (pinnCases.length > 0 && !pinnCases.some((c) => c.case_id === selectedCaseId)) {
      setSelectedCaseId(pinnCases[0].case_id);
    }
  }, [pinnCases, selectedCaseId]);

  useEffect(() => {
    return () => {
      genRef.current += 1;
      abortRef.current?.abort();
      if (activeSimRef.current) {
        const sid = activeSimRef.current;
        const ctx = activeContextRef.current;
        activeSimRef.current = null;
        activeContextRef.current = null;
        void apiClient
          .cancelSimulation(sid)
          .then((cancelled) => {
            if (ctx) onJobUpdateRef.current?.(cancelled, ctx);
          })
          .catch(() => undefined)
          .finally(() => {
            onSuiteDoneRef.current?.();
          });
      }
    };
  }, []);

  const selectedCase = pinnCases.find((c) => c.case_id === selectedCaseId) ?? pinnCases[0] ?? null;
  const is2D = selectedCase?.dimension === 2;
  const gridSpec = useMemo(() => {
    if (!is2D) {
      return gridPreset === "dense" ? { nx: 201, ny: null, nt: 201 } : { nx: 101, ny: null, nt: 101 };
    }
    return gridPreset === "dense" ? { nx: 75, ny: 75, nt: 31 } : { nx: 51, ny: 51, nt: 21 };
  }, [is2D, gridPreset]);

  const totalPoints = gridSpec.nx * (gridSpec.ny ?? 1) * gridSpec.nt;

  const stopBenchmark = async () => {
    genRef.current += 1;
    abortRef.current?.abort();
    const sid = activeSimRef.current;
    const ctx = activeContextRef.current;
    activeSimRef.current = null;
    activeContextRef.current = null;
    setIsRunning(false);
    setProgressText("Benchmark stopped by user.");
    if (sid) {
      const cancelled = await apiClient.cancelSimulation(sid).catch(() => null);
      if (cancelled && ctx) {
        onBenchmarkJobUpdate?.(cancelled, ctx);
      }
      onBenchmarkSuiteDone?.();
    }
  };

  const pollUntilComplete = async (
    simId: string,
    myGen: number,
    signal: AbortSignal,
    ctx: BenchmarkJobContext,
  ): Promise<SimulationResultsResponse> => {
    while (true) {
      if (genRef.current !== myGen || signal.aborted) {
        throw new ApiClientError(0, "request_aborted", "Benchmark aborted.");
      }
      const st = await apiClient.getSimulationStatus(simId, { signal });
      onBenchmarkJobUpdate?.(st, ctx);
      if (st.status === "completed") {
        // Request un-downsampled full grid in lossless float64 binary for exact parity verification
        const res = await apiClient.getSimulationResults(simId, {
          autoDownsample: false,
          encoding: "binary",
          dtype: "float64",
          signal,
        });
        onBenchmarkJobResult?.(res);
        return res;
      }

      if (st.status === "failed" || st.status === "cancelled") {
        throw new Error(st.error ? `${st.error.code}: ${st.error.message}` : `Job ${simId} ended as ${st.status}`);
      }
      await new Promise<void>((res) => {
        if (signal.aborted) {
          res();
          return;
        }
        const onAbort = () => {
          window.clearTimeout(timer);
          res();
        };
        const timer = window.setTimeout(() => {
          signal.removeEventListener("abort", onAbort);
          res();
        }, 150);
        signal.addEventListener("abort", onAbort, { once: true });
      });
    }
  };

  const runLiveSuite = async () => {
    if (!selectedCase || isRunning) return;
    const liveHealth = await apiClient.getHealth().catch(() => health);
    if (liveHealth && (liveHealth.active_jobs > 0 || liveHealth.queued_jobs > 0)) {
      setErrorText("Another backend simulation is currently active/queued. Wait for it to finish before benchmarking.");
      return;
    }

    const myGen = ++genRef.current;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    const runCaseId = selectedCase.case_id;
    const runGridSpec = { ...gridSpec };
    const runTotalPoints = totalPoints;

    onBenchmarkStart?.();
    setIsRunning(true);
    setErrorText(null);
    setBenchRun(null);

    const targets: { backend: ParallelBackend; device: "cpu" | "cuda"; label: string }[] = [
      { backend: "seq_cpu", device: "cpu", label: "Sequential CPU (seq_cpu)" },
      { backend: "thread_cpu", device: "cpu", label: "Multi-Threaded CPU (thread_cpu)" },
    ];
    if (systemInfo?.cuda_available) {
      targets.push({ backend: "cuda_gpu", device: "cuda", label: "CUDA Batch GPU (cuda_gpu)" });
    }

    try {
      const collected: BenchmarkMeasurement[] = [];
      let baselineResult: SimulationResultsResponse | null = null;

      // Strict sequential dispatch so in-process CPU affinity / torch threads never contend
      for (const target of targets) {
        if (genRef.current !== myGen || controller.signal.aborted) return;
        setProgressText(`Running ${target.label} on ${runCaseId} (${runGridSpec.nx}${is2D ? `x${runGridSpec.ny}` : ""}x${runGridSpec.nt})...`);
        const submitted = await apiClient.runSimulation(
          {
            case_id: runCaseId,
            execution_mode: "pinn_pretrained",
            device: target.device,
            parallel_backend: target.backend,
            reference_solver: "auto",
            nx: runGridSpec.nx,
            ny: runGridSpec.ny,
            nt: runGridSpec.nt,
            wait_for_completion: false,
          },
          { signal: controller.signal },
        );
        if (genRef.current !== myGen || controller.signal.aborted) {
          void apiClient.cancelSimulation(submitted.simulation_id).catch(() => undefined);
          return;
        }
        const jobCtx: BenchmarkJobContext = {
          caseId: runCaseId,
          parallelBackend: target.backend,
          device: target.device,
          nx: runGridSpec.nx,
          ny: runGridSpec.ny,
          nt: runGridSpec.nt,
        };
        activeSimRef.current = submitted.simulation_id;
        activeContextRef.current = jobCtx;
        onBenchmarkJobUpdate?.(submitted, jobCtx);
        const res = await pollUntilComplete(submitted.simulation_id, myGen, controller.signal, jobCtx);
        activeSimRef.current = null;
        activeContextRef.current = null;

        if (!baselineResult) {
          baselineResult = res;
        }
        const tSolve = Math.max(0.0001, res.execution_timing.inference_or_solve_elapsed_s - res.execution_timing.model_load_elapsed_s);
        const baseSolve = baselineResult
          ? Math.max(0.0001, baselineResult.execution_timing.inference_or_solve_elapsed_s - baselineResult.execution_timing.model_load_elapsed_s)
          : tSolve;
        const parity =
          target.backend === "seq_cpu" || !baselineResult
            ? { relL2: 0, lInf: 0 }
            : computePairwiseParity(
                res.temperature_field.packed ?? res.temperature_field.data,
                baselineResult.temperature_field.packed ?? baselineResult.temperature_field.data,
              );

        const row: BenchmarkMeasurement = {
          backend: target.backend,
          label: target.label,
          device: res.metadata.compute_device,
          simulation_id: res.simulation_id,
          total_elapsed_s: res.execution_timing.total_elapsed_s,
          inference_compute_s: tSolve,
          model_load_elapsed_s: res.execution_timing.model_load_elapsed_s,
          energy_audit_elapsed_s: res.execution_timing.energy_audit_elapsed_s,
          speedup_vs_seq: target.backend === "seq_cpu" ? 1.0 : baseSolve / tSolve,
          rel_l2_vs_seq: target.backend === "seq_cpu" ? null : parity.relL2,
          l_inf_vs_seq: target.backend === "seq_cpu" ? null : parity.lInf,
          temp_unit: res.coordinates.units.temperature,
        };
        collected.push(row);
        setBenchRun({
          caseId: runCaseId,
          gridSpec: runGridSpec,
          totalPoints: runTotalPoints,
          measurements: [...collected],
        });
      }

      setProgressText(`Completed live comparison across ${collected.length} backends (${formatIntEn(runTotalPoints)} points each).`);
    } catch (err) {
      if (err instanceof ApiClientError && err.code === "request_aborted") return;
      if (genRef.current !== myGen) return;
      setErrorText(err instanceof Error ? err.message : "Live benchmark run failed.");
      setProgressText(null);
    } finally {
      if (genRef.current === myGen) {
        activeSimRef.current = null;
        activeContextRef.current = null;
        setIsRunning(false);
        onBenchmarkSuiteDone?.();
      }
    }
  };

  const sessionParallelRuns = useMemo(
    () => recentRuns.filter((r) => r.status === "completed" && r.execution_time_s !== null),
    [recentRuns],
  );

  const palette = getPlotlyPalette(theme);
  const cardStyle = { backgroundColor: "var(--bg-surface)", borderColor: "var(--border-subtle)" };
  const inputStyle = { backgroundColor: "var(--bg-input)", borderColor: "var(--border-strong)", color: "var(--text-primary)" };

  return (
    <div className="space-y-5">
      <section aria-labelledby="bench-heading" className="rounded-lg border p-5" style={cardStyle}>
        <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
          <div>
            <div className="flex items-center gap-2">
              <Gauge className="h-4 w-4" style={{ color: "var(--accent-fg)" }} aria-hidden="true" />
              <h1 id="bench-heading" className="text-base font-semibold" style={{ color: "var(--text-primary)" }}>
                Live Inference Benchmark (this session)
              </h1>
            </div>
            <p className="mt-1 max-w-3xl text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
              Runs PINN grid evaluations sequentially across{" "}
              <span className="mono-num">seq_cpu</span>, <span className="mono-num">thread_cpu</span>, and{" "}
              <span className="mono-num">cuda_gpu</span> and checks full-grid numerical parity against sequential CPU
              execution.
            </p>
          </div>

          <div className="flex flex-wrap items-end gap-3">
            <div>
              <label htmlFor="bench-case" className="block text-[11px]" style={{ color: "var(--text-muted)" }}>
                PINN Case
              </label>
              <select
                id="bench-case"
                disabled={isRunning || pinnCases.length === 0}
                value={selectedCaseId}
                onChange={(e) => {
                  setSelectedCaseId(e.target.value);
                  setBenchRun(null);
                  setProgressText(null);
                }}
                className="mono-num mt-1 rounded border px-2.5 py-1.5 text-xs"
                style={inputStyle}
              >
                {pinnCases.map((c) => (
                  <option key={c.case_id} value={c.case_id}>
                    {c.case_id} ({c.dimension}D)
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="bench-grid" className="block text-[11px]" style={{ color: "var(--text-muted)" }}>
                Grid Density
              </label>
              <select
                id="bench-grid"
                disabled={isRunning}
                value={gridPreset}
                onChange={(e) => {
                  setGridPreset(e.target.value as "standard" | "dense");
                  setBenchRun(null);
                  setProgressText(null);
                }}
                className="mono-num mt-1 rounded border px-2.5 py-1.5 text-xs"
                style={inputStyle}
              >
                <option value="standard">Standard ({formatIntEn(is2D ? 51 * 51 * 21 : 101 * 101)} pts)</option>
                <option value="dense">Dense ({formatIntEn(is2D ? 75 * 75 * 31 : 201 * 201)} pts)</option>
              </select>
            </div>

            {isRunning ? (
              <button
                type="button"
                onClick={() => void stopBenchmark()}
                className="inline-flex items-center gap-1.5 rounded border px-3.5 py-1.5 text-xs font-medium"
                style={{ backgroundColor: "var(--fail-bg)", borderColor: "var(--fail-border)", color: "var(--fail-fg)" }}
              >
                <Square className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Stop Benchmark</span>
              </button>
            ) : (
              <button
                type="button"
                disabled={!health || pinnCases.length === 0 || runBlocked !== null}
                aria-describedby={runBlocked ? "benchmark-run-blocked" : undefined}
                onClick={() => void runLiveSuite()}
                className="btn-primary inline-flex items-center gap-1.5 rounded px-3.5 py-1.5 text-xs font-medium"
              >
                <Play className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Run Live Benchmark</span>
              </button>
            )}
          </div>
        </div>

        {runBlocked && (
          <div className="mt-3">
            <RunBlockedNotice id="benchmark-run-blocked" reason={runBlocked} />
          </div>
        )}

        <div
          className="mt-3 rounded border px-3 py-2 text-[11px]"
          style={{
            backgroundColor: "var(--bg-subtle)",
            borderColor: "var(--border-subtle)",
            color: "var(--text-muted)",
          }}
        >
          Note: The first run warms <span className="mono-num">CheckpointCache</span> (shown separately as{" "}
          <span className="mono-num">model_load_elapsed_s</span>). Speedup compares{" "}
          <span className="mono-num">inference_solve − model_load</span>; DDP training and hardware CPU%/GPU%
          utilization telemetry run via <span className="mono-num">thermosim.parallel</span> CLI (not exposed by{" "}
          <span className="mono-num">/results</span>).
        </div>

        {progressText && (
          <div
            role="status"
            aria-live="polite"
            className="mt-3 rounded border px-3 py-2 text-xs"
            style={{
              backgroundColor: "var(--info-bg)",
              borderColor: "var(--info-border)",
              color: "var(--info-fg)",
            }}
          >
            {progressText}
          </div>
        )}

        {errorText && (
          <div
            role="alert"
            className="mt-3 rounded border px-3 py-2 text-xs"
            style={{
              backgroundColor: "var(--fail-bg)",
              borderColor: "var(--fail-border)",
              color: "var(--fail-fg)",
            }}
          >
            {errorText}
          </div>
        )}
      </section>

      {!benchRun || benchRun.measurements.length === 0 ? (
        <div
          className="rounded-lg border border-dashed px-4 py-10 text-center text-xs"
          style={{
            backgroundColor: "var(--bg-surface)",
            borderColor: "var(--border-strong)",
            color: "var(--text-muted)",
          }}
        >
          {runBlocked ? (
            "No live benchmark in this session. Recorded results are below."
          ) : (
            <>
              Click <strong>Run Live Benchmark</strong> to measure actual execution time, compute speedup vs{" "}
              <span className="mono-num">seq_cpu</span>, and full-grid numerical parity across available hardware backends.
            </>
          )}
        </div>
      ) : (
        <div className="space-y-4">
          <div className="flex justify-end">
            <button
              type="button"
              onClick={() =>
                downloadBlob(
                  `thermosim_benchmark_${benchRun.caseId}.json`,
                  JSON.stringify(
                    { case_id: benchRun.caseId, grid: benchRun.gridSpec, measurements: benchRun.measurements },
                    null,
                    2,
                  ),
                  "application/json",
                )
              }
              className="inline-flex items-center gap-1.5 rounded border px-3 py-1.5 text-xs font-medium"
              style={{
                backgroundColor: "var(--bg-surface)",
                borderColor: "var(--border-strong)",
                color: "var(--text-primary)",
              }}
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Export Benchmark JSON</span>
            </button>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-lg border p-3" style={cardStyle}>
              <PanelErrorBoundary title="Benchmark Timing Chart" resetKey={`${benchRun.caseId}-${theme}-${benchRun.measurements.length}`}>
                <PlotlyChart
                  testId="benchmark-timing-chart"
                  theme={theme}
                  data={[
                    {
                      type: "bar",
                      name: "Inference Compute [s]",
                      x: benchRun.measurements.map((m) => m.backend),
                      y: benchRun.measurements.map((m) => m.inference_compute_s),
                      marker: { color: palette.linePrimary },
                    },
                    {
                      type: "bar",
                      name: "Total Elapsed (incl. Energy Audit) [s]",
                      x: benchRun.measurements.map((m) => m.backend),
                      y: benchRun.measurements.map((m) => m.total_elapsed_s),
                      marker: { color: palette.lineRef },
                    },
                  ]}
                  layout={{
                    title: { text: `Backend Execution Time — ${benchRun.caseId}`, font: { size: 13 } },
                    barmode: "group",
                    xaxis: { title: { text: "Backend" } },
                    yaxis: { title: { text: "Time [s]" } },
                    legend: { orientation: "h", y: -0.22 },
                  }}
                />
              </PanelErrorBoundary>
            </div>

            <div className="rounded-lg border p-3" style={cardStyle}>
              <PanelErrorBoundary title="Benchmark Speedup Chart" resetKey={`${benchRun.caseId}-${theme}-${benchRun.measurements.length}`}>
                <PlotlyChart
                  testId="benchmark-speedup-chart"
                  theme={theme}
                  data={[
                    {
                      type: "bar",
                      name: "Compute Speedup vs seq_cpu (x)",
                      x: benchRun.measurements.map((m) => m.backend),
                      y: benchRun.measurements.map((m) => m.speedup_vs_seq ?? 1),
                      marker: { color: palette.lineEnergy },
                    },
                  ]}
                  layout={{
                    title: { text: "Measured Inference Speedup (Higher = Faster)", x: 0.02, xanchor: "left", font: { size: 13 } },
                    xaxis: { title: { text: "Backend" } },
                    yaxis: { title: { text: "Speedup (×)" } },
                    margin: { t: 48, r: 20, b: 56, l: 56 },
                  }}
                />
              </PanelErrorBoundary>
            </div>
          </div>

          <div className="overflow-x-auto rounded-lg border p-4" style={cardStyle}>
            <h2 className="mb-3 text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
              Measured Execution &amp; Parity Table ({formatIntEn(benchRun.totalPoints)} pts)
            </h2>
            {/* R1-UI-1: frame live numbers against the README's offline figure instead of letting them contradict it. */}
            <p className="-mt-1 mb-3 text-xs leading-relaxed" style={{ color: "var(--text-muted)" }}>
              One cold-start run per backend on this grid. At this size, fixed costs (CUDA launch and host–device
              transfer, thread and process start-up) can outweigh the parallel gain, so speedups below 1× are real
              measurements, not errors. The README&apos;s 84.06× CUDA figure comes from a separate
              1,000,000-point offline benchmark against one CPU core (11.4× against 16 threads) and is not comparable to
              these small grids.
            </p>
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b text-[11px] uppercase" style={{ borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}>
                  <th className="py-2 pr-3">Backend</th>
                  <th className="py-2 pr-3">Sim ID</th>
                  <th className="py-2 pr-3">Inference Compute</th>
                  <th className="py-2 pr-3">Model Load</th>
                  <th className="py-2 pr-3">Energy Audit</th>
                  <th className="py-2 pr-3">Total Elapsed</th>
                  <th className="py-2 pr-3">Speedup</th>
                  <th className="py-2 pr-3">Rel L2 vs seq_cpu</th>
                  <th className="py-2">Max |ΔT| vs seq_cpu</th>
                </tr>
              </thead>
              <tbody className="mono-num divide-y" style={{ borderColor: "var(--border-subtle)" }}>
                {benchRun.measurements.map((m) => (
                  <tr key={m.simulation_id} style={{ color: "var(--text-secondary)" }}>
                    <td className="py-2 pr-3 font-semibold" style={{ color: "var(--accent-fg)" }}>
                      {m.backend}
                    </td>
                    <td className="py-2 pr-3">{m.simulation_id}</td>
                    <td className="py-2 pr-3">{m.inference_compute_s.toFixed(4)} s</td>
                    <td className="py-2 pr-3">{m.model_load_elapsed_s.toFixed(4)} s</td>
                    <td className="py-2 pr-3">{m.energy_audit_elapsed_s.toFixed(4)} s</td>
                    <td className="py-2 pr-3">{m.total_elapsed_s.toFixed(4)} s</td>
                    <td
                      className="py-2 pr-3 font-semibold"
                      title={
                        m.speedup_vs_seq === null
                          ? "Sequential CPU baseline"
                          : m.speedup_vs_seq < 1
                            ? "Slower than the sequential CPU baseline on this grid"
                            : "Faster than the sequential CPU baseline"
                      }
                      style={{
                        // Colour follows the measured value (R1-UI-2): <1x is a slowdown, not a pass.
                        color:
                          m.speedup_vs_seq === null
                            ? "var(--text-secondary)"
                            : m.speedup_vs_seq < 1
                              ? "var(--warn-fg)"
                              : "var(--pass-fg)",
                      }}
                    >
                      {m.speedup_vs_seq !== null ? `${m.speedup_vs_seq.toFixed(2)}×` : "1.00×"}
                    </td>
                    <td className="py-2 pr-3">
                      {m.rel_l2_vs_seq !== null ? formatScientific(m.rel_l2_vs_seq, 3) : "0 (baseline)"}
                    </td>
                    <td className="py-2">
                      {m.l_inf_vs_seq !== null ? `${formatScientific(m.l_inf_vs_seq, 3)} ${m.temp_unit}` : `0 ${m.temp_unit} (baseline)`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <RecordedBenchmarks />

      {sessionParallelRuns.length > 0 && (
        <section className="rounded-lg border p-4" style={cardStyle}>
          <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
            Completed Workspace Runs Timing Log
          </h2>
          <div className="mt-2 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b text-[11px] uppercase" style={{ borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}>
                  <th className="py-1.5 pr-3">ID</th>
                  <th className="py-1.5 pr-3">Case</th>
                  <th className="py-1.5 pr-3">Mode</th>
                  <th className="py-1.5 pr-3">Backend</th>
                  <th className="py-1.5">Total Time</th>
                </tr>
              </thead>
              <tbody className="mono-num divide-y" style={{ borderColor: "var(--border-subtle)" }}>
                {sessionParallelRuns.map((r) => (
                  <tr key={r.simulation_id} style={{ color: "var(--text-secondary)" }}>
                    <td className="py-1.5 pr-3" style={{ color: "var(--accent-fg)" }}>
                      {r.simulation_id}
                    </td>
                    <td className="py-1.5 pr-3">{r.case_id}</td>
                    <td className="py-1.5 pr-3" title={r.execution_mode}>{executionModeLabel(r.execution_mode)}</td>
                    <td className="py-1.5 pr-3">{r.parallel_backend ?? r.compute_device}</td>
                    <td className="py-1.5">{r.execution_time_s?.toFixed(3)} s</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}

export default BenchmarkLab;
