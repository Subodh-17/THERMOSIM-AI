/**
 * Zero-dependency WebCrypto OAuth2 PKCE + Session Lifecycle Manager.
 * Supports Supabase Auth (PKCE via /auth/v1/authorize & /auth/v1/token)
 * and standard OIDC/OAuth2 PKCE endpoints without trusting client JWT claims
 * for authorization (all security verification happens server-side).
 */

export interface AuthSession {
  accessToken: string;
  refreshToken: string | null;
  expiresAtMs: number;
  tokenType: string;
  subject: string | null;
  email: string | null;
  role: string | null;
}

export interface AuthProviderConfig {
  mode: "supabase" | "oidc" | "unconfigured";
  authorizeUrl: string;
  tokenUrl: string;
  logoutUrl: string | null;
  clientId: string;
  anonKey: string | null;
  providerParam: string | null;
  redirectUri: string;
  scopes: string;
}

interface PendingPkceTx {
  state: string;
  codeVerifier: string;
  redirectUri: string;
  createdAtMs: number;
}

const SESSION_STORAGE_KEY = "thermosim.hybrid.auth_session";
const PKCE_TX_STORAGE_KEY = "thermosim.hybrid.pkce_tx";
const EXPIRY_SKEW_MS = 60_000;
const PKCE_TX_MAX_AGE_MS = 10 * 60_000;

function readEnvString(key: string): string {
  const val = (import.meta.env as Record<string, unknown>)[key];
  return typeof val === "string" ? val.trim() : "";
}

export function resolveAuthProviderConfig(): AuthProviderConfig {
  const originRedirect =
    typeof window !== "undefined" ? `${window.location.origin}${window.location.pathname}` : "http://127.0.0.1:5173/";
  const redirectUri = readEnvString("VITE_OAUTH_REDIRECT_URI") || originRedirect;

  const supabaseUrl = readEnvString("VITE_SUPABASE_URL").replace(/\/+$/, "");
  const supabaseAnonKey = readEnvString("VITE_SUPABASE_ANON_KEY");
  if (supabaseUrl && supabaseAnonKey) {
    const providerParam = readEnvString("VITE_SUPABASE_OAUTH_PROVIDER") || "github";
    return {
      mode: "supabase",
      authorizeUrl: `${supabaseUrl}/auth/v1/authorize`,
      tokenUrl: `${supabaseUrl}/auth/v1/token`,
      logoutUrl: `${supabaseUrl}/auth/v1/logout`,
      clientId: "supabase-anon",
      anonKey: supabaseAnonKey,
      providerParam,
      redirectUri,
      scopes: readEnvString("VITE_OAUTH_SCOPES") || "openid email profile",
    };
  }

  const oidcAuthorize = readEnvString("VITE_OIDC_AUTHORIZE_URL");
  const oidcToken = readEnvString("VITE_OIDC_TOKEN_URL");
  const oidcClientId = readEnvString("VITE_OIDC_CLIENT_ID");
  if (oidcAuthorize && oidcToken && oidcClientId) {
    return {
      mode: "oidc",
      authorizeUrl: oidcAuthorize,
      tokenUrl: oidcToken,
      logoutUrl: readEnvString("VITE_OIDC_LOGOUT_URL") || null,
      clientId: oidcClientId,
      anonKey: null,
      providerParam: null,
      redirectUri,
      scopes: readEnvString("VITE_OAUTH_SCOPES") || "openid email profile",
    };
  }

  return {
    mode: "unconfigured",
    authorizeUrl: "",
    tokenUrl: "",
    logoutUrl: null,
    clientId: "",
    anonKey: null,
    providerParam: null,
    redirectUri,
    scopes: "openid email profile",
  };
}

function base64UrlEncode(bytes: Uint8Array): string {
  let binary = "";
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}

function randomBase64Url(numBytes = 32): string {
  const bytes = new Uint8Array(numBytes);
  globalThis.crypto.getRandomValues(bytes);
  return base64UrlEncode(bytes);
}

export async function computePkceChallenge(verifier: string): Promise<string> {
  const data = new TextEncoder().encode(verifier);
  const digest = await globalThis.crypto.subtle.digest("SHA-256", data);
  return base64UrlEncode(new Uint8Array(digest));
}

