import React, { useState, useEffect } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { 
  ArrowLeft, FileText, CheckCircle2, 
  Database, Upload, Loader2, Clock, Trash2, AlertTriangle, XCircle,
  ArrowRightLeft, BookOpen, X, Eye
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
      } catch (error) {
        console.error('Lỗi tải dữ liệu chuyên mục:', error);
      } finally {
        setIsLoading(false);
      }
    };
    
    fetchProject();
    fetchAllProjects();
  }, [id]);
  
  const [activeTab, setActiveTab] = useState('documents'); // documents | config
  const [isUploading, setIsUploading] = useState(false);
  const [isUploadModalOpen, setIsUploadModalOpen] = useState(false);

  const handleFileUpload = async (formData) => {
    setIsUploading(true);
    try {
      const res = await api.post(`/knowledge/projects/${project.id}/documents`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });
      toast.success(`Upload thành công! Tài liệu đang chờ xử lý.`);
      
      // Update local state temporarily to show the new doc
      setProject(prev => ({
        ...prev,
        documents: [res, ...(prev.documents || [])]
      }));
      setIsUploadModalOpen(false);
    } catch (error) {
      toast.error('Lỗi khi upload: ' + (error.response?.data?.detail || error.message));
    } finally {
      setIsUploading(false);
    }
  };

  const userRole = localStorage.getItem('userRole') || '';
  const canDelete = userRole === 'ADMIN' || userRole === 'AGRICULTURAL_EXPERT';
  const canReview = userRole === 'AGRICULTURAL_EXPERT';

  // Delete confirmation state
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
    } catch (error) {
      toast.error('Lỗi khi xóa: ' + (error.response?.data?.detail || error.message));
    } finally {
      setIsDeleting(false);
      setDeleteTarget(null);
    }
  };

  // Move document state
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
      setMoveDocTarget(null);
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Lỗi khi di chuyển tài liệu.');
    } finally {
      setIsMoving(false);
    }
  };

  // Document Detail & Chunk Viewer Modal State
  const [selectedDocForDetail, setSelectedDocForDetail] = useState(null);
  const [isDetailModalOpen, setIsDetailModalOpen] = useState(false);

  const handleOpenDocDetail = (doc) => {
    setSelectedDocForDetail(doc);
    setIsDetailModalOpen(true);
  };

  const getStatusBadge = (doc) => {
    if (doc.approval_status === 'APPROVED' && doc.publication_status === 'PUBLISHED') {
      return <span className="flex items-center gap-1 text-green-500 font-medium"><CheckCircle2 size={12} /> Đã phê duyệt (PUBLISHED / APPROVED)</span>;
    }
    if (doc.approval_status === 'PENDING_APPROVAL') {
      return <span className="flex items-center gap-1 text-yellow-500"><Clock size={12} /> Chờ duyệt (PENDING_APPROVAL / DRAFT)</span>;
    }
    if (doc.approval_status === 'DRAFT' || doc.publication_status === 'DRAFT') {
      return <span className="flex items-center gap-1 text-slate-500"><Clock size={12} /> Bản nháp (DRAFT / PENDING_APPROVAL)</span>;
    }
    if (doc.embedding_status === 'failed') {
      return <span className="flex items-center gap-1 text-red-500"><XCircle size={12} /> Lỗi xử lý</span>;
    }
    return <span className="flex items-center gap-1 text-yellow-500"><Clock size={12} /> Đang xử lý</span>;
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
                {isUploading ? 'Đang Upload...' : 'Upload tài liệu'}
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
                <div className="divide-y divide-border/50">
                  {project.documents.map((doc, idx) => (
                    <div key={doc.id || idx} className="flex items-center justify-between p-4 hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors">
                      <div 
                        onClick={() => handleOpenDocDetail(doc)}
                        className="flex items-center gap-4 cursor-pointer group flex-1 min-w-0 mr-3"
                        title="Nhấp để xem chi tiết & phân đoạn Chunks của tài liệu này"
                      >
                        <div className="w-10 h-10 rounded-lg bg-blue-500/10 text-blue-500 flex items-center justify-center shrink-0 group-hover:scale-105 transition-transform">
                          <FileText size={20} />
                        </div>
                        <div className="min-w-0">
                          <h4 className="font-semibold text-sm mb-0.5 group-hover:text-primary transition-colors truncate">{doc.title}</h4>
                          <div className="flex items-center gap-3 text-xs text-muted-foreground mt-1 flex-wrap">
                            <span>• {doc.metadata?.filename || doc.file_path?.split('/').pop() || doc.title}</span>
                            <span>•</span>
                            <span className="text-[11px] font-mono bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 rounded">
                              {doc.chunk_count || 0} chunks
                            </span>
                            <span>•</span>
                            {getStatusBadge(doc)}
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
                          <span>Chi tiết & Chunks</span>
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
                              <ArrowRightLeft size={12} /> Di chuyển
                            </button>
                            <button
                              onClick={() => setDeleteTarget(doc)}
                              className="text-xs px-3 py-1.5 rounded-lg bg-red-500/10 text-red-600 hover:bg-red-500/20 font-medium transition-colors flex items-center gap-1"
                            >
                              <Trash2 size={12} /> Xóa
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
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

      {/* Delete Confirmation Modal */}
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

      {/* Move Document Modal */}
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

      {/* Upload Modal */}
      <UploadDocumentModal 
        isOpen={isUploadModalOpen}
        onClose={() => setIsUploadModalOpen(false)}
        onUpload={handleFileUpload}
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
      />
    </div>
  );
}
