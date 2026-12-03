// Raw fetch functions for the assistants feature — kept free of React so they're easy to
// test and reuse; src/features/assistants/hooks.ts wraps these in TanStack Query.
import { authHeaders, withToken } from '@/lib/api';
import { Chatbot } from '@/types';

async function parseError(res: Response, fallback: string): Promise<never> {
  const body = await res.json().catch(() => ({} as { error?: string; detail?: string }));
  throw new Error(body.error || body.detail || fallback);
}

export async function fetchAssistants(): Promise<Chatbot[]> {
  const res = await fetch('/api/chatbots', { headers: authHeaders() });
  if (!res.ok) return parseError(res, 'Failed to load assistants');
  return res.json();
}

export async function fetchAssistant(id: string): Promise<Chatbot> {
  const res = await fetch(`/api/chatbots/${encodeURIComponent(id)}`, { headers: authHeaders() });
  if (!res.ok) return parseError(res, 'Failed to load assistant');
  return res.json();
}

export async function createAssistant(input: { websiteUrl: string }): Promise<Chatbot> {
  const res = await fetch('/api/assistants', {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(input),
  });
  if (!res.ok) return parseError(res, 'Failed to create assistant');
  return res.json();
}

export async function deleteAssistant(id: string): Promise<void> {
  const res = await fetch(`/api/chatbots/${encodeURIComponent(id)}`, { method: 'DELETE', headers: authHeaders() });
  if (!res.ok) return parseError(res, 'Failed to delete assistant');
}

export async function recrawlAssistant(id: string): Promise<{ sourceId: string; status: string; name: string }> {
  const res = await fetch(`/api/chatbots/${encodeURIComponent(id)}/recrawl`, { method: 'POST', headers: authHeaders() });
  if (!res.ok) return parseError(res, 'Failed to update from website');
  return res.json();
}

export interface SourceStatus {
  id: string; type: string; locator: string; status: string; error?: string; pageCount?: number;
  createdAt: string; updatedAt: string;
}

/** A crawl/ingestion run is still working through one of these statuses before landing on
 * "indexed", "failed", or "empty". Used to poll for progress and to show a live spinner. */
const IN_PROGRESS_SOURCE_STATUSES = ['queued', 'crawling', 'parsing', 'indexing'];
export function isSourceInProgress(status: string): boolean {
  return IN_PROGRESS_SOURCE_STATUSES.includes(status);
}

export interface KnowledgeFile {
  id: string;
  sourceId: string;
  name: string;
  content: string;
  createdAt: string;
  updatedAt: string;
}

export async function fetchSources(chatbotId: string): Promise<SourceStatus[]> {
  const res = await fetch(`/api/knowledge/sources?chatbotId=${encodeURIComponent(chatbotId)}`, { headers: authHeaders() });
  if (!res.ok) return parseError(res, 'Failed to load knowledge sources');
  return res.json();
}

export async function deleteSource(sourceId: string, chatbotId: string): Promise<void> {
  const res = await fetch(`/api/knowledge/sources/${encodeURIComponent(sourceId)}?chatbotId=${encodeURIComponent(chatbotId)}`, {
    method: 'DELETE', headers: authHeaders(),
  });
  if (!res.ok) return parseError(res, 'Failed to remove source');
}

export async function addUrlSource(chatbotId: string, url: string): Promise<void> {
  const form = new FormData();
  form.append('url', url);
  const res = await fetch(`/api/knowledge/sources/${encodeURIComponent(chatbotId)}`, {
    method: 'POST',
    headers: authHeaders(),
    body: form,
  });
  if (!res.ok) return parseError(res, 'Website crawl failed');
}

export async function fetchKnowledgeFiles(chatbotId: string): Promise<KnowledgeFile[]> {
  const res = await fetch(`/api/knowledge/files?chatbotId=${encodeURIComponent(chatbotId)}`, { headers: authHeaders() });
  if (!res.ok) return parseError(res, 'Failed to load knowledge files');
  return res.json();
}

