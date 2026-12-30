import { RECORDED_ACCURACY } from "../data/recordedAccuracy";
import { RECORDED_BENCHMARKS } from "../data/recordedBenchmarks";
import { formatIntEn, formatLargestError } from "../utils/formatting";

type ParallelRow = (typeof RECORDED_BENCHMARKS.parallel)[number];

const MODE_LABELS: Record<string, { label: string; kind: string }> = {
  seq_cpu: { label: "Sequential CPU", kind: "baseline, 1 P-core" },
  thread_cpu_w8_pcore: { label: "Threads × 8", kind: "CPU threads, P-cores" },
  thread_cpu_w16: { label: "Threads × 16", kind: "CPU threads" },
  mp_cpu_w4: { label: "Processes × 4", kind: "CPU multiprocessing" },
  mp_cpu_w8: { label: "Processes × 8", kind: "CPU multiprocessing" },
  cuda_gpu: { label: "CUDA GPU", kind: "batched on GPU" },
  train_seq_cpu: { label: "Sequential CPU", kind: "baseline, 1 P-core" },
  train_ddp_cpu_w4: { label: "DDP × 4", kind: "sample-parallel (Gloo)" },
  train_ddp_cpu_w8: { label: "DDP × 8", kind: "sample-parallel (Gloo)" },
  train_cuda_gpu: { label: "CUDA GPU", kind: "single GPU" },
};

const fmtS = (s: number): string => (s < 0.1 ? `${(s * 1000).toFixed(1)} ms` : `${s.toFixed(s < 10 ? 3 : 2)} s`);
const fmtX = (x: number): string => `${x.toFixed(2)}×`;
const fmtPct = (v: number, digits = 3): string => `${(v * 100).toFixed(digits)}%`;
const fmtRecorded = (v: number | null, unit: string): string => (v === null ? "not recorded" : `${formatIntEn(v)}${unit}`);

const SOLVER_LABELS = {
  direct_cpu: "Direct solver (Crank–Nicolson)",
  direct_cpu_same_error: "Direct solver, coarser grid",
  pinn_gpu: "Trained network on GPU",
  pinn_cpu: "Trained network on CPU",
} as const;

