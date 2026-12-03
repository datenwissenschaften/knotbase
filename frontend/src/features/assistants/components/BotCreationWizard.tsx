import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { ArrowRight, Globe } from 'lucide-react';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { useCreateAssistant } from '../hooks';
import { Chatbot } from '@/types';

interface BotCreationWizardProps {
  onCreated: (bot: Chatbot) => void;
  onCancel: () => void;
}

const schema = z.object({
  websiteUrl: z.string().min(1, 'Enter your website address').refine((v) => {
    try { const u = new URL(v); return u.protocol === 'http:' || u.protocol === 'https:'; } catch { return false; }
  }, 'Enter your website address, e.g. https://example.com'),
});
type Values = z.infer<typeof schema>;

export default function BotCreationWizard({ onCreated, onCancel }: BotCreationWizardProps) {
  const createAssistant = useCreateAssistant();
  const { register, handleSubmit, formState: { errors } } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { websiteUrl: '' },
  });

  const submit = handleSubmit(async (values) => {
    const bot = await createAssistant.mutateAsync(values);
    onCreated(bot);
  });

  return (
    <Dialog open onOpenChange={(open) => { if (!open) onCancel(); }}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>Create your assistant</DialogTitle>
          <DialogDescription>
            Turn your business website into an AI assistant. Enter your website, review what your assistant knows, and add it to your site.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={submit} className="space-y-5">
          <div className="space-y-1.5">
            <Label htmlFor="website-url" className="flex items-center gap-2 mb-1.5"><Globe className="w-3.5 h-3.5" /> Website URL</Label>
            <Input id="website-url" type="url" autoFocus placeholder="https://your-website.com" {...register('websiteUrl')} />
            {errors.websiteUrl ? (
              <p className="text-xs font-bold text-brutal-destructive">{errors.websiteUrl.message}</p>
            ) : (
              <p className="text-xs opacity-70">We'll read your website to build your assistant's knowledge. You can add documents or update this later.</p>
            )}
          </div>

          {createAssistant.isError && (
            <p className="text-sm font-bold text-brutal-destructive bg-brutal-muted border-3 border-brutal rounded-brutal p-3">
              {(createAssistant.error as Error).message}
            </p>
          )}

          <Button type="submit" disabled={createAssistant.isPending} size="lg" className="w-full">
            {createAssistant.isPending ? 'Creating assistant…' : 'Create Assistant'} <ArrowRight className="w-4 h-4" />
          </Button>
        </form>
      </DialogContent>
    </Dialog>
  );
}