export async function createKnowledgeFile(input: { chatbotId: string; name: string; content: string }): Promise<KnowledgeFile> {
  const res = await fetch('/api/knowledge/files', {
    method: 'POST', headers: authHeaders({ 'Content-Type': 'application/json' }), body: JSON.stringify(input),
  });
  if (!res.ok) return parseError(res, 'Failed to create knowledge file');
  return res.json();
}

export async function updateKnowledgeFile(fileId: string, input: { chatbotId: string; name: string; content: string }): Promise<KnowledgeFile> {
  const res = await fetch(`/api/knowledge/files/${encodeURIComponent(fileId)}`, {
    method: 'PATCH', headers: authHeaders({ 'Content-Type': 'application/json' }), body: JSON.stringify(input),
  });
  if (!res.ok) return parseError(res, 'Failed to save knowledge file');
  return res.json();
}

export async function deleteKnowledgeFile(fileId: string, chatbotId: string): Promise<void> {
  const res = await fetch(`/api/knowledge/files/${encodeURIComponent(fileId)}?chatbotId=${encodeURIComponent(chatbotId)}`, {
    method: 'DELETE', headers: authHeaders(),
  });
  if (!res.ok) return parseError(res, 'Failed to delete knowledge file');
}

export interface Appearance {
  name: string;
  avatar: string;
  widgetIcon: string;
  layout?: {
    backgroundColor?: string;
    textColor?: string;
    accentColor?: string;
    fontFamily?: string;
    borderRadius?: string;
  };
}

export async function fetchAppearance(chatbotId: string): Promise<Appearance> {
  const res = await fetch(`/api/chatbots/${encodeURIComponent(chatbotId)}/appearance`, { cache: 'no-store', headers: authHeaders() });
  if (!res.ok) return parseError(res, 'Failed to load appearance');
  return res.json();
}

export async function updateAssistant(chatbotId: string, patch: Record<string, unknown>): Promise<void> {
  const res = await fetch(`/api/chatbots/${encodeURIComponent(chatbotId)}`, {
    method: 'PATCH',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(patch),
  });
  if (!res.ok) return parseError(res, 'Failed to save');
}

export interface PromptExtras {
  systemPromptExtra: string;
  userPromptExtra: string;
  systemPromptExtraLimit: number;
  userPromptExtraLimit: number;
}

/** The owner's prompt additions. Authenticated only — this text is never part of the public
 * widget config, so it cannot be read from an embedded assistant. */
export async function fetchPromptExtras(chatbotId: string): Promise<PromptExtras> {
  const res = await fetch(`/api/chatbots/${encodeURIComponent(chatbotId)}/prompt-extras`, { cache: 'no-store', headers: authHeaders() });
  if (!res.ok) return parseError(res, 'Failed to load instructions');
  return res.json();
}

export interface WhatsAppSettings {
  phoneNumberId: string;
  hasAccessToken: boolean;
  hasAppSecret: boolean;
  hasVerifyToken: boolean;
  configured: boolean;
}

export interface DeveloperApiKeyStatus {
  configured: boolean;
  prefix: string;
  createdAt: string | null;
}

export interface GeneratedDeveloperApiKey extends DeveloperApiKeyStatus {
  apiKey: string;
}

export async function fetchDeveloperApiKeyStatus(chatbotId: string): Promise<DeveloperApiKeyStatus> {
  const res = await fetch(`/api/chatbots/${encodeURIComponent(chatbotId)}/developer-api-key`, {
    cache: 'no-store',
    headers: authHeaders(),
  });
  if (!res.ok) return parseError(res, 'Failed to load API key status');
  return res.json();
}

export async function rotateDeveloperApiKey(chatbotId: string): Promise<GeneratedDeveloperApiKey> {
  const res = await fetch(`/api/chatbots/${encodeURIComponent(chatbotId)}/developer-api-key`, {
    method: 'POST',
    headers: authHeaders(),
  });
  if (!res.ok) return parseError(res, 'Failed to generate API key');
  return res.json();
}

