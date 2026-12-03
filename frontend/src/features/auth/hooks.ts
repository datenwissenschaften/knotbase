import { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import * as api from './api';
import type { SessionUser } from './api';
import { queryClient } from '@/lib/queryClient';

const TOKEN_KEY = 'knotbase_token';
const REFRESH_TOKEN_KEY = 'knotbase_refresh_token';
const USER_KEY = 'knotbase_user';
const ADMIN_SESSION_KEY = 'knotbase_admin_session';

interface StoredAdminSession {
  user: SessionUser;
  accessToken: string;
  refreshToken: string;
}

/** Refresh this many ms before the access token's own expiry, so a request never races it. */
const REFRESH_SKEW_MS = 60_000;

function decodeJwtExpiry(token: string): number | null {
  try {
    const payload = JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')));
    return typeof payload.exp === 'number' ? payload.exp * 1000 : null;
  } catch {
    return null;
  }
}

/** The signed-in user, persisted across reloads. This is client state, not server cache, so
 * it's a plain hook rather than a query — see AGENTS.md on when (not) to reach for react-query.
 *
 * The access token is short-lived; this hook keeps it fresh in the background by scheduling a
 * refresh shortly before it expires, using the long-lived refresh token also kept in
 * localStorage. Every other part of the app just reads knotbase_token as before. */
export function useSession() {
  const [user, setUser] = useState<SessionUser | null>(null);
  const [isImpersonating, setIsImpersonating] = useState(false);
  const refreshTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  function clearRefreshTimer() {
    if (refreshTimer.current) {
      clearTimeout(refreshTimer.current);
      refreshTimer.current = null;
    }
  }

  function expireSession() {
    clearRefreshTimer();
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    localStorage.removeItem(ADMIN_SESSION_KEY);
    setUser(null);
    setIsImpersonating(false);
    queryClient.clear();
  }

  function scheduleRefresh(accessToken: string) {
    clearRefreshTimer();
    const expiresAt = decodeJwtExpiry(accessToken);
    if (!expiresAt) return;
    const delay = Math.max(expiresAt - Date.now() - REFRESH_SKEW_MS, 0);
    refreshTimer.current = setTimeout(() => { void runRefresh(); }, delay);
  }

  function readAdminSession(): StoredAdminSession | null {
    try {
      const value = localStorage.getItem(ADMIN_SESSION_KEY);
      return value ? JSON.parse(value) as StoredAdminSession : null;
    } catch {
      return null;
    }
  }

  function returnToAdmin() {
    const adminSession = readAdminSession();
    if (!adminSession) {
      expireSession();
      return;
    }
    localStorage.setItem(TOKEN_KEY, adminSession.accessToken);
    localStorage.setItem(REFRESH_TOKEN_KEY, adminSession.refreshToken);
    localStorage.setItem(USER_KEY, JSON.stringify(adminSession.user));
    localStorage.removeItem(ADMIN_SESSION_KEY);
    setUser(adminSession.user);
    setIsImpersonating(false);
    queryClient.clear();
    scheduleRefresh(adminSession.accessToken);
  }

  function scheduleImpersonationEnd(accessToken: string) {
    clearRefreshTimer();
    const expiresAt = decodeJwtExpiry(accessToken);
    if (!expiresAt) return;
    refreshTimer.current = setTimeout(returnToAdmin, Math.max(expiresAt - Date.now() - 1000, 0));
  }

  async function runRefresh() {
    const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY);
    if (!refreshToken) return;
    try {
      const tokens = await api.refreshTokens(refreshToken);
      localStorage.setItem(TOKEN_KEY, tokens.accessToken);
      localStorage.setItem(REFRESH_TOKEN_KEY, tokens.refreshToken);
      scheduleRefresh(tokens.accessToken);
    } catch {
      expireSession();
    }
  }

  useEffect(() => {
    try {
      const storedUser = localStorage.getItem(USER_KEY);
      const accessToken = localStorage.getItem(TOKEN_KEY);
      const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY);
      const adminSession = readAdminSession();
      if (!storedUser || !accessToken) return;
      setUser(JSON.parse(storedUser));
      if (adminSession) {
        setIsImpersonating(true);
        scheduleImpersonationEnd(accessToken);
        return clearRefreshTimer;
      }
      if (!refreshToken) return;
      const expiresAt = decodeJwtExpiry(accessToken);
      if (expiresAt && expiresAt - Date.now() > REFRESH_SKEW_MS) {
        scheduleRefresh(accessToken);
      } else {
        void runRefresh();
      }
    } catch { /* ignore corrupt storage */ }
    return clearRefreshTimer;
    // Mount-only: this restores whatever session was already in localStorage.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function signIn(authedUser: SessionUser, accessToken: string, refreshToken: string) {
    localStorage.removeItem(ADMIN_SESSION_KEY);
    localStorage.setItem(TOKEN_KEY, accessToken);
    localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
    localStorage.setItem(USER_KEY, JSON.stringify(authedUser));
    setUser(authedUser);
    setIsImpersonating(false);
    scheduleRefresh(accessToken);
    queryClient.clear();
  }

  function startImpersonation(impersonatedUser: SessionUser, accessToken: string) {
    const currentAccessToken = localStorage.getItem(TOKEN_KEY);
    const currentRefreshToken = localStorage.getItem(REFRESH_TOKEN_KEY);
    const original = readAdminSession();
    if (!original) {
      if (!user || !currentAccessToken || !currentRefreshToken) throw new Error('The administrator session is unavailable');
      localStorage.setItem(ADMIN_SESSION_KEY, JSON.stringify({
        user, accessToken: currentAccessToken, refreshToken: currentRefreshToken,
      } satisfies StoredAdminSession));
    }
    localStorage.setItem(TOKEN_KEY, accessToken);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
    localStorage.setItem(USER_KEY, JSON.stringify(impersonatedUser));
    setUser(impersonatedUser);
    setIsImpersonating(true);
    queryClient.clear();
    scheduleImpersonationEnd(accessToken);
  }

  function signOut() {
    const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY) || readAdminSession()?.refreshToken;
    if (refreshToken) void api.logout(refreshToken);
    expireSession();
  }

  return { user, signIn, signOut, expireSession, isImpersonating, startImpersonation, returnToAdmin };
}

export function useRequestMagicLink() {
  return useMutation({ mutationFn: (email: string) => api.requestMagicLink(email) });
}

export function useVerifyMagicLink() {
  return useMutation({ mutationFn: (token: string) => api.verifyMagicLink(token) });
}

export function useAuthConfig() {
  return useQuery({
    queryKey: ['auth-config'],
    queryFn: api.getAuthConfig,
    staleTime: 5 * 60 * 1000,
  });
}
