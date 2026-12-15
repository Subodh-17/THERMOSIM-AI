import { Activity, Cpu, Flame, Layers, SlidersHorizontal } from "lucide-react";
import type { HealthResponse, SystemInfoResponse } from "../types/api";

export type ActiveTab = "overview" | "workspace" | "results";

interface NavbarProps {
  activeTab: ActiveTab;
  onSelectTab: (tab: ActiveTab) => void;
  health: HealthResponse | null;
  systemInfo: SystemInfoResponse | null;
  backendError: string | null;
  onRefreshHealth: () => void;
  hasResults: boolean;
}

export function Navbar({
  activeTab,
  onSelectTab,
  health,
  systemInfo,
  backendError,
  onRefreshHealth,
  hasResults,
}: NavbarProps) {
  const navItems: { id: ActiveTab; label: string; icon: typeof Layers; disabled?: boolean }[] = [
    { id: "overview", label: "Overview", icon: Layers },
    { id: "workspace", label: "Simulation Workspace", icon: SlidersHorizontal },
    { id: "results", label: "Results & Visualisation", icon: Activity, disabled: !hasResults },
  ];

  return (
    <header className="sticky top-0 z-30 border-b border-slate-800 bg-[#0b1220]/95 backdrop-blur-sm">
      <div className="mx-auto flex max-w-[1480px] flex-wrap items-center justify-between gap-4 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-md border border-cyan-500/40 bg-cyan-500/10 text-cyan-400">
            <Flame className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold tracking-wider text-slate-100">THERMOSIM AI</span>
              <span className="rounded border border-slate-700 bg-slate-800/80 px-1.5 py-0.5 text-[10px] font-medium text-cyan-300">
                WCE PS3
              </span>
            </div>
            <p className="text-xs text-slate-400">
              PINN Heat Conduction &amp; Thermal Conservation Workbench
            </p>
          </div>
        </div>

        <nav aria-label="Main navigation" className="flex items-center gap-1.5">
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
                className={`flex items-center gap-2 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                  active
                    ? "border border-cyan-500/50 bg-cyan-500/15 text-cyan-200"
                    : item.disabled
                      ? "cursor-not-allowed border border-transparent text-slate-600"
                      : "border border-transparent text-slate-300 hover:border-slate-700 hover:bg-slate-800/60 hover:text-white"
                }`}
              >
                <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="flex items-center gap-2.5">
          {systemInfo && (
            <div className="hidden items-center gap-1.5 rounded-md border border-slate-800 bg-[#080d17] px-2.5 py-1 text-[11px] text-slate-300 lg:flex">
              <Cpu className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
              <span className="mono-num">
                {systemInfo.cuda_available ? systemInfo.cuda_device_name ?? "CUDA" : `${systemInfo.cpu_physical_cores}C CPU`}
              </span>
              <span className="text-slate-600">|</span>
              <span className="text-slate-400">TF32: OFF</span>
            </div>
          )}

          <button
            type="button"
            onClick={onRefreshHealth}
            title="Refresh backend connectivity status"
            className={`flex items-center gap-2 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
              health && !backendError
                ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/20"
                : "border-rose-500/40 bg-rose-500/10 text-rose-300 hover:bg-rose-500/20"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                health && !backendError ? "bg-emerald-400" : "bg-rose-400"
              }`}
              aria-hidden="true"
            />
            <span>{health && !backendError ? `API v${health.app_version}` : "Backend Offline"}</span>
          </button>
        </div>
      </div>
    </header>
  );
}
