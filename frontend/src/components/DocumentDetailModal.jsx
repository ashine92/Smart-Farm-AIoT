import React, { useState, useEffect, useMemo } from 'react';
<<<<<<< HEAD
import { documentSourceUrl } from '../lib/sourceProvenance';
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
import { motion } from 'framer-motion';
import {
  X, BookOpen, FileText, Layers, ShieldCheck, Sparkles, Search,
  Filter, Copy, Check, ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight,
  ChevronDown, ChevronUp, Loader2, ExternalLink
} from 'lucide-react';
import toast from 'react-hot-toast';
import MarkdownRenderer from './MarkdownRenderer';
import { cn } from '../lib/utils';

function HighlightMatch({ text = '', query = '' }) {
  if (!query || !query.trim() || !text) return <>{text}</>;
  const cleanQ = query.trim().replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const regex = new RegExp(`(${cleanQ})`, 'gi');
  const parts = String(text).split(regex);
  return (
    <>
      {parts.map((part, i) =>
        part.toLowerCase() === query.trim().toLowerCase() ? (
          <mark key={i} className="bg-amber-300 dark:bg-amber-500/40 text-foreground px-0.5 rounded font-bold">
            {part}
          </mark>
        ) : (
          part
        )
      )}
    </>
  );
}

/**
 * Paginate large Markdown documents into ~150-line pages so <MarkdownRenderer>
 * never blocks the browser main thread on 200KB+ documents.
 */
function paginateDocumentMarkdown(markdownText, pageSizeLines = 150) {
  if (!markdownText) return { pages: [''], totalLines: 0 };
  const allLines = markdownText.split('\n');
  const totalLines = allLines.length;
  if (totalLines <= 200 && markdownText.length < 25000) {
    return { pages: [markdownText], totalLines };
  }
  const pages = [];
  for (let i = 0; i < totalLines; i += pageSizeLines) {
    pages.push(allLines.slice(i, i + pageSizeLines).join('\n'));
  }
  return { pages: pages.length > 0 ? pages : [markdownText], totalLines };
}