export function decodeJwtClaimsUnsafeForDisplay(token: string): Record<string, unknown> {
  try {
    const parts = token.split(".");
    if (parts.length !== 3) return {};
    const b64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = b64 + "=".repeat((4 - (b64.length % 4)) % 4);
    const jsonText = atob(padded);
    const parsed = JSON.parse(jsonText);
    return typeof parsed === "object" && parsed !== null ? (parsed as Record<string, unknown>) : {};
  } catch {
    return {};
  }
}

export function buildSessionFromTokenResponse(raw: Record<string, unknown>, prevRefreshToken: string | null = null): AuthSession {
  const accessToken = typeof raw.access_token === "string" ? raw.access_token.trim() : "";
  if (!accessToken) {
    throw new Error("OAuth token response lacked 'access_token'.");
  }
  const refreshToken =
    typeof raw.refresh_token === "string" && raw.refresh_token.trim() ? raw.refresh_token.trim() : prevRefreshToken;
  const claims = decodeJwtClaimsUnsafeForDisplay(accessToken);
  const expiresInSec = typeof raw.expires_in === "number" && Number.isFinite(raw.expires_in) ? raw.expires_in : null;
  const expClaim = typeof claims.exp === "number" && Number.isFinite(claims.exp) ? claims.exp * 1000 : null;
  const expiresAtMs = expClaim ?? Date.now() + (expiresInSec ?? 3600) * 1000;
  const appMeta = typeof claims.app_metadata === "object" && claims.app_metadata !== null ? (claims.app_metadata as Record<string, unknown>) : {};
  const roleVal = appMeta.thermosim_role ?? appMeta.role ?? claims.thermosim_role ?? claims.role;
  const role =
    typeof roleVal === "string" && roleVal.trim()
      ? roleVal.trim().toLowerCase() === "authenticated"
        ? null // generic Supabase sign-in: the server assigns the THERMOSIM role, so do not guess one here
        : roleVal.trim().toLowerCase()
      : null;

  return {
    accessToken,
    refreshToken,
    expiresAtMs,
    tokenType: typeof raw.token_type === "string" ? raw.token_type : "Bearer",
    subject: typeof claims.sub === "string" ? claims.sub : null,
    email: typeof claims.email === "string" ? claims.email : null,
    role,
  };
}

function readStorage(key: string): string | null {
  try {
    return typeof window !== "undefined" ? window.sessionStorage.getItem(key) : null;
  } catch {
    return null;
  }
}

function writeStorage(key: string, val: string | null): void {
  try {
    if (typeof window === "undefined") return;
    if (val === null) {
      window.sessionStorage.removeItem(key);
    } else {
      window.sessionStorage.setItem(key, val);
    }
  } catch (error) {
    // Private mode or a full store: the sign-in then lasts until the page is reloaded.
    console.warn("Session storage is unavailable", error);
  }
}

export class PkceAuthManager {
  private session: AuthSession | null = null;
  private inflightRefresh: Promise<AuthSession | null> | null = null;
  private configProvider: () => AuthProviderConfig;
  private listeners = new Set<(session: AuthSession | null) => void>();

  constructor(configProvider: () => AuthProviderConfig = resolveAuthProviderConfig) {
    this.configProvider = configProvider;
    this.session = this.loadStoredSession();
  }

  private loadStoredSession(): AuthSession | null {
    const raw = readStorage(SESSION_STORAGE_KEY);
    if (!raw) return null;
    try {
      const parsed = JSON.parse(raw) as AuthSession;
      if (parsed && typeof parsed.accessToken === "string" && parsed.accessToken.length > 0) {
        return parsed;
      }
    } catch {
      writeStorage(SESSION_STORAGE_KEY, null);
    }
    return null;
  }

  private setSession(next: AuthSession | null): void {
    this.session = next;
    writeStorage(SESSION_STORAGE_KEY, next ? JSON.stringify(next) : null);
    for (const cb of this.listeners) {
      cb(next);
    }
  }

  subscribe(listener: (session: AuthSession | null) => void): () => void {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }

  getConfig(): AuthProviderConfig {
    return this.configProvider();
  }