export async function revokeDeveloperApiKey(chatbotId: string): Promise<void> {
  const res = await fetch(`/api/chatbots/${encodeURIComponent(chatbotId)}/developer-api-key`, {
    method: 'DELETE',
    headers: authHeaders(),
  });
  if (!res.ok) return parseError(res, 'Failed to revoke API key');
}

/** Secret values are write-only. The response only tells the form whether each value exists. */
export async function fetchWhatsAppSettings(chatbotId: string): Promise<WhatsAppSettings> {
  const res = await fetch(`/api/chatbots/${encodeURIComponent(chatbotId)}/whatsapp`, {
    cache: 'no-store',
    headers: authHeaders(),
  });
  if (!res.ok) return parseError(res, 'Failed to load WhatsApp settings');
  return res.json();
}

export interface MessageRow {
  id: string; role: string; content: string; ip: string; userIdentifier: string; model: string; createdAt: string;
}

export async function fetchMessages(chatbotId: string): Promise<MessageRow[]> {
  const res = await fetch(`/api/chatbots/${encodeURIComponent(chatbotId)}/messages`, { cache: 'no-store', headers: authHeaders() });
  if (!res.ok) return parseError(res, 'Failed to load messages');
  return res.json();
}

export type InsightsChannel = 'widget' | 'whatsapp' | 'api';

export interface InsightsCounts {
  uniqueUsers: number;
  messages: number;
  ctaDisplayed: number;
  ctaClicked: number;
}

export interface InsightsResponse {
  channel: InsightsChannel;
  from: string;
  to: string;
  counts: InsightsCounts;
  conversionRates: {
    messages: number;
    ctaDisplayed: number;
    ctaClicked: number;
    overall: number;
  };
  topItems: {
    messages: InsightTopItem[];
    ctaDisplayed: InsightTopItem[];
    ctaClicked: InsightTopItem[];
  };
  /** p10..p100 round-trip latency in milliseconds, nearest-rank; empty when nothing has a recorded duration. */
  latencyDeciles: number[];
}

export interface InsightTopItem {
  label: string;
  targetUrl: string;
  count: number;
}

export async function fetchInsights(
  chatbotId: string,
  channel: InsightsChannel,
  from: string,
  to: string,
): Promise<InsightsResponse> {
  const params = new URLSearchParams({ channel, from, to });
  const res = await fetch(`/api/chatbots/${encodeURIComponent(chatbotId)}/insights?${params}`, {
    cache: 'no-store',
    headers: authHeaders(),
  });
  if (!res.ok) return parseError(res, 'Failed to load insights');
  return res.json();
}

export async function setConversationTakeover(chatbotId: string, visitorId: string, active: boolean): Promise<void> {
  const res = await fetch(`/api/chatbots/${encodeURIComponent(chatbotId)}/conversation-takeover`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ visitorId, active }),
  });
  if (!res.ok) return parseError(res, active ? 'Failed to start human takeover' : 'Failed to end human takeover');
}

export async function sendHumanReply(chatbotId: string, visitorId: string, content: string): Promise<MessageRow> {
  const res = await fetch(`/api/chatbots/${encodeURIComponent(chatbotId)}/human-reply`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ visitorId, content }),
  });
  if (!res.ok) return parseError(res, 'Failed to send the message');
  return res.json();
}

export function messagesExportUrl(chatbotId: string, format: 'csv' | 'json'): string {
  return withToken(`/api/chatbots/${encodeURIComponent(chatbotId)}/messages/export?format=${format}`);
}

export async function fetchGlobalStats(): Promise<{ totalMessages: number; activeSessions: number }> {
  const res = await fetch('/api/stats');
  if (!res.ok) return parseError(res, 'Failed to load stats');
  return res.json();
}
