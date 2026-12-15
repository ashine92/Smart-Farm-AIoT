import React, { useMemo } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { toast } from 'react-hot-toast';
import { getAuthValue } from '../lib/authSession.js';

/**
 * Render a LaTeX formula string into KaTeX HTML if available,
 * otherwise return null to allow a graceful fallback.
 */
function renderKatex(tex, displayMode = false) {
  const trimmed = (tex || '').trim();
  if (!trimmed) return '';

  if (typeof window !== 'undefined' && window.katex && typeof window.katex.renderToString === 'function') {
    try {
      return window.katex.renderToString(trimmed, {
        displayMode,
        throwOnError: false,
        output: 'htmlAndMathml',
      });
    } catch (e) {
      console.warn('KaTeX render error:', e);
    }
  }

  return null;
}

/**
 * Preprocess inline math:
 * Converts $formula$ and \(formula\) into `math:formula`
 * while strictly protecting fenced code blocks (``` ... ```) and existing inline code (` ... `).
 */
export function normalizeInlineMath(text) {
  if (!text || typeof text !== 'string') return '';

  // Split text by code blocks/spans to avoid altering formula-like syntax inside code
  const parts = text.split(/(```[\s\S]*?```|`[^`\n]+`)/g);

  return parts
    .map((part, index) => {
      // Odd indexed items are matched code blocks or inline code spans - leave untouched
      if (index % 2 === 1) {
        return part;
      }

      // 1. Convert \( formula \) -> `math:formula`
      let normalized = part.replace(/\\\(([\s\S]*?)\\\)/g, (_, formula) => {
        return `\`math:${formula.trim()}\``;
      });

      // 2. Convert $formula$ -> `math:formula` (guarding against currency $100)
      normalized = normalized.replace(/(^|[^\\])\$([^\$\n\r]+?)\$/g, (match, prefix, formula) => {
        const trimmed = formula.trim();
        // Avoid pure numbers or price patterns like $50 or $1,000
        if (/^\d+([.,]\d+)?$/.test(trimmed)) {
          return match;
        }
        return `${prefix}\`math:${trimmed}\``;
      });

      return normalized;
    })
    .join('');
}

/**
 * Convert raw HTML <table>...</table> and false <sub>/<sup> tags (from LlamaCloud v2)
 * into clean GitHub-Flavored Markdown tables before passing to ReactMarkdown.
 */
function normalizeHtmlTablesAndTags(rawText) {
  if (!rawText || typeof rawText !== 'string') return '';

  // 1. Strip false <sub> / <sup> tags that split Vietnamese syllables (e.g. <sub>Loại ch</sub>ố<sub>i</sub> -> Loại chồi)
  let cleaned = rawText.replace(/<\/?(?:sub|sup)\b[^>]*>/gi, '');

  // 2. Convert <table>...</table> blocks to GFM Markdown tables
  if (/<table\b/i.test(cleaned)) {
    cleaned = cleaned.replace(/<table\b[^>]*>[\s\S]*?<\/table>/gi, (tableHtml) => {
      const rowMatches = [...tableHtml.matchAll(/<tr\b[^>]*>([\s\S]*?)<\/tr>/gi)];
      if (!rowMatches.length) return tableHtml;

      const rows = [];
      for (const rm of rowMatches) {
        const cellMatches = [...rm[1].matchAll(/<t[hd]\b[^>]*>([\s\S]*?)<\/t[hd]>/gi)];
        if (!cellMatches.length) continue;
        const cells = cellMatches.map((cm) =>
          cm[1]
            .replace(/<br\s*\/?>/gi, ' ')
            .replace(/<[^>]+>/g, ' ')
            .replace(/\s+/g, ' ')
            .trim()
            .replace(/\|/g, '\\|')
        );
        rows.push(cells);
      }

      if (!rows.length) return '';
      const maxCols = Math.max(...rows.map((r) => r.length));
      if (maxCols === 0) return '';

      const padded = rows.map((r) => [...r, ...Array(maxCols - r.length).fill('')]);
      const header = `| ${padded[0].join(' | ')} |`;
      const sep = `| ${Array(maxCols).fill('---').join(' | ')} |`;
      const body = padded.slice(1).map((r) => `| ${r.join(' | ')} |`);
      return `\n\n${[header, sep, ...body].join('\n')}\n\n`;
    });
  }

  return cleaned;
}

