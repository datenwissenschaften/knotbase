export type ChatbotTab = 'test' | 'knowledge' | 'install' | 'chats';

export const CHATBOT_TABS: readonly ChatbotTab[] = [
  'test', 'knowledge', 'install', 'chats',
];

export type AppRoute =
  | { kind: 'home' }
  | { kind: 'auth-callback' }
  | { kind: 'crm' }
  | { kind: 'bugs' }
  | { kind: 'analytics' }
  | { kind: 'api-docs' }
  | { kind: 'users' }
  | { kind: 'assistants' }
  | { kind: 'all-assistants' }
  | { kind: 'assistant'; assistantId: string; tab?: ChatbotTab };

export function isChatbotTab(value: string | undefined): value is ChatbotTab {
  return value !== undefined && CHATBOT_TABS.includes(value as ChatbotTab);
}

export function assistantPath(assistantId: string, tab: ChatbotTab = 'test'): string {
  const path = `/assistants/${encodeURIComponent(assistantId)}`;
  return tab === 'test' ? path : `${path}/${tab}`;
}

export function shouldShowLanding(route: AppRoute, authenticated: boolean): boolean {
  return route.kind === 'home' || !authenticated;
}

export function parseAppRoute(pathname: string): AppRoute {
  const segments = pathname.split('/').filter(Boolean).map(decodeURIComponent);

  if (segments.length === 0) return { kind: 'home' };
  if (segments.length === 2 && segments[0] === 'auth' && segments[1] === 'callback') return { kind: 'auth-callback' };
  if (segments.length === 1 && segments[0] === 'crm') return { kind: 'crm' };
  if (segments.length === 1 && segments[0] === 'bugs') return { kind: 'bugs' };
  if (segments.length === 1 && segments[0] === 'analytics') return { kind: 'analytics' };
  if (segments.length === 1 && segments[0] === 'api-docs') return { kind: 'api-docs' };
  if (segments.length === 2 && segments[0] === 'admin' && segments[1] === 'users') return { kind: 'users' };
  if (segments.length === 1 && segments[0] === 'assistants') return { kind: 'assistants' };
  if (segments.length === 2 && segments[0] === 'assistants' && segments[1] === 'all') {
    return { kind: 'all-assistants' };
  }
  if (segments.length >= 2 && segments[0] === 'assistants') {
    return {
      kind: 'assistant',
      assistantId: segments[1],
      tab: isChatbotTab(segments[2]) ? segments[2] : undefined,
    };
  }

  return { kind: 'home' };
}
