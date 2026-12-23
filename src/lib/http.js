/**
 * Low-level HTTP layer for BriefBuddy.
 *
 * - Persists a stable guest id (sent as X-Guest-Id on every request) so
 *   judges can use the full core flow with no account.
 * - Persists auth tokens in localStorage when the user optionally signs in
 *   and sends them as `Authorization: Bearer …`.
 * - On a 401 with a stored refresh token, attempts exactly one
 *   POST /api/auth/refresh and retries the original request once.
 *
 * Every failure throws an ApiError carrying the HTTP status (0 for network
 * failures) so panels can show a clear, labelled error/fallback state
 * instead of faking success.
 */

const GUEST_KEY = "briefbuddy.guestId.v1";
const AUTH_KEY = "briefbuddy.auth.v1";

export class ApiError extends Error {
  constructor(message, status = 0, detail = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

function randomId(prefix) {
  const rand =
    typeof crypto !== "undefined" && crypto.randomUUID
      ? crypto.randomUUID()
      : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
  return `${prefix}-${rand}`;
}

export function getGuestId() {
  try {
    let id = localStorage.getItem(GUEST_KEY);
    if (!id) {
      id = randomId("guest");
      localStorage.setItem(GUEST_KEY, id);
    }
    return id;
  } catch {
    return "guest-unpersisted";
  }
}

export function loadAuth() {
  try {
    const raw = localStorage.getItem(AUTH_KEY);
    const parsed = raw ? JSON.parse(raw) : null;
    if (!parsed || typeof parsed !== "object") return null;
    return {
      accessToken: parsed.accessToken || null,
      refreshToken: parsed.refreshToken || null,
      user: parsed.user || null,
    };
  } catch {
    return null;
  }
}

export function saveAuth(auth) {
  try {
    if (!auth) localStorage.removeItem(AUTH_KEY);
    else localStorage.setItem(AUTH_KEY, JSON.stringify(auth));
  } catch {
    /* storage blocked: session simply will not persist */
  }
}

/** Normalise the several token field spellings the API may return. */
export function tokensFrom(data) {
  if (!data || typeof data !== "object") return {};
  return {
    accessToken: data.access_token || data.accessToken || data.token || null,
    refreshToken: data.refresh_token || data.refreshToken || null,
    user: data.user || null,
  };
}

export function authHeaders() {
  const headers = { "X-Guest-Id": getGuestId() };
  const auth = loadAuth();
  if (auth?.accessToken) headers.Authorization = `Bearer ${auth.accessToken}`;
  return headers;
}

function errorMessage(status, data, path) {
  const detail = data && typeof data === "object" ? data.detail ?? data.message ?? data.error : null;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length) {
    const first = detail[0];
    if (first && typeof first.msg === "string") return first.msg;
  }
  if (status === 404) return `This feature's API endpoint is not available yet (${path} → 404).`;
  if (status === 401 || status === 403) return "Not authorised for this request. Sign in or continue as guest.";
  if (status >= 500) return `The backend returned an error (${status}) for ${path}.`;
  return `Request failed (${status}) for ${path}.`;
}

async function rawFetch(path, { method = "GET", body, timeoutMs = 30_000, headers = {} } = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  const isForm = typeof FormData !== "undefined" && body instanceof FormData;
  try {
    const res = await fetch(path, {
      method,
      headers: {
        ...authHeaders(),
        ...(body != null && !isForm ? { "Content-Type": "application/json" } : {}),
        ...headers,
      },
      body: body == null ? undefined : isForm ? body : JSON.stringify(body),
      signal: controller.signal,
    });
    return res;
  } catch (err) {
    if (err?.name === "AbortError") {
      throw new ApiError(`Request to ${path} timed out. The backend may be busy or unreachable.`, 0);
    }
    throw new ApiError(
      `Could not reach the backend (${path}). Check the connection and try again.`,
      0
    );
  } finally {
    clearTimeout(timer);
  }
}

let refreshInFlight = null;

async function tryRefresh() {
  const auth = loadAuth();
  if (!auth?.refreshToken) return false;
  if (!refreshInFlight) {
    refreshInFlight = (async () => {
      try {
        const res = await rawFetch("/api/auth/refresh", {
          method: "POST",
          body: { refresh_token: auth.refreshToken },
          timeoutMs: 15_000,
        });
        if (!res.ok) return false;
        const data = await res.json().catch(() => null);
        const tokens = tokensFrom(data);
        if (!tokens.accessToken) return false;
        saveAuth({
          accessToken: tokens.accessToken,
          refreshToken: tokens.refreshToken || auth.refreshToken,
          user: tokens.user || auth.user,
        });
        return true;
      } catch {
        return false;
      } finally {
        refreshInFlight = null;
      }
    })();
  }
  return refreshInFlight;
}

/**
 * JSON request helper. Returns parsed JSON (or null for empty bodies).
 * Throws ApiError on any non-2xx / network failure.
 */
export async function apiFetch(path, options = {}) {
  const { retryOn401 = true, ...rest } = options;
  let res = await rawFetch(path, rest);
  if (res.status === 401 && retryOn401 && loadAuth()?.refreshToken) {
    if (await tryRefresh()) res = await rawFetch(path, rest);
  }
  const text = await res.text().catch(() => "");
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }
  if (!res.ok) throw new ApiError(errorMessage(res.status, data, path), res.status, data);
  return data;
}

/** POST and download the response as a file (PDF reports). Throws ApiError. */
export async function downloadBlob(path, body, fallbackFilename, timeoutMs = 45_000) {
  let res = await rawFetch(path, { method: "POST", body, timeoutMs });
  if (res.status === 401 && loadAuth()?.refreshToken && (await tryRefresh())) {
    res = await rawFetch(path, { method: "POST", body, timeoutMs });
  }
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    throw new ApiError(errorMessage(res.status, data, path), res.status, data);
  }
  const blob = await res.blob();
  if (!blob.size) throw new ApiError("The report service returned an empty file.", res.status);
  const disposition = res.headers.get("Content-Disposition") || "";
  const match = disposition.match(/filename\*?=(?:UTF-8'')?"?([^";]+)"?/i);
  const filename = match ? decodeURIComponent(match[1]) : fallbackFilename;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return filename;
}

export function downloadTextFile(filename, text, type = "text/markdown") {
  const blob = new Blob([text], { type });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function slugify(value, fallback = "project") {
  return (
    String(value || fallback)
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "") || fallback
  );
}
