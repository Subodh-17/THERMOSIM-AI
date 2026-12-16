import { ChevronLeft, ChevronRight, Pause, Play, RotateCcw } from "lucide-react";
import type { ThermalColormap } from "../types/api";

interface SimulationTimelineBarProps {
  nt: number;
  safeFrame: number;
  currentTime: number;
  tMax: number;
  timeUnit: string;
  isPlaying: boolean;
  speedMult: number;
  colormap: ThermalColormap;
  is2D: boolean;
  show3DToggle: boolean;
  view3D: boolean;
  onTogglePlay: () => void;
  onPrevFrame: () => void;
  onNextFrame: () => void;
  onResetTimeline: () => void;
  onSeekFrame: (idx: number) => void;
  onChangeSpeed: (mult: number) => void;
  onChangeColormap: (map: ThermalColormap) => void;
  onToggleView3D: () => void;
}

export function SimulationTimelineBar({
  nt,
  safeFrame,
  currentTime,
  tMax,
  timeUnit,
  isPlaying,
  speedMult,
  colormap,
  is2D,
  show3DToggle,
  view3D,
  onTogglePlay,
  onPrevFrame,
  onNextFrame,
  onResetTimeline,
  onSeekFrame,
  onChangeSpeed,
  onChangeColormap,
  onToggleView3D,
}: SimulationTimelineBarProps) {
  const controlStyle = {
    backgroundColor: "var(--bg-input)",
    borderColor: "var(--border-strong)",
    color: "var(--text-primary)",
  };

  return (
    <section
      aria-label="Heat propagation animation controls"
      className="flex flex-wrap items-center justify-between gap-4 rounded-lg border px-4 py-3"
      style={{
        backgroundColor: "var(--bg-surface)",
        borderColor: "var(--border-subtle)",
      }}
    >
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={onTogglePlay}
          aria-label={isPlaying ? "Pause animation" : "Play animation"}
          className="inline-flex items-center gap-1.5 rounded border px-3 py-1.5 text-xs font-medium"
          style={{
            backgroundColor: "var(--accent-bg)",
            borderColor: "var(--accent-border)",
            color: "var(--accent-fg)",
          }}
        >
          {isPlaying ? <Pause className="h-3.5 w-3.5" aria-hidden="true" /> : <Play className="h-3.5 w-3.5" aria-hidden="true" />}
          <span>{isPlaying ? "Pause" : "Play"}</span>
        </button>
        <button
          type="button"
          aria-label="Previous time frame"
          onClick={onPrevFrame}
          className="rounded border p-1.5"
          style={controlStyle}
        >
          <ChevronLeft className="h-4 w-4" aria-hidden="true" />
        </button>
        <button
          type="button"
          aria-label="Next time frame"
          onClick={onNextFrame}
          className="rounded border p-1.5"
          style={controlStyle}
        >
          <ChevronRight className="h-4 w-4" aria-hidden="true" />
        </button>
        <button
          type="button"
          aria-label="Reset timeline"
          onClick={onResetTimeline}
          className="rounded border p-1.5"
          style={controlStyle}
        >
          <RotateCcw className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>

      <div className="flex min-w-[200px] flex-1 items-center gap-3">
        <label htmlFor="timeline-slider" className="sr-only">
          Simulation time step slider
        </label>
        <input
          id="timeline-slider"
          type="range"
          min={0}
          max={Math.max(0, nt - 1)}
          value={safeFrame}
          onChange={(e) => onSeekFrame(Number(e.target.value))}
          className="h-1.5 w-full cursor-pointer accent-[var(--accent-solid)]"
        />
      </div>

      <div className="flex flex-wrap items-center gap-3 text-xs">
        <div className="mono-num" style={{ color: "var(--text-primary)" }}>
          t = <span style={{ color: "var(--accent-fg)" }}>{currentTime.toFixed(2)}</span> / {tMax} {timeUnit}{" "}
          <span style={{ color: "var(--text-muted)" }}>
            (frame {safeFrame + 1}/{nt})
          </span>
        </div>
        <label className="flex items-center gap-1.5" style={{ color: "var(--text-muted)" }}>
          <span>Speed:</span>
          <select
            aria-label="Animation speed"
            value={speedMult}
            onChange={(e) => onChangeSpeed(Number(e.target.value))}
            className="mono-num rounded border px-2 py-1 text-xs"
            style={controlStyle}
          >
            <option value={0.5}>0.5x</option>
            <option value={1}>1x</option>
            <option value={2}>2x</option>
            <option value={4}>4x</option>
          </select>
        </label>
        <label className="flex items-center gap-1.5" style={{ color: "var(--text-muted)" }}>
          <span>Scale:</span>
          <select
            id="colormap-select"
            aria-label="Thermal colormap"
            value={colormap}
            onChange={(e) => onChangeColormap(e.target.value as ThermalColormap)}
            className="rounded border px-2 py-1 text-xs"
            style={controlStyle}
          >
            <option value="inferno">Inferno</option>
            <option value="cividis">Cividis (CVD-Safe)</option>
            <option value="viridis">Viridis</option>
          </select>
        </label>
        {is2D && show3DToggle && (
          <button
            type="button"
            onClick={onToggleView3D}
            className="rounded border px-2.5 py-1 text-xs font-medium"
            style={controlStyle}
          >
            {view3D ? "Switch to 2D Heatmap" : "Switch to 3D Surface"}
          </button>
        )}
      </div>
    </section>
  );
}
