import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { ArrowRight, Mail, MailCheck } from 'lucide-react';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { useRequestMagicLink } from '../hooks';

interface AuthProps {
  onClose: () => void;
  registrationEnabled: boolean;
}

const emailSchema = z.object({
  email: z.string().min(1, 'Email is required').email('Enter a valid email address'),
});
type EmailValues = z.infer<typeof emailSchema>;

export default function Auth({ onClose, registrationEnabled }: AuthProps) {
  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }}>
      <DialogContent className="max-w-md">
        <AuthForm registrationEnabled={registrationEnabled} />
      </DialogContent>
    </Dialog>
  );
}

function AuthForm({ registrationEnabled }: { registrationEnabled: boolean }) {
  const [sentTo, setSentTo] = useState<string | null>(null);
  const requestMagicLink = useRequestMagicLink();

  const form = useForm<EmailValues>({ resolver: zodResolver(emailSchema), defaultValues: { email: '' } });

  const submit = form.handleSubmit(async (values) => {
    await requestMagicLink.mutateAsync(values.email);
    setSentTo(values.email);
  });

  if (sentTo) {
    return (
      <>
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2"><MailCheck className="w-5 h-5" /> Check your email</DialogTitle>
          <DialogDescription>
            We sent a sign-in link to <span className="font-semibold">{sentTo}</span>. Click it to continue — it expires in 15 minutes.
          </DialogDescription>
        </DialogHeader>
        <button
          onClick={() => setSentTo(null)}
          className="mt-4 w-full text-center text-xs font-bold uppercase opacity-70 hover:opacity-100"
        >
          Use a different email
        </button>
      </>
    );
  }

  return (
    <>
      <DialogHeader>
        <DialogTitle>Welcome to Knotbase</DialogTitle>
        <DialogDescription>
          {registrationEnabled
            ? "Enter your email and we'll send you a link to sign in — no password needed."
            : "Enter your email and we'll send you a link to sign in."}
        </DialogDescription>
      </DialogHeader>

      <form onSubmit={submit} className="space-y-4">
        <div className="space-y-1.5">
          <Label htmlFor="auth-email" className="flex items-center gap-2 mb-1.5"><Mail className="w-3.5 h-3.5" /> Email address</Label>
          <Input id="auth-email" type="email" placeholder="you@example.com" {...form.register('email')} />
          {form.formState.errors.email && <p className="text-xs font-bold text-brutal-destructive">{form.formState.errors.email.message}</p>}
        </div>
        {requestMagicLink.error && (
          <p className="text-sm font-bold text-brutal-destructive bg-brutal-muted border-3 border-brutal rounded-brutal p-3">
            {(requestMagicLink.error as Error).message}
          </p>
        )}
        <Button type="submit" disabled={requestMagicLink.isPending} size="lg" className="w-full">
          {requestMagicLink.isPending ? 'Sending…' : 'Login'} <ArrowRight className="w-4 h-4" />
        </Button>
      </form>
    </>
  );
}
