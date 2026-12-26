import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { apiClient, setAuthTokenProvider, setAuthUnauthorizedHandler } from "../api/client";
import {
  PkceAuthManager,
  buildSessionFromTokenResponse,
  computePkceChallenge,
  type AuthProviderConfig,
} from "../auth/pkceAuth";

function makeFakeJwt(claims: Record<string, unknown>): string {
  const b64 = (obj: Record<string, unknown>) =>
    btoa(JSON.stringify(obj)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
  return `${b64({ alg: "RS256", typ: "JWT" })}.${b64(claims)}.sig`;
}

const SUPABASE_CFG: AuthProviderConfig = {
  mode: "supabase",
  authorizeUrl: "https://proj.supabase.co/auth/v1/authorize",
  tokenUrl: "https://proj.supabase.co/auth/v1/token",
  logoutUrl: "https://proj.supabase.co/auth/v1/logout",
  clientId: "supabase-anon",
  anonKey: "anon-key-123",
  providerParam: "github",
  redirectUri: "http://127.0.0.1:5173/",
  scopes: "openid email profile",
};

describe("Phase 2 OAuth2 PKCE Browser Auth Lifecycle", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    setAuthTokenProvider(null);
    setAuthUnauthorizedHandler(null);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    window.sessionStorage.clear();
    setAuthTokenProvider(null);
    setAuthUnauthorizedHandler(null);
  });

  it("Supabase: S256 authorize URL without client state; a real GoTrue callback (?code= only) signs in and scrubs the URL", async () => {
    const mgr = new PkceAuthManager(() => SUPABASE_CFG);
    const authUrlStr = await mgr.createAuthorizeRedirectUrl();
    const authUrl = new URL(authUrlStr);
    expect(authUrl.origin + authUrl.pathname).toBe("https://proj.supabase.co/auth/v1/authorize");
    expect(authUrl.searchParams.get("code_challenge_method")).toBe("S256");
    expect(authUrl.searchParams.get("provider")).toBe("github");
    // GoTrue strips a client `state` and redirects with `?code=` only (TASK 020 R1-SEC-2).
    expect(authUrl.searchParams.get("state")).toBeNull();
    const challenge = authUrl.searchParams.get("code_challenge");
    expect(challenge).toBeTruthy();

    const expFuture = Math.floor(Date.now() / 1000) + 3600;
    const jwt = makeFakeJwt({ sub: "user-123", email: "user@example.com", role: "authenticated", exp: expFuture });
    const replaceSpy = vi.spyOn(window.history, "replaceState");

    vi.spyOn(globalThis, "fetch").mockImplementation(async (_url, init) => {
      const body = JSON.parse(String(init?.body ?? "{}"));
      expect(body.auth_code).toBe("auth-code-99");
      expect(await computePkceChallenge(String(body.code_verifier))).toBe(challenge);
      return new Response(
        JSON.stringify({ access_token: jwt, refresh_token: "ref-abc", expires_in: 3600, token_type: "Bearer" }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    });

    const cb = await mgr.handleRedirectCallbackIfPresent("?code=auth-code-99");
    expect(cb.handled).toBe(true);
    expect(cb.error).toBeNull();
    expect(replaceSpy).toHaveBeenCalledTimes(1);

    const session = mgr.getSession();
    expect(session?.subject).toBe("user-123");
    expect(session?.email).toBe("user@example.com");
    // Supabase's generic "authenticated" claim is not a THERMOSIM role; the server assigns it (R1-SEC-3).
    expect(session?.role).toBeNull();
    expect(await mgr.getValidAccessToken()).toBe(jwt);
  });

  it("rejects mismatched CSRF OAuth state and OAuth provider errors cleanly", async () => {
    const mgr = new PkceAuthManager(() => SUPABASE_CFG);
    await mgr.createAuthorizeRedirectUrl();

    const mismatch = await mgr.handleRedirectCallbackIfPresent("?code=abc&state=wrong-state");
    expect(mismatch.handled).toBe(true);
    expect(mismatch.error).toMatch(/CSRF|state mismatch/i);
    expect(mgr.getSession()).toBeNull();

    const denied = await mgr.handleRedirectCallbackIfPresent("?error=access_denied&error_description=User%20cancelled");
    expect(denied.handled).toBe(true);
    expect(denied.error).toMatch(/User cancelled/i);
  });

  it("generic OIDC still requires the state round-trip; any returned state must match; stale attempts expire", async () => {
    const OIDC_CFG: AuthProviderConfig = {
      ...SUPABASE_CFG,
      mode: "oidc",
      authorizeUrl: "https://idp.example/authorize",
      tokenUrl: "https://idp.example/token",
      anonKey: null,
      providerParam: null,
    };
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const oidc = new PkceAuthManager(() => OIDC_CFG);
    const oidcUrl = new URL(await oidc.createAuthorizeRedirectUrl());
    expect(oidcUrl.searchParams.get("state")).toBeTruthy();
    const missing = await oidc.handleRedirectCallbackIfPresent("?code=abc");
    expect(missing.error).toMatch(/CSRF|state mismatch/i);

    const supa = new PkceAuthManager(() => SUPABASE_CFG);
    await supa.createAuthorizeRedirectUrl();
    const wrong = await supa.handleRedirectCallbackIfPresent("?code=abc&state=forged");
    expect(wrong.error).toMatch(/CSRF|state mismatch/i);

    await supa.createAuthorizeRedirectUrl();
    const tx = JSON.parse(window.sessionStorage.getItem("thermosim.hybrid.pkce_tx") ?? "{}");
    window.sessionStorage.setItem("thermosim.hybrid.pkce_tx", JSON.stringify({ ...tx, createdAtMs: Date.now() - 11 * 60_000 }));
    const stale = await supa.handleRedirectCallbackIfPresent("?code=abc");
    expect(stale.error).toMatch(/expired/i);

    expect(fetchSpy).not.toHaveBeenCalled();
    expect(supa.getSession()).toBeNull();
  });

  it("auto-refreshes expiring tokens once, handles 401 retry recovery in apiClient, and clears session on logout", async () => {
    const mgr = new PkceAuthManager(() => SUPABASE_CFG);
    const soonJwt = makeFakeJwt({ sub: "u1", exp: Math.floor(Date.now() / 1000) + 10 });
    const freshJwt = makeFakeJwt({ sub: "u1", exp: Math.floor(Date.now() / 1000) + 3600 });
    window.sessionStorage.setItem(
      "thermosim.hybrid.auth_session",
      JSON.stringify(buildSessionFromTokenResponse({ access_token: soonJwt, refresh_token: "ref-1", expires_in: 10 })),
    );
    const mgrReloaded = new PkceAuthManager(() => SUPABASE_CFG);

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.includes("grant_type=refresh_token")) {
        return new Response(
          JSON.stringify({ access_token: freshJwt, refresh_token: "ref-2", expires_in: 3600 }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/api/simulations/cases")) {
        const hdrs = (init?.headers ?? {}) as Record<string, string>;
        if (!hdrs.Authorization || hdrs.Authorization.includes(soonJwt)) {
          return new Response(JSON.stringify({ error: { code: "unauthorized", message: "Expired" } }), { status: 401 });
        }
        return new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      if (url.endsWith("/auth/v1/logout")) {
        return new Response(null, { status: 204 });
      }
      throw new Error(`Unexpected fetch: ${url}`);
    });

    const token = await mgrReloaded.getValidAccessToken();
    expect(token).toBe(freshJwt);

    // Simulate 401 unauthorized recovery through apiClient
    let servedExpiredOnce = false;
    setAuthTokenProvider(() => soonJwt);
    setAuthUnauthorizedHandler(async () => {
      servedExpiredOnce = true;
      return freshJwt;
    });
    const listRes = await apiClient.listCases();
    expect(listRes).toEqual([]);
    expect(servedExpiredOnce).toBe(true);

    await mgrReloaded.logout();
    expect(mgrReloaded.getSession()).toBeNull();
    expect(window.sessionStorage.getItem("thermosim.hybrid.auth_session")).toBeNull();
    expect(fetchMock).toHaveBeenCalledWith("https://proj.supabase.co/auth/v1/logout", expect.any(Object));
    expect(mgr.getSession()).toBeNull();
  });

  it("renders hybrid unauthenticated catalog prompt without error banner in hybrid_api mode", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/health")) {
        return new Response(
          JSON.stringify({
            status: "ok",
            app_name: "THERMOSIM AI",
            app_version: "0.2.0",
            active_jobs: 0,
            queued_jobs: 0,
            cuda_available: true,
            deployment_mode: "hybrid_api",
            worker_status: "online",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/api/system/info")) {
        return new Response(
          JSON.stringify({
            app_name: "THERMOSIM AI",
            app_version: "0.2.0",
            python_version: "3.11.0",
            torch_version: null,
            cuda_available: true,
            cuda_device_name: "RTX 5070",
            cpu_logical_cores: 32,
            cpu_physical_cores: 24,
            allow_tf32: false,
            available_checkpoints: ["Case-0"],
            supported_model_types: ["mlp", "step_lifted"],
            deployment_mode: "hybrid_api",
            worker_status: "online",
            resource_limits: {
              max_total_grid_points: 250000,
              max_canonical_2d_grid_points: 1030301,
              max_spatial_dim: 401,
              max_time_steps: 2001,
              max_response_points: 500000,
              max_workers: 1,
              max_queued_jobs: 16,
              max_train_adam_steps: 1000,
              max_train_collocation_points: 4096,
              max_estimated_ram_mb: 1024,
              max_estimated_vram_mb: 2048,
              job_timeout_s: 120,
            },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/api/simulations/cases")) {
        return new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      if (url.includes("/api/simulations")) {
        return new Response(
          JSON.stringify({ error: { code: "unauthorized", message: "Missing Bearer token." } }),
          { status: 401, headers: { "Content-Type": "application/json" } },
        );
      }
      throw new Error(`Unexpected fetch URL: ${url}`);
    });

    render(<App />);
    await waitFor(() => expect(screen.getByTestId("hybrid-auth-prompt")).toBeInTheDocument());
    expect(screen.queryByTestId("auth-error-banner")).not.toBeInTheDocument();
    expect(screen.getByTestId("auth-unconfigured-badge")).toBeInTheDocument();
  });
});