export default function DocumentDetailModal({
  isOpen,
  onClose,
  documentId,
  documentTitle,
  initialDoc = null,
  initialSnippet = '',
  initialTab = 'chunks',
  initialPage = null,
  initialChunkId = null,
  citationMeta = null,
  onChunkCountSynced = null,
}) {
  const [activeTab, setActiveTab] = useState(
    initialTab === 'pdf' ? 'pdf' : (initialSnippet ? 'snippet' : initialTab)
  ); // 'content' | 'chunks' | 'snippet' | 'pdf' | 'metadata'
  const [docData, setDocData] = useState(initialDoc);
  const [chunks, setChunks] = useState([]);
  const [isLoading, setIsLoading] = useState(false);
  const [sourceError, setSourceError] = useState(null);
  const [expandedChunks, setExpandedChunks] = useState(new Set());
  const [copiedId, setCopiedId] = useState(null);

  // Authenticated PDF Blob Viewer state
  const [pdfBlobUrl, setPdfBlobUrl] = useState(null);
  const [isLoadingPdf, setIsLoadingPdf] = useState(false);
  const [pdfError, setPdfError] = useState(null);

  // Search & Pagination state for Full Content
  const [docSearchTerm, setDocSearchTerm] = useState('');
  const [filterOnlyMatching, setFilterOnlyMatching] = useState(false);
  const [contentPage, setContentPage] = useState(1);

  // Search & Pagination state for Chunks
  const [chunkSearchTerm, setChunkSearchTerm] = useState('');
  const [chunkPage, setChunkPage] = useState(1);
  const chunksPerPage = 10;

  // Load document content and chunks in parallel
  useEffect(() => {
    if (!isOpen) return;

    let isMounted = true;
    const fetchDocAndChunks = async () => {
      setIsLoading(true);
      setSourceError(null);
      setDocSearchTerm('');
      setChunkSearchTerm('');
      setFilterOnlyMatching(false);
      setChunkPage(1);
      setContentPage(1);
      setPdfError(null);
      setExpandedChunks(initialChunkId ? new Set([initialChunkId]) : new Set());
      setActiveTab(initialTab === 'pdf' ? 'pdf' : (initialSnippet ? 'snippet' : initialTab));

      const token = localStorage.getItem('accessToken') || sessionStorage.getItem('accessToken');
      const headers = token ? { Authorization: `Bearer ${token}` } : {};

      try {
        let currentDoc = initialDoc;
        let resolvedId = documentId || (initialDoc && initialDoc.id) || citationMeta?.document_id;

        // 1. If we have a document title without an ID, resolve it from DB
        if (!resolvedId && documentTitle) {
          const res = await fetch(`/api/v1/knowledge/documents/resolve?name=${encodeURIComponent(documentTitle)}`, { headers });
          if (res.ok) {
            currentDoc = await res.json();
            resolvedId = currentDoc.id;
          }
        }

        if (resolvedId) {
          if(!documentSourceUrl(resolvedId,'content',citationMeta||{})) {
            if(isMounted)setSourceError('Định danh tài liệu chưa hợp lệ; chưa gửi truy vấn mở nguồn.');
            return;
          }
          const needContent = !currentDoc || !currentDoc.content || citationMeta?.content_hash || citationMeta?.version;
          const [contentRes, chunkRes] = await Promise.all([
            needContent
              ? fetch(documentSourceUrl(resolvedId,'content',citationMeta||{}), { headers }).catch(() => null)
              : Promise.resolve(null),
            fetch(documentSourceUrl(resolvedId,'chunks',citationMeta||{}), { headers }).catch(() => null),
          ]);

          if ([contentRes,chunkRes].some(response=>response&&[403,404,409].includes(response.status))) {
            if(isMounted) {
              setDocData(null);setChunks([]);
              setSourceError([contentRes,chunkRes].some(response=>response?.status===409)
                ? 'Tài liệu đã đổi phiên bản so với nguồn trích. Đoạn đã lưu trong hội thoại vẫn giữ nguyên; cần truy xuất lại để xem phiên bản mới.'
                : 'Không còn quyền mở nguồn hoặc tài liệu không còn khả dụng. Không dùng nội dung tài liệu khác để thay thế.');
            }
            return;
          }

          if (contentRes && contentRes.ok) {
            const data = await contentRes.json();
            currentDoc = { ...(currentDoc || {}), ...data };
          }
          if (chunkRes && chunkRes.ok) {
            const chunkList = await chunkRes.json();
            if (isMounted) {
              const validChunks = Array.isArray(chunkList) ? chunkList : [];
              setChunks(validChunks);
              if (initialChunkId) {
                const targetIdx = validChunks.findIndex(
                  (c) => String(c.id || c.qdrant_point_id || '') === String(initialChunkId)
                );
                if (targetIdx >= 0) {
                  setChunkPage(Math.floor(targetIdx / chunksPerPage) + 1);
                }
              }
              if (onChunkCountSynced && resolvedId) {
                onChunkCountSynced(resolvedId, validChunks.length);
              }
            }
          }
        }

        if (isMounted && currentDoc) {
          setDocData(currentDoc);
        }
      } catch (err) {
        console.error('Failed to load document detail and chunks:', err);
        toast.error('Không thể tải đầy đủ phân đoạn tài liệu.');
      } finally {
        if (isMounted) {
          setIsLoading(false);
        }
      }
    };

    fetchDocAndChunks();
    return () => {
      isMounted = false;
    };
  }, [isOpen, documentId, documentTitle, initialDoc, initialSnippet, initialTab, initialChunkId, citationMeta]);

  const resolvedDocId = docData?.id || documentId || citationMeta?.document_id || null;
  const hasOriginalPdf = Boolean(
    docData?.has_original_pdf ||
    docData?.pdf_url ||
    citationMeta?.has_original_pdf ||
    citationMeta?.pdf_url
  );
  const effectivePhysicalPage = initialPage || citationMeta?.physical_page || null;
  const effectivePrintedPage = citationMeta?.printed_page || null;

  // Lazy-fetch authenticated PDF blob when user views the PDF tab
  useEffect(() => {
    if (!isOpen) {
      if (pdfBlobUrl) {
        URL.revokeObjectURL(pdfBlobUrl);
        setPdfBlobUrl(null);
      }
      return;
    }
    if (activeTab !== 'pdf' || !resolvedDocId || pdfBlobUrl) return;

    let cancelled = false;
    let createdUrl = null;
    const loadPdf = async () => {
      setIsLoadingPdf(true);
      setPdfError(null);
      try {
        const token = localStorage.getItem('accessToken') || sessionStorage.getItem('accessToken');
<<<<<<< HEAD
        const pdfEndpoint = documentSourceUrl(resolvedDocId,'pdf',citationMeta||{});
        if(!pdfEndpoint)throw new Error('Định danh nguồn tài liệu chưa hợp lệ.');
=======
        const pdfEndpoint =
          docData?.pdf_url ||
          citationMeta?.pdf_url ||
          `/api/v1/knowledge/documents/${resolvedDocId}/pdf`;
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
        const res = await fetch(pdfEndpoint, {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
        });
        if (!res.ok) {
          throw new Error(`HTTP ${res.status}`);
        }
        const rawBlob = await res.blob();
        createdUrl = URL.createObjectURL(new Blob([rawBlob], { type: 'application/pdf' }));
        if (!cancelled) {
          setPdfBlobUrl(createdUrl);
        } else {
          URL.revokeObjectURL(createdUrl);
        }
      } catch {
        if (!cancelled) {
          setPdfError('Không tìm thấy tệp PDF gốc vật lý cho tài liệu này. Vui lòng xem tab Toàn văn hoặc Đoạn trích dẫn.');
        }
      } finally {
        if (!cancelled) {
          setIsLoadingPdf(false);
        }
      }
    };

    loadPdf();
    return () => {
      cancelled = true;
    };
  }, [isOpen, activeTab, resolvedDocId, docData?.pdf_url, citationMeta?.pdf_url, pdfBlobUrl]);

  // Revoke PDF blob URL when document changes or component unmounts
  useEffect(() => {
    return () => {
      if (pdfBlobUrl) {
        URL.revokeObjectURL(pdfBlobUrl);
      }
    };
  }, [pdfBlobUrl]);

  // Paginated Full Content pages (prevents rendering 200KB+ Markdown in a single frame)
  const { pages: contentPages } = useMemo(
    () => paginateDocumentMarkdown(docData?.content || '', 150),
    [docData?.content]
  );
  const totalContentPages = contentPages.length || 1;
  const currentPageMarkdown = contentPages[Math.min(contentPage - 1, totalContentPages - 1)] || '';

  // Lazy paragraph splitting ONLY when searching inside full document
  const matchingParagraphs = useMemo(() => {
    const q = docSearchTerm.trim().toLowerCase();
    if (!q || !docData?.content) return [];
    return docData.content
      .split(/\n\n+/)
      .map((p, idx) => ({ id: idx, text: p.trim() }))
      .filter(p => p.text.length > 0 && p.text.toLowerCase().includes(q))
      .slice(0, 50);
  }, [docData?.content, docSearchTerm]);

  // Filtered & Paginated Chunks
  const filteredChunks = useMemo(() => {
    if (!chunkSearchTerm.trim()) return chunks;
    const q = chunkSearchTerm.trim().toLowerCase();
    return chunks.filter(c => {
      const heading = (c.heading || '').toLowerCase();
      const sec = Array.isArray(c.section_path) ? c.section_path.join(' ').toLowerCase() : '';
      const text = (c.text || c.text_preview || '').toLowerCase();
      return heading.includes(q) || sec.includes(q) || text.includes(q);
    });
  }, [chunks, chunkSearchTerm]);

  const totalChunkPages = Math.ceil(filteredChunks.length / chunksPerPage) || 1;
  const paginatedChunks = useMemo(() => {
    const start = (chunkPage - 1) * chunksPerPage;
    return filteredChunks.slice(start, start + chunksPerPage);
  }, [filteredChunks, chunkPage, chunksPerPage]);

  const toggleExpandChunk = (id) => {
    setExpandedChunks(prev => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const copyToClipboard = (text, id) => {
    if (!text) return;
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    toast.success('Đã sao chép vào bộ nhớ tạm');
    setTimeout(() => setCopiedId(null), 2000);
  };

  if (!isOpen) return null;

  const totalChunksCount = chunks.length || docData?.chunk_count || 0;
  const resolvedAuthor =
    docData?.author ||
    docData?.source_organization ||
    docData?.author_or_organization ||
    citationMeta?.author ||
    null;
  const resolvedPubDate =
    docData?.publication_date ||
    docData?.source_year ||
    citationMeta?.publication_date ||
    citationMeta?.publication_year ||
    null;
  const pdfTargetSrc = pdfBlobUrl
    ? (effectivePhysicalPage ? `${pdfBlobUrl}#page=${effectivePhysicalPage}` : pdfBlobUrl)
    : null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-5">
      {/* Backdrop */}
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        className="absolute inset-0 bg-black/60 backdrop-blur-xs"
        onClick={onClose}
      />

      {/* Modal Dialog */}
      <motion.div
        initial={{ opacity: 0, scale: 0.96, y: 16 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        exit={{ opacity: 0, scale: 0.96, y: 16 }}
        className="relative w-full max-w-5xl bg-card border border-border rounded-2xl shadow-2xl overflow-hidden flex flex-col max-h-[92vh] z-10"
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-border bg-muted/40">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-10 h-10 rounded-xl bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 flex items-center justify-center shrink-0">
              <BookOpen size={22} />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30">
                  Cơ sở Tri thức RAG
                </span>
                {docData?.document_type && (
                  <span className="text-[10px] px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-muted-foreground border border-border/50">
                    {docData.document_type}
                  </span>
                )}
                {effectivePhysicalPage && (
                  <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30 font-semibold">
                    {effectivePrintedPage && String(effectivePrintedPage) !== String(effectivePhysicalPage)
                      ? `Trang in ${effectivePrintedPage} · PDF tr. ${effectivePhysicalPage}`
                      : `Trang ${effectivePhysicalPage} (PDF)`}
                  </span>
                )}
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-blue-500/10 text-blue-600 dark:text-blue-400 border border-blue-500/20 font-medium">
                  {totalChunksCount} chunks
                </span>
              </div>
              <h3 className="font-bold text-foreground text-base truncate mt-1" title={docData?.title || documentTitle}>
                {docData?.title || documentTitle || 'Chi tiết tài liệu'}
              </h3>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-muted-foreground hover:text-foreground hover:bg-muted transition cursor-pointer shrink-0 ml-4"
            title="Đóng (Esc)"
          >
            <X size={18} />
          </button>
        </div>

        {/* Tab Navigation */}
        <div className="px-6 pt-3 pb-2 border-b border-border bg-muted/20 flex items-center justify-between gap-3 overflow-x-auto">
          <div className="flex items-center gap-1.5">
            {initialSnippet && (
              <button
                type="button"
                onClick={() => setActiveTab('snippet')}
                className={cn(
                  "px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer whitespace-nowrap",
                  activeTab === 'snippet'
                    ? "bg-emerald-600 text-white font-semibold shadow-xs"
                    : "text-muted-foreground hover:text-foreground hover:bg-muted"
                )}
              >
                <Sparkles size={13} />
                <span>Đoạn AI đã trích dẫn</span>
              </button>
            )}

            {hasOriginalPdf && (
              <button
                type="button"
                onClick={() => setActiveTab('pdf')}
                className={cn(
                  "px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer whitespace-nowrap",
                  activeTab === 'pdf'
                    ? "bg-primary text-white font-semibold shadow-xs"
                    : "text-muted-foreground hover:text-foreground hover:bg-muted"
                )}
              >
                <BookOpen size={13} />
                <span>
                  {effectivePhysicalPage ? `Tệp PDF gốc (Tr. ${effectivePhysicalPage})` : 'Tệp PDF gốc'}
                </span>
              </button>
            )}

            <button
              type="button"
              onClick={() => setActiveTab('content')}
              className={cn(
                "px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer whitespace-nowrap",
                activeTab === 'content'
                  ? "bg-primary text-white font-semibold shadow-xs"
                  : "text-muted-foreground hover:text-foreground hover:bg-muted"
              )}
            >
              <FileText size={13} />
              <span>Toàn văn tài liệu</span>
            </button>

            <button
              type="button"
              onClick={() => setActiveTab('chunks')}
              className={cn(
                "px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer whitespace-nowrap",
                activeTab === 'chunks'
                  ? "bg-primary text-white font-semibold shadow-xs"
                  : "text-muted-foreground hover:text-foreground hover:bg-muted"
              )}
            >
              <Layers size={13} />
              <span>Danh sách Chunks ({totalChunksCount})</span>
            </button>

            <button
              type="button"
              onClick={() => setActiveTab('metadata')}
              className={cn(
                "px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer whitespace-nowrap",
                activeTab === 'metadata'
                  ? "bg-primary text-white font-semibold shadow-xs"
                  : "text-muted-foreground hover:text-foreground hover:bg-muted"
              )}
            >
              <ShieldCheck size={13} />
              <span>Xuất xứ & Metadata</span>
            </button>
          </div>

          <div className="flex items-center gap-2 text-xs text-muted-foreground shrink-0 font-mono">
            {resolvedDocId && (
              <span className="hidden sm:inline bg-muted px-2 py-0.5 rounded text-[10px]">
                ID: {String(resolvedDocId).slice(0, 8)}...
              </span>
            )}
          </div>
        </div>

        {sourceError && <p role="alert" className="px-6 py-3 text-sm text-amber-800 dark:text-amber-200 bg-amber-50 dark:bg-amber-950/30">{sourceError}</p>}
        {/* Modal Body */}
        <div className="p-6 overflow-y-auto space-y-4 custom-scrollbar text-sm flex-1 min-h-[400px]">
          {isLoading ? (
            <div className="flex flex-col items-center justify-center py-24 space-y-3">
              <Loader2 size={36} className="text-emerald-500 animate-spin" />
              <p className="text-sm font-medium text-foreground">Đang truy xuất toàn văn và các phân đoạn chunks...</p>
              <p className="text-xs text-muted-foreground">Đối soát chỉ mục vector Qdrant và cơ sở dữ liệu PostgreSQL</p>
            </div>
          ) : (
            <>
              {/* TAB PDF GỐC TẠI TRANG ĐƯỢC TRÍCH DẪN */}
              {activeTab === 'pdf' && (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 p-3 rounded-xl bg-muted/30 border border-border text-xs">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-semibold text-foreground">
                        Trình xem tệp PDF gốc
                      </span>
                      {effectivePhysicalPage && (
                        <span className="px-2 py-0.5 rounded-md bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 font-mono font-semibold">
                          {effectivePrintedPage && String(effectivePrintedPage) !== String(effectivePhysicalPage)
                            ? `Trang vật lý PDF: ${effectivePhysicalPage} (Trang in trên tài liệu: ${effectivePrintedPage})`
                            : `Đang mở tại trang ${effectivePhysicalPage}`}
                        </span>
                      )}
                    </div>
                    {pdfTargetSrc && (
                      <button
                        type="button"
                        onClick={() => window.open(pdfTargetSrc, '_blank', 'noopener,noreferrer')}
                        className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-primary text-white font-medium hover:opacity-90 transition cursor-pointer"
                      >
                        <ExternalLink size={12} />
                        <span>Mở trong tab trình duyệt mới</span>
                      </button>
                    )}
                  </div>

                  {isLoadingPdf ? (
                    <div className="flex flex-col items-center justify-center py-20 space-y-2 border border-border rounded-xl">
                      <Loader2 size={30} className="text-primary animate-spin" />
                      <p className="text-xs text-muted-foreground">Đang tải tệp PDF gốc...</p>
                    </div>
                  ) : pdfError ? (
                    <div className="p-8 text-center text-muted-foreground border border-dashed border-border rounded-xl">
                      <FileText size={32} className="mx-auto mb-2 opacity-40" />
                      <p className="text-xs font-medium">{pdfError}</p>
                    </div>
                  ) : pdfTargetSrc ? (
                    <iframe
                      title={docData?.title || documentTitle || 'Tài liệu PDF gốc'}
                      src={pdfTargetSrc}
                      className="w-full h-[62vh] rounded-xl border border-border bg-slate-900/5"
                    />
                  ) : null}
                </div>
              )}

              {/* TAB 1: TOÀN VĂN TÀI LIỆU */}
              {activeTab === 'content' && (
                <div className="space-y-4">
                  {/* Search Toolbar */}
                  <div className="flex flex-wrap items-center justify-between gap-3 p-3 bg-muted/30 border border-border rounded-xl">
                    <div className="relative flex-1 min-w-[240px] max-w-md">
                      <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                      <input
                        type="text"
                        value={docSearchTerm}
                        onChange={(e) => setDocSearchTerm(e.target.value)}
                        placeholder="Tìm từ khóa trong tài liệu (vd: pH, NPK, rệp sáp, tưới)..."
                        className="w-full pl-9 pr-8 py-1.5 text-xs bg-background border border-border rounded-lg text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary shadow-2xs"
                      />
                      {docSearchTerm && (
                        <button
                          type="button"
                          onClick={() => {
                            setDocSearchTerm('');
                            setFilterOnlyMatching(false);
                          }}
                          className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground p-0.5 rounded cursor-pointer"
                        >
                          <X size={12} />
                        </button>
                      )}
                    </div>

                    <div className="flex items-center gap-2">
                      {docSearchTerm.trim() && (
                        <>
                          <span className={cn(
                            "px-2.5 py-1 rounded-lg font-medium text-xs flex items-center gap-1.5",
                            matchingParagraphs.length > 0
                              ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20"
                              : "bg-rose-500/10 text-rose-600 dark:text-rose-400 border border-rose-500/20"
                          )}>
                            <Filter size={12} />
                            {matchingParagraphs.length > 0 ? `${matchingParagraphs.length} đoạn khớp` : 'Không khớp'}
                          </span>
                          <button
                            type="button"
                            onClick={() => setFilterOnlyMatching(!filterOnlyMatching)}
                            className={cn(
                              "px-2.5 py-1 rounded-lg text-xs font-semibold border transition-colors cursor-pointer",
                              filterOnlyMatching
                                ? "bg-amber-500 text-white border-amber-500 shadow-2xs"
                                : "bg-background border-border text-foreground hover:bg-muted"
                            )}
                          >
                            {filterOnlyMatching ? "Đang lọc đoạn khớp" : "Chỉ xem đoạn khớp"}
                          </button>
                        </>
                      )}

                      {docData?.content && (
                        <button
                          type="button"
                          onClick={() => copyToClipboard(docData.content, 'full_doc')}
                          className="flex items-center gap-1.5 px-3 py-1 rounded-lg border border-border bg-background hover:bg-muted text-xs font-medium transition cursor-pointer"
                        >
                          {copiedId === 'full_doc' ? <Check size={12} className="text-emerald-500" /> : <Copy size={12} />}
                          <span>{copiedId === 'full_doc' ? 'Đã chép' : 'Sao chép toàn văn'}</span>
                        </button>
                      )}
                    </div>
                  </div>

                  {/* Content View */}
                  {docSearchTerm.trim() && filterOnlyMatching ? (
                    <div className="space-y-3">
                      {matchingParagraphs.map((para) => (
                        <div key={para.id} className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-border/80 shadow-xs">
                          <p className="text-xs text-foreground leading-relaxed">
                            <HighlightMatch text={para.text} query={docSearchTerm} />
                          </p>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="p-6 rounded-2xl bg-white dark:bg-slate-900 border border-border/70 shadow-xs space-y-4">
                      {docData?.content ? (
                        <>
                          {totalContentPages > 1 && (
                            <div className="flex items-center justify-between pb-3 border-b border-border/60 text-xs text-muted-foreground">
                              <span>
                                Đang xem trang <strong>{contentPage}</strong> / {totalContentPages} (Phân trang tự động giúp hiển thị mượt mà)
                              </span>
                              <div className="flex items-center gap-1">
                                <button
                                  type="button"
                                  onClick={() => setContentPage(1)}
                                  disabled={contentPage === 1}
                                  className="p-1 rounded border border-border bg-background hover:bg-muted disabled:opacity-40 cursor-pointer"
                                >
                                  <ChevronsLeft size={13} />
                                </button>
                                <button
                                  type="button"
                                  onClick={() => setContentPage(p => Math.max(1, p - 1))}
                                  disabled={contentPage === 1}
                                  className="p-1 rounded border border-border bg-background hover:bg-muted disabled:opacity-40 cursor-pointer"
                                >
                                  <ChevronLeft size={13} />
                                </button>
                                <span className="px-2 font-semibold text-foreground">{contentPage} / {totalContentPages}</span>
                                <button
                                  type="button"
                                  onClick={() => setContentPage(p => Math.min(totalContentPages, p + 1))}
                                  disabled={contentPage === totalContentPages}
                                  className="p-1 rounded border border-border bg-background hover:bg-muted disabled:opacity-40 cursor-pointer"
                                >
                                  <ChevronRight size={13} />
                                </button>
                                <button
                                  type="button"
                                  onClick={() => setContentPage(totalContentPages)}
                                  disabled={contentPage === totalContentPages}
                                  className="p-1 rounded border border-border bg-background hover:bg-muted disabled:opacity-40 cursor-pointer"
                                >
                                  <ChevronsRight size={13} />
                                </button>
                              </div>
                            </div>
                          )}
                          <div className="prose prose-sm dark:prose-invert max-w-none break-words leading-relaxed chat-markdown">
                            <MarkdownRenderer documentId={resolvedDocId}>{currentPageMarkdown}</MarkdownRenderer>
                          </div>
                        </>
                      ) : (
                        <div className="py-16 text-center text-muted-foreground">
                          <FileText size={40} className="mx-auto mb-3 opacity-30" />
                          <p className="font-semibold text-sm">Chưa có nội dung văn bản thuần cho tài liệu này.</p>
                          <p className="text-xs mt-1">Bạn có thể chuyển sang tab Phân đoạn Chunks để xem các đoạn đã lập chỉ mục vector.</p>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}

              {/* TAB 2: DANH SÁCH CHUNKS */}
              {activeTab === 'chunks' && (
                <div className="space-y-4">
                  {/* Toolbar */}
                  <div className="flex flex-wrap items-center justify-between gap-3 p-3 bg-muted/30 border border-border rounded-xl">
                    <div className="relative flex-1 min-w-[240px] max-w-md">
                      <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                      <input
                        type="text"
                        value={chunkSearchTerm}
                        onChange={(e) => {
                          setChunkSearchTerm(e.target.value);
                          setChunkPage(1);
                        }}
                        placeholder="Tìm kiếm nội dung hoặc tiêu đề bên trong chunks..."
                        className="w-full pl-9 pr-8 py-1.5 text-xs bg-background border border-border rounded-lg text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary shadow-2xs"
                      />
                      {chunkSearchTerm && (
                        <button
                          type="button"
                          onClick={() => {
                            setChunkSearchTerm('');
                            setChunkPage(1);
                          }}
                          className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground p-0.5 rounded cursor-pointer"
                        >
                          <X size={12} />
                        </button>
                      )}
                    </div>

                    <div className="flex items-center gap-2 text-xs text-muted-foreground">
                      <span>Hiển thị <strong>{filteredChunks.length}</strong> / {chunks.length} chunks</span>
                    </div>
                  </div>

                  {/* Chunks List */}
                  {filteredChunks.length > 0 ? (
                    <div className="space-y-3">
                      {paginatedChunks.map((chunk, idx) => {
                        const chunkIdx = chunk.chunk_index !== undefined ? chunk.chunk_index : idx;
                        const cId = chunk.id || chunk.qdrant_point_id || `chunk_${chunkIdx}`;
                        const isCitedChunk = Boolean(initialChunkId && String(cId) === String(initialChunkId));
                        const isExpanded = expandedChunks.has(cId) || isCitedChunk;
                        const fullText = chunk.text || chunk.text_preview || '';
                        const charCount = chunk.char_count || fullText.length;
                        const tokenCount = chunk.token_count || Math.max(1, Math.round(charCount / 4));
                        const sectionPathStr = Array.isArray(chunk.section_path) && chunk.section_path.length > 0
                          ? chunk.section_path.join(' > ')
                          : null;

                        return (
                          <div
                            key={cId}
                            className={cn(
                              "p-4 rounded-xl bg-white dark:bg-slate-900 border shadow-xs transition-all space-y-3",
                              isCitedChunk
                                ? "border-emerald-500 ring-1 ring-emerald-500/30"
                                : "border-border/80 hover:border-primary/40"
                            )}
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border/40 pb-2.5">
                              <div className="flex items-center gap-2 min-w-0">
                                <span className="px-2 py-0.5 rounded-md bg-primary/10 text-primary font-bold text-xs font-mono shrink-0">
                                  Chunk #{chunkIdx + 1}
                                </span>
                                {isCitedChunk && (
                                  <span className="px-2 py-0.5 rounded-md bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 font-bold text-[10px] shrink-0">
                                    Chunk được trích dẫn
                                  </span>
                                )}
                                <span className="font-semibold text-foreground text-xs truncate max-w-md" title={chunk.heading || sectionPathStr || `Phân đoạn ${chunkIdx + 1}`}>
                                  <HighlightMatch text={chunk.heading || sectionPathStr || `Phân đoạn ${chunkIdx + 1}`} query={chunkSearchTerm} />
                                </span>
                              </div>

                              <div className="flex items-center gap-2 text-[11px] text-muted-foreground font-mono">
                                <span className="uppercase px-1.5 py-0.5 rounded bg-muted text-[10px]">
                                  {chunk.chunk_type || 'section'}
                                </span>
                                <span>{charCount} ký tự</span>
                                <span>•</span>
                                <span>~{tokenCount} tokens</span>
                                {chunk.page && (
                                  <>
                                    <span>•</span>
                                    <span>Trang {chunk.page}</span>
                                  </>
                                )}
                              </div>
                            </div>

                            {/* Section Path Breadcrumbs */}
                            {sectionPathStr && (
                              <p className="text-[11px] text-muted-foreground flex items-center gap-1 font-mono">
                                <span className="text-primary font-medium">Đường dẫn:</span> {sectionPathStr}
                              </p>
                            )}

                            {/* Chunk Text Body */}
                            <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-950/60 border border-border/50 text-xs font-mono leading-relaxed whitespace-pre-wrap text-foreground">
                              {isExpanded ? (
                                <HighlightMatch text={fullText} query={chunkSearchTerm} />
                              ) : (
                                <HighlightMatch text={fullText.slice(0, 280) + (fullText.length > 280 ? '...' : '')} query={chunkSearchTerm} />
                              )}
                            </div>

                            {/* Card Footer Actions */}
                            <div className="flex items-center justify-between pt-1 text-xs">
                              <button
                                type="button"
                                onClick={() => toggleExpandChunk(cId)}
                                className="flex items-center gap-1 text-primary hover:underline font-medium cursor-pointer"
                              >
                                {isExpanded ? (
                                  <>
                                    <ChevronUp size={13} /> Thu gọn
                                  </>
                                ) : (
                                  <>
                                    <ChevronDown size={13} /> Xem toàn bộ ({charCount} ký tự)
                                  </>
                                )}
                              </button>

                              <button
                                type="button"
                                onClick={() => copyToClipboard(fullText, cId)}
                                className="flex items-center gap-1 text-muted-foreground hover:text-foreground border border-border/60 px-2 py-1 rounded bg-background transition cursor-pointer"
                                title="Sao chép văn bản chunk"
                              >
                                {copiedId === cId ? <Check size={12} className="text-emerald-500" /> : <Copy size={12} />}
                                <span>{copiedId === cId ? 'Đã sao chép' : 'Chép chunk'}</span>
                              </button>
                            </div>
                          </div>
                        );
                      })}

                      {/* Pagination Controls */}
                      {totalChunkPages > 1 && (
                        <div className="flex items-center justify-between pt-4 border-t border-border">
                          <p className="text-xs text-muted-foreground">
                            Trang <strong>{chunkPage}</strong> / {totalChunkPages}
                          </p>
                          <div className="flex items-center gap-1">
                            <button
                              type="button"
                              onClick={() => setChunkPage(1)}
                              disabled={chunkPage === 1}
                              className="p-1.5 rounded-lg border border-border bg-background hover:bg-muted disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
                              title="Trang đầu"
                            >
                              <ChevronsLeft size={14} />
                            </button>
                            <button
                              type="button"
                              onClick={() => setChunkPage(p => Math.max(1, p - 1))}
                              disabled={chunkPage === 1}
                              className="p-1.5 rounded-lg border border-border bg-background hover:bg-muted disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
                              title="Trang trước"
                            >
                              <ChevronLeft size={14} />
                            </button>
                            <span className="px-3 py-1 text-xs font-semibold">
                              {chunkPage}
                            </span>
                            <button
                              type="button"
                              onClick={() => setChunkPage(p => Math.min(totalChunkPages, p + 1))}
                              disabled={chunkPage === totalChunkPages}
                              className="p-1.5 rounded-lg border border-border bg-background hover:bg-muted disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
                              title="Trang tiếp"
                            >
                              <ChevronRight size={14} />
                            </button>
                            <button
                              type="button"
                              onClick={() => setChunkPage(totalChunkPages)}
                              disabled={chunkPage === totalChunkPages}
                              className="p-1.5 rounded-lg border border-border bg-background hover:bg-muted disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
                              title="Trang cuối"
                            >
                              <ChevronsRight size={14} />
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="p-12 text-center text-muted-foreground border border-dashed border-border rounded-xl">
                      <Layers size={36} className="mx-auto mb-2 opacity-30" />
                      <p className="font-semibold text-sm">
                        {chunkSearchTerm.trim() ? `Không tìm thấy chunk nào khớp với "${chunkSearchTerm}"` : "Chưa có phân đoạn chunks nào"}
                      </p>
                      <p className="text-xs mt-1">
                        {chunkSearchTerm.trim() ? "Vui lòng thử từ khóa khác." : "Tài liệu này chưa hoàn tất quá trình chunking và indexing."}
                      </p>
                    </div>
                  )}
                </div>
              )}

              {/* TAB 3: ĐOẠN AI TRÍCH DẪN */}
              {activeTab === 'snippet' && initialSnippet && (
                <div className="space-y-3">
                  <div className="p-3.5 rounded-xl bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-500/30 text-xs text-emerald-900 dark:text-emerald-200 flex items-start justify-between gap-3 flex-wrap">
                    <div className="flex items-start gap-2.5">
                      <Sparkles size={16} className="text-emerald-500 shrink-0 mt-0.5" />
                      <div>
                        <p className="font-semibold text-xs">Đoạn văn bản gốc (Retrieved Chunk) đã dùng để sinh câu trả lời:</p>
                        <p className="text-[11px] text-emerald-800/80 dark:text-emerald-300/80 mt-0.5">
                          Trích xuất nguyên văn từ chỉ mục cơ sở tri thức — không tự suy diễn metadata bị khuyết.
                        </p>
                      </div>
                    </div>
                    {hasOriginalPdf && (
                      <button
                        type="button"
                        onClick={() => setActiveTab('pdf')}
                        className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white font-semibold text-xs hover:bg-emerald-700 transition cursor-pointer shrink-0"
                      >
                        {effectivePhysicalPage ? `Mở PDF tại trang ${effectivePhysicalPage}` : 'Xem tệp PDF gốc'}
                      </button>
                    )}
                  </div>

                  {citationMeta && (
                    <div className="flex flex-wrap gap-2 text-[11px]">
                      {(citationMeta.physical_page || citationMeta.printed_page) && (
                        <span className="px-2.5 py-1 rounded-lg bg-muted border border-border font-mono">
                          {citationMeta.printed_page && citationMeta.physical_page && String(citationMeta.printed_page) !== String(citationMeta.physical_page)
                            ? `Trang in ${citationMeta.printed_page} · PDF trang ${citationMeta.physical_page}`
                            : `Trang ${citationMeta.physical_page || citationMeta.printed_page}`}
                        </span>
                      )}
                      {citationMeta.section && (
                        <span className="px-2.5 py-1 rounded-lg bg-muted border border-border">
                          Mục: <strong>{citationMeta.section}</strong>
                        </span>
                      )}
                      {citationMeta.chunk_id && (
                        <span className="px-2.5 py-1 rounded-lg bg-muted border border-border font-mono">
                          Chunk ID: {citationMeta.chunk_id}
                        </span>
                      )}
                      {typeof citationMeta.score === 'number' && (
                        <span className="px-2.5 py-1 rounded-lg bg-muted border border-border font-mono">
                          {citationMeta.score_type === 'cross_encoder_rerank' ? 'Rerank' : 'Hybrid RRF'}: {citationMeta.score.toFixed(4)}
                        </span>
                      )}
                    </div>
                  )}

                  <div className="p-5 rounded-2xl bg-white dark:bg-slate-900 border border-emerald-500/20 shadow-xs font-mono text-xs leading-relaxed whitespace-pre-wrap text-foreground">
                    <HighlightMatch text={initialSnippet} query={docSearchTerm} />
                  </div>
                </div>
              )}

              {/* TAB 4: METADATA & XUẤT XỨ */}
              {activeTab === 'metadata' && (
                <div className="space-y-4">
                  <div className="rounded-xl border border-border/70 overflow-hidden bg-white dark:bg-slate-900">
                    <table className="w-full text-xs text-left">
                      <tbody className="divide-y divide-border/60">
                        <tr className="hover:bg-muted/30">
                          <td className="py-2.5 px-4 font-semibold text-muted-foreground w-1/3">Tiêu đề tài liệu</td>
                          <td className="py-2.5 px-4 font-medium text-foreground">{docData?.title || documentTitle || 'Chưa ghi nhận'}</td>
                        </tr>
                        <tr className="hover:bg-muted/30">
                          <td className="py-2.5 px-4 font-semibold text-muted-foreground">Mã định danh (UUID)</td>
                          <td className="py-2.5 px-4 font-mono text-xs text-foreground select-all">{resolvedDocId || 'Chưa ghi nhận'}</td>
                        </tr>
                        <tr className="hover:bg-muted/30">
                          <td className="py-2.5 px-4 font-semibold text-muted-foreground">Tác giả / Tổ chức phát hành</td>
                          <td className="py-2.5 px-4 text-foreground">
                            {resolvedAuthor || <span className="italic text-muted-foreground">Chưa cung cấp trong metadata gốc</span>}
                          </td>
                        </tr>
                        <tr className="hover:bg-muted/30">
                          <td className="py-2.5 px-4 font-semibold text-muted-foreground">Năm / Ngày xuất bản</td>
                          <td className="py-2.5 px-4 text-foreground">
                            {resolvedPubDate || <span className="italic text-muted-foreground">Chưa cung cấp trong metadata gốc</span>}
                          </td>
                        </tr>
                        {docData?.document_type && (
                          <tr className="hover:bg-muted/30">
                            <td className="py-2.5 px-4 font-semibold text-muted-foreground">Phân loại tài liệu</td>
                            <td className="py-2.5 px-4 text-foreground">{docData.document_type}</td>
                          </tr>
                        )}
                        <tr className="hover:bg-muted/30">
                          <td className="py-2.5 px-4 font-semibold text-muted-foreground">Tổng số Chunks</td>
                          <td className="py-2.5 px-4 font-medium text-foreground">{totalChunksCount}</td>
                        </tr>
                        {docData?.file_path && (
                          <tr className="hover:bg-muted/30">
                            <td className="py-2.5 px-4 font-semibold text-muted-foreground">Đường dẫn lưu trữ</td>
                            <td className="py-2.5 px-4 font-mono text-xs text-foreground break-all">{docData.file_path}</td>
                          </tr>
                        )}
                        {docData?.approval_status && (
                          <tr className="hover:bg-muted/30">
                            <td className="py-2.5 px-4 font-semibold text-muted-foreground">Trạng thái phê duyệt</td>
                            <td className="py-2.5 px-4 text-foreground">
                              <span className="px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 font-semibold border border-emerald-500/20 text-[10px]">
                                {docData.approval_status}
                              </span>
                            </td>
                          </tr>
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-3 border-t border-border bg-muted/40 flex items-center justify-between text-xs text-muted-foreground">
          <div className="flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-emerald-500 inline-block animate-pulse" />
            <span>Chỉ mục Hybrid Vector BGE-M3 (Dense + Sparse) & Qdrant</span>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-1.5 rounded-lg bg-background hover:bg-muted border border-border text-foreground font-medium transition cursor-pointer"
          >
            Đóng
          </button>
        </div>
      </motion.div>
    </div>
  );
}
