import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { MarkdownContent } from '../src/components/MarkdownContent';

describe('MarkdownContent', () => {
  it('renders common assistant Markdown and keeps unsafe links as text', () => {
    const markup = renderToStaticMarkup(
      <MarkdownContent content={'# Answer\n\n**Bold** and `code`\n\n- First\n- Second\n\n[Docs](https://example.com) [bad](javascript:alert(1))'} />,
    );

    expect(markup).toContain('<h1>Answer</h1>');
    expect(markup).toContain('<strong>Bold</strong>');
    expect(markup).toContain('<code>code</code>');
    expect(markup).toContain('<ul><li>First</li><li>Second</li></ul>');
    expect(markup).toContain('href="https://example.com/"');
    expect(markup).not.toContain('href="javascript:');
    expect(markup).not.toContain('<script');
  });
});
