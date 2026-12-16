import type { ThemeMode } from "../types/api";

const STORAGE_KEY = "thermosim-theme";

export function readInitialTheme(): ThemeMode {
  if (typeof window === "undefined") return "dark";
  try {
    const attr = document.documentElement.dataset.theme;
    if (attr === "light" || attr === "dark") return attr;
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved === "light" || saved === "dark") return saved;
    if (window.matchMedia?.("(prefers-color-scheme: light)").matches) {
      return "light";
    }
  } catch {
    // Ignore storage access restrictions
  }
  return "dark";
}

export function applyTheme(theme: ThemeMode): void {
  if (typeof document === "undefined") return;
  document.documentElement.dataset.theme = theme;
  document.documentElement.classList.toggle("dark", theme === "dark");
  document.documentElement.classList.toggle("light", theme === "light");
  try {
    window.localStorage.setItem(STORAGE_KEY, theme);
  } catch {
    // Ignore storage access restrictions
  }
}

export interface PlotlyThemePalette {
  paperBg: string;
  plotBg: string;
  text: string;
  grid: string;
  linePrimary: string;
  lineRef: string;
  lineMuted: string;
  lineEnergy: string;
  lineError: string;
  hoverBg: string;
  hoverBorder: string;
}

export function getPlotlyPalette(theme: ThemeMode): PlotlyThemePalette {
  if (theme === "light") {
    return {
      paperBg: "#ffffff",
      plotBg: "#f8fafc",
      text: "#1e293b",
      grid: "#dbe3ee",
      linePrimary: "#0284c7",
      lineRef: "#b45309",
      lineMuted: "#64748b",
      lineEnergy: "#047857",
      lineError: "#be123c",
      hoverBg: "#ffffff",
      hoverBorder: "#94a3b8",
    };
  }
  return {
    paperBg: "#0f1726",
    plotBg: "#0b1220",
    text: "#cbd5e1",
    grid: "#1e293b",
    linePrimary: "#38bdf8",
    lineRef: "#f59e0b",
    lineMuted: "#94a3b8",
    lineEnergy: "#10b981",
    lineError: "#fb7185",
    hoverBg: "#0f1726",
    hoverBorder: "#334155",
  };
}

function mergeAxis(
  baseAxis: Record<string, unknown> | undefined,
  palette: PlotlyThemePalette,
): Record<string, unknown> | undefined {
  if (!baseAxis) {
    return { gridcolor: palette.grid, zerolinecolor: palette.grid, linecolor: palette.grid };
  }
  return {
    gridcolor: palette.grid,
    zerolinecolor: palette.grid,
    linecolor: palette.grid,
    tickfont: { color: palette.text, size: 10 },
    ...baseAxis,
  };
}

export function mergePlotlyThemeLayout(
  layout: Record<string, unknown>,
  theme: ThemeMode,
): Record<string, unknown> {
  const palette = getPlotlyPalette(theme);
  const rawScene = layout.scene as Record<string, unknown> | undefined;
  const themedScene = rawScene
    ? {
        ...rawScene,
        xaxis: mergeAxis(rawScene.xaxis as Record<string, unknown> | undefined, palette),
        yaxis: mergeAxis(rawScene.yaxis as Record<string, unknown> | undefined, palette),
        zaxis: mergeAxis(rawScene.zaxis as Record<string, unknown> | undefined, palette),
      }
    : undefined;

  return {
    paper_bgcolor: palette.paperBg,
    plot_bgcolor: palette.plotBg,
    font: {
      color: palette.text,
      family: 'Inter, "Segoe UI", system-ui, -apple-system, sans-serif',
      size: 11,
    },
    hoverlabel: {
      bgcolor: palette.hoverBg,
      bordercolor: palette.hoverBorder,
      font: { color: palette.text, family: '"JetBrains Mono", Consolas, monospace', size: 11 },
    },
    margin: { t: 44, r: 24, b: 54, l: 62 },
    ...layout,
    xaxis: mergeAxis(layout.xaxis as Record<string, unknown> | undefined, palette),
    yaxis: mergeAxis(layout.yaxis as Record<string, unknown> | undefined, palette),
    ...(themedScene ? { scene: themedScene } : {}),
  };
}
