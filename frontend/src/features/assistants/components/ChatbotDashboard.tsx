import { useEffect, useRef, useState } from 'react';
import {
  ArrowLeft, Bot, Eye, MessageSquare,
  Trash2, ArrowUpRight, Copy, Check,
  Download, RefreshCw, X, Upload, AlertCircle, Palette, Save, Smartphone
} from 'lucide-react';
import { Chatbot } from '@/types';
import { motion } from 'motion/react';
import KnowledgeFilesEditor from './KnowledgeFilesEditor';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Tabs, TabsContent } from '@/components/ui/tabs';
import { messagesExportUrl, sendHumanReply, setConversationTakeover } from '../api';
import {
  useAppearance, useMessages, usePromptExtras, useRecrawl, useSources,
  useUpdateAssistant, useWhatsAppSettings,
} from '../hooks';
import type { ChatbotTab } from '@/app/routes';

interface ChatbotDashboardProps {
  chatbot: Chatbot;
  activeTab?: ChatbotTab;
  onTabChange?: (tab: ChatbotTab) => void;
  onDeleteBot?: (id: string) => void;
  onChatbotUpdate?: (id: string, updates: Partial<Chatbot>) => void;
}

interface MessageRow {
  id: string;
  role: string;
  content: string;
  ip: string;
  userIdentifier: string;
  model: string;
  createdAt: string;
}

function plainSourceStatus(s: string): string {
  if (s === 'indexed') return 'Ready';
  if (s === 'failed') return "Couldn't be added";
  if (s === 'empty') return 'No content found';
  if (['queued', 'crawling', 'parsing', 'indexing'].includes(s)) return 'Updating…';
  return s;
}
function sourceStatusVariant(s: string): 'default' | 'accent' | 'success' | 'danger' {
  if (s === 'indexed') return 'success';
  if (s === 'failed' || s === 'empty') return 'danger';
  if (['queued', 'crawling', 'parsing', 'indexing'].includes(s)) return 'accent';
  return 'default';
}

const DEFAULT_APPEARANCE = { name: '', avatar: '', widgetIcon: '' };
const DEFAULT_PROMPT_EXTRAS = { systemPromptExtra: '', userPromptExtra: '' };
const DEFAULT_WHATSAPP = { phoneNumberId: '', accessToken: '', appSecret: '', verifyToken: '' };
// Fallbacks only; the real limits come from the server with the saved values so the two
// cannot drift apart.
const FALLBACK_LIMITS = { systemPromptExtraLimit: 5000, userPromptExtraLimit: 500 };

