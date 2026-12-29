import type { AuthSession } from "../auth/pkceAuth";
import type { HealthResponse } from "../types/api";
import { formatIntEn } from "./formatting";

/** Why a new run cannot start right now, in words for the user, or null when it can. The server still enforces access. */
export function runBlockReason({
  health,
  connectionFailed,
  session,
  authConfigured,
  referencePoints,
}: {
  health: HealthResponse | null;
  connectionFailed: boolean;
  session: AuthSession | null;
  authConfigured: boolean;
  /** Grid points of a reference run, which the server may solve itself; leave out for a PINN run. */
  referencePoints?: number;
}): string | null {
  if (connectionFailed) return "The server is not responding, so new runs cannot start. The sample result still works.";
  if (!health) return "Connecting to the server. This can take about a minute if it was asleep. The sample result works now.";
  if (health.deployment_mode !== "hybrid_api") return null;
  const serverMax = health.server_solver_max_points ?? 0;
  if (!session) {
    return authConfigured
      ? "Sign in to start a simulation. The sample result needs no sign-in."
      : "Sign-in is not set up on this site, so new runs cannot start. The sample result needs no sign-in.";
  }
  if (health.worker_status === "offline") {
    if (serverMax > 0 && referencePoints !== undefined) {
      return referencePoints > serverMax
        ? `The server solves up to ${formatIntEn(serverMax)} grid points and this grid has ${formatIntEn(referencePoints)}. Choose a coarser grid or fewer time steps.`
        : null;
    }
    if (serverMax > 0) return "The GPU worker is offline, so PINN runs cannot start. The reference solver still works.";
    return "The GPU worker is offline, so new runs cannot start. View the sample result instead, or try again later.";
  }
  return null;
}

/** Every signed-in user may compare their own runs: the API computes it itself, so the GPU worker does not matter. */
export function compareBlockReason(input: Parameters<typeof runBlockReason>[0]): string | null {
  return input.session && input.health && !input.connectionFailed ? null : runBlockReason(input);
}
