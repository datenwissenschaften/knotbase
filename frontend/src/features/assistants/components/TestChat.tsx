import { useRef, useState } from 'react';
import { Send, Sparkles, RotateCcw } from 'lucide-react';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { MarkdownContent } from '@/components/MarkdownContent';

interface ChatTurn {
  role: 'user' | 'assistant';
  content: string;
}

interface TestChatProps {
  chatbotId: string;
  businessName: string;
  suggestions?: string[];
  fullHeight?: boolean;
  /** Word shown before the business name in the header. */
  title?: string;
}

const DEFAULT_SUGGESTIONS = [
  'What services do you provide?',
  'When are you open?',
  'Where are you located?',
  'How can I contact you?',
];

/** A live test chat that talks to the exact same public chat endpoint the embedded widget
 * uses — so "does the assistant answer this correctly" can be checked right in the
 * dashboard, before ever touching the embed code. This is deliberately styled like the rest
 * of the admin dashboard, not like the real embed — for a pixel-accurate look at the actual
 * embedded widget (colors/fonts/layout scraped from the site), see the Preview tab, which
 * loads the real chatbot-widget.js in an iframe instead of reimplementing its styles here. */
export default function TestChat({ chatbotId, businessName, suggestions = DEFAULT_SUGGESTIONS, fullHeight = false, title = 'Test' }: TestChatProps) {
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const visitorId = useRef(`test_${Math.random().toString(36).slice(2, 10)}`);

  const send = async (message: string) => {
    const text = message.trim();
    if (!text || sending) return;
    setError('');
    setInput('');
    const history = turns.filter(turn => turn.content.trim()).slice(-10);
    setTurns(prev => [...prev, { role: 'user', content: text }, { role: 'assistant', content: '' }]);
    setSending(true);
    try {
      const res = await fetch(`/api/public/chat/${encodeURIComponent(chatbotId)}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Visitor-Id': visitorId.current },
        body: JSON.stringify({ message: text, history, visitorId: visitorId.current }),
      });
      if (!res.ok || !res.body) throw new Error('The assistant could not be reached');
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split('\n');
        buffer = events.pop() || '';
        for (const event of events) {
          if (!event.startsWith('data: ') || event === 'data: [DONE]') continue;
          try {
            const parsed = JSON.parse(event.slice(6)) as { token?: string; error?: string };
            if (parsed.token) {
              setTurns(prev => {
                const next = [...prev];
                next[next.length - 1] = { role: 'assistant', content: next[next.length - 1].content + parsed.token };
                return next;
              });
            }
          } catch { /* ignore incomplete chunk */ }
        }
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Something went wrong');
    } finally {
      setSending(false);
    }
  };

  return (
    <Card
      padding="none"
      className={`flex flex-col overflow-hidden ${fullHeight ? 'h-[calc(100vh-9rem)] min-h-[32rem]' : ''}`}
      style={fullHeight ? undefined : { height: 480 }}
    >
      <div className="px-4 py-3 border-b-3 border-brutal flex items-center justify-between shrink-0">
        <div className="flex items-center gap-2 text-sm font-black uppercase tracking-wide">
          <Sparkles className="w-4 h-4" /> {title} {businessName || 'your assistant'}
        </div>
        {turns.length > 0 && (
          <Button variant="ghost" size="sm" onClick={() => setTurns([])}>
            <RotateCcw className="w-3 h-3" /> Reset
          </Button>
        )}
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-3">
        {turns.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center gap-3">
            <Sparkles className="w-8 h-8 opacity-30" />
            <p className="text-sm max-w-xs font-medium">Ask a question the way a customer would — you'll see exactly what they'd see.</p>
            <div className="flex flex-wrap gap-2 justify-center max-w-sm">
              {suggestions.map(s => (
                <Button key={s} variant="outline" size="sm" onClick={() => send(s)}>{s}</Button>
              ))}
            </div>
          </div>
        ) : (
          turns.map((t, i) => (
            <div key={i} className={`flex ${t.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              <div className={`max-w-[85%] border-3 border-brutal rounded-brutal px-3 py-2 text-sm font-medium break-words ${t.role === 'user' ? 'bg-brutal-primary text-brutal-fg whitespace-pre-wrap' : 'bg-brutal-muted text-brutal-fg'}`}>
                {t.role === 'assistant' ? <MarkdownContent content={t.content || (sending && i === turns.length - 1 ? '…' : '')} /> : t.content}
              </div>
            </div>
          ))
        )}
        {error && <div className="text-xs font-bold text-brutal-destructive text-center">{error}</div>}
      </div>

      <form
        onSubmit={(e) => { e.preventDefault(); send(input); }}
        className="p-3 border-t-3 border-brutal flex items-center gap-2 shrink-0"
      >
        <Input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask a question…"
          className="flex-1"
          size="sm"
          disabled={sending}
        />
        <Button type="submit" size="sm" disabled={sending || !input.trim()}>
          <Send className="w-4 h-4" />
        </Button>
      </form>
    </Card>
  );
}