export default function ChatbotDashboard({
  chatbot, activeTab: controlledTab, onTabChange, onDeleteBot, onChatbotUpdate
}: ChatbotDashboardProps) {
  const [localActiveTab, setLocalActiveTab] = useState<ChatbotTab>('test');
  const [copied, setCopied] = useState(false);
  const [inlineCopied, setInlineCopied] = useState(false);
  // The preview iframe loads the real widget once and fetches appearance itself on that
  // first load only — bumping this remounts the iframe so a saved change shows up without
  // the admin having to manually reload the page.
  const [previewRefreshKey, setPreviewRefreshKey] = useState(0);
  const activeTab = controlledTab ?? localActiveTab;

  const sourcesQuery = useSources(chatbot._id);
  const sources = sourcesQuery.data ?? [];
  const messagesQuery = useMessages(chatbot._id, activeTab === 'chats', activeTab === 'chats' ? 3000 : false);
  const messages: MessageRow[] = messagesQuery.data ?? [];
  const appearanceQuery = useAppearance(chatbot._id);
  const promptExtrasQuery = usePromptExtras(chatbot._id);
  const whatsappQuery = useWhatsAppSettings(chatbot._id);
  const updateAssistant = useUpdateAssistant(chatbot._id);
  const recrawl = useRecrawl(chatbot._id);

  // Editable draft, seeded from the fetched appearance once it arrives — the classic
  // "query owns the source of truth, a local draft owns the form" split.
  const [appearance, setAppearance] = useState(DEFAULT_APPEARANCE);
  const [appearanceMsg, setAppearanceMsg] = useState('');

  useEffect(() => {
    if (!appearanceQuery.data) return;
    const data = appearanceQuery.data;
    setAppearance({
      name: data.name || chatbot.name,
      avatar: data.avatar || '',
      widgetIcon: data.widgetIcon || '',
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [appearanceQuery.data]);

  // Editable draft for the two prompt additions. Seeded once per assistant rather than on every
  // query result: a background refetch mid-edit must not overwrite what is being typed.
  const [promptExtras, setPromptExtras] = useState(DEFAULT_PROMPT_EXTRAS);
  const [promptExtrasMsg, setPromptExtrasMsg] = useState('');
  const seededPromptExtrasFor = useRef<string | null>(null);
  const [whatsapp, setWhatsapp] = useState(DEFAULT_WHATSAPP);
  const [whatsappMsg, setWhatsappMsg] = useState('');
  const [webhookCopied, setWebhookCopied] = useState(false);
  const seededWhatsappFor = useRef<string | null>(null);

  useEffect(() => {
    const data = promptExtrasQuery.data;
    if (!data || seededPromptExtrasFor.current === chatbot._id) return;
    seededPromptExtrasFor.current = chatbot._id;
    setPromptExtras({
      systemPromptExtra: data.systemPromptExtra || '',
      userPromptExtra: data.userPromptExtra || '',
    });
  }, [promptExtrasQuery.data, chatbot._id]);

  useEffect(() => {
    const data = whatsappQuery.data;
    if (!data || seededWhatsappFor.current === chatbot._id) return;
    seededWhatsappFor.current = chatbot._id;
    setWhatsapp({ ...DEFAULT_WHATSAPP, phoneNumberId: data.phoneNumberId || '' });
  }, [whatsappQuery.data, chatbot._id]);

  const DEPLOY_URL = window.location.origin;
  const whatsappWebhookUrl = `${DEPLOY_URL}/api/whatsapp/webhook/${chatbot._id}`;
  const embedCode = `<script>
  window.BotConfig = {
    chatUrl: "${DEPLOY_URL}/api/public/chat/${chatbot._id}"
  };
</script>
<script src="${DEPLOY_URL}/chatbot-widget.js" async></script>`;

  const inlineEmbedCode = `<div id="knotbase-chat"></div>
<script>
  window.BotConfig = {
    chatUrl: "${DEPLOY_URL}/api/public/chat/${chatbot._id}",
    mode: "inline",
    container: "#knotbase-chat"
  };
</script>
<script src="${DEPLOY_URL}/chatbot-widget.js" async></script>`;

  const copyToClipboard = () => {
    navigator.clipboard.writeText(embedCode);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const copyInlineToClipboard = () => {
    navigator.clipboard.writeText(inlineEmbedCode);
    setInlineCopied(true);
    setTimeout(() => setInlineCopied(false), 2000);
  };

  const handleRecrawl = async () => {
    try {
      await recrawl.mutateAsync();
    } catch { /* surfaced via recrawl.isError below */ }
  };

  const handleAppearanceSave = async () => {
    setAppearanceMsg('');
    try {
      await updateAssistant.mutateAsync({
        avatar: appearance.avatar,
        widgetIcon: appearance.widgetIcon,
      });
      setAppearanceMsg('Saved');
      const wasDataUrl = appearance.widgetIcon.startsWith('data:image');
      const wasAvatarDataUrl = appearance.avatar.startsWith('data:image');
      if (onChatbotUpdate) {
        const cleanAvatar = appearance.avatar.startsWith('data:image') ? `/api/public/avatar/${chatbot._id}` : appearance.avatar.split('?')[0];
        onChatbotUpdate(chatbot._id, { avatar: cleanAvatar });
      }
      await appearanceQuery.refetch();
      if (wasDataUrl) setAppearance(prev => ({ ...prev, widgetIcon: `/api/public/widget-icon/${chatbot._id}?v=${Date.now()}` }));
      if (wasAvatarDataUrl) setAppearance(prev => ({ ...prev, avatar: `/api/public/avatar/${chatbot._id}?v=${Date.now()}` }));
      setPreviewRefreshKey(k => k + 1);
      setTimeout(() => setAppearanceMsg(''), 2000);
    } catch (e: unknown) {
      setAppearanceMsg((e as Error).message);
    }
  };

  const handlePromptExtrasSave = async () => {
    setPromptExtrasMsg('');
    try {
      await updateAssistant.mutateAsync({
        systemPromptExtra: promptExtras.systemPromptExtra,
        userPromptExtra: promptExtras.userPromptExtra,
      });
      setPromptExtrasMsg('Saved. The assistant uses this from its next message.');
      setTimeout(() => setPromptExtrasMsg(''), 4000);
    } catch (e: unknown) {
      setPromptExtrasMsg((e as Error).message);
    }
  };

  const handleWhatsAppSave = async () => {
    setWhatsappMsg('');
    const patch: Record<string, string> = { whatsappPhoneNumberId: whatsapp.phoneNumberId };
    if (whatsapp.accessToken) patch.whatsappAccessToken = whatsapp.accessToken;
    if (whatsapp.appSecret) patch.whatsappAppSecret = whatsapp.appSecret;
    if (whatsapp.verifyToken) patch.whatsappVerifyToken = whatsapp.verifyToken;
    try {
      await updateAssistant.mutateAsync(patch);
      setWhatsapp((current) => ({ ...current, accessToken: '', appSecret: '', verifyToken: '' }));
      await whatsappQuery.refetch();
      setWhatsappMsg('Saved. Complete the webhook setup in Meta, then message your WhatsApp number.');
    } catch (e: unknown) {
      setWhatsappMsg((e as Error).message);
    }
  };

  const clearWhatsApp = async () => {
    if (!confirm('Disconnect WhatsApp and remove its saved credentials?')) return;
    setWhatsappMsg('');
    try {
      await updateAssistant.mutateAsync({
        whatsappPhoneNumberId: '', whatsappAccessToken: '', whatsappAppSecret: '', whatsappVerifyToken: '',
      });
      setWhatsapp(DEFAULT_WHATSAPP);
      await whatsappQuery.refetch();
      setWhatsappMsg('WhatsApp disconnected.');
    } catch (e: unknown) {
      setWhatsappMsg((e as Error).message);
    }
  };

  const downloadChats = (format: 'csv' | 'json') => {
    window.open(messagesExportUrl(chatbot._id, format), '_blank');
  };

  const websitePages = sources.filter(s => s.type === 'url');
  const promptExtraLimits = promptExtrasQuery.data ?? FALLBACK_LIMITS;
  const systemPromptOver = promptExtras.systemPromptExtra.trim().length > promptExtraLimits.systemPromptExtraLimit;
  const userPromptOver = promptExtras.userPromptExtra.trim().length > promptExtraLimits.userPromptExtraLimit;
  const whatsappSaved = whatsappQuery.data;

  const renderTest = () => (
    <motion.div key="test" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }} className="space-y-6">
      <h3 className="font-semibold flex items-center gap-2">Preview</h3>

      <div className="grid gap-6 lg:grid-cols-[340px_1fr] lg:items-start">
        <div className="rounded-brutal border-3 border-brutal bg-brutal-bg px-6 py-5 space-y-5">
          <h4 className="text-sm font-bold uppercase tracking-wide flex items-center gap-2"><Palette className="w-4 h-4" /> Appearance</h4>

          <div className="space-y-3">
            <label className="text-xs font-medium opacity-70">Logo / avatar</label>
            <div className="flex items-center gap-4">
              <div className="w-16 h-16 rounded-xl border-3 border-brutal bg-brutal-muted flex items-center justify-center overflow-hidden shrink-0">
                {appearance.avatar ? <img src={appearance.avatar} alt="avatar" className="w-full h-full object-cover" /> : <Bot className="w-6 h-6 opacity-60" />}
              </div>
              <div className="space-y-1.5">
                <label className="inline-flex h-9 items-center gap-2 border-3 border-brutal rounded-lg px-3 text-sm cursor-pointer hover:bg-brutal-muted">
                  <Upload className="w-4 h-4" /> Upload
                  <input type="file" accept="image/*" className="hidden" onChange={e=>{
                    const f=e.target.files?.[0]; if(!f) return;
                    if(f.size>2*1024*1024) { setAppearanceMsg('Logo must be under 2MB'); return; }
                    const r=new FileReader();
                    r.onload=()=>{
                      const dataUrl = String(r.result);
                      const img = new Image();
                      img.onload=()=>{
                        if(img.width!==img.height){ setAppearanceMsg('Logo must be square (equal width and height)'); return; }
                        if(img.width>1000){ setAppearanceMsg('Logo dimensions must not exceed 1000x1000 pixels'); return; }
                        setAppearance({...appearance, avatar: dataUrl});
                      };
                      img.onerror=()=>{ setAppearanceMsg('Failed to load image'); };
                      img.src=dataUrl;
                    };
                    r.readAsDataURL(f);
                  }} />
                </label>
                {appearance.avatar && <button onClick={()=>setAppearance({...appearance, avatar:''})} className="block text-xs opacity-70 hover:opacity-100"><X className="w-3 h-3 inline" /> Clear</button>}
              </div>
            </div>
            {appearance.avatar && appearance.avatar.startsWith('data:image') && (
              <div className="text-xs bg-brutal-accent text-brutal-accent-fg border-3 border-brutal rounded-brutal p-2 font-medium">New image selected — click <b>Save appearance</b> to store.</div>
            )}
          </div>

          <div className="space-y-3 border-t-3 border-brutal pt-5">
            <label className="text-xs font-medium opacity-70">Widget icon (floating button)</label>
            <div className="flex items-center gap-4">
              <div className="w-16 h-16 rounded-xl border-3 border-brutal bg-brutal-muted flex items-center justify-center overflow-hidden shrink-0">
                {appearance.widgetIcon ? <img src={appearance.widgetIcon} alt="widget icon" className="w-full h-full object-cover" /> : <Bot className="w-6 h-6 opacity-60" />}
              </div>
              <div className="space-y-1.5">
                <label className="inline-flex h-9 items-center gap-2 border-3 border-brutal rounded-lg px-3 text-sm cursor-pointer hover:bg-brutal-muted">
                  <Upload className="w-4 h-4" /> Upload
                  <input type="file" accept="image/png,image/jpeg,image/webp,image/gif" className="hidden" onChange={e=>{
                    const f=e.target.files?.[0]; if(!f) return;
                    const allowed = ["image/png", "image/jpeg", "image/webp", "image/gif"];
                    if (!allowed.includes(f.type)) { setAppearanceMsg('Only PNG, JPG, WEBP, or GIF allowed'); return; }
                    if (f.size > 1 * 1024 * 1024) { setAppearanceMsg('Widget icon must be under 1 MB'); return; }
                    setAppearanceMsg('');
                    const r=new FileReader();
                    r.onload = () => setAppearance({...appearance, widgetIcon: String(r.result)});
                    r.readAsDataURL(f);
                  }} />
                </label>
                {appearance.widgetIcon && <button onClick={()=>setAppearance({...appearance, widgetIcon:''})} className="block text-xs opacity-70 hover:opacity-100"><X className="w-3 h-3 inline" /> Clear</button>}
              </div>
            </div>
            {appearance.widgetIcon && appearance.widgetIcon.startsWith('data:image') && (
              <div className="text-xs bg-brutal-accent text-brutal-accent-fg border-3 border-brutal rounded-brutal p-2 font-medium">New image selected — click <b>Save appearance</b> to store.</div>
            )}
          </div>

          <div className="border-t-3 border-brutal pt-5 flex items-center gap-3">
            <Button onClick={handleAppearanceSave} disabled={updateAssistant.isPending} size="sm" className="flex-1 justify-center">
              <Save className="w-4 h-4" /> {updateAssistant.isPending ? 'Saving…' : 'Save appearance'}
            </Button>
          </div>
          {appearanceMsg && <span className="block text-xs opacity-70">{appearanceMsg}</span>}
        </div>

        <div className="rounded-brutal border-3 border-brutal bg-brutal-bg p-4 overflow-hidden">
          <iframe
            key={previewRefreshKey}
            title="Assistant preview"
            src={`/widget-preview.html?chatUrl=${encodeURIComponent(`${window.location.origin}/api/public/chat/${chatbot._id}`)}`}
            style={{ width: '100%', maxWidth: 440, height: 650, border: 'none', background: 'transparent', display: 'block' }}
          />
        </div>
      </div>
    </motion.div>
  );

  const renderKnowledge = () => (
    <motion.div key="knowledge" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }} className="space-y-6">
      <h3 className="font-semibold">Knowledge</h3>

      {recrawl.isError && (
        <div className="text-xs text-brutal-destructive">{(recrawl.error as Error).message}</div>
      )}

      <section className="rounded-brutal border-3 border-brutal bg-brutal-bg p-5 space-y-3">
        <div>
          <h3 className="font-semibold">Learned from website</h3>
          <p className="mt-1 text-xs opacity-70">This knowledge is generated from the website and is read-only. Use “Update from website” to refresh it.</p>
        </div>
        {sourcesQuery.isLoading ? <div className="text-sm opacity-70">Loading…</div> : (
          <>
          {websitePages.length > 0 && (
            <div className="space-y-2">
              {websitePages.map(s => (
                <div key={s.id} className="rounded-brutal border-3 border-brutal bg-brutal-bg p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant={sourceStatusVariant(s.status)}>{plainSourceStatus(s.status)}</Badge>
                      <span className="text-xs opacity-60">Last crawled {new Date(s.updatedAt).toLocaleString()}</span>
                      {typeof s.pageCount === 'number' && (
                        <span className="text-xs opacity-60">• {s.pageCount} {s.pageCount === 1 ? 'page' : 'pages'} crawled</span>
                      )}
                    </div>
                    <div className="font-medium text-sm truncate mt-1">{s.locator}</div>
                    {s.error && <div className="text-xs text-brutal-destructive mt-1 flex items-center gap-1"><AlertCircle className="w-3 h-3" /> {s.error}</div>}
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <button onClick={handleRecrawl} disabled={recrawl.isPending || !chatbot.website} className="inline-flex items-center gap-1 border-3 border-brutal rounded-brutal bg-brutal-bg px-3 py-1.5 text-xs font-bold uppercase hover:bg-brutal-muted disabled:opacity-40">
                      <RefreshCw className={`w-3 h-3 ${recrawl.isPending ? 'animate-spin' : ''}`} /> Update from website
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
          {websitePages.length === 0 && (
            <div className="flex flex-col items-start justify-between gap-3 py-4 sm:flex-row sm:items-center">
              <div className="min-w-0">
                <p className="text-sm opacity-60">No website knowledge has been learned yet.</p>
                {chatbot.website && <p className="mt-1 truncate text-xs opacity-60">{chatbot.website}</p>}
              </div>
              {chatbot.website && (
                <button
                  onClick={handleRecrawl}
                  disabled={recrawl.isPending}
                  className="inline-flex shrink-0 items-center gap-1 border-3 border-brutal rounded-brutal bg-brutal-primary px-3 py-1.5 text-xs font-bold uppercase shadow-brutal-sm hover:shadow-brutal disabled:opacity-40"
                >
                  <RefreshCw className={`w-3 h-3 ${recrawl.isPending ? 'animate-spin' : ''}`} /> Learn from website
                </button>
              )}
            </div>
          )}
        </>
      )}
      </section>

      <KnowledgeFilesEditor chatbotId={chatbot._id} />

      <div className="rounded-brutal border-3 border-brutal bg-brutal-bg p-5 space-y-5">
        <div>
          <h3 className="font-semibold">Extra instructions</h3>
          <p className="text-sm opacity-70 mt-1">
            Optional. These are added to what the AI is told, on top of the built-in instructions and your
            knowledge files. Leave them empty to keep the default behaviour. Saved changes apply from the
            assistant's next message, here in Test and in the embedded widget.
          </p>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="system-prompt-extra">Added to the system prompt</Label>
          <Textarea
            id="system-prompt-extra"
            rows={5}
            value={promptExtras.systemPromptExtra}
            onChange={(e) => setPromptExtras({ ...promptExtras, systemPromptExtra: e.target.value })}
            variant={systemPromptOver ? 'error' : 'default'}
            placeholder={'e.g. Always answer in German.\nNever discuss pricing — point people to the contact form.'}
          />
          <div className="flex flex-wrap items-start justify-between gap-2">
            <p className="text-xs opacity-70 max-w-2xl">
              Standing rules for every conversation — tone, language, what to emphasise or avoid. Visitors
              never see this text. It can't override the assistant's grounding: it will still answer only
              from your knowledge and still refuse to invent prices, opening hours or policies.
            </p>
            <span className={`text-xs shrink-0 ${systemPromptOver ? 'text-brutal-destructive font-bold' : 'opacity-60'}`}>
              {promptExtras.systemPromptExtra.trim().length} / {promptExtraLimits.systemPromptExtraLimit}
            </span>
          </div>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="user-prompt-extra">Added to every visitor message</Label>
          <Textarea
            id="user-prompt-extra"
            rows={2}
            value={promptExtras.userPromptExtra}
            onChange={(e) => setPromptExtras({ ...promptExtras, userPromptExtra: e.target.value })}
            variant={userPromptOver ? 'error' : 'default'}
            placeholder="e.g. Keep the answer under three sentences."
          />
          <div className="flex flex-wrap items-start justify-between gap-2">
            <p className="text-xs opacity-70 max-w-2xl">
              Attached to the end of each message sent to the AI — the opening greeting included — so it's
              the last thing read before answering. That makes it stick better than a standing rule, which
              suits a short nudge that keeps getting ignored. It's re-sent with every single message, so keep
              it brief. Visitors never see it, and their message is stored exactly as they typed it.
            </p>
            <span className={`text-xs shrink-0 ${userPromptOver ? 'text-brutal-destructive font-bold' : 'opacity-60'}`}>
              {promptExtras.userPromptExtra.trim().length} / {promptExtraLimits.userPromptExtraLimit}
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <Button onClick={handlePromptExtrasSave} disabled={updateAssistant.isPending || systemPromptOver || userPromptOver}>
            <Save className="w-4 h-4" /> {updateAssistant.isPending ? 'Saving…' : 'Save instructions'}
          </Button>
          {promptExtrasQuery.isError && <span className="text-xs text-brutal-destructive">Couldn't load the saved instructions.</span>}
          {promptExtrasMsg && <span className="text-xs opacity-70">{promptExtrasMsg}</span>}
        </div>
      </div>
    </motion.div>
  );

  const renderInstall = () => (
    <motion.div key="install" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }} className="space-y-4">
      <div>
        <h3 className="text-sm font-semibold">Choose how visitors should start a conversation</h3>
        <p className="text-xs opacity-70 mt-1">Both options use this assistant, stream responses, and remember each visitor’s conversation.</p>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-brutal border-3 border-brutal bg-brutal-bg p-5 space-y-4">
          <div className="flex justify-between items-start gap-3">
            <div>
              <h4 className="text-sm font-semibold">Floating chat bubble</h4>
              <p className="text-xs opacity-70 mt-1">A button stays in the corner of the page.</p>
            </div>
            <button onClick={copyToClipboard} className="inline-flex items-center gap-2 border-3 border-brutal rounded-brutal bg-brutal-primary px-3 py-1.5 text-xs font-bold uppercase shadow-brutal-sm hover:shadow-brutal shrink-0">
              {copied ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />} {copied ? 'Copied' : 'Copy'}
            </button>
          </div>
          <pre className="bg-brutal-fg text-brutal-bg p-4 rounded-lg text-xs overflow-x-auto whitespace-pre-wrap break-all max-h-64">{embedCode}</pre>
        </div>
        <div className="rounded-brutal border-3 border-brutal bg-brutal-bg p-5 space-y-4">
          <div className="flex justify-between items-start gap-3">
            <div>
              <h4 className="text-sm font-semibold">Inline ask box</h4>
              <p className="text-xs opacity-70 mt-1">A full width search style box expands into chat when clicked.</p>
            </div>
            <button onClick={copyInlineToClipboard} className="inline-flex items-center gap-2 border-3 border-brutal rounded-brutal bg-brutal-primary px-3 py-1.5 text-xs font-bold uppercase shadow-brutal-sm hover:shadow-brutal shrink-0">
              {inlineCopied ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />} {inlineCopied ? 'Copied' : 'Copy'}
            </button>
          </div>
          <pre className="bg-brutal-fg text-brutal-bg p-4 rounded-lg text-xs overflow-x-auto whitespace-pre-wrap break-all max-h-64">{inlineEmbedCode}</pre>
        </div>
      </div>
      <p className="text-xs opacity-70">Paste the selected snippet where you want the assistant to appear. The inline option includes its own container element.</p>

      <div className="rounded-brutal border-3 border-brutal bg-brutal-bg p-5 space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <Smartphone className="w-4 h-4" />
              <h3 className="font-semibold">WhatsApp</h3>
            </div>
            <p className="text-sm opacity-70 mt-1 max-w-2xl">
              Connect a number from Meta's WhatsApp Cloud API. When someone messages that number, this
              assistant replies using the same knowledge, instructions, and conversation history as the web chat.
            </p>
          </div>
          <Badge variant={whatsappSaved?.configured ? 'success' : 'default'}>
            {whatsappSaved?.configured ? 'Configured' : 'Not configured'}
          </Badge>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="whatsapp-webhook-url">Callback URL</Label>
          <div className="flex gap-2">
            <Input id="whatsapp-webhook-url" readOnly value={whatsappWebhookUrl} />
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                navigator.clipboard.writeText(whatsappWebhookUrl);
                setWebhookCopied(true);
                setTimeout(() => setWebhookCopied(false), 2000);
              }}
            >
              {webhookCopied ? <Check className="w-4 h-4" /> : <Copy className="w-4 h-4" />}
              {webhookCopied ? 'Copied' : 'Copy'}
            </Button>
          </div>
          <p className="text-xs opacity-70">Enter this as the callback URL under WhatsApp → Configuration in your Meta app.</p>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div className="space-y-1.5">
            <Label htmlFor="whatsapp-phone-number-id">Phone number ID</Label>
            <Input
              id="whatsapp-phone-number-id"
              inputMode="numeric"
              value={whatsapp.phoneNumberId}
              onChange={(e) => setWhatsapp({ ...whatsapp, phoneNumberId: e.target.value })}
              placeholder="e.g. 123456789012345"
            />
            <p className="text-xs opacity-70">From WhatsApp → API Setup. This is the numeric ID, not the displayed phone number.</p>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="whatsapp-access-token">Permanent access token</Label>
            <Input
              id="whatsapp-access-token"
              type="password"
              autoComplete="new-password"
              value={whatsapp.accessToken}
              onChange={(e) => setWhatsapp({ ...whatsapp, accessToken: e.target.value })}
              placeholder={whatsappSaved?.hasAccessToken ? 'Saved — enter a new token to replace it' : 'Paste the Meta access token'}
            />
            <p className="text-xs opacity-70">Use a permanent system-user token for production. It is encrypted after saving.</p>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="whatsapp-app-secret">Meta app secret</Label>
            <Input
              id="whatsapp-app-secret"
              type="password"
              autoComplete="new-password"
              value={whatsapp.appSecret}
              onChange={(e) => setWhatsapp({ ...whatsapp, appSecret: e.target.value })}
              placeholder={whatsappSaved?.hasAppSecret ? 'Saved — enter a new secret to replace it' : 'From App settings → Basic'}
            />
            <p className="text-xs opacity-70">Used to verify that incoming webhook requests really came from Meta.</p>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="whatsapp-verify-token">Webhook verify token</Label>
            <Input
              id="whatsapp-verify-token"
              type="password"
              autoComplete="new-password"
              value={whatsapp.verifyToken}
              onChange={(e) => setWhatsapp({ ...whatsapp, verifyToken: e.target.value })}
              placeholder={whatsappSaved?.hasVerifyToken ? 'Saved — enter a new token to replace it' : 'Choose a private random value'}
            />
            <p className="text-xs opacity-70">Choose this value yourself, save it here, then enter the same value when Meta verifies the callback.</p>
          </div>
        </div>

        <div className="rounded-brutal border-3 border-brutal bg-brutal-muted p-4 text-xs space-y-1">
          <div className="font-semibold">Finish in Meta</div>
          <ol className="list-decimal pl-5 space-y-1 opacity-80">
            <li>Save all four fields above.</li>
            <li>Add the callback URL and the same verify token in WhatsApp → Configuration.</li>
            <li>Subscribe the webhook to the <code>messages</code> field.</li>
            <li>Send a text to the connected WhatsApp number to test the assistant.</li>
          </ol>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <Button onClick={handleWhatsAppSave} disabled={updateAssistant.isPending || whatsappQuery.isLoading}>
            <Save className="w-4 h-4" /> {updateAssistant.isPending ? 'Saving…' : 'Save WhatsApp settings'}
          </Button>
          {(whatsappSaved?.phoneNumberId || whatsappSaved?.hasAccessToken || whatsappSaved?.hasAppSecret || whatsappSaved?.hasVerifyToken) && (
            <Button type="button" variant="outline" onClick={clearWhatsApp} disabled={updateAssistant.isPending}>
              Disconnect
            </Button>
          )}
          {whatsappQuery.isError && <span className="text-xs text-brutal-destructive">Couldn't load WhatsApp settings.</span>}
          {whatsappMsg && <span className="text-xs opacity-70">{whatsappMsg}</span>}
        </div>
      </div>

      <div className="rounded-brutal border-3 border-brutal bg-brutal-bg p-5">
        <h3 className="font-semibold text-brutal-destructive">Danger zone</h3>
        <p className="text-xs opacity-70 mt-1">Delete this assistant and everything it knows — chats, knowledge, and settings.</p>
        <button onClick={() => onDeleteBot?.(chatbot._id)} className="mt-4 inline-flex items-center gap-2 border-3 border-brutal rounded-brutal bg-brutal-destructive px-4 py-2 text-sm font-bold uppercase hover:shadow-brutal">
          <Trash2 className="w-4 h-4" /> Delete assistant
        </button>
      </div>
    </motion.div>
  );

  const [selectedUser, setSelectedUser] = useState<string | null>(null);
  const [humanReply, setHumanReply] = useState('');
  const [humanReplyError, setHumanReplyError] = useState('');
  const [takeoverReady, setTakeoverReady] = useState(false);
  const [sendingHumanReply, setSendingHumanReply] = useState(false);

  useEffect(() => {
    if (activeTab !== 'chats' || !selectedUser) {
      setTakeoverReady(false);
      return;
    }
    let active = true;
    const renew = async () => {
      try {
        await setConversationTakeover(chatbot._id, selectedUser, true);
        if (active) {
          setTakeoverReady(true);
          setHumanReplyError('');
        }
      } catch (error) {
        if (active) {
          setTakeoverReady(false);
          setHumanReplyError((error as Error).message);
        }
      }
    };
    void renew();
    const heartbeat = window.setInterval(renew, 30_000);
    return () => {
      active = false;
      window.clearInterval(heartbeat);
      setTakeoverReady(false);
      void setConversationTakeover(chatbot._id, selectedUser, false).catch(() => {});
    };
  }, [activeTab, chatbot._id, selectedUser]);

  const handleHumanReply = async () => {
    const content = humanReply.trim();
    if (!selectedUser || !content || !takeoverReady || sendingHumanReply) return;
    setSendingHumanReply(true);
    setHumanReplyError('');
    try {
      await sendHumanReply(chatbot._id, selectedUser, content);
      setHumanReply('');
      await messagesQuery.refetch();
    } catch (error) {
      setHumanReplyError((error as Error).message);
    } finally {
      setSendingHumanReply(false);
    }
  };
  const grouped = (() => {
    const map = new Map<string, MessageRow[]>();
    for (const m of messages) {
      const key = (m.userIdentifier && m.userIdentifier !== 'anon' ? m.userIdentifier : m.ip) || m.ip || 'unknown';
      if (!map.has(key)) map.set(key, []);
      map.get(key)!.push(m);
    }
    for (const arr of map.values()) arr.sort((a,b)=> new Date(a.createdAt).getTime() - new Date(b.createdAt).getTime());
    return Array.from(map.entries()).map(([user, msgs]) => {
      const last = msgs[msgs.length - 1];
      const first = msgs[0];
      return { user, msgs, count: msgs.length, lastAt: last.createdAt, firstAt: first.createdAt, lastIp: last.ip };
    }).sort((a,b)=> new Date(b.lastAt).getTime() - new Date(a.lastAt).getTime());
  })();
  const selectedGroup = selectedUser ? grouped.find(g=>g.user===selectedUser) : null;

  const renderChats = () => (
    <motion.div key="chats" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }} className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="font-semibold">Conversations {selectedUser ? `— ${selectedUser.slice(0,24)}` : `(${grouped.length} visitors, ${messages.length} msgs)`}</h3>
        <div className="flex items-center gap-2">
          {selectedUser && <button onClick={()=>setSelectedUser(null)} className="inline-flex items-center gap-1 border-3 border-brutal rounded-brutal bg-brutal-bg px-3 py-1.5 text-xs font-bold uppercase hover:bg-brutal-muted"><ArrowLeft className="w-3 h-3" /> Back</button>}
          <button onClick={() => messagesQuery.refetch()} className="inline-flex items-center gap-1 border-3 border-brutal rounded-brutal bg-brutal-bg px-3 py-1.5 text-xs font-bold uppercase hover:bg-brutal-muted"><RefreshCw className="w-3 h-3" /> Refresh</button>
          <button onClick={()=>downloadChats('csv')} className="inline-flex items-center gap-1 border-3 border-brutal rounded-brutal bg-brutal-primary px-3 py-1.5 text-xs font-bold uppercase shadow-brutal-sm hover:shadow-brutal hover:-translate-x-0.5 hover:-translate-y-0.5"><Download className="w-3 h-3" /> CSV</button>
          <button onClick={()=>downloadChats('json')} className="inline-flex items-center gap-1 border-3 border-brutal rounded-brutal bg-brutal-bg px-3 py-1.5 text-xs font-bold uppercase hover:bg-brutal-muted">JSON</button>
        </div>
      </div>

      {messagesQuery.isLoading ? <div className="text-sm opacity-70">Loading…</div> : messages.length === 0 ? (
        <div className="rounded-brutal border-3 border-dashed border-brutal text-center py-16">
          <MessageSquare className="w-10 h-10 opacity-10 mx-auto" />
          <div className="mt-3 font-medium">No conversations yet</div>
          <div className="text-xs opacity-70 max-w-sm mx-auto mt-1">When visitors chat via the embed, their conversations appear here — grouped by visitor.</div>
        </div>
      ) : selectedUser && selectedGroup ? (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="opacity-70">{selectedGroup.count} messages • from {new Date(selectedGroup.firstAt).toLocaleDateString()} to {new Date(selectedGroup.lastAt).toLocaleDateString()}</span>
            <Badge variant={takeoverReady ? 'success' : 'accent'}>{takeoverReady ? 'Human takeover active' : 'Starting takeover…'}</Badge>
          </div>
          <div className="rounded-brutal border-3 border-brutal bg-brutal-bg p-0 overflow-hidden">
            <div className="max-h-[480px] overflow-y-auto divide-y-3 divide-brutal">
              {(() => {
                const byDate = new Map<string, MessageRow[]>();
                for (const m of selectedGroup.msgs) {
                  const d = new Date(m.createdAt).toLocaleDateString();
                  if (!byDate.has(d)) byDate.set(d, []);
                  byDate.get(d)!.push(m);
                }
                return Array.from(byDate.entries()).map(([date, list]) => (
                  <div key={date}>
                    <div className="sticky top-0 bg-brutal-muted px-3 py-1 text-xs font-bold opacity-70 border-y-3 border-brutal">{date}</div>
                    <div className="p-3 space-y-2">
                      {list.map(m=>(
                        <div key={m.id} className={`flex ${m.role==='user' ? 'justify-end' : 'justify-start'}`}>
                          <div className={`max-w-[80%] rounded-2xl px-3 py-2 text-sm ${m.role==='user' ? 'bg-brutal-primary text-brutal-fg rounded-br-sm' : 'bg-brutal-muted text-brutal-fg rounded-bl-sm'}`}>
                            <div className="break-words whitespace-pre-wrap">{m.content}</div>
                            <div className={`text-xs mt-1 ${m.role==='user' ? 'opacity-70' : 'opacity-60'}`}>{new Date(m.createdAt).toLocaleTimeString()}</div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                ));
              })()}
            </div>
          </div>
          <div className="rounded-brutal border-3 border-brutal bg-brutal-bg p-3">
            <div className="flex items-end gap-2">
              <Textarea
                value={humanReply}
                onChange={(event) => setHumanReply(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' && !event.shiftKey) {
                    event.preventDefault();
                    void handleHumanReply();
                  }
                }}
                rows={2}
                maxLength={4000}
                placeholder="Reply as a human…"
                disabled={!takeoverReady || sendingHumanReply}
              />
              <Button onClick={handleHumanReply} disabled={!takeoverReady || !humanReply.trim() || sendingHumanReply}>
                <ArrowUpRight className="h-4 w-4" /> {sendingHumanReply ? 'Sending…' : 'Send'}
              </Button>
            </div>
            <div className="mt-2 text-xs opacity-70">
              The assistant stays paused for this visitor while this conversation is open.
            </div>
            {humanReplyError && <div className="mt-2 text-xs text-brutal-destructive">{humanReplyError}</div>}
          </div>
        </div>
      ) : (
        <div className="rounded-brutal border-3 border-brutal bg-brutal-bg p-0 overflow-hidden">
          <div className="divide-y-3 divide-brutal">
            {grouped.map(g=>(
              <button key={g.user} onClick={()=>setSelectedUser(g.user)} className="w-full text-left px-4 py-3 hover:bg-brutal-muted flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <div className="text-sm truncate">{g.count} messages</div>
                  <div className="text-xs opacity-60 truncate max-w-md">{g.msgs[g.msgs.length-1]?.content.slice(0,80)}</div>
                </div>
                <div className="shrink-0 text-xs opacity-60 flex items-center gap-2">
                  <span>{new Date(g.lastAt).toLocaleDateString()}</span>
                  <ArrowUpRight className="w-3 h-3" />
                </div>
              </button>
            ))}
          </div>
        </div>
      )}
    </motion.div>
  );

  return (
    <div className="space-y-6">
      <Tabs value={activeTab} onValueChange={(v) => {
        const nextTab = v as ChatbotTab;
        setLocalActiveTab(nextTab);
        onTabChange?.(nextTab);
      }}>
        <TabsContent value="test">{renderTest()}</TabsContent>
        <TabsContent value="knowledge">{renderKnowledge()}</TabsContent>
        <TabsContent value="install">{renderInstall()}</TabsContent>
        <TabsContent value="chats">{renderChats()}</TabsContent>
      </Tabs>
    </div>
  );
}
