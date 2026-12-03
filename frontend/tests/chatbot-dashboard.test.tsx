import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const mockState = vi.hoisted(() => ({
  sources: [] as Array<{
    id: string;
    type: string;
    locator: string;
    status: string;
    createdAt: string;
    updatedAt: string;
  }>,
}));

vi.mock('motion/react', async () => {
  const React = await import('react');
  return {
    motion: new Proxy({}, {
      get: (_target, tag: string) => ({ initial: _initial, animate: _animate, exit: _exit, ...props }: Record<string, unknown>) => (
        React.createElement(tag, props)
      ),
    }),
  };
});

vi.mock('../src/features/assistants/hooks', () => ({
  useAppearance: () => ({ data: undefined }),
  useMessages: () => ({ data: [], isLoading: false, refetch: vi.fn() }),
  usePromptExtras: () => ({ data: undefined, isError: false }),
  useRecrawl: () => ({ isError: false, isPending: false, mutateAsync: vi.fn() }),
  useSources: () => ({ data: mockState.sources, isLoading: false }),
  useUpdateAssistant: () => ({ isPending: false, mutateAsync: vi.fn() }),
  useWhatsAppSettings: () => ({ data: undefined, isError: false, isLoading: false }),
}));

vi.mock('../src/features/assistants/components/KnowledgeFilesEditor', () => ({
  default: () => null,
}));

import ChatbotDashboard from '../src/features/assistants/components/ChatbotDashboard';

describe('ChatbotDashboard website knowledge', () => {
  beforeEach(() => {
    mockState.sources = [];
    vi.stubGlobal('window', {
      location: { origin: 'https://knotbase.test' },
      setInterval: vi.fn(),
      clearInterval: vi.fn(),
    });
  });

  afterEach(() => vi.unstubAllGlobals());

  function renderKnowledge() {
    return renderToStaticMarkup(
      <ChatbotDashboard
        chatbot={{
          _id: 'bot_test',
          name: 'Test assistant',
          createdAt: '2026-09-25T00:00:00Z',
          website: 'https://example.com',
        }}
        activeTab="knowledge"
      />,
    );
  }

  it('offers to relearn the saved website after the last website source is removed', () => {
    const markup = renderKnowledge();

    expect(markup).toContain('No website knowledge has been learned yet.');
    expect(markup).toContain('Learn from website');
    expect(markup).toContain('https://example.com');
  });

  it('does not offer to remove website knowledge', () => {
    mockState.sources = [{
      id: 'source_test',
      type: 'url',
      locator: 'https://example.com',
      status: 'indexed',
      createdAt: '2026-09-25T00:00:00Z',
      updatedAt: '2026-09-25T00:00:00Z',
    }];

    const markup = renderKnowledge();

    expect(markup).toContain('Update from website');
    expect(markup).not.toContain('Remove</button>');
  });
});
