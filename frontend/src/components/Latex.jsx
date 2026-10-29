import React, { useState, useEffect, useMemo } from 'react';

/**
 * Latex Component: Renders mathematical formulas using KaTeX.
 * Uses window.katex (provided via CDN in index.html) with graceful fallback
 * and auto-refresh once the CDN script finishes loading.
 * Does NOT require bundling 'katex' from npm to avoid container node_modules sync issues.
 */
export default function Latex({ math, block = false, className = '' }) {
  const [katexReady, setKatexReady] = useState(
    typeof window !== 'undefined' && Boolean(window.katex?.renderToString)
  );

  useEffect(() => {
    if (katexReady) return;

    // Check periodically until window.katex is available
    const interval = setInterval(() => {
      if (typeof window !== 'undefined' && window.katex?.renderToString) {
        setKatexReady(true);
        clearInterval(interval);
      }
    }, 100);

    const timer = setTimeout(() => clearInterval(interval), 5000);

    return () => {
      clearInterval(interval);
      clearTimeout(timer);
    };
  }, [katexReady]);

  const html = useMemo(() => {
    if (!math) return '';

    if (typeof window !== 'undefined' && window.katex && typeof window.katex.renderToString === 'function') {
      try {
        return window.katex.renderToString(math.trim(), {
          displayMode: block,
          throwOnError: false,
          output: 'htmlAndMathml',
        });
      } catch (err) {
        console.warn('KaTeX render error:', err);
      }
    }

    return null;
  }, [math, block, katexReady]);

  if (block) {
    if (html) {
      return (
        <div
          className={`katex-block-wrapper overflow-x-auto py-2.5 my-1 text-center transition-all ${className}`}
          dangerouslySetInnerHTML={{ __html: html }}
        />
      );
    }
    return (
      <div className={`font-mono text-sm py-2 my-1 text-center text-primary font-bold ${className}`}>
        {math}
      </div>
    );
  }

  if (html) {
    return (
      <span
        className={`katex-inline-wrapper inline-block align-middle px-0.5 ${className}`}
        dangerouslySetInnerHTML={{ __html: html }}
      />
    );
  }

  return (
    <span className={`font-mono text-xs px-1 text-primary font-semibold ${className}`}>
      {math}
    </span>
  );
}
