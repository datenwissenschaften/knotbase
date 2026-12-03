import { createElement, type ReactNode } from 'react';

interface MarkdownContentProps {
  content: string;
}

function safeHref(value: string): string | null {
  try {
    const url = new URL(value, typeof window === 'undefined' ? 'https://knotbase.invalid/' : window.location.href);
    return ['http:', 'https:', 'mailto:'].includes(url.protocol) ? url.href : null;
  } catch {
    return null;
  }
}

function inlineMarkdown(value: string, keyPrefix = 'inline'): ReactNode[] {
  const pattern = /(`+)([\s\S]*?)\1|\[([^\]]+)\]\((\S+?)(?:\s+["'].*?["'])?\)|((?:\*\*|__)(?=\S))([\s\S]*?\S)\5|((?:~~)(?=\S))([\s\S]*?\S)\7|((?:\*|_)(?=\S))([\s\S]*?\S)\9/g;
  const nodes: ReactNode[] = [];
  let last = 0;
  let token = 0;
  let match: RegExpExecArray | null;

  while ((match = pattern.exec(value))) {
    if (match.index > last) nodes.push(value.slice(last, match.index));
    const key = `${keyPrefix}-${token++}`;
    if (match[1]) {
      nodes.push(<code key={key}>{match[2].replace(/\s+/g, ' ').trim()}</code>);
    } else if (match[3]) {
      const href = safeHref(match[4]);
      nodes.push(href ? (
        <a key={key} href={href} target="_blank" rel="noopener noreferrer">
          {inlineMarkdown(match[3], key)}
        </a>
      ) : match[0]);
    } else if (match[5]) {
      nodes.push(<strong key={key}>{inlineMarkdown(match[6], key)}</strong>);
    } else if (match[7]) {
      nodes.push(<del key={key}>{inlineMarkdown(match[8], key)}</del>);
    } else if (match[9]) {
      nodes.push(<em key={key}>{inlineMarkdown(match[10], key)}</em>);
    } else {
      nodes.push(match[0]);
    }
    last = pattern.lastIndex;
  }
  if (last < value.length) nodes.push(value.slice(last));
  return nodes;
}

function markdownLine(value: string, keyPrefix: string): ReactNode[] {
  return inlineMarkdown(value.replace(/  $/, ''), keyPrefix);
}

function renderBlocks(source: string): ReactNode[] {
  const lines = source.replace(/\r\n?/g, '\n').split('\n');
  const blocks: ReactNode[] = [];
  let index = 0;
  let block = 0;

  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) {
      index++;
      continue;
    }

    const fence = line.match(/^\s*(```+|~~~+)\s*([\w+-]*)\s*$/);
    if (fence) {
      const codeLines: string[] = [];
      const closing = new RegExp(`^\\s*${fence[1][0]}{${fence[1].length},}\\s*$`);
      index++;
      while (index < lines.length && !closing.test(lines[index])) codeLines.push(lines[index++]);
      if (index < lines.length) index++;
      blocks.push(
        <pre key={`block-${block++}`}>
          <code className={fence[2] ? `language-${fence[2]}` : undefined}>{codeLines.join('\n')}</code>
        </pre>,
      );
      continue;
    }

    const heading = line.match(/^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$/);
    if (heading) {
      const headingTag = `h${heading[1].length}` as 'h1' | 'h2' | 'h3' | 'h4' | 'h5' | 'h6';
      blocks.push(createElement(headingTag, { key: `block-${block++}` }, markdownLine(heading[2], `block-${block}`)));
      index++;
      continue;
    }

    if (/^\s{0,3}([-*_])(?:\s*\1){2,}\s*$/.test(line)) {
      blocks.push(<hr key={`block-${block++}`} />);
      index++;
      continue;
    }

    const list = line.match(/^\s{0,3}([-+*]|\d+[.)])\s+(.+)$/);
    if (list) {
      const ordered = /^\d/.test(list[1]);
      const items: ReactNode[] = [];
      while (index < lines.length) {
        const item = lines[index].match(/^\s{0,3}([-+*]|\d+[.)])\s+(.+)$/);
        if (!item || /^\d/.test(item[1]) !== ordered) break;
        items.push(<li key={`item-${items.length}`}>{markdownLine(item[2], `block-${block}-item-${items.length}`)}</li>);
        index++;
      }
      const start = ordered && !/^1[.)]$/.test(list[1]) ? parseInt(list[1], 10) : undefined;
      blocks.push(ordered ? <ol key={`block-${block++}`} start={start}>{items}</ol> : <ul key={`block-${block++}`}>{items}</ul>);
      continue;
    }

    if (/^\s{0,3}>/.test(line)) {
      const quoteLines: ReactNode[] = [];
      while (index < lines.length && /^\s{0,3}>/.test(lines[index])) {
        if (quoteLines.length) quoteLines.push(<br key={`quote-break-${quoteLines.length}`} />);
        quoteLines.push(...markdownLine(lines[index].replace(/^\s{0,3}>\s?/, ''), `block-${block}-quote-${quoteLines.length}`));
        index++;
      }
      blocks.push(<blockquote key={`block-${block++}`}>{quoteLines}</blockquote>);
      continue;
    }

    const paragraph: string[] = [];
    while (
      index < lines.length && lines[index].trim() &&
      !/^\s*(```+|~~~+)/.test(lines[index]) &&
      !/^\s{0,3}#{1,6}\s+/.test(lines[index]) &&
      !/^\s{0,3}(?:[-+*]|\d+[.)])\s+/.test(lines[index]) &&
      !/^\s{0,3}>/.test(lines[index]) &&
      !/^\s{0,3}([-*_])(?:\s*\1){2,}\s*$/.test(lines[index])
    ) {
      paragraph.push(lines[index++]);
    }
    blocks.push(
      <p key={`block-${block++}`}>
        {paragraph.flatMap((paragraphLine, lineIndex) => [
          ...(lineIndex ? [<br key={`line-break-${lineIndex}`} />] : []),
          ...markdownLine(paragraphLine, `block-${block}-line-${lineIndex}`),
        ])}
      </p>,
    );
  }
  return blocks;
}

export function MarkdownContent({ content }: MarkdownContentProps) {
  return <div className="markdown-content whitespace-normal">{renderBlocks(content)}</div>;
}
