import Plotly from "plotly.js-dist-min";
import { useEffect, useRef } from "react";

interface PlotlyChartProps {
  data: Record<string, unknown>[];
  layout: Record<string, unknown>;
  config?: Record<string, unknown>;
  className?: string;
  testId?: string;
}

export function PlotlyChart({ data, layout, config, className = "h-[360px] w-full", testId }: PlotlyChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const mergedLayout: Record<string, unknown> = {
      paper_bgcolor: "#0b1220",
      plot_bgcolor: "#0b1220",
      font: { color: "#cbd5e1", family: "Inter, Segoe UI, system-ui, sans-serif", size: 11 },
      margin: { t: 42, r: 24, b: 48, l: 58 },
      ...layout,
    };

    const mergedConfig: Record<string, unknown> = {
      responsive: true,
      displaylogo: false,
      modeBarButtonsToRemove: ["lasso2d", "select2d"],
      ...config,
    };

    void Plotly.react(el, data, mergedLayout, mergedConfig);
  }, [data, layout, config]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const ro = new ResizeObserver(() => {
      try {
        Plotly.Plots.resize(el);
      } catch {
        // Ignore resize prior to mount
      }
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      try {
        Plotly.purge(el);
      } catch {
        // Ignore purge errors on fast unmount
      }
    };
  }, []);

  return <div ref={containerRef} data-testid={testId} className={className} />;
}
