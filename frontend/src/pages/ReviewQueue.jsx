import React, { useState, useEffect, useMemo } from 'react';
import { motion } from 'framer-motion';
import { 
  FileCheck, Search, Clock, CheckCircle, XCircle, AlertCircle, FileText, 
  Download, Edit3, Save, X, ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight, 
  Loader2, FileDown, Layers, Eye
} from 'lucide-react';
import api from '../lib/api';
import toast from 'react-hot-toast';
import { useNavigate } from 'react-router-dom';
import MarkdownRenderer from '../components/MarkdownRenderer';

/**
 * Split large markdown documents into manageable, fast-rendering pages.
 * Preserves exact document structure without losing formatting or content.
 */
function paginateMarkdown(markdownText, pageSizeLines = 150) {
  if (!markdownText) return { pages: [''], totalLines: 0, totalChars: 0, isPaginated: false };

  const allLines = markdownText.split('\n');
  const totalLines = allLines.length;
  const totalChars = markdownText.length;

  // Small documents (< 250 lines and < 30KB) do not need pagination
  if (totalLines <= 250 && totalChars < 30000) {
    return {
      pages: [markdownText],
      totalLines,
      totalChars,
      isPaginated: false,
    };
  }

  // Strategy 1: Lookahead split by table or page metadata comments (standard in our pipeline)
  if (markdownText.includes('<!-- table_id:') || markdownText.includes('<!-- page:')) {
    const rawSections = markdownText.split(/(?=\n<!-- (?:table_id|page):)/g);
    const pages = [];
    let currentChunk = '';
    let currentLines = 0;

    for (const sec of rawSections) {
      const secLines = sec.split('\n').length;
      if (currentLines > 0 && currentLines + secLines > pageSizeLines) {
        pages.push(currentChunk);
        currentChunk = sec;
        currentLines = secLines;
      } else {
        currentChunk += sec;
        currentLines += secLines;
      }
    }
    if (currentChunk) {
      pages.push(currentChunk);
    }
    return { pages: pages.length > 0 ? pages : [markdownText], totalLines, totalChars, isPaginated: true };
  }

  // Strategy 2: Lookahead split by markdown headings (# or ##)
  if (/(?:\n|^)#{1,3} /.test(markdownText)) {
    const rawSections = markdownText.split(/(?=\n#{1,3} )/g);
    if (rawSections.length > 2) {
      const pages = [];
      let currentChunk = '';
      let currentLines = 0;

      for (const sec of rawSections) {
        const secLines = sec.split('\n').length;
        if (currentLines > 0 && currentLines + secLines > pageSizeLines) {
          pages.push(currentChunk);
          currentChunk = sec;
          currentLines = secLines;
        } else {
          currentChunk += sec;
          currentLines += secLines;
        }
      }
      if (currentChunk) {
        pages.push(currentChunk);
      }
      return { pages: pages.length > 0 ? pages : [markdownText], totalLines, totalChars, isPaginated: true };
    }
  }

  // Strategy 3: Uniform line-based pagination
  const pages = [];
  for (let i = 0; i < allLines.length; i += pageSizeLines) {
    pages.push(allLines.slice(i, i + pageSizeLines).join('\n'));
  }
  return { pages: pages.length > 0 ? pages : [markdownText], totalLines, totalChars, isPaginated: true };
}

export default function ReviewQueue() {
  const [documents, setDocuments] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [selectedDoc, setSelectedDoc] = useState(null);
  
  // Document Content States
  const [markdownContent, setMarkdownContent] = useState('');
  const [isContentLoading, setIsContentLoading] = useState(false);
  const [contentHash, setContentHash] = useState(null);
  
  // Pagination & Search States
  const [currentPage, setCurrentPage] = useState(1);
  const [docSearchKeyword, setDocSearchKeyword] = useState('');
  const [forceShowAll, setForceShowAll] = useState(false);
  
  // Edit Mode States
  const [isEditingMarkdown, setIsEditingMarkdown] = useState(false);
  const [editedMarkdown, setEditedMarkdown] = useState('');
  const [editScope, setEditScope] = useState('current_page'); // 'current_page' | 'full_document'
  const [isSavingMarkdown, setIsSavingMarkdown] = useState(false);
  
  // Review Decision State
  const [reviewNote, setReviewNote] = useState('');
  
  const navigate = useNavigate();
  const userRole = localStorage.getItem('userRole') || '';

  // Only AGRICULTURAL_EXPERT should access
  useEffect(() => {
    if (userRole !== 'AGRICULTURAL_EXPERT') {
      toast.error('Chỉ Chuyên gia Nông nghiệp được truy cập trang này.');
      navigate('/app/knowledge');
    }
  }, [userRole, navigate]);

  const fetchQueue = async () => {
    setIsLoading(true);
    try {
      const data = await api.get('/knowledge/review-queue?skip=0&limit=50');
      setDocuments(data || []);
    } catch (error) {
      toast.error('Lỗi tải danh sách duyệt.');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchQueue();
  }, []);

  // Compute pagination
  const paginationData = useMemo(() => {
    return paginateMarkdown(markdownContent, 160);
  }, [markdownContent]);

  const { pages, totalLines, totalChars, isPaginated } = paginationData;
  const totalPages = pages.length;

  // Search matches across pages
  const searchResults = useMemo(() => {
    if (!docSearchKeyword.trim() || !pages.length) return [];
    const query = docSearchKeyword.trim().toLowerCase();
    const results = [];
    pages.forEach((pageText, idx) => {
      try {
        const matches = pageText.toLowerCase().split(query).length - 1;
        if (matches > 0) {
          results.push({ pageNum: idx + 1, count: matches });
        }
      } catch (e) {
        // ignore regex escaping issues
      }
    });
    return results;
  }, [docSearchKeyword, pages]);

  const loadDocumentContent = async (doc) => {
    setSelectedDoc(doc);
    setIsContentLoading(true);
    setMarkdownContent('');
    setIsEditingMarkdown(false);
    setCurrentPage(1);
    setDocSearchKeyword('');
    setForceShowAll(false);

    try {
      const res = await api.get(`/knowledge/documents/${doc.id}/normalized-content`);
      const content = res?.content || '';
      setMarkdownContent(content);
      setContentHash(res?.content_hash || null);
    } catch (error) {
      toast.error('Không thể tải nội dung tài liệu: ' + (error.response?.data?.detail || error.message));
      setMarkdownContent('*Không thể tải nội dung (Document chưa extract xong hoặc lỗi file).*');
    } finally {
      setIsContentLoading(false);
    }
  };

  const handleStartEdit = (scope = 'current_page') => {
    setEditScope(scope);
    if (scope === 'current_page') {
      const targetPageText = pages[currentPage - 1] || '';
      setEditedMarkdown(targetPageText);
    } else {
      setEditedMarkdown(markdownContent);
    }
    setIsEditingMarkdown(true);
  };

  const handleSaveMarkdown = async () => {
    if (!selectedDoc) return;
    setIsSavingMarkdown(true);

    try {
      let fullContentToSave = editedMarkdown;

      if (editScope === 'current_page' && isPaginated && pages.length > 1) {
        // Splice the edited page back into the full document
        const newPages = [...pages];
        newPages[currentPage - 1] = editedMarkdown;
        fullContentToSave = newPages.join('');
      }

      const response = await api.put(`/knowledge/documents/${selectedDoc.id}/normalized-content`, {
        content: fullContentToSave,
        expected_hash: contentHash
      });

      if (response && response.content_hash) {
        setContentHash(response.content_hash);
      }
      setMarkdownContent(fullContentToSave);
      setIsEditingMarkdown(false);
      toast.success('Đã lưu nội dung cập nhật.');
    } catch (error) {
      toast.error('Lỗi lưu nội dung: ' + (error.response?.data?.detail || error.message));
    } finally {
      setIsSavingMarkdown(false);
    }
  };

  const handleDownloadOriginal = async () => {
    if (!selectedDoc) return;
    try {
      const response = await fetch(`/api/v1/knowledge/documents/${selectedDoc.id}/original-file`, {
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('accessToken')}`
        }
      });
      if (!response.ok) {
        throw new Error('Download failed');
      }
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = selectedDoc.metadata?.filename || selectedDoc.title || 'original-file';
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (error) {
      toast.error('Không thể tải file gốc: ' + error.message);
    }
  };

  const handleDownloadMarkdown = () => {
    if (!markdownContent) return;
    const blob = new Blob([markdownContent], { type: 'text/markdown;charset=utf-8' });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${(selectedDoc?.title || 'document').replace(/[^\w.-]/g, '_')}_normalized.md`;
    a.click();
    window.URL.revokeObjectURL(url);
    toast.success('Đã tải xuống file Markdown.');
  };

  const handleAction = async (decision) => {
    if (decision === 'DENY' && !reviewNote.trim()) {
      toast.error('Vui lòng nhập lý do từ chối.');
      return;
    }
    
    try {
      const payload = { decision, note: reviewNote, expected_hash: contentHash };
      await api.post(`/knowledge/documents/${selectedDoc.id}/approval`, payload);
      
      const labels = {
        'APPROVE': 'Đã duyệt nội dung; đang lập chỉ mục trước khi xuất bản',
        'DENY': 'Đã từ chối và loại khỏi truy hồi; giữ lịch sử thẩm định'
      };
      toast.success(labels[decision] || `Đã xử lý: ${decision}`);
      setSelectedDoc(null);
      setReviewNote('');
      fetchQueue();
    } catch (error) {
      toast.error('Xử lý thất bại: ' + (error.response?.data?.detail || error.message));
    }
  };

  // Determine what text to render
  const renderedText = useMemo(() => {
    if (forceShowAll || !isPaginated) {
      return markdownContent;
    }
    return pages[currentPage - 1] || '';
  }, [markdownContent, pages, currentPage, forceShowAll, isPaginated]);

  if (selectedDoc) {
    return (
      <div className="max-w-7xl mx-auto pb-12 space-y-6">
        {/* Header navigation */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-4">
            <button 
              onClick={() => setSelectedDoc(null)} 
              className="px-3 py-1.5 rounded-lg border border-border hover:bg-slate-100 dark:hover:bg-slate-800 text-sm font-medium transition-colors"
            >
              ← Quay lại hàng đợi
            </button>
            <h1 className="text-2xl font-bold truncate max-w-xl">{selectedDoc.title}</h1>
          </div>
          
          <div className="flex items-center gap-2">
            <button
              onClick={handleDownloadMarkdown}
              className="flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded-lg border border-border hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
              title="Tải toàn bộ file Markdown về máy tính"
            >
              <FileDown size={14} className="text-emerald-500" /> Tải Markdown (.md)
            </button>
            <button
              onClick={handleDownloadOriginal}
              className="flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded-lg border border-border hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
              title="Tải file PDF / DOC gốc"
            >
              <Download size={14} className="text-blue-500" /> Tải bản gốc
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Main Left: Normalized Markdown Content Viewer */}
          <div className="lg:col-span-2 space-y-4">
            <div className="bg-white dark:bg-slate-900 rounded-xl border border-border p-5 shadow-sm">
              {/* Header Bar */}
              <div className="flex flex-wrap items-center justify-between gap-3 mb-4 pb-3 border-b border-border/70">
                <div className="flex items-center gap-2">
                  <h2 className="text-lg font-bold flex items-center gap-2">
                    <FileText size={18} className="text-primary" />
                    Nội dung chuẩn hóa (Markdown)
                  </h2>
                  {totalLines > 0 && (
                    <span className="text-xs text-muted-foreground bg-slate-100 dark:bg-slate-800 px-2.5 py-0.5 rounded-full">
                      {totalLines.toLocaleString()} dòng • ~{Math.round(totalChars / 1024)} KB
                    </span>
                  )}
                </div>

                {!isEditingMarkdown ? (
                  <div className="flex items-center gap-2">
                    {isPaginated && (
                      <button
                        onClick={() => setForceShowAll(!forceShowAll)}
                        className={`text-xs px-2.5 py-1.5 rounded border transition-colors ${
                          forceShowAll 
                            ? 'bg-amber-500/10 text-amber-600 border-amber-500/30' 
                            : 'border-border hover:bg-slate-100 dark:hover:bg-slate-800 text-muted-foreground'
                        }`}
                        title={forceShowAll ? "Chuyển về chế độ phân trang mượt mà" : "Hiển thị toàn văn (lưu ý: tài liệu rất dài có thể làm chậm trình duyệt)"}
                      >
                        <Eye size={12} className="inline mr-1" />
                        {forceShowAll ? 'Đang xem toàn bộ' : 'Xem toàn văn'}
                      </button>
                    )}
                    <button 
                      onClick={() => handleStartEdit(isPaginated ? 'current_page' : 'full_document')}
                      className="flex items-center gap-1.5 font-medium text-xs bg-primary/10 text-primary hover:bg-primary/20 px-3 py-1.5 rounded-lg transition-colors"
                    >
                      <Edit3 size={14} /> Chỉnh sửa
                    </button>
                  </div>
                ) : (
                  <div className="flex items-center gap-2">
                    {isPaginated && (
                      <div className="flex items-center gap-1 text-xs bg-slate-100 dark:bg-slate-800 p-1 rounded-lg">
                        <button
                          onClick={() => handleStartEdit('current_page')}
                          className={`px-2 py-1 rounded font-medium transition-colors ${
                            editScope === 'current_page' ? 'bg-white dark:bg-slate-900 shadow-sm text-primary' : 'text-muted-foreground'
                          }`}
                        >
                          Sửa trang {currentPage}
                        </button>
                        <button
                          onClick={() => handleStartEdit('full_document')}
                          className={`px-2 py-1 rounded font-medium transition-colors ${
                            editScope === 'full_document' ? 'bg-white dark:bg-slate-900 shadow-sm text-primary' : 'text-muted-foreground'
                          }`}
                        >
                          Sửa toàn văn
                        </button>
                      </div>
                    )}
                    <button 
                      onClick={() => setIsEditingMarkdown(false)}
                      className="flex items-center gap-1 font-medium text-xs bg-slate-100 hover:bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-300 px-3 py-1.5 rounded-lg transition-colors"
                      disabled={isSavingMarkdown}
                    >
                      <X size={14} /> Hủy
                    </button>
                    <button 
                      onClick={handleSaveMarkdown}
                      className="flex items-center gap-1 font-medium text-xs bg-primary text-white hover:bg-primary/90 px-3 py-1.5 rounded-lg transition-colors"
                      disabled={isSavingMarkdown}
                    >
                      {isSavingMarkdown ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />} 
                      {isSavingMarkdown ? 'Đang lưu...' : 'Lưu lại'}
                    </button>
                  </div>
                )}
              </div>

              {/* In-Document Search & Fast Jump Bar (Only when paginated) */}
              {isPaginated && !forceShowAll && !isEditingMarkdown && (
                <div className="mb-4 space-y-2 bg-slate-50 dark:bg-slate-800/40 p-3 rounded-lg border border-border/60">
                  <div className="flex items-center gap-2">
                    <Search size={14} className="text-muted-foreground shrink-0" />
                    <input
                      type="text"
                      placeholder="Tìm từ khóa trong văn bản (ví dụ: hoạt chất, liều lượng, dứa)..."
                      value={docSearchKeyword}
                      onChange={(e) => setDocSearchKeyword(e.target.value)}
                      className="w-full bg-white dark:bg-slate-900 border border-border rounded px-2.5 py-1 text-xs outline-none focus:ring-1 focus:ring-primary"
                    />
                    {docSearchKeyword && (
                      <button 
                        onClick={() => setDocSearchKeyword('')} 
                        className="text-xs text-muted-foreground hover:text-foreground px-1"
                      >
                        ✕
                      </button>
                    )}
                  </div>

                  {searchResults.length > 0 && (
                    <div className="flex flex-wrap items-center gap-1.5 text-xs pt-1">
                      <span className="text-muted-foreground font-medium">Tìm thấy ở các trang:</span>
                      {searchResults.slice(0, 10).map((res) => (
                        <button
                          key={res.pageNum}
                          onClick={() => setCurrentPage(res.pageNum)}
                          className={`px-2 py-0.5 rounded text-[11px] font-medium transition-colors ${
                            currentPage === res.pageNum
                              ? 'bg-primary text-white'
                              : 'bg-white dark:bg-slate-900 border border-border hover:border-primary text-foreground'
                          }`}
                        >
                          Trang {res.pageNum} ({res.count})
                        </button>
                      ))}
                      {searchResults.length > 10 && (
                        <span className="text-muted-foreground text-[11px]">+{searchResults.length - 10} trang khác...</span>
                      )}
                    </div>
                  )}

                  {docSearchKeyword.trim() && searchResults.length === 0 && (
                    <p className="text-[11px] text-amber-500">Không tìm thấy từ khóa "{docSearchKeyword}" trong tài liệu.</p>
                  )}
                </div>
              )}

              {/* Document Content Box */}
              {isContentLoading ? (
                <div className="flex flex-col items-center justify-center p-16 space-y-3">
                  <Loader2 size={32} className="text-primary animate-spin" />
                  <p className="text-sm font-medium text-foreground">Đang tải nội dung tài liệu...</p>
                  <p className="text-xs text-muted-foreground">Tài liệu đang được tải và chuẩn hóa, vui lòng chờ trong giây lát.</p>
                </div>
              ) : isEditingMarkdown ? (
                <div className="space-y-2">
                  <div className="text-xs text-muted-foreground flex justify-between">
                    <span>
                      {editScope === 'current_page' 
                        ? `Đang chỉnh sửa nội dung Trang ${currentPage} / ${totalPages}`
                        : `Đang chỉnh sửa toàn văn tài liệu (${totalLines} dòng)`}
                    </span>
                    <span>Hỗ trợ cú pháp Markdown chuẩn GFM</span>
                  </div>
                  <textarea
                    className="w-full bg-slate-50 dark:bg-slate-800/80 border border-border rounded-lg p-4 text-xs font-mono h-[550px] focus:ring-2 focus:ring-primary outline-none"
                    value={editedMarkdown}
                    onChange={(e) => setEditedMarkdown(e.target.value)}
                    placeholder="Nhập nội dung markdown..."
                  />
                </div>
              ) : (
                <div className="space-y-3">
                  <div className="prose prose-sm dark:prose-invert max-w-none min-h-[400px] max-h-[600px] overflow-y-auto pr-3 border-l-4 border-primary/20 pl-4 py-1">
                    <MarkdownRenderer documentId={selectedDoc?.id}>
                      {renderedText}
                    </MarkdownRenderer>
                  </div>

                  {/* Pagination Controls */}
                  {isPaginated && !forceShowAll && (
                    <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-border/70 text-xs text-muted-foreground">
                      <div className="flex items-center gap-1.5">
                        <Layers size={14} className="text-primary" />
                        <span>Trang <strong className="text-foreground">{currentPage}</strong> / {totalPages}</span>
                        <span className="text-muted-foreground/60">•</span>
                        <span>{(renderedText.split('\n').length).toLocaleString()} dòng trang này</span>
                      </div>

                      <div className="flex items-center gap-1">
                        <button
                          onClick={() => setCurrentPage(1)}
                          disabled={currentPage === 1}
                          className="p-1.5 rounded border border-border hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-30 disabled:pointer-events-none transition-colors"
                          title="Về trang đầu"
                        >
                          <ChevronsLeft size={16} />
                        </button>
                        <button
                          onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                          disabled={currentPage === 1}
                          className="flex items-center gap-1 px-2.5 py-1 rounded border border-border hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-30 disabled:pointer-events-none transition-colors"
                        >
                          <ChevronLeft size={14} /> Trước
                        </button>

                        {/* Page selector */}
                        <div className="flex items-center gap-1 px-1">
                          <input
                            type="number"
                            min="1"
                            max={totalPages}
                            value={currentPage}
                            onChange={(e) => {
                              const val = parseInt(e.target.value, 10);
                              if (!isNaN(val) && val >= 1 && val <= totalPages) {
                                setCurrentPage(val);
                              }
                            }}
                            className="w-12 text-center bg-white dark:bg-slate-900 border border-border rounded py-1 text-xs text-foreground font-medium outline-none focus:ring-1 focus:ring-primary"
                          />
                          <span>/ {totalPages}</span>
                        </div>

                        <button
                          onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
                          disabled={currentPage === totalPages}
                          className="flex items-center gap-1 px-2.5 py-1 rounded border border-border hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-30 disabled:pointer-events-none transition-colors"
                        >
                          Sau <ChevronRight size={14} />
                        </button>
                        <button
                          onClick={() => setCurrentPage(totalPages)}
                          disabled={currentPage === totalPages}
                          className="p-1.5 rounded border border-border hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-30 disabled:pointer-events-none transition-colors"
                          title="Đến trang cuối"
                        >
                          <ChevronsRight size={16} />
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
          
          {/* Main Right: Document Metadata & Approval Decision */}
          <div className="space-y-4">
            <div className="bg-white dark:bg-slate-900 rounded-xl border border-border p-5 shadow-sm">
              <h3 className="font-semibold text-base mb-3 flex items-center gap-2">
                <FileCheck size={18} className="text-primary" />
                Thông tin bản gốc
              </h3>
              <div className="space-y-2.5 text-xs text-muted-foreground">
                <div>
                  <span className="font-medium text-foreground block mb-0.5">Tiêu đề:</span>
                  <span className="text-foreground/90 font-mono text-[11px] bg-slate-50 dark:bg-slate-800/60 p-1.5 rounded block break-words">
                    {selectedDoc.title}
                  </span>
                </div>
                <div>
                  <span className="font-medium text-foreground block mb-0.5">File gốc:</span>
                  <span className="break-all">{selectedDoc.metadata?.filename || selectedDoc.original_file_path?.split('/').pop() || 'N/A'}</span>
                </div>
                {selectedDoc.author_or_organization && (
                  <div>
                    <span className="font-medium text-foreground block mb-0.5">Tác giả / Cơ quan ban hành:</span>
                    <span>{selectedDoc.author_or_organization}</span>
                  </div>
                )}
                {selectedDoc.publication_date && (
                  <div>
                    <span className="font-medium text-foreground block mb-0.5">Ngày ban hành (Hiệu lực):</span>
                    <span className="font-semibold text-foreground">{selectedDoc.publication_date}</span>
                  </div>
                )}
                {(selectedDoc.document_number || selectedDoc.version) && (
                  <div className="flex items-center gap-2 flex-wrap">
                    {selectedDoc.document_number && (
                      <span className="bg-blue-500/10 text-blue-600 dark:text-blue-400 px-2 py-0.5 rounded font-semibold">
                        Số hiệu: {selectedDoc.document_number}
                      </span>
                    )}
                    {selectedDoc.version && (
                      <span className="bg-purple-500/10 text-purple-600 dark:text-purple-400 px-2 py-0.5 rounded font-mono">
                        Phiên bản: v{selectedDoc.version}
                      </span>
                    )}
                  </div>
                )}
                {(selectedDoc.supersedes_document_id || selectedDoc.metadata?.supersedes_title) && (
                  <div className="p-2.5 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-700 dark:text-amber-300 space-y-1">
                    <span className="font-bold block">🔄 Cập nhật thay thế tài liệu cũ:</span>
                    <span>
                      Tài liệu này sẽ thay thế cho:{' '}
                      <strong>{selectedDoc.metadata?.supersedes_title || selectedDoc.supersedes_document_id}</strong>.
                      Khi bấm Duyệt, hệ thống sẽ tự động thu hồi hiệu lực và gỡ vector của bản cũ khỏi Qdrant.
                    </span>
                  </div>
                )}
                <div>
                  <span className="font-medium text-foreground block mb-0.5">Thời gian upload:</span>
                  <span>{new Date(selectedDoc.created_at).toLocaleString()}</span>
                </div>
                <div>
                  <span className="font-medium text-foreground block mb-0.5">Định dạng trích xuất:</span>
                  <span className="inline-flex items-center gap-1 text-[11px] text-emerald-600 dark:text-emerald-400 bg-emerald-500/10 px-2 py-0.5 rounded font-medium">
                    ✓ Docling / Pdfplumber Normalized
                  </span>
                </div>
              </div>
            </div>

            <div className="bg-white dark:bg-slate-900 rounded-xl border border-border p-5 shadow-sm">
              <h3 className="font-semibold text-base mb-2">Quyết định của Chuyên gia</h3>
              <p className="text-xs text-muted-foreground mb-3">
                Xác minh nội dung đạt chuẩn nông nghiệp trước khi đưa vào hệ thống RAG phục vụ tư vấn nông dân.
              </p>
              
              <textarea 
                className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg p-3 text-xs min-h-[90px] mb-3 focus:ring-2 focus:ring-primary outline-none"
                placeholder="Nhập nhận xét hoặc lý do (bắt buộc nếu Không duyệt)..."
                value={reviewNote}
                onChange={(e) => setReviewNote(e.target.value)}
              />

              <div className="flex flex-col gap-2">
                <button 
                  onClick={() => handleAction('APPROVE')}
                  className="w-full flex items-center justify-center gap-2 bg-emerald-600 hover:bg-emerald-700 text-white py-2.5 rounded-lg text-xs font-semibold shadow-sm transition-colors"
                >
                  <CheckCircle size={16} /> Xác minh & Publish vào KB
                </button>
                <button 
                  onClick={() => handleAction('DENY')}
                  className="w-full flex items-center justify-center gap-2 bg-rose-600 hover:bg-rose-700 text-white py-2.5 rounded-lg text-xs font-semibold shadow-sm transition-colors"
                >
                  <XCircle size={16} /> Không duyệt
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-6xl mx-auto pb-12 space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <motion.div initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }}>
          <h1 className="text-3xl font-bold flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-orange-500/10 text-orange-500 flex items-center justify-center">
              <FileCheck size={24} />
            </div>
            Duyệt tài liệu (Expert Review)
          </h1>
          <p className="text-muted-foreground mt-2">Dành cho Chuyên gia Nông nghiệp duyệt kiến thức trước khi Publish vào Knowledge Base chung.</p>
        </motion.div>
      </div>

      <div className="bg-white dark:bg-slate-900 rounded-xl border border-border shadow-sm overflow-hidden">
        <div className="p-4 border-b border-border flex items-center justify-between bg-slate-50/50 dark:bg-slate-800/20">
          <div className="relative w-72">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" size={16} />
            <input 
              type="text" 
              placeholder="Tìm kiếm tài liệu chờ duyệt..." 
              className="w-full pl-9 pr-4 py-2 rounded-lg bg-white dark:bg-slate-900 border border-border focus:ring-2 focus:ring-primary outline-none text-sm" 
            />
          </div>
          <div className="text-sm text-muted-foreground">
            Hiển thị <span className="font-medium text-foreground">{documents.length}</span> tài liệu
          </div>
        </div>

        {isLoading ? (
          <div className="p-12 text-center text-muted-foreground flex flex-col items-center justify-center gap-2">
            <Loader2 size={24} className="animate-spin text-primary" />
            <span>Đang tải danh sách tài liệu...</span>
          </div>
        ) : documents.length === 0 ? (
          <div className="p-12 text-center">
            <FileCheck size={48} className="mx-auto text-muted-foreground/50 mb-4" />
            <p className="text-muted-foreground">Không có tài liệu nào đang chờ duyệt.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="text-xs text-muted-foreground bg-slate-50 dark:bg-slate-800/50 border-b border-border">
                <tr>
                  <th className="px-6 py-4 font-medium">Tên tài liệu</th>
                  <th className="px-6 py-4 font-medium">Bản gốc</th>
                  <th className="px-6 py-4 font-medium">Thời gian tạo</th>
                  <th className="px-6 py-4 font-medium">Trạng thái xử lý</th>
                  <th className="px-6 py-4 font-medium text-right">Thao tác</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/50">
                {documents.map((doc) => (
                  <tr key={doc.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/30 transition-colors">
                    <td className="px-6 py-4 font-medium">
                      <div className="flex items-center gap-2">
                        <FileText size={16} className="text-primary" />
                        <span className="line-clamp-1">{doc.title}</span>
                      </div>
                    </td>
                    <td className="px-6 py-4 text-muted-foreground truncate max-w-[200px]">
                      {doc.metadata?.filename || doc.original_file_path?.split('/').pop() || 'N/A'}
                    </td>
                    <td className="px-6 py-4 text-muted-foreground">
                      {new Date(doc.created_at).toLocaleDateString()}
                    </td>
                    <td className="px-6 py-4">
                      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-blue-500/10 text-blue-600 dark:text-blue-400">
                        <Clock size={12} />
                        {doc.embedding_status === 'completed' ? 'Chờ xử lý' : 'Đang xử lý'}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-right">
                      <button 
                        onClick={() => loadDocumentContent(doc)}
                        className="text-primary hover:text-primary-hover font-medium transition-colors"
                      >
                        Đọc & Duyệt
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
