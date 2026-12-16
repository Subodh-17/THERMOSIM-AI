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

    const themed = mergePlotlyThemeLayout({ uirevision: "thermosim-camera", ...layout }, activeTheme);
    // Narrow (phone) containers: the always-visible touch modebar sat on top of the title (R1-UI-4), so move the
    // title below it. shortcut: decided at render width, not on later resize; fine for phones, revisit for split panes.
    const title = themed.title as Record<string, unknown> | undefined;
    const mergedLayout =
      el.clientWidth > 0 && el.clientWidth < 640 && typeof title === "object" && title !== null
        ? {
            ...themed,
            margin: { ...(themed.margin as Record<string, unknown>), t: 84 },
            title: { ...title, yref: "container", y: 1, yanchor: "top", pad: { t: 40 } },
          }
        : themed;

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

  const titleText = (layout.title as { text?: string } | undefined)?.text;
  // Text alternative for the chart (figure keeps the modebar buttons reachable, unlike role="img").
  return (
    <div
      ref={containerRef}
      data-testid={testId}
      className={className}
      role="figure"
      aria-label={titleText ? `Chart: ${titleText}` : "Chart"}
    />
  );
}

export default PlotlyChart;
