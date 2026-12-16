import { useMemo } from 'react';
import { marked } from 'marked';
import DOMPurify from 'dompurify';

interface Props { source: string; className?: string; }

/**
 * Renders user-authored Markdown with strict sanitization.
 * SRS §14.2: "Output encoding and Markdown sanitization."
 * SRS §14.2: "Protection against ... XSS."
 */
export function MarkdownView({ source, className }: Props) {
  const html = useMemo(() => {
    if (!source) return '';
    const raw = marked.parse(source, { async: false, gfm: true, breaks: true }) as string;
    return DOMPurify.sanitize(raw, {
      ALLOWED_TAGS: [
        'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
        'p', 'br', 'hr', 'strong', 'em', 'del',
        'ul', 'ol', 'li', 'blockquote', 'code', 'pre',
        'a', 'table', 'thead', 'tbody', 'tr', 'th', 'td',
      ],
      ALLOWED_ATTR: ['href', 'title'],
      ALLOWED_URI_REGEXP: /^(?:https?:|mailto:|#)/i,
      FORBID_TAGS: ['script', 'style', 'iframe', 'object', 'embed', 'form', 'input'],
      FORBID_ATTR: ['onerror', 'onload', 'onclick', 'onmouseover', 'style'],
    });
  }, [source]);

  return <div className={className ?? 'markdown'} dangerouslySetInnerHTML={{ __html: html }} />;
}