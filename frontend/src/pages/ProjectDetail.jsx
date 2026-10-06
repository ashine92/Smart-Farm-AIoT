import React, { useState, useEffect } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { 
  ArrowLeft, FileText, CheckCircle2, 
  Settings2, Database, Sliders, Save, Layers, Box, Upload, Loader2, Clock, Trash2, AlertTriangle, XCircle
} from 'lucide-react';
import toast from 'react-hot-toast';
import api from '../lib/api';
import UploadDocumentModal from '../components/UploadDocumentModal';

export default function ProjectDetail() {
  const { id } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  
  // Project detail state
  const [project, setProject] = useState(location.state?.project || {
    id: id,
    name: 'Chuyên mục Nông học',
    description: 'Cơ sở tri thức quản lý qua source code /knowledge_base.',
    domain: 'agriculture',
    documents: []
  });
  
  const [isLoading, setIsLoading] = useState(false);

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
    
    // Always fetch latest data to ensure documents are up-to-date
    fetchProject();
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

  const getStatusBadge = (doc) => {
    if (doc.publication_status === 'PUBLISHED') {
      return <span className="flex items-center gap-1 text-green-500"><CheckCircle2 size={12} /> Đã xác minh</span>;
    }
    if (doc.approval_status === 'REJECTED') {
      return <span className="flex items-center gap-1 text-red-500"><XCircle size={12} /> Không được duyệt</span>;
    }
    if (doc.approval_status === 'PENDING_APPROVAL') {
      return <span className="flex items-center gap-1 text-yellow-500"><Clock size={12} /> Chờ xử lý</span>;
    }
    if (doc.embedding_status === 'failed') {
      return <span className="flex items-center gap-1 text-red-500"><XCircle size={12} /> Lỗi xử lý</span>;
    }
    return <span className="flex items-center gap-1 text-yellow-500"><Clock size={12} /> Đang xử lý</span>;
  };

  // RAG Configuration State
  const [ragConfig, setRagConfig] = useState({
    embeddingModel: 'BAAI/bge-m3',
    chunkSize: 800,
    chunkOverlap: 150,
    topK: 5,
    temperature: 0.7,
    llm: 'gpt-4o',
    ragMode: 'hybrid',
    vectorDb: 'qdrant'
  });

  const saveConfig = () => {
    toast.success("Cấu hình RAG đã được lưu thành công.");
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
              <div className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-primary/10 text-primary text-xs font-semibold">
                <Database size={15} /> Source Code Managed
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
          className={`flex items-center gap-2 px-6 py-3 font-medium text-sm transition-colors relative ${activeTab === 'documents' ? 'text-primary' : 'text-muted-foreground hover:text-foreground'}`}
        >
          <FileText size={16} /> Tài liệu ({project.documents?.length || 0})
          {activeTab === 'documents' && <motion.div layoutId="tab-indicator" className="absolute bottom-0 left-0 right-0 h-0.5 bg-primary" />}
        </button>
        <button 
          onClick={() => setActiveTab('config')}
          className={`flex items-center gap-2 px-6 py-3 font-medium text-sm transition-colors relative ${activeTab === 'config' ? 'text-primary' : 'text-muted-foreground hover:text-foreground'}`}
        >
          <Settings2 size={16} /> Cấu hình RAG
          {activeTab === 'config' && <motion.div layoutId="tab-indicator" className="absolute bottom-0 left-0 right-0 h-0.5 bg-primary" />}
        </button>
      </div>

      {/* Tab Content */}
      <AnimatePresence mode="wait">
        {activeTab === 'documents' ? (
          <motion.div key="docs" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }}>
            <div className="bg-white dark:bg-slate-900 border border-border/50 rounded-2xl overflow-hidden shadow-sm">
              {(project.documents && project.documents.length > 0) ? (
                <div className="divide-y divide-border/50">
                  {project.documents.map((doc, idx) => (
                    <div key={doc.id || idx} className="flex items-center justify-between p-4 hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors">
                      <div className="flex items-center gap-4">
                        <div className="w-10 h-10 rounded-lg bg-blue-500/10 text-blue-500 flex items-center justify-center">
                          <FileText size={20} />
                        </div>
                        <div>
                          <h4 className="font-semibold text-sm mb-0.5">{doc.title}</h4>
                          <div className="flex items-center gap-3 text-xs text-muted-foreground mt-1">
                            <span>• {doc.metadata?.filename || doc.file_path?.split('/').pop() || doc.title}</span>
                            <span>•</span>
                            {getStatusBadge(doc)}
                          </div>
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        {canReview && doc.approval_status === 'PENDING_APPROVAL' && (
                          <button
                            onClick={() => navigate('/app/review-queue')}
                            className="text-xs px-3 py-1.5 rounded-lg bg-orange-500/10 text-orange-600 hover:bg-orange-500/20 font-medium transition-colors"
                          >
                            Duyệt
                          </button>
                        )}
                        {canDelete && (
                          <button
                            onClick={() => setDeleteTarget(doc)}
                            className="text-xs px-3 py-1.5 rounded-lg bg-red-500/10 text-red-600 hover:bg-red-500/20 font-medium transition-colors flex items-center gap-1"
                          >
                            <Trash2 size={12} /> Xóa
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="p-12 text-center text-muted-foreground">
                  <FileText size={40} className="mx-auto mb-3 opacity-20" />
                  <p>Chưa có tài liệu nào trong chuyên mục này.</p>
                  <p className="text-xs mt-1 mb-4">Thêm tệp qua thư mục source code hoặc sử dụng nút Upload.</p>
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
        ) : (
          <motion.div key="config" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }}>
            <div className="glass-card p-6 bg-white dark:bg-slate-900 border border-border/50 rounded-2xl shadow-sm">
              <h2 className="text-lg font-bold mb-6 flex items-center gap-2"><Sliders size={20} className="text-primary" /> Thông số AI & RAG</h2>
              
              <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
                {/* Embeddings */}
                <div className="space-y-4">
                  <h3 className="font-semibold flex items-center gap-2 text-muted-foreground"><Layers size={16} /> Processing & Embeddings</h3>
                  
                  <div>
                    <label className="block text-sm font-medium mb-1.5">Embedding Model</label>
                    <select value={ragConfig.embeddingModel} onChange={e => setRagConfig({...ragConfig, embeddingModel: e.target.value})} className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-4 py-2.5 text-sm focus:ring-1 focus:ring-primary outline-none">
                      <option value="text-embedding-ada-002">OpenAI - text-embedding-ada-002</option>
                      <option value="text-embedding-3-small">OpenAI - text-embedding-3-small</option>
                      <option value="nomic-embed-text">Ollama - nomic-embed-text</option>
                    </select>
                  </div>
                  
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="block text-sm font-medium mb-1.5">Chunk Size</label>
                      <input type="number" value={ragConfig.chunkSize} onChange={e => setRagConfig({...ragConfig, chunkSize: e.target.value})} className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-4 py-2.5 text-sm focus:ring-1 focus:ring-primary outline-none" />
                    </div>
                    <div>
                      <label className="block text-sm font-medium mb-1.5">Chunk Overlap</label>
                      <input type="number" value={ragConfig.chunkOverlap} onChange={e => setRagConfig({...ragConfig, chunkOverlap: e.target.value})} className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-4 py-2.5 text-sm focus:ring-1 focus:ring-primary outline-none" />
                    </div>
                  </div>

                  <div>
                    <label className="block text-sm font-medium mb-1.5">Vector Database</label>
                    <select value={ragConfig.vectorDb} onChange={e => setRagConfig({...ragConfig, vectorDb: e.target.value})} className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-4 py-2.5 text-sm focus:ring-1 focus:ring-primary outline-none">
                      <option value="qdrant">Qdrant (Hybrid Dense + Sparse BGE-M3)</option>
                      <option value="pgvector">PostgreSQL (pgvector)</option>
                    </select>
                  </div>
                </div>

                {/* Retrieval & Generation */}
                <div className="space-y-4">
                  <h3 className="font-semibold flex items-center gap-2 text-muted-foreground"><Box size={16} /> Retrieval & Generation</h3>
                  
                  <div>
                    <label className="block text-sm font-medium mb-1.5">Retrieval Mode (RAG)</label>
                    <select value={ragConfig.ragMode} onChange={e => setRagConfig({...ragConfig, ragMode: e.target.value})} className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-4 py-2.5 text-sm focus:ring-1 focus:ring-primary outline-none">
                      <option value="standard">Standard (Vector Search Only)</option>
                      <option value="hybrid">Hybrid (Vector + Keyword Search)</option>
                      <option value="graph">Knowledge Graph RAG</option>
                    </select>
                  </div>

                  <div>
                    <label className="block text-sm font-medium mb-1.5 flex justify-between">
                      Top-K (Số đoạn văn bản lấy ra) <span>{ragConfig.topK}</span>
                    </label>
                    <input type="range" min="1" max="20" value={ragConfig.topK} onChange={e => setRagConfig({...ragConfig, topK: e.target.value})} className="w-full accent-primary" />
                  </div>

                  <div>
                    <label className="block text-sm font-medium mb-1.5">Large Language Model (LLM)</label>
                    <select value={ragConfig.llm} onChange={e => setRagConfig({...ragConfig, llm: e.target.value})} className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-4 py-2.5 text-sm focus:ring-1 focus:ring-primary outline-none">
                      <option value="gpt-4-turbo">GPT-4 Turbo</option>
                      <option value="gpt-4o">GPT-4o</option>
                      <option value="gemini-1.5-pro">Gemini 1.5 Pro</option>
                      <option value="llama-3">Llama 3 8B (Local)</option>
                    </select>
                  </div>

                  <div>
                    <label className="block text-sm font-medium mb-1.5 flex justify-between">
                      Temperature <span>{ragConfig.temperature}</span>
                    </label>
                    <input type="range" min="0" max="1" step="0.1" value={ragConfig.temperature} onChange={e => setRagConfig({...ragConfig, temperature: e.target.value})} className="w-full accent-primary" />
                    <p className="text-[10px] text-muted-foreground mt-1">0 = Chính xác tuyệt đối, 1 = Sáng tạo cao.</p>
                  </div>
                </div>
              </div>

              <div className="pt-6 mt-6 border-t border-border/50 flex justify-end">
                <button onClick={saveConfig} className="bg-primary hover:bg-primary-hover text-white px-6 py-2.5 rounded-xl font-medium shadow-md shadow-primary/20 transition-all flex items-center gap-2">
                  <Save size={18} /> Lưu Cấu hình
                </button>
              </div>
            </div>
          </motion.div>
        )}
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
      {/* Upload Modal */}
      <UploadDocumentModal 
        isOpen={isUploadModalOpen}
        onClose={() => setIsUploadModalOpen(false)}
        onUpload={handleFileUpload}
        isUploading={isUploading}
      />
    </div>
  );
}
