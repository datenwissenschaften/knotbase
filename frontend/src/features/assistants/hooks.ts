// TanStack Query hooks for the assistants feature. Components call these instead of
// fetch/useState/useEffect directly — see AGENTS.md.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import * as api from './api';
import { Chatbot } from '@/types';

export const assistantKeys = {
  all: ['assistants'] as const,
  detail: (id: string) => ['assistants', id] as const,
  sources: (id: string) => ['assistants', id, 'sources'] as const,
  files: (id: string) => ['assistants', id, 'knowledge-files'] as const,
  appearance: (id: string) => ['assistants', id, 'appearance'] as const,
  promptExtras: (id: string) => ['assistants', id, 'prompt-extras'] as const,
  whatsapp: (id: string) => ['assistants', id, 'whatsapp'] as const,
  developerApiKey: (id: string) => ['assistants', id, 'developer-api-key'] as const,
  messages: (id: string) => ['assistants', id, 'messages'] as const,
  insights: (id: string, channel: api.InsightsChannel, from: string, to: string) => (
    ['assistants', id, 'insights', channel, from, to] as const
  ),
  stats: ['stats'] as const,
};

export function useAssistants(enabled = true) {
  return useQuery({ queryKey: assistantKeys.all, queryFn: api.fetchAssistants, enabled });
}

export function useCreateAssistant() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: api.createAssistant,
    onSuccess: (bot) => {
      qc.setQueryData<Chatbot[]>(assistantKeys.all, (old = []) => [bot, ...old]);
    },
  });
}

export function useDeleteAssistant() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: api.deleteAssistant,
    onSuccess: (_result, id) => {
      qc.setQueryData<Chatbot[]>(assistantKeys.all, (old = []) => old.filter((b) => b._id !== id));
    },
  });
}

/** Merges a local patch into the cached assistant list immediately (e.g. after an
 * appearance save) without waiting for a refetch — the dashboard/overview cards feel
 * instant, and a background invalidate still catches up any server-computed fields. */
export function usePatchAssistantCache() {
  const qc = useQueryClient();
  return (id: string, patch: Partial<Chatbot>) => {
    qc.setQueryData<Chatbot[]>(assistantKeys.all, (old = []) => old.map((b) => (b._id === id ? { ...b, ...patch } : b)));
  };
}

type RefetchInterval = number | false | ((sources: api.SourceStatus[] | undefined) => number | false);

export function useSources(chatbotId: string, options?: { refetchInterval?: RefetchInterval; enabled?: boolean }) {
  const interval = options?.refetchInterval;
  return useQuery({
    queryKey: assistantKeys.sources(chatbotId),
    queryFn: () => api.fetchSources(chatbotId),
    enabled: options?.enabled ?? true,
    refetchInterval: typeof interval === 'function' ? (query) => interval(query.state.data) : interval ?? false,
  });
}

export function recrawlMutationKey(chatbotId: string) {
  return ['assistants', chatbotId, 'recrawl'] as const;
}

export function useRecrawl(chatbotId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationKey: recrawlMutationKey(chatbotId),
    mutationFn: () => api.recrawlAssistant(chatbotId),
    onSuccess: (result) => {
      qc.setQueryData<Chatbot[]>(assistantKeys.all, (old = []) => old.map((b) => (b._id === chatbotId ? { ...b, name: result.name } : b)));
      qc.invalidateQueries({ queryKey: assistantKeys.sources(chatbotId) });
    },
  });
}

export function useDeleteSource(chatbotId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sourceId: string) => api.deleteSource(sourceId, chatbotId),
    onSuccess: () => qc.invalidateQueries({ queryKey: assistantKeys.sources(chatbotId) }),
  });
}

export function useAddUrlSource(chatbotId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (url: string) => api.addUrlSource(chatbotId, url),
    onSuccess: () => qc.invalidateQueries({ queryKey: assistantKeys.sources(chatbotId) }),
  });
}

export function useKnowledgeFiles(chatbotId: string, enabled = true) {
  return useQuery({ queryKey: assistantKeys.files(chatbotId), queryFn: () => api.fetchKnowledgeFiles(chatbotId), enabled });
}

export function useCreateKnowledgeFile(chatbotId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: { name: string; content: string }) => api.createKnowledgeFile({ chatbotId, ...input }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: assistantKeys.files(chatbotId) });
      qc.invalidateQueries({ queryKey: assistantKeys.sources(chatbotId) });
    },
  });
}

export function useUpdateKnowledgeFile(chatbotId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: { id: string; name: string; content: string }) => api.updateKnowledgeFile(input.id, { chatbotId, name: input.name, content: input.content }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: assistantKeys.files(chatbotId) });
      qc.invalidateQueries({ queryKey: assistantKeys.sources(chatbotId) });
    },
  });
}

export function useDeleteKnowledgeFile(chatbotId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (fileId: string) => api.deleteKnowledgeFile(fileId, chatbotId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: assistantKeys.files(chatbotId) });
      qc.invalidateQueries({ queryKey: assistantKeys.sources(chatbotId) });
    },
  });
}

export function useAppearance(chatbotId: string) {
  return useQuery({ queryKey: assistantKeys.appearance(chatbotId), queryFn: () => api.fetchAppearance(chatbotId) });
}

export function usePromptExtras(chatbotId: string) {
  return useQuery({ queryKey: assistantKeys.promptExtras(chatbotId), queryFn: () => api.fetchPromptExtras(chatbotId) });
}

export function useWhatsAppSettings(chatbotId: string) {
  return useQuery({ queryKey: assistantKeys.whatsapp(chatbotId), queryFn: () => api.fetchWhatsAppSettings(chatbotId) });
}

export function useDeveloperApiKeyStatus(chatbotId: string) {
  return useQuery({
    queryKey: assistantKeys.developerApiKey(chatbotId),
    queryFn: () => api.fetchDeveloperApiKeyStatus(chatbotId),
    enabled: Boolean(chatbotId),
  });
}

export function useRotateDeveloperApiKey(chatbotId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.rotateDeveloperApiKey(chatbotId),
    onSuccess: (result) => qc.setQueryData(assistantKeys.developerApiKey(chatbotId), result),
  });
}

export function useRevokeDeveloperApiKey(chatbotId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.revokeDeveloperApiKey(chatbotId),
    onSuccess: () => qc.setQueryData(assistantKeys.developerApiKey(chatbotId), {
      configured: false, prefix: '', createdAt: null,
    }),
  });
}

export function useUpdateAssistant(chatbotId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (patch: Record<string, unknown>) => api.updateAssistant(chatbotId, patch),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: assistantKeys.appearance(chatbotId) });
      qc.invalidateQueries({ queryKey: assistantKeys.promptExtras(chatbotId) });
      qc.invalidateQueries({ queryKey: assistantKeys.whatsapp(chatbotId) });
    },
  });
}

export function useMessages(chatbotId: string, enabled = true, refetchInterval: number | false = false) {
  return useQuery({
    queryKey: assistantKeys.messages(chatbotId),
    queryFn: () => api.fetchMessages(chatbotId),
    enabled,
    refetchInterval,
  });
}

export function useInsights(
  chatbotId: string,
  channel: api.InsightsChannel,
  from: string,
  to: string,
) {
  return useQuery({
    queryKey: assistantKeys.insights(chatbotId, channel, from, to),
    queryFn: () => api.fetchInsights(chatbotId, channel, from, to),
    enabled: Boolean(chatbotId && from && to),
  });
}

export function useGlobalStats() {
  return useQuery({ queryKey: assistantKeys.stats, queryFn: api.fetchGlobalStats, refetchInterval: 5000 });
}
