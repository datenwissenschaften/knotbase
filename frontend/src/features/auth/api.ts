export interface SessionUser { id: string; email: string; isAdmin: boolean }
export interface AuthTokens { accessToken: string; refreshToken: string }
export interface AuthResult extends AuthTokens { user: SessionUser }
export interface AuthConfig { registrationsEnabled: boolean }

async function parseError(res: Response, fallback: string): Promise<never> {
  const body = await res.json().catch(() => ({} as { detail?: string }));
  throw new Error(body.detail || fallback);
}

/** Sends a sign-in link to the given address. Works for both existing and (when
 * registrations are enabled) brand-new accounts — the account itself is created on verify. */
export async function requestMagicLink(email: string): Promise<void> {
  const res = await fetch('/api/auth/magic-link', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email }),
  });
  if (!res.ok) return parseError(res, 'Could not send the magic link');
}

export async function verifyMagicLink(token: string): Promise<AuthResult> {
  const res = await fetch('/api/auth/magic-link/verify', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token }),
  });
  if (!res.ok) return parseError(res, 'This link is invalid or has expired');
  return res.json();
}

export async function refreshTokens(refreshToken: string): Promise<AuthTokens> {
  const res = await fetch('/api/auth/refresh', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refreshToken }),
  });
  if (!res.ok) return parseError(res, 'Session expired');
  return res.json();
}

/** Best-effort — revokes the refresh token server-side, but sign-out proceeds locally either way. */
export async function logout(refreshToken: string): Promise<void> {
  await fetch('/api/auth/logout', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refreshToken }),
  }).catch(() => {});
}

export async function getAuthConfig(): Promise<AuthConfig> {
  const res = await fetch('/api/auth/config');
  if (!res.ok) return parseError(res, 'Unable to load authentication settings');
  return res.json();
}
