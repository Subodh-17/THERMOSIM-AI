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

function ParallelTable({ title, scope, rows }: { title: string; scope: string; rows: ParallelRow[] }) {
  const cases = [...new Set(rows.map((r) => r.case_id))];
  return (
    <div className="overflow-x-auto" tabIndex={0} role="region" aria-label={`${title} (scrolls horizontally)`}>
      <h3 className="text-xs font-semibold" style={{ color: "var(--text-primary)" }}>
        {title}
      </h3>
      <p className="mt-0.5 text-[11px] leading-relaxed" style={{ color: "var(--text-muted)" }}>
        {scope}
      </p>
      <table className="mt-2 w-full min-w-[640px] text-left text-xs">
        <thead>
          <tr className="border-b text-[11px] uppercase" style={{ borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}>
            <th scope="col" className="py-1.5 pr-3">Case · workload</th>
            <th scope="col" className="py-1.5 pr-3">Backend</th>
            <th scope="col" className="py-1.5 pr-3 text-right">Compute (median)</th>
            <th scope="col" className="py-1.5 pr-3 text-right">Speedup [95% CI]</th>
            <th scope="col" className="py-1.5 pr-3 text-right">End-to-end speedup</th>
            <th scope="col" className="py-1.5 text-right">Rel. L2 (ΔT)</th>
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
                      <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                        {mode.kind}
                      </span>
                    </td>
                    <td className="py-1.5 pr-3 text-right">{fmtS(r.compute_median_s)}</td>
                    <td className="py-1.5 pr-3 text-right">
                      <span className="font-semibold" style={{ color: "var(--text-primary)" }}>
                        {fmtX(r.speedup_compute)}
                      </span>{" "}
                      <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                        [{r.speedup_ci95[0].toFixed(2)}–{r.speedup_ci95[1].toFixed(2)}]
                      </span>
                    </td>
                    <td className="py-1.5 pr-3 text-right">{fmtX(r.speedup_e2e)}</td>
                    <td className="py-1.5 text-right">{fmtPct(r.relative_l2_delta_t)}</td>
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
        Recorded Benchmark Evidence
      </h2>
      <p className="mt-1 max-w-4xl text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
        Controlled offline runs, not re-measured in your browser. Hardware: {env.gpu_name}, {env.physical_cores} physical /{" "}
        {env.logical_cores} logical CPU cores, PyTorch {env.torch}, {env.dtype}, TF32 off{env.on_ac_power ? ", on AC power" : ""}. Each row is the median
        of 5 warm samples; speedup is against the sequential CPU row of the same case. <em>Compute</em> excludes process start-up
        and model load; <em>end-to-end</em> includes them.
      </p>

      <div className="mt-4 space-y-5">
        <ParallelTable
          title="Inference: parallel prediction of a trained PINN"
          scope={`The same checkpoint evaluated on a large grid by different backends; Rel. L2 shows the backends agree. It is an average: Case-1A's largest recorded error is ${formatLargestError("Case-1A")}.`}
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
          <p className="mt-0.5 text-[11px] leading-relaxed" style={{ color: "var(--text-muted)" }}>
            {dd.case_id}, 1D: an XPINN/cPINN with {dd.xpinn.n_subdomains} subdomains, each with its own network, coupled by
            temperature, heat-flux and residual continuity at the interface, trained in one process on one GPU. Compared with a
            single-domain HeatPINN of similar size under the same budget ({dd.protocol.adam_steps} Adam +{" "}
            {dd.protocol.lbfgs_max_iter} L-BFGS steps, float64), mean ± std over {dd.xpinn.seeds} seeds.
          </p>
          <table className="mt-2 w-full min-w-[560px] text-left text-xs">
            <thead>
              <tr className="border-b text-[11px] uppercase" style={{ borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}>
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
                  <td className="py-1.5 pr-3 text-right">{fmt(dd.xpinn[key])}</td>
                  <td className="py-1.5 text-right">{fmt(dd.single_domain[key])}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-1.5 text-[11px] leading-relaxed" style={{ color: "var(--text-muted)" }}>
            On this smooth single-material case the single-domain model has the lower error and trains and infers faster; the
            XPINN shows a lower peak energy imbalance at this budget. Production keeps the canonical HeatPINN.
          </p>
        </div>
      </div>

      <p className="mt-4 break-all text-[11px]" style={{ color: "var(--text-muted)" }}>
        Sources: <span className="mono-id">{sources.parallel.path}</span> (SHA-256 {sources.parallel.sha256.slice(0, 12)}…),{" "}
        <span className="mono-id">{sources.domain_decomposition.path}</span> (SHA-256 {sources.domain_decomposition.sha256.slice(0, 12)}…)
      </p>
    </section>
  );
}
