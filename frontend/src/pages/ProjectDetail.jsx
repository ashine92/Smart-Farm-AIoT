import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import {
  ArrowLeft, FileText, CheckCircle2,
  Upload, Loader2, Clock, Trash2, AlertTriangle, XCircle,
  ArrowRightLeft, BookOpen, X, Eye, Search, CheckSquare, Square, Cpu,
  ShieldCheck, ShieldAlert, Calendar, Hash, GitBranch
} from 'lucide-react';
import toast from 'react-hot-toast';
import api from '../lib/api';
import UploadDocumentModal from '../components/UploadDocumentModal';
import DocumentDetailModal from '../components/DocumentDetailModal';

export default function ProjectDetail() {
  const { id } = useParams();
  const location = useLocation();
  const navigate = useNavigate();

  // Project detail state
  const [project, setProject] = useState(location.state?.project || {
    id: id,
    name: 'Chuyên mục Nông học',
    description: 'Cơ sở tri thức chuyên môn phục vụ AI Assistant.',
    domain: 'agriculture',
    documents: []
  });

  const [isLoading, setIsLoading] = useState(false);
  const [allProjects, setAllProjects] = useState([]);
  const [searchQuery, setSearchQuery] = useState('');

  // Multi-select state for bulk delete / bulk move
  const [selectedDocIds, setSelectedDocIds] = useState([]);
  const [isBulkDeleteOpen, setIsBulkDeleteOpen] = useState(false);
  const [isBulkDeleting, setIsBulkDeleting] = useState(false);
  const [isBulkMoveOpen, setIsBulkMoveOpen] = useState(false);
  const [isBulkMoving, setIsBulkMoving] = useState(false);

  const fetchAllProjects = async () => {
    try {
      const data = await api.get('/knowledge/projects');
      setAllProjects(data || []);
    } catch (err) {
      console.error('Lỗi tải danh sách chuyên mục:', err);
    }
  };

  useEffect(() => {
    const fetchProject = async () => {
      try {
        setIsLoading(true);
        const data = await api.get(`/knowledge/projects/${id}`);
        setProject(data);
        setSelectedDocIds([]);
      } catch (error) {
        console.error('Lỗi tải dữ liệu chuyên mục:', error);
      } finally {
        setIsLoading(false);
      }
    };

    fetchProject();
    fetchAllProjects();
  }, [id]);

  const [activeTab, setActiveTab] = useState('documents');
  const [isUploading, setIsUploading] = useState(false);
  const [isUploadModalOpen, setIsUploadModalOpen] = useState(false);

  // Callback when each document finishes uploading in UploadDocumentModal
  const handleDocumentUploaded = useCallback((newDoc) => {
    if (!newDoc) return;
    setProject((prev) => {
      const existing = prev.documents || [];
      const exists = existing.some((d) => String(d.id) === String(newDoc.id));
      if (exists) {
        return {
          ...prev,
          documents: existing.map((d) =>
            String(d.id) === String(newDoc.id) ? newDoc : d
          )
        };
      }
      return {
        ...prev,
        documents: [newDoc, ...existing]
      };
    });
  }, []);

  // Callback when UploadDocumentModal polls status updates
  const handleDocumentStatusUpdated = useCallback((updatedDoc) => {
    if (!updatedDoc) return;
    setProject((prev) => ({
      ...prev,
      documents: (prev.documents || []).map((d) =>
        String(d.id) === String(updatedDoc.id) ? { ...d, ...updatedDoc } : d
      )
    }));
  }, []);

  // Background polling in ProjectDetail for any document currently processing
  useEffect(() => {
    const docs = project.documents || [];
    const processingIds = docs
      .filter((d) => {
        const st = String(d.embedding_status || '').toLowerCase();
        return st === 'pending' || st === 'processing';
      })
      .map((d) => d.id);

    if (processingIds.length === 0) return;

    const interval = setInterval(async () => {
      try {
        const updatedList = await api.post('/knowledge/documents/batch-status', {
          document_ids: processingIds
        });
        if (!Array.isArray(updatedList) || updatedList.length === 0) return;

        const mapById = new Map(updatedList.map((u) => [String(u.id), u]));
        setProject((prev) => ({
          ...prev,
          documents: (prev.documents || []).map((d) =>
            mapById.has(String(d.id)) ? { ...d, ...mapById.get(String(d.id)) } : d
          )
        }));
      } catch (e) {
        // ignore transient error
      }
    }, 2000);

    return () => clearInterval(interval);
  }, [project.documents]);

  const userRole = localStorage.getItem('userRole') || '';
  const canDelete = userRole === 'ADMIN' || userRole === 'AGRICULTURAL_EXPERT';
  const canReview = userRole === 'AGRICULTURAL_EXPERT';

  // Filtered documents
  const filteredDocuments = useMemo(() => {
    const docs = project.documents || [];
    if (!searchQuery.trim()) return docs;
    const q = searchQuery.trim().toLowerCase();
    return docs.filter(doc => {
      const title = (doc.title || '').toLowerCase();
      const filename = (doc.metadata?.filename || doc.file_path || '').toLowerCase();
      const author = (doc.author_or_organization || '').toLowerCase();
      return title.includes(q) || filename.includes(q) || author.includes(q);
    });
  }, [project.documents, searchQuery]);

  // Multi-select helpers
  const toggleSelectDoc = (docId, e) => {
    e?.stopPropagation();
    setSelectedDocIds(prev =>
      prev.includes(docId) ? prev.filter(idItem => idItem !== docId) : [...prev, docId]
    );
  };

  const isAllFilteredSelected =
    filteredDocuments.length > 0 &&
    filteredDocuments.every(d => selectedDocIds.includes(d.id));

  const toggleSelectAllFiltered = () => {
    if (isAllFilteredSelected) {
      const filteredIds = new Set(filteredDocuments.map(d => d.id));
      setSelectedDocIds(prev => prev.filter(idItem => !filteredIds.has(idItem)));
    } else {
      const filteredIds = filteredDocuments.map(d => d.id);
      setSelectedDocIds(prev => Array.from(new Set([...prev, ...filteredIds])));
    }
  };

  const selectedDocuments = useMemo(() => {
    const idSet = new Set(selectedDocIds);
    return (project.documents || []).filter(d => idSet.has(d.id));
  }, [project.documents, selectedDocIds]);

  // Single Delete confirmation state
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setIsDeleting(true);
    try {
      await api.delete(`/knowledge/documents/${deleteTarget.id}`);
      toast.success('Đã xóa tài liệu thành công.');
      setProject(prev => ({
        ...prev,
        documents: (prev.documents || []).filter(d => d.id !== deleteTarget.id)
      }));
      setSelectedDocIds(prev => prev.filter(idItem => idItem !== deleteTarget.id));
    } catch (error) {
      toast.error('Lỗi khi xóa: ' + (error.response?.data?.detail || error.message));
    } finally {
      setIsDeleting(false);
      setDeleteTarget(null);
    }
  };

  // Bulk Delete handler
  const handleBulkDelete = async () => {
    if (selectedDocIds.length === 0) return;
    setIsBulkDeleting(true);
    try {
      const res = await api.post('/knowledge/documents/batch-delete', {
        document_ids: selectedDocIds
      });
      const deletedIds = new Set(res?.deleted_ids || selectedDocIds);
      toast.success(res?.message || `Đã xóa ${deletedIds.size} tài liệu thành công.`);
      setProject(prev => ({
        ...prev,
        documents: (prev.documents || []).filter(d => !deletedIds.has(String(d.id)))
      }));
      setSelectedDocIds(prev => prev.filter(idItem => !deletedIds.has(String(idItem))));
      setIsBulkDeleteOpen(false);
    } catch (error) {
      toast.error('Lỗi khi xóa hàng loạt: ' + (error.response?.data?.detail || error.message));
    } finally {
      setIsBulkDeleting(false);
    }
  };

  // Move document state (single & bulk)
  const [moveDocTarget, setMoveDocTarget] = useState(null);
  const [selectedTargetProjectId, setSelectedTargetProjectId] = useState('');
  const [isMoving, setIsMoving] = useState(false);

  const handleOpenMoveModal = (doc) => {
    setMoveDocTarget(doc);
    const otherProjects = allProjects.filter(p => p.id !== project.id);
    if (otherProjects.length > 0) {
      setSelectedTargetProjectId(otherProjects[0].id);
    } else {
      setSelectedTargetProjectId('');
    }
  };

  const handleOpenBulkMoveModal = () => {
    const otherProjects = allProjects.filter(p => p.id !== project.id);
    if (otherProjects.length > 0) {
      setSelectedTargetProjectId(otherProjects[0].id);
    } else {
      setSelectedTargetProjectId('');
    }
    setIsBulkMoveOpen(true);
  };

  const handleMoveDocument = async () => {
    if (!moveDocTarget || !selectedTargetProjectId) {
      toast.error('Vui lòng chọn thư mục đích.');
      return;
    }
    setIsMoving(true);
    try {
      await api.patch(`/knowledge/documents/${moveDocTarget.id}`, {
        project_id: selectedTargetProjectId
      });
      const targetProj = allProjects.find(p => p.id === selectedTargetProjectId);
      toast.success(`Đã di chuyển tài liệu sang "${targetProj?.name || 'thư mục mới'}" thành công!`);
      setProject(prev => ({
        ...prev,
        documents: (prev.documents || []).filter(d => d.id !== moveDocTarget.id)
      }));
      setSelectedDocIds(prev => prev.filter(idItem => idItem !== moveDocTarget.id));
      setMoveDocTarget(null);
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Lỗi khi di chuyển tài liệu.');
    } finally {
      setIsMoving(false);
    }
  };

  const handleBulkMoveDocuments = async () => {
    if (selectedDocIds.length === 0 || !selectedTargetProjectId) {
      toast.error('Vui lòng chọn thư mục đích.');
      return;
    }
    setIsBulkMoving(true);
    try {
      const res = await api.post('/knowledge/documents/batch-move', {
        document_ids: selectedDocIds,
        target_project_id: selectedTargetProjectId
      });
      const movedIds = new Set(res?.moved_ids || selectedDocIds);
      toast.success(res?.message || `Đã di chuyển ${movedIds.size} tài liệu thành công!`);
      setProject(prev => ({
        ...prev,
        documents: (prev.documents || []).filter(d => !movedIds.has(String(d.id)))
      }));
      setSelectedDocIds(prev => prev.filter(idItem => !movedIds.has(String(idItem))));
      setIsBulkMoveOpen(false);
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Lỗi khi di chuyển hàng loạt.');
    } finally {
      setIsBulkMoving(false);
    }
  };

  // Document Detail & Chunk Viewer Modal State
  const [selectedDocForDetail, setSelectedDocForDetail] = useState(null);
  const [isDetailModalOpen, setIsDetailModalOpen] = useState(false);

  const handleOpenDocDetail = (doc) => {
    setSelectedDocForDetail(doc);
    setIsDetailModalOpen(true);
  };

  const isDocumentVerified = (doc) =>
    Boolean(
      doc &&
        (doc.trust_tier === 'GOLD_VERIFIED' ||
          doc.approval_status === 'APPROVED' ||
          doc.publication_status === 'PUBLISHED') &&
        !doc.is_superseded &&
        doc.publication_status !== 'SUPERSEDED'
    );

  const getStatusBadge = (doc) => {
    if (doc.is_superseded || doc.publication_status === 'SUPERSEDED') {
      return (
        <span className="flex items-center gap-1 text-rose-600 dark:text-rose-400 font-semibold bg-rose-500/10 px-2 py-0.5 rounded-full">
          <XCircle size={12} /> Đã bị thay thế (Hết hiệu lực • Đã gỡ vector RAG)
        </span>
      );
    }
    // Once a document is verified ("Đã thẩm định"), do not show any processing/pending review text
    if (isDocumentVerified(doc)) {
      return null;
    }
    const embStatus = String(doc.embedding_status || '').toLowerCase();
    if (embStatus === 'failed') {
      return (
        <span className="flex items-center gap-1 text-red-500 font-medium">
          <XCircle size={12} /> Lỗi xử lý {doc.error_message ? `(${doc.error_message})` : ''}
        </span>
      );
    }
    if (doc.approval_status === 'PENDING_APPROVAL') {
      return <span className="flex items-center gap-1 text-yellow-600 dark:text-yellow-400"><Clock size={12} /> Chờ chuyên gia duyệt</span>;
    }
    if (embStatus === 'pending' || embStatus === 'processing') {
      const progress = doc.metadata?.processing_progress || 15;
      const rawLabel = doc.metadata?.processing_label || 'Đang trích xuất & chuẩn hóa...';
      const label = rawLabel.includes('chờ chuyên gia')
        ? 'Đang trích xuất & chuẩn hóa...'
        : rawLabel;
      return (
        <span className="flex items-center gap-1.5 text-indigo-600 dark:text-indigo-400 font-medium">
          <Loader2 size={12} className="animate-spin" />
          <span>{label} ({progress}%)</span>
        </span>
      );
    }
    if (doc.approval_status === 'DRAFT' || doc.publication_status === 'DRAFT') {
      return <span className="flex items-center gap-1 text-slate-500"><Clock size={12} /> Bản nháp</span>;
    }
    return <span className="flex items-center gap-1 text-yellow-500"><Clock size={12} /> Đang xử lý</span>;
  };

  const getTrustTierBadge = (doc) => {
    if (isDocumentVerified(doc)) {
      return (
        <span
          className="inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border border-emerald-500/20"
          title="Dữ liệu đã được Chuyên gia Nông nghiệp thẩm định - Được phép dùng cho hỗ trợ ra quyết định & điều khiển tự động"
        >
          <ShieldCheck size={11} /> Đã thẩm định
        </span>
      );
    }
    return null;
  };

  return (
    <div className="max-w-5xl mx-auto pb-12 space-y-6">
      <button
        onClick={() => navigate('/app/knowledge')}
        className="flex items-center gap-2 text-sm font-medium text-muted-foreground hover:text-foreground transition-colors"
      >
        <ArrowLeft size={16} /> Quay lại danh sách
      </button>

      {/* Project Header */}
      <div className="glass-card rounded-2xl p-6 border border-border/50 bg-white dark:bg-slate-900">
        <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-3 mb-2">
              <h1 className="text-2xl font-bold">{project.name}</h1>
              <span className="text-xs font-medium bg-slate-100 dark:bg-slate-800 text-muted-foreground px-2 py-1 rounded-md">
                {project.domain || 'Nông nghiệp'}
              </span>
            </div>
            <p className="text-muted-foreground">{project.description}</p>
          </div>
          {activeTab === 'documents' && (
            <div className="flex flex-col items-end gap-3">
              <div className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-purple-500/10 text-purple-600 dark:text-purple-400 text-xs font-semibold">
                <BookOpen size={15} /> Chuyên mục tri thức
              </div>
              <button
                onClick={() => setIsUploadModalOpen(true)}
                disabled={isUploading}
                className="flex items-center gap-2 bg-primary hover:bg-primary-hover text-white px-4 py-2 rounded-xl text-sm font-medium transition-colors disabled:opacity-60"
              >
                {isUploading ? <Loader2 size={16} className="animate-spin" /> : <Upload size={16} />}
                {isUploading ? 'Đang Upload...' : 'Thêm / Upload tài liệu'}
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-2 border-b border-border">
        <button
          onClick={() => setActiveTab('documents')}
          className="flex items-center gap-2 px-6 py-3 font-medium text-sm text-primary relative"
        >
          <FileText size={16} /> Tài liệu ({project.documents?.length || 0})
          <motion.div layoutId="tab-indicator" className="absolute bottom-0 left-0 right-0 h-0.5 bg-primary" />
        </button>
      </div>

      {/* Tab Content */}
      <AnimatePresence mode="wait">
        <motion.div key="docs" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }}>
          <div className="bg-white dark:bg-slate-900 border border-border/50 rounded-2xl overflow-hidden shadow-sm">
            {(project.documents && project.documents.length > 0) ? (
              <>
                {/* Toolbar: Select All, Search, and Bulk Actions */}
                <div className="p-3.5 sm:px-4 border-b border-border/60 bg-slate-50/70 dark:bg-slate-800/30 flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-3 flex-wrap">
                    {canDelete && (
                      <button
                        type="button"
                        onClick={toggleSelectAllFiltered}
                        className="flex items-center gap-2 text-xs sm:text-sm font-medium text-foreground hover:text-primary transition-colors px-2 py-1.5 rounded-lg hover:bg-slate-200/50 dark:hover:bg-slate-800"
                      >
                        {isAllFilteredSelected ? (
                          <CheckSquare size={17} className="text-primary" />
                        ) : (
                          <Square size={17} className="text-muted-foreground" />
                        )}
                        <span>
                          {isAllFilteredSelected ? 'Bỏ chọn tất cả' : 'Chọn tất cả'}
                        </span>
                      </button>
                    )}

                    {selectedDocIds.length > 0 && (
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-primary/10 text-primary">
                          Đã chọn {selectedDocIds.length} tài liệu
                        </span>
                        <button
                          type="button"
                          onClick={handleOpenBulkMoveModal}
                          className="text-xs px-3 py-1.5 rounded-lg bg-blue-500/10 text-blue-600 dark:text-blue-400 hover:bg-blue-500/20 font-semibold transition-colors flex items-center gap-1.5"
                        >
                          <ArrowRightLeft size={13} />
                          <span>Di chuyển ({selectedDocIds.length})</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => setIsBulkDeleteOpen(true)}
                          className="text-xs px-3 py-1.5 rounded-lg bg-red-500 hover:bg-red-600 text-white font-semibold transition-colors flex items-center gap-1.5 shadow-xs"
                        >
                          <Trash2 size={13} />
                          <span>Xóa đã chọn ({selectedDocIds.length})</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => setSelectedDocIds([])}
                          className="text-xs px-2.5 py-1.5 rounded-lg text-muted-foreground hover:text-foreground hover:bg-slate-200/60 dark:hover:bg-slate-800 transition-colors"
                        >
                          Bỏ chọn
                        </button>
                      </div>
                    )}
                  </div>

                  {/* Quick search box */}
                  <div className="relative w-full sm:w-64">
                    <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                    <input
                      type="text"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      placeholder="Tìm kiếm tài liệu..."
                      className="w-full pl-8 pr-7 py-1.5 text-xs rounded-xl border border-border bg-white dark:bg-slate-900 focus:outline-none focus:ring-2 focus:ring-primary/30"
                    />
                    {searchQuery && (
                      <button
                        type="button"
                        onClick={() => setSearchQuery('')}
                        className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
                      >
                        <X size={13} />
                      </button>
                    )}
                  </div>
                </div>

                {/* Documents list */}
                {filteredDocuments.length > 0 ? (
                  <div className="divide-y divide-border/50">
                    {filteredDocuments.map((doc, idx) => {
                      const isSelected = selectedDocIds.includes(doc.id);
                      const embStatus = String(doc.embedding_status || '').toLowerCase();
                      const verified = isDocumentVerified(doc);
                      const statusBadge = getStatusBadge(doc);
                      const isDocProcessing =
                        !verified &&
                        doc.approval_status !== 'PENDING_APPROVAL' &&
                        (embStatus === 'pending' || embStatus === 'processing');
                      const docProgress = doc.metadata?.processing_progress || 15;

                      return (
                        <div
                          key={doc.id || idx}
                          className={`flex flex-col p-4 transition-colors ${isSelected
                            ? 'bg-primary/[0.04] dark:bg-primary/[0.08]'
                            : 'hover:bg-slate-50 dark:hover:bg-slate-800/50'
                            }`}
                        >
                          <div className="flex items-center justify-between">
                            <div className="flex items-center gap-3.5 flex-1 min-w-0 mr-3">
                              {canDelete && (
                                <button
                                  type="button"
                                  onClick={(e) => toggleSelectDoc(doc.id, e)}
                                  aria-label={`Chọn tài liệu ${doc.title}`}
                                  className="p-1 rounded-md text-muted-foreground hover:text-primary transition-colors shrink-0"
                                >
                                  {isSelected ? (
                                    <CheckSquare size={18} className="text-primary" />
                                  ) : (
                                    <Square size={18} />
                                  )}
                                </button>
                              )}

                              <div
                                onClick={() => handleOpenDocDetail(doc)}
                                className="flex items-center gap-3.5 cursor-pointer group flex-1 min-w-0"
                                title="Nhấp để xem chi tiết & phân đoạn Chunks của tài liệu này"
                              >
                                <div className="w-10 h-10 rounded-lg bg-blue-500/10 text-blue-500 flex items-center justify-center shrink-0 group-hover:scale-105 transition-transform">
                                  <FileText size={20} />
                                </div>
                                <div className="min-w-0 flex-1">
                                  <div className="flex items-center gap-2 flex-wrap mb-0.5">
                                    <h4 className={`font-semibold text-sm group-hover:text-primary transition-colors truncate ${doc.is_superseded ? 'line-through opacity-70' : ''}`}>
                                      {doc.title}
                                    </h4>
                                    {getTrustTierBadge(doc)}
                                  </div>
                                  <div className="flex items-center gap-2.5 text-xs text-muted-foreground mt-1 flex-wrap">
                                    {doc.document_number && (
                                      <span className="inline-flex items-center gap-1 text-[11px] font-semibold bg-blue-500/10 text-blue-600 dark:text-blue-400 px-1.5 py-0.5 rounded">
                                        <Hash size={10} /> {doc.document_number}
                                      </span>
                                    )}
                                    {doc.version && (
                                      <span className="text-[11px] font-mono bg-purple-500/10 text-purple-600 dark:text-purple-400 px-1.5 py-0.5 rounded">
                                        v{doc.version}
                                      </span>
                                    )}
                                    {doc.publication_date && (
                                      <span className="inline-flex items-center gap-1 text-[11px] bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 rounded">
                                        <Calendar size={10} /> Ban hành: {doc.publication_date}
                                      </span>
                                    )}
                                    <span className="text-[11px] font-mono bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 rounded">
                                      {doc.chunk_count || 0} chunks
                                    </span>
                                    {statusBadge && (
                                      <>
                                        <span>•</span>
                                        {statusBadge}
                                      </>
                                    )}
                                  </div>
                                  {(doc.metadata?.supersedes_title || doc.metadata?.superseded_by_title) && (
                                    <div className="mt-1.5 flex items-center gap-2 flex-wrap text-[11px]">
                                      {doc.metadata?.supersedes_title && !doc.is_superseded && (
                                        <span className="inline-flex items-center gap-1 text-blue-600 dark:text-blue-400 bg-blue-500/10 px-2 py-0.5 rounded-md font-medium">
                                          <GitBranch size={11} /> Thay thế bản cũ: {doc.metadata.supersedes_title}
                                        </span>
                                      )}
                                      {doc.metadata?.superseded_by_title && (
                                        <span className="inline-flex items-center gap-1 text-rose-600 dark:text-rose-400 bg-rose-500/10 px-2 py-0.5 rounded-md font-medium">
                                          <GitBranch size={11} /> Đã bị thay thế bởi: {doc.metadata.superseded_by_title}
                                        </span>
                                      )}
                                    </div>
                                  )}
                                </div>
                              </div>
                            </div>

                            <div className="flex items-center gap-2 shrink-0">
                              <button
                                type="button"
                                onClick={() => handleOpenDocDetail(doc)}
                                className="text-xs px-3 py-1.5 rounded-lg bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 hover:bg-emerald-500/20 font-medium transition-colors flex items-center gap-1.5 cursor-pointer"
                                title="Xem toàn văn & chi tiết các phân đoạn vector chunks"
                              >
                                <Eye size={13} />
                                <span className="hidden sm:inline">Chi tiết & Chunks</span>
                              </button>
                              {canReview && doc.approval_status === 'PENDING_APPROVAL' && (
                                <button
                                  onClick={() => navigate('/app/review-queue')}
                                  className="text-xs px-3 py-1.5 rounded-lg bg-orange-500/10 text-orange-600 hover:bg-orange-500/20 font-medium transition-colors"
                                >
                                  Duyệt
                                </button>
                              )}
                              {canDelete && (
                                <>
                                  <button
                                    onClick={() => handleOpenMoveModal(doc)}
                                    title="Di chuyển sang thư mục khác"
                                    className="text-xs px-3 py-1.5 rounded-lg bg-blue-500/10 text-blue-600 dark:text-blue-400 hover:bg-blue-500/20 font-medium transition-colors flex items-center gap-1"
                                  >
                                    <ArrowRightLeft size={12} /> <span className="hidden md:inline">Di chuyển</span>
                                  </button>
                                  <button
                                    onClick={() => setDeleteTarget(doc)}
                                    className="text-xs px-3 py-1.5 rounded-lg bg-red-500/10 text-red-600 hover:bg-red-500/20 font-medium transition-colors flex items-center gap-1"
                                  >
                                    <Trash2 size={12} /> <span className="hidden md:inline">Xóa</span>
                                  </button>
                                </>
                              )}
                            </div>
                          </div>

                          {/* Live inline progress bar when document is being extracted/normalized in background */}
                          {isDocProcessing && (
                            <div className="mt-2.5 ml-12 mr-2 space-y-1">
                              <div className="w-full h-1.5 bg-slate-200 dark:bg-slate-700 rounded-full overflow-hidden">
                                <motion.div
                                  initial={{ width: 0 }}
                                  animate={{ width: `${docProgress}%` }}
                                  transition={{ duration: 0.3 }}
                                  className="h-full bg-gradient-to-r from-indigo-500 to-purple-500 rounded-full animate-pulse"
                                />
                              </div>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <div className="p-10 text-center text-muted-foreground text-sm">
                    Không tìm thấy tài liệu nào khớp với từ khóa "{searchQuery}".
                  </div>
                )}
              </>
            ) : (
              <div className="p-12 text-center text-muted-foreground">
                <FileText size={40} className="mx-auto mb-3 opacity-20" />
                <p>Chưa có tài liệu nào trong chuyên mục này.</p>
                <p className="text-xs mt-1 mb-4">Tài liệu upload sẽ được chuyên gia xem xét và phê duyệt trước khi kích hoạt.</p>
                <button
                  onClick={() => setIsUploadModalOpen(true)}
                  disabled={isUploading}
                  className="inline-flex items-center gap-2 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-foreground px-4 py-2 rounded-xl text-sm font-medium transition-colors"
                >
                  <Upload size={16} /> Upload tài liệu đầu tiên
                </button>
              </div>
            )}
          </div>
        </motion.div>
      </AnimatePresence>

      {/* Single Delete Confirmation Modal */}
      {deleteTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            animate={{ opacity: 1, scale: 1 }}
            className="bg-white dark:bg-slate-900 rounded-2xl shadow-xl w-full max-w-md overflow-hidden border border-border"
          >
            <div className="p-6">
              <div className="flex items-center gap-4 text-red-500 mb-4">
                <div className="w-12 h-12 rounded-full bg-red-100 dark:bg-red-900/30 flex items-center justify-center shrink-0">
                  <AlertTriangle size={24} />
                </div>
                <h3 className="text-xl font-bold text-foreground">Xóa vĩnh viễn tài liệu?</h3>
              </div>
              <div className="space-y-3">
                <p className="text-sm text-muted-foreground">
                  Tài liệu: <strong className="text-foreground">{deleteTarget.title}</strong>
                </p>
                <div className="p-3 bg-red-500/10 border border-red-500/20 rounded-lg text-sm text-red-700 dark:text-red-400">
                  <p className="font-semibold mb-2">Thao tác này sẽ:</p>
                  <ul className="list-disc pl-5 space-y-1">
                    <li>xóa file gốc</li>
                    <li>xóa bản Markdown</li>
                    <li>xóa dữ liệu khỏi cơ sở dữ liệu</li>
                    <li>xóa toàn bộ vector/chunk trong Qdrant</li>
                    <li>xóa các phiên bản/generation liên quan</li>
                    <li>loại bỏ tài liệu khỏi Knowledge Base và Farm AI Agent</li>
                  </ul>
                </div>
                <p className="text-sm font-semibold text-red-500 pt-2">
                  Không thể hoàn tác.
                </p>
              </div>
            </div>
            <div className="px-6 py-4 bg-slate-50 dark:bg-slate-800/50 flex justify-end gap-3 border-t border-border">
              <button
                onClick={() => setDeleteTarget(null)}
                disabled={isDeleting}
                className="px-4 py-2 font-medium text-sm bg-white dark:bg-slate-800 border border-border rounded-xl hover:bg-slate-50 dark:hover:bg-slate-700 transition-colors disabled:opacity-60"
              >
                Hủy
              </button>
              <button
                onClick={handleDelete}
                disabled={isDeleting}
                className="px-4 py-2 font-medium text-sm bg-red-500 hover:bg-red-600 text-white rounded-xl transition-colors flex items-center gap-2 disabled:opacity-60"
              >
                {isDeleting ? <Loader2 size={16} className="animate-spin" /> : <Trash2 size={16} />}
                {isDeleting ? 'Đang xóa...' : 'Xóa vĩnh viễn'}
              </button>
            </div>
          </motion.div>
        </div>
      )}

      {/* Bulk Delete Confirmation Modal */}
      {isBulkDeleteOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            animate={{ opacity: 1, scale: 1 }}
            className="bg-white dark:bg-slate-900 rounded-2xl shadow-xl w-full max-w-lg overflow-hidden border border-border"
          >
            <div className="p-6">
              <div className="flex items-center gap-4 text-red-500 mb-4">
                <div className="w-12 h-12 rounded-full bg-red-100 dark:bg-red-900/30 flex items-center justify-center shrink-0">
                  <AlertTriangle size={24} />
                </div>
                <div>
                  <h3 className="text-xl font-bold text-foreground">
                    Xóa vĩnh viễn {selectedDocuments.length} tài liệu đã chọn?
                  </h3>
                  <p className="text-xs text-muted-foreground mt-0.5">
                    Thao tác xóa hàng loạt này không thể hoàn tác
                  </p>
                </div>
              </div>

              <div className="space-y-3">
                <div className="max-h-40 overflow-y-auto p-3 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-border space-y-1.5 custom-scrollbar">
                  {selectedDocuments.map((doc, i) => (
                    <div key={doc.id} className="flex items-center gap-2 text-xs text-foreground">
                      <span className="text-muted-foreground font-mono">{i + 1}.</span>
                      <FileText size={13} className="text-primary shrink-0" />
                      <span className="font-medium truncate">{doc.title}</span>
                    </div>
                  ))}
                </div>

                <div className="p-3 bg-red-500/10 border border-red-500/20 rounded-xl text-xs sm:text-sm text-red-700 dark:text-red-400">
                  <p className="font-semibold mb-1.5">Toàn bộ {selectedDocuments.length} tài liệu trên sẽ bị:</p>
                  <ul className="list-disc pl-5 space-y-1 text-xs">
                    <li>Xóa file gốc và bản chuẩn hóa Markdown trên ổ đĩa</li>
                    <li>Xóa toàn bộ bản ghi trong cơ sở dữ liệu</li>
                    <li>Xóa toàn bộ vector/chunk trong Qdrant</li>
                    <li>Loại bỏ vĩnh viễn khỏi Knowledge Base và Farm AI Agent</li>
                  </ul>
                </div>
              </div>
            </div>

            <div className="px-6 py-4 bg-slate-50 dark:bg-slate-800/50 flex justify-end gap-3 border-t border-border">
              <button
                onClick={() => setIsBulkDeleteOpen(false)}
                disabled={isBulkDeleting}
                className="px-4 py-2 font-medium text-sm bg-white dark:bg-slate-800 border border-border rounded-xl hover:bg-slate-50 dark:hover:bg-slate-700 transition-colors disabled:opacity-60"
              >
                Hủy
              </button>
              <button
                onClick={handleBulkDelete}
                disabled={isBulkDeleting}
                className="px-4 py-2 font-medium text-sm bg-red-500 hover:bg-red-600 text-white rounded-xl transition-colors flex items-center gap-2 disabled:opacity-60"
              >
                {isBulkDeleting ? <Loader2 size={16} className="animate-spin" /> : <Trash2 size={16} />}
                {isBulkDeleting ? 'Đang xóa hàng loạt...' : `Xóa vĩnh viễn (${selectedDocuments.length})`}
              </button>
            </div>
          </motion.div>
        </div>
      )}

      {/* Single Move Document Modal */}
      {moveDocTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0, scale: 0.95 }}
            className="bg-white dark:bg-slate-900 border border-border rounded-2xl shadow-xl w-full max-w-md overflow-hidden"
          >
            <div className="flex items-center justify-between p-5 border-b border-border">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-lg bg-blue-500/10 text-blue-500 flex items-center justify-center">
                  <ArrowRightLeft size={18} />
                </div>
                <h3 className="font-bold text-lg">Di chuyển tài liệu</h3>
              </div>
              <button
                onClick={() => setMoveDocTarget(null)}
                className="p-1 rounded-lg text-muted-foreground hover:text-foreground hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X size={18} />
              </button>
            </div>

            <div className="p-5 space-y-4">
              <div>
                <label className="block text-xs font-semibold mb-1 text-muted-foreground">
                  Tài liệu cần di chuyển:
                </label>
                <div className="font-medium text-sm text-foreground bg-slate-50 dark:bg-slate-800/50 p-2.5 rounded-xl border border-border flex items-center gap-2">
                  <FileText size={16} className="text-primary shrink-0" />
                  <span className="truncate">{moveDocTarget.title}</span>
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold mb-1 text-muted-foreground">
                  Thư mục hiện tại:
                </label>
                <div className="text-sm text-muted-foreground">
                  {project.name}
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold mb-1 text-foreground">
                  Chọn thư mục đích <span className="text-red-500">*</span>
                </label>
                {allProjects.filter(p => p.id !== project.id).length > 0 ? (
                  <select
                    value={selectedTargetProjectId}
                    onChange={(e) => setSelectedTargetProjectId(e.target.value)}
                    className="w-full px-3.5 py-2 text-sm rounded-xl border border-border bg-slate-50 dark:bg-slate-800/50 focus:outline-none focus:ring-2 focus:ring-primary/40"
                  >
                    {allProjects
                      .filter(p => p.id !== project.id)
                      .map(p => (
                        <option key={p.id} value={p.id}>
                          {p.name}
                        </option>
                      ))}
                  </select>
                ) : (
                  <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/20 text-xs text-amber-600 dark:text-amber-400">
                    Chưa có thư mục nào khác để di chuyển. Vui lòng tạo thêm thư mục ở trang Cơ sở Tri thức.
                  </div>
                )}
              </div>
            </div>

            <div className="flex items-center justify-end gap-2.5 px-5 py-4 border-t border-border bg-slate-50 dark:bg-slate-800/50">
              <button
                type="button"
                disabled={isMoving}
                onClick={() => setMoveDocTarget(null)}
                className="px-4 py-2 text-sm font-medium rounded-xl border border-border hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
              >
                Hủy
              </button>
              <button
                type="button"
                disabled={isMoving || allProjects.filter(p => p.id !== project.id).length === 0}
                onClick={handleMoveDocument}
                className="flex items-center gap-2 bg-primary hover:bg-primary-hover text-white px-4 py-2 text-sm font-medium rounded-xl transition-colors disabled:opacity-60"
              >
                {isMoving && <Loader2 size={16} className="animate-spin" />}
                Xác nhận di chuyển
              </button>
            </div>
          </motion.div>
        </div>
      )}

      {/* Bulk Move Documents Modal */}
      {isBulkMoveOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0, scale: 0.95 }}
            className="bg-white dark:bg-slate-900 border border-border rounded-2xl shadow-xl w-full max-w-md overflow-hidden"
          >
            <div className="flex items-center justify-between p-5 border-b border-border">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-lg bg-blue-500/10 text-blue-500 flex items-center justify-center">
                  <ArrowRightLeft size={18} />
                </div>
                <h3 className="font-bold text-lg">Di chuyển {selectedDocuments.length} tài liệu</h3>
              </div>
              <button
                onClick={() => setIsBulkMoveOpen(false)}
                className="p-1 rounded-lg text-muted-foreground hover:text-foreground hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X size={18} />
              </button>
            </div>

            <div className="p-5 space-y-4">
              <div>
                <label className="block text-xs font-semibold mb-1 text-muted-foreground">
                  Tài liệu đã chọn ({selectedDocuments.length}):
                </label>
                <div className="max-h-32 overflow-y-auto p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-border space-y-1 custom-scrollbar">
                  {selectedDocuments.map((doc) => (
                    <div key={doc.id} className="flex items-center gap-2 text-xs text-foreground">
                      <FileText size={13} className="text-primary shrink-0" />
                      <span className="truncate">{doc.title}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold mb-1 text-foreground">
                  Chọn thư mục đích <span className="text-red-500">*</span>
                </label>
                {allProjects.filter(p => p.id !== project.id).length > 0 ? (
                  <select
                    value={selectedTargetProjectId}
                    onChange={(e) => setSelectedTargetProjectId(e.target.value)}
                    className="w-full px-3.5 py-2 text-sm rounded-xl border border-border bg-slate-50 dark:bg-slate-800/50 focus:outline-none focus:ring-2 focus:ring-primary/40"
                  >
                    {allProjects
                      .filter(p => p.id !== project.id)
                      .map(p => (
                        <option key={p.id} value={p.id}>
                          {p.name}
                        </option>
                      ))}
                  </select>
                ) : (
                  <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/20 text-xs text-amber-600 dark:text-amber-400">
                    Chưa có thư mục nào khác để di chuyển. Vui lòng tạo thêm thư mục ở trang Cơ sở Tri thức.
                  </div>
                )}
              </div>
            </div>

            <div className="flex items-center justify-end gap-2.5 px-5 py-4 border-t border-border bg-slate-50 dark:bg-slate-800/50">
              <button
                type="button"
                disabled={isBulkMoving}
                onClick={() => setIsBulkMoveOpen(false)}
                className="px-4 py-2 text-sm font-medium rounded-xl border border-border hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
              >
                Hủy
              </button>
              <button
                type="button"
                disabled={isBulkMoving || allProjects.filter(p => p.id !== project.id).length === 0}
                onClick={handleBulkMoveDocuments}
                className="flex items-center gap-2 bg-primary hover:bg-primary-hover text-white px-4 py-2 text-sm font-medium rounded-xl transition-colors disabled:opacity-60"
              >
                {isBulkMoving && <Loader2 size={16} className="animate-spin" />}
                Xác nhận di chuyển ({selectedDocuments.length})
              </button>
            </div>
          </motion.div>
        </div>
      )}

      {/* Upload Modal (Supports Per-File Live Upload Progress & Processing Status) */}
      <UploadDocumentModal
        isOpen={isUploadModalOpen}
        onClose={() => setIsUploadModalOpen(false)}
        defaultProjectId={project.id}
        existingDocuments={project.documents || []}
        onDocumentUploaded={handleDocumentUploaded}
        onDocumentStatusUpdated={handleDocumentStatusUpdated}
        isUploading={isUploading}
      />

      {/* Document Detail & Chunk Viewer Modal */}
      <DocumentDetailModal
        isOpen={isDetailModalOpen}
        onClose={() => {
          setIsDetailModalOpen(false);
          setSelectedDocForDetail(null);
        }}
        documentId={selectedDocForDetail?.id}
        documentTitle={selectedDocForDetail?.title}
        initialDoc={selectedDocForDetail}
        onChunkCountSynced={(docId, count) => {
          setProject((prev) => {
            if (!prev || !Array.isArray(prev.documents)) return prev;
            return {
              ...prev,
              documents: prev.documents.map((d) =>
                String(d.id) === String(docId) && d.chunk_count !== count
                  ? { ...d, chunk_count: count }
                  : d
              ),
            };
          });
        }}
      />
    </div>
  );
}