  getSession(): AuthSession | null {
    return this.session;
  }

  clearSession(): void {
    writeStorage(PKCE_TX_STORAGE_KEY, null);
    this.setSession(null);
  }

  async createAuthorizeRedirectUrl(): Promise<string> {
    const cfg = this.configProvider();
    if (cfg.mode === "unconfigured") {
      throw new Error("OAuth / Supabase authentication is not configured for this build.");
    }
    const codeVerifier = randomBase64Url(48);
    const codeChallenge = await computePkceChallenge(codeVerifier);
    const state = randomBase64Url(24);
    const tx: PendingPkceTx = {
      state,
      codeVerifier,
      redirectUri: cfg.redirectUri,
      createdAtMs: Date.now(),
    };
    writeStorage(PKCE_TX_STORAGE_KEY, JSON.stringify(tx));

    const url = new URL(cfg.authorizeUrl);
    if (cfg.mode === "supabase") {
      if (cfg.providerParam) {
        url.searchParams.set("provider", cfg.providerParam);
      }
      url.searchParams.set("redirect_to", cfg.redirectUri);
    } else {
      url.searchParams.set("response_type", "code");
      url.searchParams.set("client_id", cfg.clientId);
      url.searchParams.set("redirect_uri", cfg.redirectUri);
      url.searchParams.set("scope", cfg.scopes);
      // Supabase (GoTrue) reserves `state` for its own provider leg and never returns ours, so send it only here.
      url.searchParams.set("state", state);
    }
    url.searchParams.set("code_challenge", codeChallenge);
    url.searchParams.set("code_challenge_method", "S256");
    return url.toString();
  }

  async handleRedirectCallbackIfPresent(searchStr: string = typeof window !== "undefined" ? window.location.search : ""): Promise<{
    handled: boolean;
    error: string | null;
  }> {
    if (!searchStr) {
      return { handled: false, error: null };
    }
    const params = new URLSearchParams(searchStr);
    const oauthErr = params.get("error");
    const oauthErrDesc = params.get("error_description");
    const code = params.get("code");
    const returnedState = params.get("state");

    if (!code && !oauthErr) {
      return { handled: false, error: null };
    }

    // Immediately scrub OAuth parameters from browser URL/history
    if (typeof window !== "undefined" && typeof window.history?.replaceState === "function") {
      const cleanUrl = `${window.location.pathname}${window.location.hash || ""}`;
      window.history.replaceState({}, document.title, cleanUrl);
    }

    if (oauthErr) {
      writeStorage(PKCE_TX_STORAGE_KEY, null);
      return {
        handled: true,
        error: oauthErrDesc ? `Login cancelled or denied: ${oauthErrDesc}` : `OAuth error: ${oauthErr}`,
      };
    }

    const rawTx = readStorage(PKCE_TX_STORAGE_KEY);
    writeStorage(PKCE_TX_STORAGE_KEY, null);
    if (!rawTx) {
      return { handled: true, error: "Login callback could not verify PKCE session state. Please sign in again." };
    }
    let tx: PendingPkceTx;
    try {
      tx = JSON.parse(rawTx) as PendingPkceTx;
    } catch {
      return { handled: true, error: "Malformed PKCE transaction state. Please sign in again." };
    }
    const cfg = this.configProvider();
    if (cfg.mode === "unconfigured") {
      return { handled: true, error: "OAuth provider configuration is missing." };
    }
    // Generic OIDC must echo our `state`. Supabase returns only `?code=`: there the PKCE verifier, held only in
    // this tab's sessionStorage, binds the callback to this browser (a code minted for another challenge fails
    // the exchange). A `state` that does come back must still match.
    const stateRequired = cfg.mode !== "supabase";
    if (!tx.state || (returnedState !== null ? tx.state !== returnedState : stateRequired)) {
      return { handled: true, error: "OAuth state mismatch detected (CSRF check failed). Please retry login." };
    }
    if (!(Date.now() - tx.createdAtMs <= PKCE_TX_MAX_AGE_MS)) {
      return { handled: true, error: "The sign-in attempt expired. Please sign in again." };
    }

    try {
      const tokenEndpoint =
        cfg.mode === "supabase" ? `${cfg.tokenUrl}${cfg.tokenUrl.includes("?") ? "&" : "?"}grant_type=pkce` : cfg.tokenUrl;
      const headers: Record<string, string> = {};
      let body: string;
      if (cfg.mode === "supabase") {
        headers["Content-Type"] = "application/json";
        if (cfg.anonKey) headers["apikey"] = cfg.anonKey;
        body = JSON.stringify({ auth_code: code, code_verifier: tx.codeVerifier });
      } else {
        headers["Content-Type"] = "application/x-www-form-urlencoded";
        const form = new URLSearchParams({
          grant_type: "authorization_code",
          client_id: cfg.clientId,
          code: code ?? "",
          redirect_uri: tx.redirectUri,
          code_verifier: tx.codeVerifier,
        });
        body = form.toString();
      }
      const resp = await fetch(tokenEndpoint, { method: "POST", headers, body });
      if (!resp.ok) {
        const errText = await resp.text();
        return {
          handled: true,
          error: `Token exchange failed (HTTP ${resp.status}): ${errText.slice(0, 160)}`,
        };
      }
      const jsonBody = (await resp.json()) as Record<string, unknown>;
      const session = buildSessionFromTokenResponse(jsonBody);
      this.setSession(session);
      return { handled: true, error: null };
    } catch (err) {
      return {
        handled: true,
        error: err instanceof Error ? `OAuth token exchange error: ${err.message}` : "OAuth token exchange failed.",
      };
    }
  }