function SolverChoice() {
  const { cases, environment: env, started_utc, warm_rounds } = RECORDED_BENCHMARKS.solver_comparison;
  const training = cases.map((c) => c.training_s);
  return (
    <section aria-labelledby="solver-choice-heading">
      <h3 id="solver-choice-heading" className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
        Which solver should I use?
      </h3>
      <p className="mt-1 max-w-4xl text-xs leading-relaxed" style={{ color: "var(--text-primary)" }}>
        <strong>Use the direct solver.</strong> It needs no training and had the lower error in all five cases below. Each network answers one fixed problem: a new material, size or boundary value means training again, which took{" "}
        {Math.min(...training).toFixed(0)} to {Math.max(...training).toFixed(0)} s for these five.
      </p>
      <p className="mt-1 max-w-4xl text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
        After that training, a trained network on the GPU was quicker at filling the same grid; on the CPU it was slower than the
        direct solver in the 2D cases. That comparison favours the network, because the direct solver is far more accurate on this
        grid. On a coarser grid, with an average error no larger than the network&apos;s, the direct solver was quicker than the GPU network in both
        2D cases and slower in the three 1D cases.
      </p>
      <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Solver comparison table (scrolls horizontally)">
        <table className="stack-table mt-2 w-full text-left text-xs lg:min-w-[900px]">
          <thead>
            <tr className="border-b text-xs" style={{ borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}>
              <th scope="col" className="py-1.5 pr-3">Case · grid</th>
              <th scope="col" className="py-1.5 pr-3">Method</th>
              <th scope="col" className="py-1.5 pr-3 text-right">Time, median [range]</th>
              <th scope="col" className="py-1.5 pr-3 text-right">Rel. L2 (ΔT)</th>
              <th scope="col" className="py-1.5 pr-3 text-right">Largest error</th>
              <th scope="col" className="py-1.5 pr-3">Ran on</th>
              <th scope="col" className="py-1.5 text-right">Training first</th>
            </tr>
          </thead>
          <tbody className="mono-num">
            {cases.flatMap((c) =>
              (["direct_cpu", "direct_cpu_same_error", "pinn_gpu", "pinn_cpu"] as const).map((method, i) => {
                const m = c.methods[method];
                const { nx, ny, nt } = c.grid;
                return (
                  <tr
                    key={c.case_id + method}
                    className={i === 0 ? "border-t" : ""}
                    style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
                  >
                    <td className="py-1.5 pr-3">
                      {i === 0 && (
                        <>
                          <span className="font-semibold" style={{ color: "var(--text-primary)" }}>
                            {c.case_id}
                          </span>{" "}
                          <span style={{ color: "var(--text-muted)" }}>
                            {nx}
                            {ny === null ? "" : ` × ${ny}`} points, {nt} times
                          </span>
                        </>
                      )}
                    </td>
                    <td className="py-1.5 pr-3" style={{ color: "var(--text-primary)" }}>{SOLVER_LABELS[method]}</td>
                    <td data-label="Time, median [range]" className="py-1.5 pr-3 text-right">
                      {fmtS(m.median_s)}{" "}
                      <span className="text-xs" style={{ color: "var(--text-muted)" }}>
                        [{fmtS(m.min_s)}–{fmtS(m.max_s)}]
                      </span>
                    </td>
                    <td data-label="Rel. L2 (ΔT)" className="py-1.5 pr-3 text-right">{fmtPct(m.relative_l2_delta_t, 4)}</td>
                    <td data-label="Largest error" className="py-1.5 pr-3 text-right">
                      {m.l_inf.toPrecision(3)}
                      {RECORDED_ACCURACY[c.case_id]?.units === "K" ? " K" : ""}
                    </td>
                    <td data-label="Ran on" className="py-1.5 pr-3">{method === "pinn_gpu" ? env.gpu_name : env.cpu_name}</td>
                    <td data-label="Training first" className="py-1.5 text-right">{method.startsWith("direct") ? "none" : `${c.training_s.toFixed(0)} s`}</td>
                  </tr>
                );
              }),
            )}
          </tbody>
        </table>
      </div>
      <p className="mt-1.5 max-w-4xl text-xs leading-relaxed" style={{ color: "var(--text-muted)" }}>
        Times and errors come from one run on one laptop on {started_utc.slice(0, 10)}: {warm_rounds} rounds after a warm-up,
        methods taking turns, PyTorch {env.torch} with {env.torch_cpu_threads} CPU threads, SciPy {env.scipy}
        {env.on_ac_power ? ", on AC power" : ""}. Time runs from the loaded problem or network to the full temperature field in
        memory; it excludes loading and training. Training times are from the earlier run that made each network. Errors are
        against the closed-form solution; Case-2B has none, so both methods are compared with the direct solver on a grid twice
        as fine. The coarser direct solve is the coarsest tried whose average error is no larger than the network&apos;s, filled in to the full grid. This grid has more time steps than the one behind the case cards, so average errors can differ from theirs.
      </p>
    </section>
  );
}

function ParallelTable({ title, scope, rows }: { title: string; scope: string; rows: ParallelRow[] }) {
  const cases = [...new Set(rows.map((r) => r.case_id))];
  return (
    <div className="overflow-x-auto" tabIndex={0} role="region" aria-label={`${title} (scrolls horizontally)`}>
      <h3 className="text-xs font-semibold" style={{ color: "var(--text-primary)" }}>
        {title}
      </h3>
      <p className="mt-0.5 text-xs leading-relaxed" style={{ color: "var(--text-muted)" }}>
        {scope}
      </p>
      <table className="stack-table mt-2 w-full text-left text-xs lg:min-w-[1000px]">
        <thead>
          <tr className="border-b text-xs" style={{ borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}>
            <th scope="col" className="py-1.5 pr-3">Case · workload</th>
            <th scope="col" className="py-1.5 pr-3">Backend</th>
            <th scope="col" className="py-1.5 pr-3 text-right">Compute (median)</th>
            <th scope="col" className="py-1.5 pr-3 text-right">Speedup [95% CI]</th>
            <th scope="col" className="py-1.5 pr-3 text-right">End-to-end speedup</th>
            <th scope="col" className="py-1.5 pr-3 text-right">Rel. L2 (ΔT)</th>
            <th scope="col" className="py-1.5 pr-3 text-right">CPU (mean)</th>
            <th scope="col" className="py-1.5 pr-3 text-right">GPU (mean)</th>
            <th scope="col" className="py-1.5 pr-3 text-right">Peak RAM</th>
            <th scope="col" className="py-1.5 text-right">Peak GPU memory</th>
          </tr>
        </thead>
        <tbody className="mono-num">
          {cases.flatMap((c) =>
            rows
              .filter((r) => r.case_id === c)
              .map((r, i) => {
                const mode = MODE_LABELS[r.mode] ?? { label: r.mode, kind: "" };
                const workload =
                  r.category === "training"
                    ? `${r.workload_steps} Adam steps · ${formatIntEn(r.n_points)} pts/step`
                    : `${formatIntEn(r.n_points)} grid points`; // workload_steps here is the warm-sample count, stated in the header
                return (
                  <tr
                    key={r.mode + r.case_id}
                    className={i === 0 ? "border-t" : ""}
                    style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
                  >
                    <td className="py-1.5 pr-3">
                      {i === 0 && (
                        <>
                          <span className="font-semibold" style={{ color: "var(--text-primary)" }}>
                            {r.case_id}
                          </span>{" "}
                          <span style={{ color: "var(--text-muted)" }}>{r.model_type} · {workload}</span>
                        </>
                      )}
                    </td>
                    <td className="py-1.5 pr-3" title={r.notes}>
                      <span style={{ color: "var(--text-primary)" }}>{mode.label}</span>{" "}
                      <span className="text-xs" style={{ color: "var(--text-muted)" }}>
                        {mode.kind}
                      </span>
                    </td>
                    <td data-label="Compute (median)" className="py-1.5 pr-3 text-right">{fmtS(r.compute_median_s)}</td>
                    <td data-label="Speedup [95% CI]" className="py-1.5 pr-3 text-right">
                      <span className="font-semibold" style={{ color: "var(--text-primary)" }}>
                        {fmtX(r.speedup_compute)}
                      </span>{" "}
                      <span className="text-xs" style={{ color: "var(--text-muted)" }}>
                        [{r.speedup_ci95[0].toFixed(2)}–{r.speedup_ci95[1].toFixed(2)}]
                      </span>
                    </td>
                    <td data-label="End-to-end speedup" className="py-1.5 pr-3 text-right">{fmtX(r.speedup_e2e)}</td>
                    <td data-label="Rel. L2 (ΔT)" className="py-1.5 pr-3 text-right">{fmtPct(r.relative_l2_delta_t)}</td>
                    <td data-label="CPU (mean)" className="py-1.5 pr-3 text-right">{fmtRecorded(r.cpu_util_pct_mean, "%")}</td>
                    <td data-label="GPU (mean)" className="py-1.5 pr-3 text-right">{fmtRecorded(r.gpu_util_pct_mean, "%")}</td>
                    <td data-label="Peak RAM" className="py-1.5 pr-3 text-right">{fmtRecorded(r.peak_ram_rss_mb, " MB")}</td>
                    <td data-label="Peak GPU memory" className="py-1.5 text-right">{fmtRecorded(r.peak_vram_allocated_mb, " MB")}</td>
                  </tr>
                );
              }),
          )}
        </tbody>
      </table>
    </div>
  );
}

export function RecordedBenchmarks() {
  const { environment: env, parallel, domain_decomposition: dd, sources } = RECORDED_BENCHMARKS;
  const metrics = [
    ["Rel. L2 (ΔT), lower is better", "rel_l2_delta_t", (m: { mean: number; std: number }) => `${fmtPct(m.mean)} ± ${fmtPct(m.std)}`],
    ["Training time", "training_time_s", (m: { mean: number; std: number }) => `${m.mean.toFixed(2)} ± ${m.std.toFixed(2)} s`],
    ["Inference, 101×101 grid (end-to-end)", "inference_time_s", (m: { mean: number; std: number }) => `${(m.mean * 1000).toFixed(2)} ± ${(m.std * 1000).toFixed(2)} ms`],
    ["Max energy imbalance ε_E", "max_energy_imbalance", (m: { mean: number; std: number }) => `${fmtPct(m.mean)} ± ${fmtPct(m.std)}`],
  ] as const;

  return (
    <section
      aria-labelledby="recorded-bench-heading"
      className="rounded-lg border p-5"
      style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}
    >
      <h2 id="recorded-bench-heading" className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
        Recorded benchmarks
      </h2>
      <p className="mt-1 max-w-4xl text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
        Controlled offline runs, not re-measured in your browser. Hardware: {env.gpu_name}, {env.physical_cores} physical /{" "}
        {env.logical_cores} logical CPU cores, PyTorch {env.torch}, {env.dtype}, TF32 off{env.on_ac_power ? ", on AC power" : ""}. Each row is the median
        of 5 warm samples; speedup is against the sequential CPU row of the same case. <em>Compute</em> excludes process start-up
        and model load; <em>end-to-end</em> includes them. CPU use counts 100% per logical core, and a run of a few
        milliseconds can read 0%. &quot;Not recorded&quot; means the run did not measure that value.
      </p>

      <div className="mt-4 space-y-5">
        <SolverChoice />
        <ParallelTable
          title="Inference: parallel prediction of a trained PINN"
          scope={`The same checkpoint evaluated on a large grid by different backends; Rel. L2 shows the backends agree. Case-1A was timed with its previous network; the current one has a lower error (its largest is ${formatLargestError("Case-1A")}). Case-2B's Rel. L2 here was measured against the less exact reference used until 28 December 2026.`}
          rows={parallel.filter((r) => r.category === "prediction")}
        />
        <ParallelTable
          title="Training: data-parallel PINN training"
          scope="DDP splits collocation samples across processes that each hold a full copy of the network and average gradients (sample parallelism). It does not split the spatial domain. Each run trains from the same initialisation for a short fixed budget, so Rel. L2 checks that all backends learn alike; it is not the accuracy of the canonical checkpoints."
          rows={parallel.filter((r) => r.category === "training")}
        />

        <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Spatial domain decomposition comparison (scrolls horizontally)">
          <h3 className="text-xs font-semibold" style={{ color: "var(--text-primary)" }}>
            Spatial domain decomposition (experimental, not used in production)
          </h3>
          <p className="mt-0.5 text-xs leading-relaxed" style={{ color: "var(--text-muted)" }}>
            {dd.case_id}, 1D: an XPINN/cPINN with {dd.xpinn.n_subdomains} subdomains, each with its own network, coupled by
            temperature, heat-flux and residual continuity at the interface, trained in one process on one GPU. Compared with a
            single-domain HeatPINN of similar size under the same budget ({dd.protocol.adam_steps} Adam +{" "}
            {dd.protocol.lbfgs_max_iter} L-BFGS steps, float64), mean ± std over {dd.xpinn.seeds} seeds.
          </p>
          <table className="stack-table mt-2 w-full text-left text-xs lg:min-w-[560px]">
            <thead>
              <tr className="border-b text-xs" style={{ borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}>
                <th scope="col" className="py-1.5 pr-3">Metric</th>
                <th scope="col" className="py-1.5 pr-3 text-right">
                  XPINN/cPINN ({formatIntEn(dd.xpinn.params)} params)
                </th>
                <th scope="col" className="py-1.5 text-right">
                  Single-domain HeatPINN ({formatIntEn(dd.single_domain.params)} params)
                </th>
              </tr>
            </thead>
            <tbody className="mono-num">
              {metrics.map(([label, key, fmt]) => (
                <tr key={key} className="border-t" style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}>
                  <td className="py-1.5 pr-3">{label}</td>
                  <td data-label="XPINN/cPINN" className="py-1.5 pr-3 text-right">{fmt(dd.xpinn[key])}</td>
                  <td data-label="Single-domain HeatPINN" className="py-1.5 text-right">{fmt(dd.single_domain[key])}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-1.5 text-xs leading-relaxed" style={{ color: "var(--text-muted)" }}>
            On this smooth single-material case the single-domain model has the lower error and trains and infers faster; the
            XPINN shows a lower peak energy imbalance at this budget. Production keeps HeatPINN.
          </p>
        </div>
      </div>

      <p className="mt-4 break-all text-xs" style={{ color: "var(--text-muted)" }}>
        Sources: <span className="mono-id">{sources.parallel.path}</span> (SHA-256 {sources.parallel.sha256.slice(0, 12)}…),{" "}
        <span className="mono-id">{sources.solver_comparison.path}</span> (SHA-256 {sources.solver_comparison.sha256.slice(0, 12)}…),{" "}
        <span className="mono-id">{sources.domain_decomposition.path}</span> (SHA-256 {sources.domain_decomposition.sha256.slice(0, 12)}…)
      </p>
    </section>
  );
}