/**
 * Split text into segments: display math blocks vs markdown segments.
 */
function parseSegments(rawText) {
  if (!rawText || typeof rawText !== 'string') return [];
  rawText = normalizeHtmlTablesAndTags(rawText);

  const segments = [];
  let lastIndex = 0;

  // Match display math: $$...$$ or \[...\]
  const displayMathRegex = /\$\$([\s\S]*?)\$\$|\\\[([\s\S]*?)\\\]/g;
  let match;

  while ((match = displayMathRegex.exec(rawText)) !== null) {
    const matchStart = match.index;
    const matchEnd = displayMathRegex.lastIndex;
    const formula = match[1] !== undefined ? match[1] : match[2];

    if (matchStart > lastIndex) {
      segments.push({
        type: 'markdown',
        content: rawText.substring(lastIndex, matchStart),
      });
    }

    segments.push({
      type: 'math-block',
      content: formula.trim(),
    });

    lastIndex = matchEnd;
  }

  if (lastIndex < rawText.length) {
    segments.push({
      type: 'markdown',
      content: rawText.substring(lastIndex),
    });
  }

  return segments;
}

/**
 * Convert verified inline citation markers `[1]`, `[2]` (outside code blocks & markdown links)
 * into `` `cite:1` `` tokens so ReactMarkdown renders interactive citation buttons cleanly.
 */
export function normalizeInlineCitations(text, validIndicesSet) {
  if (!text || typeof text !== 'string' || !validIndicesSet || validIndicesSet.size === 0) {
    return text || '';
  }

  const parts = text.split(/(```[\s\S]*?```|`[^`\n]+`)/g);
  return parts
    .map((part, index) => {
      if (index % 2 === 1) return part;
      return part.replace(/\[(\d{1,2})\](?!\()/g, (match, numStr) => {
        const idxNum = Number(numStr);
        if (validIndicesSet.has(idxNum)) {
          return `\`cite:${idxNum}\``;
        }
        return match;
      });
    })
    .join('');
}

