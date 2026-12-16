import { Activity, Cpu, Flame, Gauge, Layers, Moon, SlidersHorizontal, Sun } from "lucide-react";
import type { HealthResponse, SystemInfoResponse, ThemeMode } from "../types/api";

export type ActiveTab = "overview" | "workspace" | "results" | "benchmarks";

interface NavbarProps {
  activeTab: ActiveTab;
  onSelectTab: (tab: ActiveTab) => void;
  health: HealthResponse | null;
  systemInfo: SystemInfoResponse | null;
  backendError: string | null;
  onRefreshHealth: () => void;
  hasResults: boolean;
  theme: ThemeMode;
  onToggleTheme: () => void;
}

export function Navbar({
  activeTab,
  onSelectTab,
  health,
  systemInfo,
  backendError,
  onRefreshHealth,
  hasResults,
  theme,
  onToggleTheme,
}: NavbarProps) {
  const navItems: { id: ActiveTab; label: string; icon: typeof Layers; disabled?: boolean }[] = [
    { id: "overview", label: "Overview", icon: Layers },
    { id: "workspace", label: "Simulation Workspace", icon: SlidersHorizontal },
    { id: "results", label: "Results & Visualisation", icon: Activity, disabled: !hasResults },
    { id: "benchmarks", label: "Benchmarks", icon: Gauge },
  ];

  const isConnected = Boolean(health && !backendError);

  return (
    <header
      className="sticky top-0 z-30 border-b"
      style={{
        backgroundColor: "var(--bg-header)",
        borderColor: "var(--border-subtle)",
      }}
    >
      <div className="mx-auto flex max-w-[1480px] flex-wrap items-center gap-x-3 gap-y-0 px-4 sm:gap-x-6 sm:px-6">
        <div className="flex h-14 shrink-0 items-center gap-2.5">
          <Flame className="h-5 w-5 shrink-0" style={{ color: "var(--accent-fg)" }} aria-hidden="true" />
          <div className="leading-tight">
            <div className="flex items-center gap-2">
              <span className="text-[15px] font-semibold tracking-wide" style={{ color: "var(--text-primary)" }}>
                THERMOSIM AI
              </span>
              <span
                className="hidden rounded border px-1.5 text-[11px] font-medium sm:inline"
                style={{ borderColor: "var(--border-strong)", color: "var(--text-secondary)" }}
              >
                WCE PS3
              </span>
            </div>
            <p className="hidden text-xs 2xl:block" style={{ color: "var(--text-muted)" }}>
              PINN Heat Conduction &amp; Thermal Conservation Workbench
            </p>
          </div>
        </div>

        <nav
          aria-label="Main navigation"
          className="scrollbar-none order-last -mx-4 flex w-[calc(100%+2rem)] items-stretch gap-1 overflow-x-auto border-t px-3 sm:-mx-6 sm:w-[calc(100%+3rem)] sm:px-5 lg:order-none lg:mx-0 lg:w-auto lg:flex-1 lg:border-t-0 lg:px-0"
          style={{ borderColor: "var(--border-subtle)" }}
        >
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                disabled={item.disabled}
                onClick={() => onSelectTab(item.id)}
                aria-current={active ? "page" : undefined}
                className="-mb-px flex h-11 shrink-0 items-center gap-1.5 border-b-2 px-2.5 text-[13px] font-medium whitespace-nowrap transition-colors disabled:cursor-not-allowed disabled:opacity-50 lg:h-14"
                style={{
                  borderColor: active ? "var(--accent-fg)" : "transparent",
                  color: active ? "var(--text-primary)" : item.disabled ? "var(--text-muted)" : "var(--text-secondary)",
                }}
              >
                <Icon className="h-4 w-4 shrink-0" style={active ? { color: "var(--accent-fg)" } : undefined} aria-hidden="true" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="ml-auto flex h-14 items-center gap-2">
          {systemInfo && (
            <div
              className="hidden items-center gap-1.5 text-xs 2xl:flex"
              style={{ color: "var(--text-secondary)" }}
              title={systemInfo.allow_tf32 ? "TF32 enabled (reduced-precision matmul)" : "TF32 disabled (full-precision float32 matmul)"}
            >
              <Cpu className="h-3.5 w-3.5" style={{ color: "var(--text-muted)" }} aria-hidden="true" />
              <span className="mono-num">
                {systemInfo.cuda_available ? systemInfo.cuda_device_name ?? "CUDA" : `${systemInfo.cpu_physical_cores}C CPU`}
              </span>
              <span style={{ color: "var(--text-muted)" }}>· TF32: {systemInfo.allow_tf32 ? "ON" : "OFF"}</span>
            </div>
          )}

          <button
            type="button"
            onClick={onToggleTheme}
            aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
            data-testid="theme-toggle-button"
            className="inline-flex h-8 items-center gap-1.5 rounded border px-2.5 text-xs font-medium transition-colors"
            style={{
              backgroundColor: "transparent",
              borderColor: "var(--border-subtle)",
              color: "var(--text-secondary)",
            }}
          >
            {theme === "dark" ? (
              <>
                <Sun className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="hidden sm:inline">Light</span>
              </>
            ) : (
              <>
                <Moon className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="hidden sm:inline">Dark</span>
              </>
            )}
          </button>

          <button
            type="button"
            onClick={onRefreshHealth}
            title="Refresh backend connectivity status"
            className="inline-flex h-8 items-center gap-2 rounded border px-2.5 text-xs font-medium transition-colors"
            style={
              isConnected
                ? {
                    backgroundColor: "var(--pass-bg)",
                    borderColor: "var(--pass-border)",
                    color: "var(--pass-fg)",
                  }
                : {
                    backgroundColor: "var(--fail-bg)",
                    borderColor: "var(--fail-border)",
                    color: "var(--fail-fg)",
                  }
            }
          >
            <span
              className="h-2 w-2 rounded-full"
              style={{ backgroundColor: isConnected ? "var(--pass-fg)" : "var(--fail-fg)" }}
              aria-hidden="true"
            />
            <span>{isConnected && health ? `API v${health.app_version}` : "Backend Offline"}</span>
          </button>
        </div>
      </div>
      <div className="thermal-rule" aria-hidden="true" />
    </header>
  );
}
