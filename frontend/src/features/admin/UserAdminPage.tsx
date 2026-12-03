import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { LogIn, Plus, RefreshCw, Trash2, UsersRound } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import type { SessionUser } from '@/features/auth/api';
import { createAdminUser, deleteAdminUser, fetchAdminUsers, impersonateAdminUser } from './api';

const USERS_QUERY_KEY = ['admin', 'users'] as const;

export default function UserAdminPage({
  onImpersonate,
}: {
  onImpersonate: (user: SessionUser, accessToken: string) => void;
}) {
  const queryClient = useQueryClient();
  const usersQuery = useQuery({ queryKey: USERS_QUERY_KEY, queryFn: fetchAdminUsers });
  const [email, setEmail] = useState('');
  const [error, setError] = useState('');

  const createUser = useMutation({
    mutationFn: createAdminUser,
    onSuccess: async () => {
      setEmail('');
      setError('');
      await queryClient.invalidateQueries({ queryKey: USERS_QUERY_KEY });
    },
    onError: (value) => setError((value as Error).message),
  });
  const deleteUser = useMutation({
    mutationFn: deleteAdminUser,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: USERS_QUERY_KEY }),
    onError: (value) => setError((value as Error).message),
  });
  const impersonate = useMutation({
    mutationFn: impersonateAdminUser,
    onSuccess: (result) => onImpersonate(result.user, result.accessToken),
    onError: (value) => setError((value as Error).message),
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setError('');
    createUser.mutate({ email: email.trim() });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Registered users</h2>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">Manage accounts and open their workspace for support.</p>
        </div>
        <Button variant="outline" onClick={() => usersQuery.refetch()} disabled={usersQuery.isFetching}>
          <RefreshCw className={`h-4 w-4 ${usersQuery.isFetching ? 'animate-spin' : ''}`} /> Refresh
        </Button>
      </div>

      <form onSubmit={submit} className="grid gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900 md:grid-cols-[1fr_auto] md:items-end">
        <div className="space-y-1.5">
          <Label htmlFor="admin-user-email">Email</Label>
          <Input id="admin-user-email" type="email" required value={email} onChange={(event) => setEmail(event.target.value)} placeholder="user@example.com" />
        </div>
        <Button type="submit" disabled={createUser.isPending || !email.trim()}>
          <Plus className="h-4 w-4" /> {createUser.isPending ? 'Adding…' : 'Add user'}
        </Button>
      </form>

      {error && <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">{error}</div>}
      {usersQuery.isError && <div className="text-sm text-red-600">{(usersQuery.error as Error).message}</div>}

      {usersQuery.isLoading ? (
        <div className="text-sm text-slate-500">Loading users…</div>
      ) : (
        <div className="space-y-4">
          {(usersQuery.data ?? []).map((user) => {
            return (
              <section key={user.id} className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
                <div className="flex flex-wrap items-start justify-between gap-4 p-5">
                  <div className="flex min-w-0 items-start gap-3">
                    <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300"><UsersRound className="h-5 w-5" /></span>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="truncate font-semibold">{user.email}</h3>
                        {user.isAdmin && <Badge variant="accent">Administrator</Badge>}
                      </div>
                      <div className="mt-1 text-xs text-slate-400">Created {user.createdAt ? new Date(user.createdAt).toLocaleDateString() : '—'}</div>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="default">{user.assistantCount} assistants</Badge>
                    <Badge variant="default">{user.totalMessages} messages</Badge>
                    {!user.isAdmin && (
                      <>
                        <Button size="sm" variant="outline" onClick={() => impersonate.mutate(user.id)} disabled={impersonate.isPending}>
                          <LogIn className="h-4 w-4" /> Support login
                        </Button>
                        <Button
                          size="sm"
                          variant="danger"
                          onClick={() => {
                            if (window.confirm(`Delete ${user.email} and all of their assistants, messages, and knowledge?`)) deleteUser.mutate(user.id);
                          }}
                          disabled={deleteUser.isPending}
                        >
                          <Trash2 className="h-4 w-4" /> Delete
                        </Button>
                      </>
                    )}
                  </div>
                </div>
                <div className="border-t border-slate-100 dark:border-slate-800">
                  {user.assistants.length === 0 ? (
                    <div className="px-5 py-4 text-sm text-slate-400">No assistants</div>
                  ) : user.assistants.map((assistant) => (
                    <div key={assistant.id} className="grid gap-1 border-b border-slate-100 px-5 py-3 last:border-b-0 dark:border-slate-800 sm:grid-cols-[1fr_auto] sm:items-center">
                      <div className="min-w-0">
                        <div className="text-sm font-medium">{assistant.name}</div>
                        <div className="truncate text-xs text-slate-400">{assistant.website || 'No website set'}</div>
                      </div>
                      <div className="text-sm text-slate-500 dark:text-slate-400">{assistant.messageCount} messages</div>
                    </div>
                  ))}
                </div>
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}
