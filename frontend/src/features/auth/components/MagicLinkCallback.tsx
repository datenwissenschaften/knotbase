import { useEffect, useRef } from 'react';
import { Loader2, MailWarning } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { useVerifyMagicLink } from '../hooks';
import type { SessionUser } from '../api';

interface MagicLinkCallbackProps {
  token: string | null;
  onSuccess: (user: SessionUser, accessToken: string, refreshToken: string) => void;
  onCancel: () => void;
}

/** Rendered at /auth/callback?token=... — exchanges the emailed token for a session. */
export default function MagicLinkCallback({ token, onSuccess, onCancel }: MagicLinkCallbackProps) {
  const verifyMagicLink = useVerifyMagicLink();
  const attempted = useRef(false);

  useEffect(() => {
    if (!token || attempted.current) return;
    attempted.current = true;
    verifyMagicLink.mutate(token, {
      onSuccess: (result) => onSuccess(result.user, result.accessToken, result.refreshToken),
    });
  }, [token, verifyMagicLink, onSuccess]);

  const failed = !token || verifyMagicLink.isError;

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 dark:bg-slate-950">
      <div className="max-w-sm text-center">
        {failed ? (
          <>
            <MailWarning className="mx-auto mb-4 h-10 w-10 text-brutal-destructive" />
            <h1 className="text-lg font-semibold">This link is invalid or has expired</h1>
            <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
              {token ? (verifyMagicLink.error as Error)?.message : 'No sign-in token was found in this URL.'} Request a new one to continue.
            </p>
            <Button className="mt-6" onClick={onCancel}>Back to sign in</Button>
          </>
        ) : (
          <>
            <Loader2 className="mx-auto mb-4 h-8 w-8 animate-spin text-slate-400" />
            <p className="text-sm text-slate-500 dark:text-slate-400">Signing you in…</p>
          </>
        )}
      </div>
    </div>
  );
}