  async refreshSession(): Promise<AuthSession | null> {
    if (this.inflightRefresh) {
      return this.inflightRefresh;
    }
    const current = this.session;
    if (!current || !current.refreshToken) {
      this.clearSession();
      return null;
    }
    const cfg = this.configProvider();
    if (cfg.mode === "unconfigured") {
      this.clearSession();
      return null;
    }

    this.inflightRefresh = (async () => {
      try {
        const tokenEndpoint =
          cfg.mode === "supabase"
            ? `${cfg.tokenUrl}${cfg.tokenUrl.includes("?") ? "&" : "?"}grant_type=refresh_token`
            : cfg.tokenUrl;
        const headers: Record<string, string> = {};
        let body: string;
        if (cfg.mode === "supabase") {
          headers["Content-Type"] = "application/json";
          if (cfg.anonKey) headers["apikey"] = cfg.anonKey;
          body = JSON.stringify({ refresh_token: current.refreshToken });
        } else {
          headers["Content-Type"] = "application/x-www-form-urlencoded";
          body = new URLSearchParams({
            grant_type: "refresh_token",
            client_id: cfg.clientId,
            refresh_token: current.refreshToken ?? "",
          }).toString();
        }
        const resp = await fetch(tokenEndpoint, { method: "POST", headers, body });
        if (!resp.ok) {
          this.clearSession();
          return null;
        }
        const jsonBody = (await resp.json()) as Record<string, unknown>;
        const nextSession = buildSessionFromTokenResponse(jsonBody, current.refreshToken);
        this.setSession(nextSession);
        return nextSession;
      } catch {
        return null;
      } finally {
        this.inflightRefresh = null;
      }
    })();
    return this.inflightRefresh;
  }

  async getValidAccessToken(): Promise<string | null> {
    const cur = this.session;
    if (!cur) return null;
    if (cur.expiresAtMs - Date.now() <= EXPIRY_SKEW_MS) {
      const refreshed = await this.refreshSession();
      return refreshed?.accessToken ?? null;
    }
    return cur.accessToken;
  }

  async logout(): Promise<void> {
    const cur = this.session;
    const cfg = this.configProvider();
    this.clearSession();
    if (cur && cfg.logoutUrl) {
      try {
        const headers: Record<string, string> = {
          Authorization: `Bearer ${cur.accessToken}`,
        };
        if (cfg.anonKey) headers["apikey"] = cfg.anonKey;
        await fetch(cfg.logoutUrl, { method: "POST", headers });
      } catch (error) {
        // The local session is already cleared; the sign-in service ends its own session later.
        console.warn("The sign-in service did not confirm the sign-out", error);
      }
    }
  }
}

export const authManager = new PkceAuthManager();
