import { useMemo, useState } from 'react';
import { Check, Clipboard, Code2, KeyRound, RotateCw, ShieldCheck, Trash2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import type { Chatbot } from '@/types';
import {
  useDeveloperApiKeyStatus,
  useRevokeDeveloperApiKey,
  useRotateDeveloperApiKey,
} from '../hooks';

function CodeBlock({ children }: { children: string }) {
  return (
    <pre className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-950 p-4 text-xs leading-6 text-slate-200 shadow-inner">
      <code>{children}</code>
    </pre>
  );
}

export default function ApiDocsPage({ chatbot }: { chatbot: Chatbot | null }) {
  const chatbotId = chatbot?._id ?? '';
  const keyStatus = useDeveloperApiKeyStatus(chatbotId);
  const rotateKey = useRotateDeveloperApiKey(chatbotId);
  const revokeKey = useRevokeDeveloperApiKey(chatbotId);
  const [revealedKey, setRevealedKey] = useState('');
  const [copied, setCopied] = useState(false);

  const endpoint = `${window.location.origin}/api/v1/assistants/${encodeURIComponent(chatbotId)}/messages`;
  const exampleKey = revealedKey || '<YOUR_API_KEY>';
  const curl = useMemo(() => `curl --request POST '${endpoint}' \\
  --header 'Authorization: Bearer ${exampleKey}' \\
  --header 'Content-Type: application/json' \\
  --data '{
    "message": "My pipe burst. Who can help?",
    "user_id": "customer_123"
  }'`, [endpoint, exampleKey]);

  if (!chatbot) {
    return <div className="rounded-2xl border border-slate-200 bg-white p-8 text-sm text-slate-500 dark:border-slate-800 dark:bg-slate-900">Select an assistant to configure API access.</div>;
  }

  const generate = async () => {
    const result = await rotateKey.mutateAsync();
    setRevealedKey(result.apiKey);
    setCopied(false);
  };

  const revoke = async () => {
    await revokeKey.mutateAsync();
    setRevealedKey('');
  };

  const copyKey = async () => {
    if (!revealedKey) return;
    await navigator.clipboard.writeText(revealedKey);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <section>
        <div className="flex items-center gap-3">
          <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-100 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300"><Code2 className="h-5 w-5" /></span>
          <div>
            <h2 className="text-2xl font-semibold tracking-tight">Assistant REST API</h2>
            <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">Call {chatbot.name} from your application using a server-side API key.</p>
          </div>
        </div>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-7 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <div className="flex items-center gap-2"><KeyRound className="h-5 w-5 text-indigo-600" /><h3 className="font-semibold">API key</h3></div>
            <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-500 dark:text-slate-400">Keep this key on your server. Generating a new key immediately invalidates the previous one.</p>
            {keyStatus.data?.configured && !revealedKey && (
              <p className="mt-3 text-sm font-medium text-emerald-700 dark:text-emerald-400">Active key: <code>{keyStatus.data.prefix}</code></p>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="primary" onClick={generate} loading={rotateKey.isPending}>
              <RotateCw className="h-4 w-4" /> {keyStatus.data?.configured ? 'Rotate key' : 'Generate key'}
            </Button>
            {keyStatus.data?.configured && (
              <Button variant="danger" onClick={revoke} loading={revokeKey.isPending}><Trash2 className="h-4 w-4" /> Revoke</Button>
            )}
          </div>
        </div>

        {revealedKey && (
          <div className="mt-5 rounded-xl border border-amber-300 bg-amber-50 p-4 dark:border-amber-800 dark:bg-amber-950/40">
            <div className="flex items-center gap-2 text-sm font-semibold text-amber-900 dark:text-amber-200"><ShieldCheck className="h-4 w-4" /> Copy this key now. It will not be shown again.</div>
            <div className="mt-3 flex gap-2">
              <code className="min-w-0 flex-1 overflow-x-auto rounded-lg bg-white px-3 py-2.5 text-sm text-slate-900 dark:bg-slate-950 dark:text-slate-100">{revealedKey}</code>
              <Button variant="outline" size="icon" onClick={copyKey} aria-label="Copy API key">{copied ? <Check className="h-4 w-4" /> : <Clipboard className="h-4 w-4" />}</Button>
            </div>
          </div>
        )}
        {(rotateKey.isError || revokeKey.isError || keyStatus.isError) && <p className="mt-4 text-sm text-red-600">{rotateKey.error?.message || revokeKey.error?.message || keyStatus.error?.message}</p>}
      </section>

      <section className="space-y-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-7 dark:border-slate-800 dark:bg-slate-900">
        <div><h3 className="text-lg font-semibold">Send a message</h3><p className="mt-1 text-sm leading-6 text-slate-500 dark:text-slate-400">Send JSON with a message and a stable user ID. The user ID keeps conversation context and powers unique-user Insights.</p></div>
        <div><div className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Endpoint</div><CodeBlock>{`POST ${endpoint}`}</CodeBlock></div>
        <div><div className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">cURL</div><CodeBlock>{curl}</CodeBlock></div>
        <div><div className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">JavaScript</div><CodeBlock>{`const response = await fetch('${endpoint}', {
  method: 'POST',
  headers: {
    'Authorization': 'Bearer ${exampleKey}',
    'Content-Type': 'application/json'
  },
  body: JSON.stringify({
    message: 'My pipe burst. Who can help?',
    user_id: 'customer_123'
  })
});

const data = await response.json();
console.log(data.answer);`}</CodeBlock></div>
        <div><div className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Response</div><CodeBlock>{`{
  "id": "resp_4cf9…",
  "assistant_id": "${chatbotId}",
  "user_id": "customer_123",
  "answer": "FlowWorks Plumbing can help…",
  "created_at": "2026-09-19T08:30:00Z"
}`}</CodeBlock></div>
      </section>

      <section className="grid gap-4 sm:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"><h3 className="font-semibold">Authentication</h3><p className="mt-2 text-sm leading-6 text-slate-500 dark:text-slate-400">Send the key in the Bearer authorization header. Never put it in browser code, URLs, or source control.</p></div>
        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"><h3 className="font-semibold">Errors</h3><p className="mt-2 text-sm leading-6 text-slate-500 dark:text-slate-400"><code>401</code> means the key is missing, invalid, revoked, or belongs to another assistant. Invalid request bodies return <code>422</code>; rate limits return <code>429</code>.</p></div>
      </section>
    </div>
  );
}
