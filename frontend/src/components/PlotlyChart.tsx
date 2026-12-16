import Plotly from "plotly.js-dist-min";
import { useEffect, useRef } from "react";
import type { ThemeMode } from "../types/api";
import { mergePlotlyThemeLayout, readInitialTheme } from "../utils/theme";

interface PlotlyChartProps {
  data: Record<string, unknown>[];
  layout: Record<string, unknown>;
  config?: Record<string, unknown>;
  theme?: ThemeMode;
  className?: string;
  testId?: string;
}

export function PlotlyChart({
  data,
  layout,
  config,
  theme,
  className = "h-[360px] w-full",
  testId,
}: PlotlyChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const activeTheme = theme ?? readInitialTheme();

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const mergedLayout = mergePlotlyThemeLayout(
      { uirevision: "thermosim-camera", ...layout },
      activeTheme,
    );

    const mergedConfig: Record<string, unknown> = {
      responsive: true,
      displaylogo: false,
      modeBarButtonsToRemove: ["lasso2d", "select2d"],
      ...config,
    };

    void Plotly.react(el, data, mergedLayout, mergedConfig).catch(() => undefined);
  }, [data, layout, config, activeTheme]);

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

export default PlotlyChart;
