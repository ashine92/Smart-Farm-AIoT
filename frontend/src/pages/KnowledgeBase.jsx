import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { 
  Database, FolderOpen, FileText, ChevronRight, CheckCircle2, 
  Plus, Edit2, Trash2, X, Loader2, AlertTriangle, FolderPlus, Upload, Sparkles
} from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import api from '../lib/api';
import toast from 'react-hot-toast';
import UploadDocumentModal from '../components/UploadDocumentModal';

const DOMAIN_OPTIONS = [
  { value: 'agriculture', label: 'Nông nghiệp' },
  { value: 'hydroponics', label: 'Thuỷ canh' },
  { value: 'equipment', label: 'Thiết bị & Máy móc' },
  { value: 'other', label: 'Khác' },
];

const DOMAIN_LABELS = {
  agriculture: 'Nông nghiệp',
  hydroponics: 'Thuỷ canh',
  equipment: 'Thiết bị & Máy móc',
  other: 'Khác'
};

export default function KnowledgeBase() {
  const [projects, setProjects] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const navigate = useNavigate();

  const userRole = localStorage.getItem('userRole') || '';
  const canManage = userRole === 'ADMIN' || userRole === 'AGRICULTURAL_EXPERT';

  // Modal State for Create / Edit Folder
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [modalMode, setModalMode] = useState('create'); // 'create' | 'edit'
  const [selectedProject, setSelectedProject] = useState(null);
  const [formData, setFormData] = useState({
    name: '',
    description: '',
    domain: 'agriculture'
  });
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Direct Upload Modal State from KnowledgeBase page
  const [isUploadModalOpen, setIsUploadModalOpen] = useState(false);
  const [isUploading, setIsUploading] = useState(false);

  // Delete State
  const [deletingProject, setDeletingProject] = useState(null);
  const [isDeleting, setIsDeleting] = useState(false);
  const [parserQuota, setParserQuota] = useState(null);

  const fetchParserQuota = async () => {
    try {
      const data = await api.get('/knowledge/parser-quota');
      if (data) {
        setParserQuota(data);
      }
    } catch (err) {
      // Ignore transient errors
    }
  };

  const fetchProjects = async () => {
    try {
      const data = await api.get('/knowledge/projects');
      setProjects(data || []);
    } catch (error) {
      console.error('Lỗi tải danh sách chuyên mục:', error);
      toast.error('Không thể tải danh sách thư mục phân loại.');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchProjects();
    fetchParserQuota();
  }, []);

  const openCreateModal = () => {
    setModalMode('create');
    setSelectedProject(null);
    setFormData({
      name: '',
      description: '',
      domain: 'agriculture'
    });
    setIsModalOpen(true);
  };

  const openEditModal = (project, e) => {
    e.stopPropagation();
    setModalMode('edit');
    setSelectedProject(project);
    const domainVal = (project.tags && project.tags[0]) || project.domain || 'agriculture';
    setFormData({
      name: project.name || '',
      description: project.description || '',
      domain: domainVal
    });
    setIsModalOpen(true);
  };

  const handleFormSubmit = async (e) => {
    e.preventDefault();
    if (!formData.name.trim()) {
      toast.error('Vui lòng nhập tên thư mục.');
      return;
    }

    setIsSubmitting(true);
    try {
      const payload = {
        name: formData.name.trim(),
        description: formData.description.trim() || null,
        tags: [formData.domain]
      };

      if (modalMode === 'create') {
        const res = await api.post('/knowledge/projects', payload);
        toast.success(`Đã tạo thư mục "${res.name}" thành công!`);
      } else {
        const res = await api.patch(`/knowledge/projects/${selectedProject.id}`, payload);
        toast.success(`Đã cập nhật thư mục "${res.name}" thành công!`);
      }
      setIsModalOpen(false);
      await fetchProjects();
    } catch (error) {
      toast.error(error.response?.data?.detail || error.message || 'Thao tác không thành công.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleDeleteProject = async () => {
    if (!deletingProject) return;
    setIsDeleting(true);
    try {
      await api.delete(`/knowledge/projects/${deletingProject.id}`);
      toast.success('Đã xóa thư mục và các tài liệu liên quan thành công.');
      setProjects(prev => prev.filter(p => p.id !== deletingProject.id));
      setDeletingProject(null);
    } catch (error) {
      toast.error(error.response?.data?.detail || error.message || 'Lỗi khi xóa thư mục.');
    } finally {
      setIsDeleting(false);
    }
  };

  const handleDirectUploadSingle = async (singleFormData, targetProjectId) => {
    const pid = targetProjectId || projects[0]?.id;
    if (!pid) {
      toast.error('Vui lòng tạo thư mục trước khi tải tài liệu lên.');
      return;
    }
    setIsUploading(true);
    try {
      await api.post(`/knowledge/projects/${pid}/documents`, singleFormData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });
      toast.success('Upload thành công! Tài liệu đang chờ xử lý.');
      setIsUploadModalOpen(false);
      await fetchProjects();
    } catch (error) {
      toast.error('Lỗi khi upload: ' + (error.response?.data?.detail || error.message));
    } finally {
      setIsUploading(false);
    }
  };

  const handleDirectUploadBatch = async (batchFormData, targetProjectId) => {
    const pid = targetProjectId || projects[0]?.id;
    if (!pid) {
      toast.error('Vui lòng tạo thư mục trước khi tải tài liệu lên.');
      return;
    }
    setIsUploading(true);
    try {
      const res = await api.post(`/knowledge/projects/${pid}/documents/batch`, batchFormData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });
      const uploadedDocs = res?.uploaded || [];
      const failedItems = res?.failed || [];

      if (uploadedDocs.length > 0) {
        toast.success(`Đã tải lên thành công ${uploadedDocs.length} tài liệu!`);
        setIsUploadModalOpen(false);
        await fetchProjects();
      }
      if (failedItems.length > 0) {
        const reasons = failedItems.map(f => `${f.filename}: ${f.reason}`).join('\n');
        toast.error(`Không thể tải lên ${failedItems.length} tệp:\n${reasons}`, { duration: 6000 });
      }
    } catch (error) {
      toast.error('Lỗi khi tải lên hàng loạt: ' + (error.response?.data?.detail || error.message));
    } finally {
      setIsUploading(false);
    }
  };

  return (
    <div className="max-w-6xl mx-auto pb-12 space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <motion.div initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }}>
          <h1 className="text-3xl font-bold flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-purple-500/10 text-purple-500 flex items-center justify-center">
              <Database size={24} />
            </div>
            Cơ sở Tri thức RAG
          </h1>
          <p className="text-muted-foreground mt-2">
            Quản lý kho tài liệu và kiến thức chuyên môn nông học phục vụ AI Assistant.
          </p>
        </motion.div>
        
        {canManage && (
          <div className="flex items-center gap-2.5 flex-wrap">
            {projects.length > 0 && (
              <motion.button
                initial={{ opacity: 0, scale: 0.9 }}
                animate={{ opacity: 1, scale: 1 }}
                className="flex items-center gap-2 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-foreground px-4 py-2.5 rounded-xl font-medium transition-colors border border-border/60"
                onClick={() => setIsUploadModalOpen(true)}
              >
                <Upload size={18} className="text-primary" />
                <span>Thêm / Upload nhiều tài liệu</span>
              </motion.button>
            )}
            <motion.button 
              initial={{ opacity: 0, scale: 0.9 }} 
              animate={{ opacity: 1, scale: 1 }}
              className="flex items-center gap-2 bg-primary hover:bg-primary-hover text-white px-4 py-2.5 rounded-xl font-medium transition-colors shadow-sm shadow-primary/20"
              onClick={openCreateModal}
            >
              <Plus size={18} />
              <span>Tạo thư mục mới</span>
            </motion.button>
          </div>
        )}
      </div>

      {/* Thông báo quy trình kiểm duyệt tri thức & Hạn mức AI Parser */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="p-4 rounded-2xl bg-amber-500/10 border border-amber-500/20 flex items-start gap-3.5">
          <div className="w-8 h-8 rounded-xl bg-amber-500/15 text-amber-600 dark:text-amber-400 flex items-center justify-center shrink-0 mt-0.5">
            <CheckCircle2 size={18} />
          </div>
          <div className="text-xs space-y-1">
            <p className="font-semibold text-foreground text-sm">Quy trình kiểm duyệt cơ sở tri thức:</p>
            <p className="text-muted-foreground leading-relaxed">
              Tài liệu upload sẽ được chuyên gia xem xét và phê duyệt trước khi được lập chỉ mục và kích hoạt phục vụ AI Assistant. Bạn có thể chọn tải lên hoặc xóa nhiều tài liệu cùng lúc trong từng thư mục chuyên đề.
            </p>
          </div>
        </div>

        {parserQuota && (
          <div className="p-4 rounded-2xl bg-gradient-to-r from-emerald-500/10 via-teal-500/10 to-indigo-500/10 border border-emerald-500/20 flex flex-col justify-between gap-2.5">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-xl bg-emerald-500/20 text-emerald-600 dark:text-emerald-400 flex items-center justify-center shrink-0">
                  <Sparkles size={16} />
                </div>
                <div>
                  <div className="flex items-center gap-1.5">
                    <span className="font-semibold text-foreground text-sm">Hạn mức AI Cloud Parser</span>
                    <span className="text-[10px] font-bold px-1.5 py-0.5 rounded-full bg-emerald-500/20 text-emerald-600 dark:text-emerald-400">
                      {parserQuota.tier_description || '10.000 credits/tháng'}
                    </span>
                  </div>
                  <p className="text-[11px] text-muted-foreground">
                    {parserQuota.reset_time_utc || 'Làm mới ngày 22 hàng tháng'}
                  </p>
                </div>
              </div>
              <div className="text-right">
                <span className={`text-xs font-bold ${
                  (parserQuota.estimated_pages_remaining || 0) <= 50 ? 'text-rose-500' :
                  (parserQuota.estimated_pages_remaining || 0) <= 200 ? 'text-amber-500' :
                  'text-emerald-600 dark:text-emerald-400'
                }`}>
                  ~{(parserQuota.estimated_pages_remaining || Math.floor((parserQuota.remaining_today || 0) / 3))?.toLocaleString()} trang (~{(parserQuota.remaining_credits || parserQuota.remaining_today)?.toLocaleString()} credits)
                </span>
                <p className="text-[10px] text-muted-foreground">
                  Đã dùng {parserQuota.used_credits || parserQuota.used_today || 0} / {(parserQuota.monthly_credits_limit || parserQuota.daily_limit)?.toLocaleString()} credits
                </p>
              </div>
            </div>

            <div className="w-full bg-slate-200 dark:bg-slate-700/60 h-2 rounded-full overflow-hidden">
              <div
                className={`h-full rounded-full transition-all duration-500 ${
                  parserQuota.percent_used >= 90
                    ? 'bg-rose-500'
                    : parserQuota.percent_used >= 70
                    ? 'bg-amber-500'
                    : 'bg-emerald-500'
                }`}
                style={{ width: `${Math.min(100, Math.max(parserQuota.percent_used, 1))}%` }}
              />
            </div>
          </div>
        )}
      </div>

      {/* Projects Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {isLoading ? (
          <div className="col-span-full py-12 text-center text-muted-foreground">
            <Loader2 size={32} className="motion-safe:animate-spin mx-auto mb-2 text-primary" />
            Đang tải danh sách thư mục…
          </div>
        ) : projects.map((project, index) => {
          const domainKey = (project.tags && project.tags[0]) || project.domain || 'other';
          return (
            <motion.div
              key={project.id}
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: index * 0.05 }}
              className="glass-card rounded-2xl border border-border/50 hover:border-primary/50 transition-colors transition-shadow hover:shadow-lg bg-white dark:bg-slate-800/50 cursor-pointer group flex flex-col relative overflow-hidden"
              onClick={() => navigate(`/app/knowledge/${project.id}`, { state: { project } })}
            >
              <div className="p-5 flex-1">
                <div className="flex justify-between items-start mb-3">
                  <div className="w-10 h-10 rounded-lg bg-slate-100 dark:bg-slate-800 flex items-center justify-center text-muted-foreground group-hover:text-primary group-hover:bg-primary/10 transition-colors">
                    <FolderOpen size={20} />
                  </div>
                  
                  <div className="flex items-center gap-1.5">
                    <span className="text-xs font-medium bg-slate-100 dark:bg-slate-800 text-muted-foreground px-2 py-1 rounded-md">
                      {DOMAIN_LABELS[domainKey] || domainKey}
                    </span>

                    {canManage && (
                      <div className="flex items-center ml-1">
                        <button
                          onClick={(e) => openEditModal(project, e)}
                          title="Chỉnh sửa thư mục"
                          className="p-1 rounded-md text-muted-foreground hover:text-primary hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                        >
                          <Edit2 size={14} />
                        </button>
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            setDeletingProject(project);
                          }}
                          title="Xóa thư mục"
                          className="p-1 rounded-md text-muted-foreground hover:text-red-500 hover:bg-red-500/10 transition-colors"
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    )}
                  </div>
                </div>

                <h3 className="font-bold text-lg mb-2 line-clamp-1 group-hover:text-primary transition-colors">
                  {project.name}
                </h3>
                <p className="text-sm text-muted-foreground line-clamp-2 leading-relaxed">
                  {project.description || 'Chưa có mô tả.'}
                </p>
              </div>
              
              <div className="px-5 py-3 border-t border-border/50 flex items-center justify-between text-xs text-muted-foreground bg-slate-50/50 dark:bg-slate-900/20 rounded-b-2xl">
                <div className="flex items-center gap-1.5 font-medium">
                  <FileText size={14} />
                  {(project.documents || []).length} tài liệu
                </div>
                <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity text-primary font-medium">
                  Mở <ChevronRight size={14} />
                </div>
              </div>
            </motion.div>
          );
        })}
      </div>

      {!isLoading && projects.length === 0 && (
        <div className="text-center py-20 bg-slate-50 dark:bg-slate-800/30 rounded-2xl border border-dashed border-border">
          <FolderOpen size={48} className="mx-auto text-muted-foreground/50 mb-4" />
          <h3 className="text-lg font-bold mb-1">Chưa có thư mục phân loại nào</h3>
          <p className="text-sm text-muted-foreground mb-4">
            Hãy tạo thư mục đầu tiên để tổ chức và tải lên tài liệu tri thức.
          </p>
          {canManage && (
            <button 
              className="inline-flex items-center gap-2 bg-primary hover:bg-primary-hover text-white px-4 py-2 rounded-xl text-sm font-medium transition-colors"
              onClick={openCreateModal}
            >
              <Plus size={16} /> Tạo thư mục mới
            </button>
          )}
        </div>
      )}

      {/* Modal: Create / Edit Category Folder */}
      <AnimatePresence>
        {isModalOpen && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="bg-white dark:bg-slate-900 border border-border rounded-2xl shadow-xl w-full max-w-md overflow-hidden"
            >
              <div className="flex items-center justify-between p-5 border-b border-border">
                <div className="flex items-center gap-2.5">
                  <div className="w-8 h-8 rounded-lg bg-primary/10 text-primary flex items-center justify-center">
                    <FolderPlus size={18} />
                  </div>
                  <h3 className="font-bold text-lg">
                    {modalMode === 'create' ? 'Tạo thư mục phân loại mới' : 'Chỉnh sửa thư mục phân loại'}
                  </h3>
                </div>
                <button
                  onClick={() => setIsModalOpen(false)}
                  className="p-1 rounded-lg text-muted-foreground hover:text-foreground hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  <X size={18} />
                </button>
              </div>

              <form onSubmit={handleFormSubmit} className="p-5 space-y-4">
                <div>
                  <label className="block text-xs font-semibold mb-1 text-foreground">
                    Tên thư mục <span className="text-red-500">*</span>
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="VD: Cây có múi, Thủy canh xà lách..."
                    value={formData.name}
                    onChange={(e) => setFormData(prev => ({ ...prev, name: e.target.value }))}
                    className="w-full px-3.5 py-2 text-sm rounded-xl border border-border bg-slate-50 dark:bg-slate-800/50 focus:outline-none focus:ring-2 focus:ring-primary/40"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold mb-1 text-foreground">
                    Miền kiến thức / Phân loại
                  </label>
                  <select
                    value={formData.domain}
                    onChange={(e) => setFormData(prev => ({ ...prev, domain: e.target.value }))}
                    className="w-full px-3.5 py-2 text-sm rounded-xl border border-border bg-slate-50 dark:bg-slate-800/50 focus:outline-none focus:ring-2 focus:ring-primary/40"
                  >
                    {DOMAIN_OPTIONS.map(opt => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold mb-1 text-foreground">
                    Mô tả thư mục
                  </label>
                  <textarea
                    rows={3}
                    placeholder="Mô tả nội dung hoặc phạm vi tài liệu trong thư mục này..."
                    value={formData.description}
                    onChange={(e) => setFormData(prev => ({ ...prev, description: e.target.value }))}
                    className="w-full px-3.5 py-2 text-sm rounded-xl border border-border bg-slate-50 dark:bg-slate-800/50 focus:outline-none focus:ring-2 focus:ring-primary/40 resize-none"
                  />
                </div>

                <div className="flex items-center justify-end gap-2.5 pt-3 border-t border-border">
                  <button
                    type="button"
                    disabled={isSubmitting}
                    onClick={() => setIsModalOpen(false)}
                    className="px-4 py-2 text-sm font-medium rounded-xl border border-border hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                  >
                    Hủy
                  </button>
                  <button
                    type="submit"
                    disabled={isSubmitting}
                    className="flex items-center gap-2 bg-primary hover:bg-primary-hover text-white px-4 py-2 text-sm font-medium rounded-xl transition-colors disabled:opacity-60"
                  >
                    {isSubmitting && <Loader2 size={16} className="animate-spin" />}
                    {modalMode === 'create' ? 'Tạo thư mục' : 'Lưu thay đổi'}
                  </button>
                </div>
              </form>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* Modal: Delete Confirmation */}
      <AnimatePresence>
        {deletingProject && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="bg-white dark:bg-slate-900 border border-border rounded-2xl shadow-xl w-full max-w-md p-6"
            >
              <div className="flex items-center gap-3 text-red-600 mb-4">
                <div className="w-10 h-10 rounded-xl bg-red-100 dark:bg-red-950/50 flex items-center justify-center shrink-0">
                  <AlertTriangle size={20} />
                </div>
                <div>
                  <h3 className="font-bold text-lg text-foreground">Xác nhận xóa thư mục</h3>
                  <p className="text-xs text-muted-foreground">Hành động này không thể hoàn tác</p>
                </div>
              </div>

              <p className="text-sm text-foreground/80 mb-2 leading-relaxed">
                Bạn có chắc chắn muốn xóa thư mục <strong className="text-red-500 font-semibold">{deletingProject.name}</strong>?
              </p>
              
              <div className="p-3 bg-red-500/10 border border-red-500/20 rounded-xl text-xs text-red-600 dark:text-red-400 mb-6 leading-relaxed">
                Cảnh báo: Tất cả <strong>{deletingProject.documents?.length || 0} tài liệu</strong> thuộc thư mục này và các vector index tương ứng sẽ bị xóa vĩnh viễn.
              </div>

              <div className="flex items-center justify-end gap-3">
                <button
                  type="button"
                  disabled={isDeleting}
                  onClick={() => setDeletingProject(null)}
                  className="px-4 py-2 text-sm font-medium rounded-xl border border-border hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                >
                  Hủy
                </button>
                <button
                  type="button"
                  disabled={isDeleting}
                  onClick={handleDeleteProject}
                  className="flex items-center gap-2 bg-red-600 hover:bg-red-700 text-white px-4 py-2 text-sm font-medium rounded-xl transition-colors disabled:opacity-60"
                >
                  {isDeleting && <Loader2 size={16} className="animate-spin" />}
                  Xóa thư mục
                </button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* Upload Modal directly from KnowledgeBase root page */}
      <UploadDocumentModal
        isOpen={isUploadModalOpen}
        onClose={() => {
          setIsUploadModalOpen(false);
          fetchProjects();
        }}
        onUpload={handleDirectUploadSingle}
        onUploadBatch={handleDirectUploadBatch}
        onDocumentUploaded={() => {
          fetchProjects();
        }}
        isUploading={isUploading}
        projects={projects}
        defaultProjectId={projects[0]?.id || ''}
      />
    </div>
  );
}
