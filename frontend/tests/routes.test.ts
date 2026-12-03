import { describe, expect, it } from 'vitest';
import { assistantPath, parseAppRoute, shouldShowLanding } from '../src/app/routes';

describe('application routes', () => {
  it('maps an assistant and tab to a readable nested URL', () => {
    expect(assistantPath('assistant-123', 'knowledge')).toBe('/assistants/assistant-123/knowledge');
    expect(parseAppRoute('/assistants/assistant-123/knowledge')).toEqual({
      kind: 'assistant',
      assistantId: 'assistant-123',
      tab: 'knowledge',
    });
  });

  it('keeps the default dashboard tab short and distinguishes the all-assistants view', () => {
    expect(assistantPath('assistant-123')).toBe('/assistants/assistant-123');
    expect(parseAppRoute('/assistants/all')).toEqual({ kind: 'all-assistants' });
    expect(parseAppRoute('/assistants')).toEqual({ kind: 'assistants' });
  });

  it('keeps the website home page visible to authenticated users', () => {
    expect(shouldShowLanding(parseAppRoute('/'), true)).toBe(true);
    expect(shouldShowLanding(parseAppRoute('/assistants'), true)).toBe(false);
    expect(shouldShowLanding(parseAppRoute('/assistants'), false)).toBe(true);
  });

  it('maps the admin module routes', () => {
    expect(parseAppRoute('/crm')).toEqual({ kind: 'crm' });
    expect(parseAppRoute('/bugs')).toEqual({ kind: 'bugs' });
    expect(parseAppRoute('/analytics')).toEqual({ kind: 'analytics' });
    expect(parseAppRoute('/api-docs')).toEqual({ kind: 'api-docs' });
    expect(parseAppRoute('/admin/users')).toEqual({ kind: 'users' });
  });
});
