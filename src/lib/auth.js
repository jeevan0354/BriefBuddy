/**
 * Optional account auth. Guest mode is the default and fully functional;
 * signing in only attaches an identity (tokens in localStorage, sent as
 * Bearer alongside the persistent X-Guest-Id — see lib/http.js).
 *
 * Contracts:
 *   POST /api/auth/register|login {email, password, name?}
 *     -> {user, access_token, refresh_token}
 *   POST /api/auth/refresh {refresh_token} -> {access_token, ...}
 *   GET  /api/auth/me -> {user} | user
 */

import { ApiError, apiFetch, loadAuth, saveAuth, tokensFrom } from "@/lib/http";

export { getGuestId } from "@/lib/http";

function persistSession(data) {
  const tokens = tokensFrom(data);
  if (!tokens.accessToken) {
    throw new ApiError("The auth service responded without an access token.", 0, data);
  }
  const previous = loadAuth();
  const auth = {
    accessToken: tokens.accessToken,
    refreshToken: tokens.refreshToken || previous?.refreshToken || null,
    user: tokens.user || previous?.user || null,
  };
  saveAuth(auth);
  return auth;
}

export async function register({ name, email, password }) {
  const data = await apiFetch("/api/auth/register", {
    method: "POST",
    body: { name: name || undefined, email, password },
    retryOn401: false,
  });
  return persistSession(data);
}

export async function login({ email, password }) {
  const data = await apiFetch("/api/auth/login", {
    method: "POST",
    body: { email, password },
    retryOn401: false,
  });
  return persistSession(data);
}

export function logout() {
  saveAuth(null);
}

export function currentAuth() {
  return loadAuth();
}

/**
 * Restore a persisted session on load. Returns the user, or null for guest
 * mode. Never throws: if /api/auth/me is absent or rejects the token, the
 * stored user (if any) is kept only when the failure looks like a missing
 * endpoint/network issue; a definitive 401 clears the session to guest.
 */
export async function restoreSession() {
  const auth = loadAuth();
  if (!auth?.accessToken) return null;
  try {
    const data = await apiFetch("/api/auth/me", { timeoutMs: 10_000 });
    const user = (data && (data.user || data)) || auth.user;
    if (user && (user.email || user.name || user.id)) {
      saveAuth({ ...auth, user });
      return user;
    }
    return auth.user;
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      saveAuth(null);
      return null;
    }
    // Endpoint not live yet / offline: keep the locally stored identity but
    // let the UI label it as unverified via the returned flag.
    return auth.user ? { ...auth.user, _unverified: true } : null;
  }
}
