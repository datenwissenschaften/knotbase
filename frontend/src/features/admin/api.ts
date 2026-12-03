import { authHeaders } from '@/lib/api';
import type { SessionUser } from '@/features/auth/api';

export interface AdminAssistantStats {
  id: string;
  name: string;
  website: string;
  messageCount: number;
}

export interface AdminUserStats extends SessionUser {
  createdAt: string;
  assistantCount: number;
  totalMessages: number;
  assistants: AdminAssistantStats[];
}

export interface ImpersonationResult {
  accessToken: string;
  user: SessionUser;
}

async function parseError(response: Response, fallback: string): Promise<never> {
  const body = await response.json().catch(() => ({} as { detail?: string }));
  throw new Error(body.detail || fallback);
}

export async function fetchAdminUsers(): Promise<AdminUserStats[]> {
  const response = await fetch('/api/admin/users', { headers: authHeaders(), cache: 'no-store' });
  if (!response.ok) return parseError(response, 'Failed to load users');
  return response.json();
}

export async function createAdminUser(input: { email: string }): Promise<AdminUserStats> {
  const response = await fetch('/api/admin/users', {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(input),
  });
  if (!response.ok) return parseError(response, 'Failed to create user');
  return response.json();
}

export async function deleteAdminUser(userId: string): Promise<void> {
  const response = await fetch(`/api/admin/users/${encodeURIComponent(userId)}`, {
    method: 'DELETE', headers: authHeaders(),
  });
  if (!response.ok) return parseError(response, 'Failed to delete user');
}

export async function impersonateAdminUser(userId: string): Promise<ImpersonationResult> {
  const response = await fetch(`/api/admin/users/${encodeURIComponent(userId)}/impersonate`, {
    method: 'POST', headers: authHeaders(),
  });
  if (!response.ok) return parseError(response, 'Failed to open the user account');
  return response.json();
}
