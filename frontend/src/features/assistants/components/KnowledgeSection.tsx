import { useEffect, useState } from 'react';
import {
  Copy, Check, ArrowRight, Globe, Loader2, AlertCircle, Sparkles
} from 'lucide-react';
import TestChat from './TestChat';
import { Dialog, DialogContent } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { useSources } from '../hooks';
import type { SourceStatus } from '../api';

interface KnowledgeSectionProps {
  chatbotId: string;
  businessName?: string;
  /** Skip the "add a source" step and go straight to the build-progress view — used right
   * after "Create Assistant", where the website has already been queued server-side. */
  skipIntake?: boolean;
  onAddUrl?: (url: string) => Promise<void>;
  onDashboard?: () => void;
  onCancel?: () => void;
}

const PHASES = ['Creating assistant', 'Reading your website', 'Building knowledge', 'Preparing assistant', 'Ready'];
const STEP_LABELS = ['Knowledge', 'Building', 'Test', 'Install'];

/** Maps raw source statuses to the plain-language progress a business owner sees — never the
 * underlying "queued/crawling/parsing/indexing" pipeline terminology. */
function currentPhase(sources: SourceStatus[]): string {
  if (sources.length === 0) return PHASES[0];
  if (sources.some(s => s.status === 'queued')) return PHASES[0];
  if (sources.some(s => s.status === 'crawling')) return PHASES[1];
  if (sources.some(s => s.status === 'parsing')) return PHASES[2];
  if (sources.some(s => s.status === 'indexing')) return PHASES[3];
  return PHASES[4];
}

function plainStatus(s: string): string {
  if (s === 'indexed') return 'Ready';
  if (s === 'failed') return "Couldn't be added";
  if (s === 'empty') return 'No content found';
  if (['queued', 'crawling', 'parsing', 'indexing'].includes(s)) return 'Updating…';
  return s;
}
function statusVariant(s: string): 'success' | 'danger' | 'accent' | 'default' {
  if (s === 'indexed') return 'success';
  if (s === 'failed' || s === 'empty') return 'danger';
  if (['queued', 'crawling', 'parsing', 'indexing'].includes(s)) return 'accent';
  return 'default';
}

