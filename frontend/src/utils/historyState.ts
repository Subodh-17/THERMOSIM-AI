import type { RecentRunSummary, ResultsAvailabilityStatus, SimulationHistoryItem, SimulationStatus } from "../types/api";

const ACTIVE_SIM_STORAGE_KEY = "thermosim.activeSimulationId";
const ACTIVE_TAB_STORAGE_KEY = "thermosim.activeTab";

export function isTerminalJobStatus(status: SimulationStatus): boolean {
  return status === "completed" || status === "failed" || status === "cancelled";
}

export function isRunInspectable(run: RecentRunSummary): boolean {
  if (run.status !== "completed") {
    return false;
  }
  if (run.results_available === false) {
    return false;
  }
  if (run.results_status && run.results_status !== "available") {
    return false;
  }
  return true;
}

export function historyItemToRecentRun(item: SimulationHistoryItem): RecentRunSummary {
  return {
    simulation_id: item.simulation_id,
    case_id: item.case_id,
    execution_mode: item.execution_mode,
    parallel_backend: item.parallel_backend,
    status: item.status,
    stage: item.stage,
    is_interrupted: item.is_interrupted,
    status_unavailable: false,
    is_canonical: item.is_canonical,
    scientifically_validated: item.scientifically_validated,
    validation_status: item.validation_status,
    validation_label: item.validation_label,
    model_type: item.model_type,
    compute_device: item.compute_device,
    execution_time_s: item.execution_time_s,
    nx: item.nx ?? undefined,
    ny: item.ny ?? null,
    nt: item.nt ?? undefined,
    created_at_utc: item.created_at_utc,
    started_at_utc: item.started_at_utc,
    completed_at_utc: item.completed_at_utc,
    error: item.error ?? null,
    results_available: item.results_available,
    results_status: item.results_status,
    deletion_pending: item.deletion_pending ?? false,
  };
}

/**
 * Merge paginated backend history items with in-memory run metadata without duplicating IDs
 * or regressing an already-settled terminal client status against a stale queued/running snapshot.
 */
export function mergeHistoryWithLiveRuns(args: {
  serverItems: SimulationHistoryItem[];
  currentRuns: RecentRunSummary[];
  offset?: number;
  preserveSessionIds?: ReadonlySet<string>;
  knownUnretrievable?: ReadonlyMap<string, Extract<ResultsAvailabilityStatus, "corrupt" | "expired">>;
}): RecentRunSummary[] {
  const { serverItems, currentRuns, offset = 0, preserveSessionIds, knownUnretrievable } = args;
  const byId = new Map(currentRuns.map((r) => [r.simulation_id, r]));
  const seen = new Set<string>();
  const serverMerged: RecentRunSummary[] = [];

  for (const item of serverItems) {
    if (seen.has(item.simulation_id)) {
      continue;
    }
    seen.add(item.simulation_id);
    let base = historyItemToRecentRun(item);
    const knownBad = knownUnretrievable?.get(item.simulation_id);
    if (knownBad && base.status === "completed") {
      base = {
        ...base,
        results_available: false,
        results_status: knownBad,
      };
    }
    const existing = byId.get(item.simulation_id);
    if (!existing) {
      serverMerged.push(base);
      continue;
    }
    if (isTerminalJobStatus(existing.status) && !isTerminalJobStatus(base.status)) {
      serverMerged.push({
        ...base,
        ...existing,
        status_unavailable: false,
      });
      continue;
    }
    serverMerged.push({
      ...base,
      inference_or_solve_elapsed_s: existing.inference_or_solve_elapsed_s ?? base.inference_or_solve_elapsed_s,
      model_load_elapsed_s: existing.model_load_elapsed_s ?? base.model_load_elapsed_s,
      energy_audit_elapsed_s: existing.energy_audit_elapsed_s ?? base.energy_audit_elapsed_s,
    });
  }

  if (offset !== 0 || !preserveSessionIds || preserveSessionIds.size === 0) {
    return serverMerged;
  }

  const unmatchedSessionRuns = currentRuns.filter(
    (r) => !seen.has(r.simulation_id) && preserveSessionIds.has(r.simulation_id),
  );
  return [...unmatchedSessionRuns, ...serverMerged];
}

export function formatUtcTimestamp(iso: string | null | undefined): string {
  if (!iso) {
    return "—";
  }
  const trimmed = iso.trim();
  if (trimmed.length >= 19 && trimmed.includes("T")) {
    return `${trimmed.slice(0, 10)} ${trimmed.slice(11, 19)}Z`;
  }
  return trimmed;
}

export function readStoredActiveSimulationId(): string | null {
  try {
    const val = window.sessionStorage.getItem(ACTIVE_SIM_STORAGE_KEY);
    return val && val.trim().length > 0 ? val.trim() : null;
  } catch {
    return null;
  }
}

export function writeStoredActiveSimulationId(simId: string | null): void {
  try {
    if (simId) {
      window.sessionStorage.setItem(ACTIVE_SIM_STORAGE_KEY, simId);
    } else {
      window.sessionStorage.removeItem(ACTIVE_SIM_STORAGE_KEY);
    }
  } catch (error) {
    console.warn("The open run will not be remembered after a reload", error);
  }
}

export function readStoredActiveTab<T extends string>(allowed: readonly T[]): T | null {
  try {
    const val = window.sessionStorage.getItem(ACTIVE_TAB_STORAGE_KEY);
    if (val && (allowed as readonly string[]).includes(val)) {
      return val as T;
    }
  } catch (error) {
    console.warn("The last open page could not be read", error);
  }
  return null;
}

export function writeStoredActiveTab(tab: string): void {
  try {
    window.sessionStorage.setItem(ACTIVE_TAB_STORAGE_KEY, tab);
  } catch (error) {
    console.warn("The open page will not be remembered after a reload", error);
  }
}