export default function MarkdownRenderer({
  children,
  className = '',
  documentId = null,
  citations = null,
  onCitationClick = null,
}) {
  const segments = useMemo(() => parseSegments(children || ''), [children]);

  const citationMap = useMemo(() => {
    const map = new Map();
    if (Array.isArray(citations)) {
      citations.forEach((c, idx) => {
        if (c && typeof c === 'object') {
          const cIdx = Number(c.citation_index || idx + 1);
          map.set(cIdx, c);
        }
      });
    }
    return map;
  }, [citations]);

  const validIndicesSet = useMemo(() => new Set(citationMap.keys()), [citationMap]);

  // Custom components for ReactMarkdown to handle inline math and image assets
  const components = useMemo(() => ({
    img({ node, src, alt, ...props }) {
      let resolvedSrc = src;
      if (resolvedSrc && resolvedSrc.startsWith('assets/') && documentId) {
        const filename = resolvedSrc.replace(/^assets\//, '');
        resolvedSrc = `/api/v1/knowledge/documents/${documentId}/assets/${filename}`;
      }
      return (
        <figure className="my-4 text-center">
          <img
            src={resolvedSrc}
            alt={alt || 'Hình minh họa'}
            className="rounded-lg max-w-full h-auto mx-auto border border-border/70 shadow-sm transition-transform hover:scale-[1.01]"
            loading="lazy"
            {...props}
          />
        </figure>
      );
    },
    a({ node, href, children: linkChildren, ...props }) {
      const isReportDownload = typeof href === 'string' && href.startsWith('/api/v1/reports/download/');
      if (isReportDownload) {
        const handleAuthenticatedDownload = async (e) => {
          e.preventDefault();
          const token = getAuthValue('accessToken');
          try {
            const resp = await fetch(href, {
              method: 'GET',
              headers: token ? { Authorization: `Bearer ${token}` } : {},
            });
            if (!resp.ok) {
              let detail = 'Không thể tải tệp báo cáo.';
              try {
                const errJson = await resp.json();
                if (errJson?.detail) detail = errJson.detail;
              } catch { /* ignore */ }
              toast.error(detail);
              return;
            }
            const blob = await resp.blob();
            const cd = resp.headers.get('Content-Disposition') || '';
            const fnMatch = cd.match(/filename="?([^";]+)"?/i);
            const fallbackName = href.split('/').pop() || 'smartfarm_report.md';
            const downloadName = fnMatch?.[1] || fallbackName;
            const blobUrl = URL.createObjectURL(blob);
            const anchor = document.createElement('a');
            anchor.href = blobUrl;
            anchor.download = downloadName;
            document.body.appendChild(anchor);
            anchor.click();
            document.body.removeChild(anchor);
            URL.revokeObjectURL(blobUrl);
            toast.success(`Đã tải xuống báo cáo (${downloadName})`);
          } catch {
            toast.error('Lỗi kết nối khi tải tệp báo cáo.');
          }
        };
        return (
          <a
            href={href}
            onClick={handleAuthenticatedDownload}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 my-1 rounded-lg bg-primary/10 hover:bg-primary/20 text-primary font-semibold border border-primary/25 no-underline transition-colors cursor-pointer"
            {...props}
          >
            {linkChildren}
          </a>
        );
      }
      return (
        <a href={href} target="_blank" rel="noopener noreferrer" {...props}>
          {linkChildren}
        </a>
      );
    },
    code({ node, className: codeClassName, children: codeChildren, ...props }) {
      const text = Array.isArray(codeChildren) ? codeChildren.join('') : String(codeChildren || '');

      if (text.startsWith('cite:')) {
        const citeIdx = Number(text.slice(5));
        const citeObj = citationMap.get(citeIdx);
        if (citeObj) {
          const tipParts = [`[${citeIdx}] ${citeObj.title || 'Nguồn tham chiếu'}`];
          if (citeObj.subtitle) tipParts.push(citeObj.subtitle);
          return (
            <button
              type="button"
              onClick={() => onCitationClick && onCitationClick(citeObj)}
              className="ag-inline-cite not-prose"
              title={tipParts.join(' — ')}
              aria-label={`Xem nguồn tham chiếu số ${citeIdx}: ${citeObj.title || ''}`}
            >
              {citeIdx}
            </button>
          );
        }
      }

      if (text.startsWith('math:')) {
        const formula = text.slice(5);
        const html = renderKatex(formula, false);

        if (html) {
          return (
            <span
              className="katex-inline inline-block px-1 align-baseline"
              dangerouslySetInnerHTML={{ __html: html }}
            />
          );
        }

        return (
          <code className="font-mono text-xs text-emerald-600 dark:text-emerald-400 bg-emerald-500/10 px-1.5 py-0.5 rounded border border-emerald-500/20">
            ${formula}$
          </code>
        );
      }

      return (
        <code className={codeClassName} {...props}>
          {codeChildren}
        </code>
      );
    },
  }), [documentId, citationMap, onCitationClick]);

  return (
    <div className={`markdown-content space-y-2 ${className}`}>
      {segments.map((segment, idx) => {
        if (segment.type === 'math-block') {
          const html = renderKatex(segment.content, true);
          if (html) {
            return (
              <div
                key={idx}
                className="katex-display my-3 overflow-x-auto py-2 text-center rounded-xl bg-slate-500/5 border border-border/50"
                dangerouslySetInnerHTML={{ __html: html }}
              />
            );
          }
          return (
            <div
              key={idx}
              className="my-3 p-3 rounded-xl bg-slate-900/80 text-emerald-300 font-mono text-sm overflow-x-auto border border-emerald-500/30"
            >
              $${segment.content}$$
            </div>
          );
        }

        const normalizedMarkdown = normalizeInlineCitations(
          normalizeInlineMath(segment.content),
          validIndicesSet
        );
        return (
          <ReactMarkdown
            key={idx}
            remarkPlugins={[remarkGfm]}
            components={components}
          >
            {normalizedMarkdown}
          </ReactMarkdown>
        );
      })}
    </div>
  );
}
