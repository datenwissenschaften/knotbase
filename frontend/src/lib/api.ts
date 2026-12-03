// Small shared helper so every dashboard component talks to the authenticated API the same
// way. `App.tsx`'s top-level `api()` helper covers most calls; this covers the handful of
// places (KnowledgeSection, ChatbotDashboard) that fetch directly, plus link-based downloads
// (window.open) which can't carry an Authorization header at all.

export function getToken(): string | null {
  return typeof window !== 'undefined' ? localStorage.getItem('knotbase_token') : null;
}

export function authHeaders(extra: Record<string, string> = {}): Record<string, string> {
  const token = getToken();
  return { ...extra, ...(token ? { Authorization: `Bearer ${token}` } : {}) };
}

/** For window.open()/<a href> style downloads, which can't set headers — the server also
 * accepts the JWT as a `token` query param for this reason (see server.ts `authenticate`). */
export function withToken(url: string): string {
  const token = getToken();
  if (!token) return url;
  const sep = url.includes('?') ? '&' : '?';
  return `${url}${sep}token=${encodeURIComponent(token)}`;
}
