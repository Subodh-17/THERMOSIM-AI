import { useEffect, useMemo, useState } from "react";
import type { ThemeMode, ThermalColormap } from "../types/api";
import { THERMAL_COLORSCALES } from "../utils/fieldAnalytics";
import { getPlotlyPalette } from "../utils/theme";
import { PlotlyChart } from "./PlotlyChart";
import { SimulationTimelineBar } from "./SimulationTimelineBar";

/** Written by scripts/export_sample_fields.py. A static file, so this page needs no API. */
export const SAMPLE_URL = `${import.meta.env.BASE_URL}samples/case-1b.json`;

export interface SampleField {
  title: string;
  description: string;
  case_id: string;
  recorded_utc: string;
  source: { path: string; sha256: string; checkpoint_sha256: string };
  downsampling: { original_shape_t_x: number[]; t_stride: number; x_stride: number; decimals: number };
  accuracy_full_resolution: { reference: string; relative_l2_delta_t: number; l_inf_K: number };
  x_m: number[];
  t_s: number[];
  T_pinn_K: number[][];
  T_ref_K: number[][];
}

const cardStyle = { backgroundColor: "var(--bg-surface)", borderColor: "var(--border-subtle)" };

export function SampleResult({ theme }: { theme: ThemeMode }) {
  const [sample, setSample] = useState<SampleField | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [frame, setFrame] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [speedMult, setSpeedMult] = useState(1);
  const [colormap, setColormap] = useState<ThermalColormap>("inferno");
  const palette = useMemo(() => getPlotlyPalette(theme), [theme]);
  const nt = sample?.t_s.length ?? 0;

  useEffect(() => {
    let active = true;
    fetch(SAMPLE_URL)
      .then((res) => (res.ok ? (res.json() as Promise<SampleField>) : Promise.reject(new Error(String(res.status)))))
      .then((data) => active && setSample(data))
      .catch(() => active && setLoadFailed(true));
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!isPlaying || nt <= 1) return;
    const timer = window.setInterval(() => setFrame((f) => (f + 1) % nt), Math.max(40, Math.round(250 / speedMult)));
    return () => window.clearInterval(timer);
  }, [isPlaying, speedMult, nt]);

  if (!sample) {
    return (
      <p role="status" className="rounded-lg border px-6 py-12 text-center text-sm" style={{ ...cardStyle, color: "var(--text-secondary)" }}>
        {loadFailed ? "The sample result could not be loaded. Reload the page to try again." : "Loading sample result…"}
      </p>
    );
  }

  const seek = (next: number) => {
    setIsPlaying(false);
    setFrame((next + nt) % nt);
  };
  const time = sample.t_s[frame];
  const tMax = sample.t_s[nt - 1];
  const tMin = Math.min(...sample.T_pinn_K.flat());
  const tHigh = Math.max(...sample.T_pinn_K.flat());
  const recordedOn = new Date(sample.recorded_utc).toLocaleDateString("en-GB", { dateStyle: "long", timeZone: "UTC" });
  const { accuracy_full_resolution: accuracy, downsampling } = sample;

  return (
    <div className="space-y-5">
      <section aria-labelledby="sample-heading" className="rounded-lg border p-4" style={cardStyle}>
        <p
          data-testid="sample-label"
          className="inline-block rounded border px-2 py-0.5 text-xs font-medium"
          style={{ backgroundColor: "var(--warn-bg)", borderColor: "var(--warn-border)", color: "var(--warn-fg)" }}
        >
          Precomputed result, recorded {recordedOn}. Not a live run.
        </p>
        <h1 id="sample-heading" className="mt-2 text-lg font-semibold" style={{ color: "var(--text-primary)" }}>
          {sample.title}
        </h1>
        <p className="mt-1 max-w-3xl text-sm" style={{ color: "var(--text-secondary)" }}>
          {sample.description} Press Play to watch the neural network&rsquo;s prediction next to the exact solution.
        </p>
      </section>

      <SimulationTimelineBar
        nt={nt}
        safeFrame={frame}
        currentTime={time}
        tMax={tMax}
        timeUnit="s"
        isPlaying={isPlaying}
        speedMult={speedMult}
        colormap={colormap}
        is2D={false}
        show3DToggle={false}
        view3D={false}
        onTogglePlay={() => setIsPlaying((p) => !p)}
        onPrevFrame={() => seek(frame - 1)}
        onNextFrame={() => seek(frame + 1)}
        onResetTimeline={() => seek(0)}
        onSeekFrame={seek}
        onChangeSpeed={setSpeedMult}
        onChangeColormap={setColormap}
        onToggleView3D={() => undefined}
      />

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-lg border p-3" style={cardStyle}>
          <PlotlyChart
            testId="sample-profile-plot"
            theme={theme}
            className="h-[380px] w-full"
            data={[
              { type: "scatter", mode: "lines", name: "Neural network", x: sample.x_m, y: sample.T_pinn_K[frame], line: { color: palette.linePrimary, width: 2.5 } },
              { type: "scatter", mode: "lines", name: "Exact solution", x: sample.x_m, y: sample.T_ref_K[frame], line: { color: palette.lineRef, width: 2, dash: "dash" } },
            ]}
            layout={{
              title: { text: `Temperature along the rod (t = ${time.toFixed(0)} s)`, font: { size: 13 } },
              xaxis: { title: { text: "Position [m]" } },
              yaxis: { title: { text: "Temperature [K]" }, range: [tMin - 5, tHigh + 5] },
              legend: { orientation: "h", y: -0.2 },
            }}
          />
        </div>
        <div className="rounded-lg border p-3" style={cardStyle}>
          <PlotlyChart
            testId="sample-spacetime-plot"
            theme={theme}
            className="h-[380px] w-full"
            data={[
              { type: "heatmap", x: sample.x_m, y: sample.t_s, z: sample.T_pinn_K, colorscale: THERMAL_COLORSCALES[colormap], zmin: tMin, zmax: tHigh, colorbar: { title: { text: "T [K]" } } },
            ]}
            layout={{
              title: { text: "Neural network prediction over time", font: { size: 13 } },
              xaxis: { title: { text: "Position [m]" } },
              yaxis: { title: { text: "Time [s]" } },
              shapes: [
                { type: "line", x0: sample.x_m[0], x1: sample.x_m[sample.x_m.length - 1], y0: time, y1: time, line: { color: palette.linePrimary, width: 1.5, dash: "dash" } },
              ],
            }}
          />
        </div>
      </div>

      <section aria-labelledby="sample-source-heading" className="rounded-lg border p-4 text-xs" style={{ ...cardStyle, color: "var(--text-secondary)" }}>
        <h2 id="sample-source-heading" className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
          Accuracy and source
        </h2>
        <p className="mt-2">
          Against the exact solution, the relative L2 error is {(accuracy.relative_l2_delta_t * 100).toFixed(3)}% and the largest error
          anywhere is {accuracy.l_inf_K.toFixed(3)} K. Both were measured on the full {downsampling.original_shape_t_x.join(" × ")} grid
          (time × position). This page shows 1 in {downsampling.t_stride} time steps and 1 in {downsampling.x_stride} positions, rounded to{" "}
          {downsampling.decimals} decimals.
        </p>
        <p className="mono-num mt-2 break-all" style={{ color: "var(--text-muted)" }}>
          {sample.case_id}, {sample.source.path}, SHA-256 {sample.source.sha256}
        </p>
      </section>
    </div>
  );
}

export default SampleResult;