export default function KnowledgeSection({ chatbotId, businessName, skipIntake, onAddUrl, onDashboard, onCancel }: KnowledgeSectionProps) {
  const [step, setStep] = useState(skipIntake ? 2 : 1);
  const [websiteUrl, setWebsiteUrl] = useState('');
  const [copied, setCopied] = useState(false);
  const [inlineCopied, setInlineCopied] = useState(false);
  const [uploadError, setUploadError] = useState('');
  const [polling, setPolling] = useState(!!skipIntake);
  const [queueing, setQueueing] = useState(false);

  const DEPLOY_URL = window.location.origin;
  const chatUrl = `${DEPLOY_URL}/api/public/chat/${chatbotId}`;

  const sourcesQuery = useSources(chatbotId, { refetchInterval: polling ? 2000 : false });
  const sources = sourcesQuery.data ?? [];

  const getEmbedCode = () => `<script>
  window.BotConfig = {
    chatUrl: "${chatUrl}"
  };
</script>
<script src="${DEPLOY_URL}/chatbot-widget.js" async></script>`;

  const getInlineEmbedCode = () => `<div id="knotbase-chat"></div>
<script>
  window.BotConfig = {
    chatUrl: "${chatUrl}",
    mode: "inline",
    container: "#knotbase-chat"
  };
</script>
<script src="${DEPLOY_URL}/chatbot-widget.js" async></script>`;

  const copyToClipboard = () => {
    navigator.clipboard.writeText(getEmbedCode());
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const copyInlineToClipboard = () => {
    navigator.clipboard.writeText(getInlineEmbedCode());
    setInlineCopied(true);
    setTimeout(() => setInlineCopied(false), 2000);
  };

  // TanStack Query's refetchInterval (above) does the actual polling; this just watches the
  // results and decides when building is done, same as the old setInterval loop used to.
  useEffect(() => {
    if (!polling) return;
    const pending = sources.some(s => ['queued', 'crawling', 'parsing', 'indexing'].includes(s.status));
    if (!pending && sources.length > 0) {
      setPolling(false);
      setStep(3);
    }
  }, [polling, sources]);

  // Safety net: never block the user in "building" forever, even if a status update is missed.
  useEffect(() => {
    if (!polling) return;
    const safety = setTimeout(() => { setPolling(false); setStep(3); }, 90000);
    return () => clearTimeout(safety);
  }, [polling]);

  const handleNext = async () => {
    if (step !== 1) return;
    if (!websiteUrl.trim()) {
      setUploadError('Add a website URL');
      return;
    }
    if (websiteUrl.trim()) {
      try { new URL(websiteUrl.trim()); } catch { setUploadError('Invalid website URL'); return; }
      if (!/^https?:\/\//i.test(websiteUrl.trim())) { setUploadError('URL must use HTTP or HTTPS'); return; }
    }
    setUploadError('');
    setQueueing(true);
    try {
      if (websiteUrl.trim() && onAddUrl) await onAddUrl(websiteUrl.trim());
    } catch (e: unknown) {
      setUploadError((e as Error).message || 'Failed to queue sources');
      setQueueing(false);
      return;
    }
    setQueueing(false);
    setStep(2);
    setPolling(true);
    setTimeout(() => sourcesQuery.refetch(), 600);
  };

  const stepIndicator = (
    <div className="flex items-center gap-2 mb-6">
      {[1, 2, 3, 4].map((s) => (
        <div key={s} className="flex items-center gap-2">
          <div className={`w-8 h-8 flex items-center justify-center border-3 border-brutal rounded-brutal text-xs font-black transition-all ${
            step > s ? 'bg-brutal-success' : step === s ? 'bg-brutal-primary scale-110' : 'bg-brutal-muted opacity-60'
          }`}>
            {step > s ? <Check className="w-4 h-4" /> : s}
          </div>
          {s < 4 && <div className={`w-6 h-[3px] transition-all ${step > s ? 'bg-brutal-success' : 'bg-brutal-muted'}`} />}
        </div>
      ))}
      <span className="ml-2 text-xs font-bold uppercase tracking-wide opacity-60">{STEP_LABELS[step - 1]}</span>
    </div>
  );

  const stepKnowledge = (
    <div className="space-y-6">
      <div className="space-y-1">
        <h3 className="text-2xl font-black uppercase">Add website knowledge</h3>
        <p className="text-sm opacity-70">The assistant will learn from this website. Custom Knowledge can be created later from the Knowledge page.</p>
      </div>
      <div className="space-y-1.5">
        <Label className="flex items-center gap-2"><Globe className="w-3.5 h-3.5" /> Website URL</Label>
        <Input type="url" value={websiteUrl} onChange={(e) => setWebsiteUrl(e.target.value)} placeholder="https://your-website.com" />
      </div>
      {uploadError && <p className="text-sm font-bold text-brutal-destructive text-center flex items-center justify-center gap-2"><AlertCircle className="w-4 h-4" />{uploadError}</p>}
    </div>
  );

  const phaseLabel = currentPhase(sources);
  const currentIdx = PHASES.indexOf(phaseLabel);
  const stepBuilding = (
    <div className="flex flex-col items-center justify-center py-8 space-y-6">
      <div className="relative">
        <div className="w-16 h-16 border-3 border-brutal rounded-brutal opacity-20" />
        <Loader2 className="absolute inset-0 m-auto w-8 h-8 animate-spin" />
      </div>
      <div className="text-center space-y-1">
        <h3 className="text-2xl font-black uppercase">{phaseLabel}…</h3>
        <p className="text-xs opacity-60">This runs in the background — you can leave this open or come back later.</p>
      </div>
      <div className="w-full max-w-sm space-y-2">
        {PHASES.slice(0, 4).map((p, i) => (
          <div key={p} className={`flex items-center gap-2 text-xs font-bold ${i < currentIdx ? 'opacity-100' : i === currentIdx ? '' : 'opacity-40'}`}>
            {i < currentIdx ? <Check className="w-3.5 h-3.5" /> : i === currentIdx ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <div className="w-3.5 h-3.5 rounded-full border-3 border-brutal" />}
            {p}
          </div>
        ))}
      </div>
      <Button variant="link" size="sm" onClick={() => sourcesQuery.refetch()}>Refresh status</Button>
    </div>
  );

  const stepTest = (
    <div className="space-y-4">
      <div className="space-y-1 text-center">
        <h3 className="text-2xl font-black uppercase flex items-center justify-center gap-2"><Sparkles className="w-5 h-5" /> Your assistant is ready</h3>
        <p className="text-sm opacity-70">Try asking it something a customer would ask.</p>
      </div>
      <TestChat chatbotId={chatbotId} businessName={businessName || 'your assistant'} />
      {sources.some(s => s.status === 'failed' || s.status === 'empty') && (
        <p className="text-xs font-bold text-brutal-destructive text-center">Some sources couldn't be added — check the Knowledge tab after setup.</p>
      )}
    </div>
  );

  const stepInstall = (
    <div className="space-y-6">
      <div className="space-y-1">
        <h3 className="text-2xl font-black uppercase">Add this assistant to your website</h3>
        <p className="text-sm opacity-70">Paste this before the closing <code className="bg-brutal-muted px-1 rounded-brutal">&lt;/body&gt;</code> tag on your website.</p>
      </div>
      <pre className="bg-brutal-fg text-brutal-bg border-3 border-brutal rounded-brutal p-6 text-xs overflow-x-auto leading-relaxed whitespace-pre-wrap break-all">
        {getEmbedCode()}
      </pre>
      <Button type="button" variant="secondary" onClick={copyToClipboard}>
        {copied ? <Check className="w-4 h-4" /> : <Copy className="w-4 h-4" />} {copied ? 'Copied' : 'Copy code'}
      </Button>
      <div className="border-3 border-brutal rounded-brutal bg-brutal-muted p-4 space-y-3">
        <div>
          <h4 className="text-sm font-semibold">Prefer an inline ask box?</h4>
          <p className="text-xs opacity-70 mt-1">This full width box expands into a chat window when a visitor clicks it.</p>
        </div>
        <pre className="bg-brutal-fg text-brutal-bg border-3 border-brutal rounded-brutal p-4 text-xs overflow-x-auto leading-relaxed whitespace-pre-wrap break-all">{getInlineEmbedCode()}</pre>
        <Button type="button" variant="secondary" onClick={copyInlineToClipboard}>
          {inlineCopied ? <Check className="w-4 h-4" /> : <Copy className="w-4 h-4" />} {inlineCopied ? 'Copied' : 'Copy inline code'}
        </Button>
      </div>
      <Button type="button" size="lg" className="w-full" onClick={onDashboard}>
        Done <ArrowRight className="w-4 h-4" />
      </Button>
    </div>
  );

  return (
    <Dialog open onOpenChange={(open) => { if (!open && step < 4) onCancel?.(); }}>
      <DialogContent className="max-w-2xl" showCloseButton={step < 4}>
        {stepIndicator}

        {step === 1 && stepKnowledge}
        {step === 2 && stepBuilding}
        {step === 3 && stepTest}
        {step === 4 && stepInstall}

        {step === 1 && (
          <div className="flex justify-between items-center mt-8 pt-6 border-t-3 border-brutal">
            <div className="text-xs opacity-50">{sources.length > 0 && `${sources.length} source(s) already added`}</div>
            <Button type="button" onClick={handleNext} disabled={queueing}>
              {queueing ? (<><Loader2 className="w-4 h-4 animate-spin" /> Queuing…</>) : (<>Continue <ArrowRight className="w-4 h-4" /></>)}
            </Button>
          </div>
        )}
        {step === 3 && (
          <div className="flex justify-end mt-6">
            <Button type="button" onClick={() => setStep(4)}>Continue to Install <ArrowRight className="w-4 h-4" /></Button>
          </div>
        )}
        {(step === 2 || step === 3) && sources.length > 0 && (
          <div className="mt-4 flex flex-wrap gap-2">
            {sources.map(s => (
              <Badge key={s.id} variant={statusVariant(s.status)}>{plainStatus(s.status)} · {s.locator.slice(0, 30)}</Badge>
            ))}
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
