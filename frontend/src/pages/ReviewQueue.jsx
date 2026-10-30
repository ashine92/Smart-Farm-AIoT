import React, { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { FileCheck, Search, Clock, CheckCircle, XCircle, AlertCircle, FileText, Download, Edit3, Save, X } from 'lucide-react';
import api from '../lib/api';
import toast from 'react-hot-toast';
import { useNavigate } from 'react-router-dom';
import MarkdownRenderer from '../components/MarkdownRenderer';

export default function ReviewQueue() {
  const [documents, setDocuments] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [selectedDoc, setSelectedDoc] = useState(null);
  const [markdownContent, setMarkdownContent] = useState('');
  const [reviewNote, setReviewNote] = useState('');
  const [isEditingMarkdown, setIsEditingMarkdown] = useState(false);
  const [editedMarkdown, setEditedMarkdown] = useState('');
  const [isSavingMarkdown, setIsSavingMarkdown] = useState(false);
  const [contentHash, setContentHash] = useState(null);
  const navigate = useNavigate();
  const userRole = localStorage.getItem('userRole') || '';

  // Only AGRICULTURAL_EXPERT should be here — redirect others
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

  const loadDocumentContent = async (doc) => {
    setSelectedDoc(doc);
    setMarkdownContent('Đang tải nội dung...');
    setIsEditingMarkdown(false);
    try {
      const res = await api.get(`/knowledge/documents/${doc.id}/normalized-content`);
      setMarkdownContent(res.content);
      setEditedMarkdown(res.content);
      setContentHash(res.content_hash);
    } catch (error) {
      setMarkdownContent('*Không thể tải nội dung (Document chưa extract xong hoặc lỗi).*');
    }
  };

  const handleSaveMarkdown = async () => {
    if (!selectedDoc) return;
    setIsSavingMarkdown(true);
    try {
      const response = await api.put(`/knowledge/documents/${selectedDoc.id}/normalized-content`, {
        content: editedMarkdown,
        expected_hash: contentHash
      });
      // Update local hash to prevent stale conflict after successful save
      if (response && response.content_hash) {
        setContentHash(response.content_hash);
      }
      setMarkdownContent(editedMarkdown);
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
      a.download = selectedDoc.metadata?.filename || 'original-file';
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (error) {
      toast.error('Không thể tải file gốc: ' + error.message);
    }
  };

  const handleAction = async (decision) => {
    if (decision === 'DENY' && !reviewNote.trim()) {
      toast.error('Vui lòng nhập lý do từ chối.');
      return;
    }
    
    try {
      const payload = { decision, note: reviewNote };
      await api.post(`/knowledge/documents/${selectedDoc.id}/approval`, payload);
      
      const labels = {
        'APPROVE': 'Đã xác minh',
        'DENY': 'Không duyệt'
      };
      toast.success(labels[decision] || `Đã xử lý: ${decision}`);
      setSelectedDoc(null);
      setReviewNote('');
      fetchQueue();
    } catch (error) {
      toast.error('Xử lý thất bại: ' + (error.response?.data?.detail || error.message));
    }
  };

  if (selectedDoc) {
    return (
      <div className="max-w-6xl mx-auto pb-12 space-y-6">
        <div className="flex items-center gap-4">
          <button onClick={() => setSelectedDoc(null)} className="text-muted-foreground hover:text-foreground">
            ← Quay lại hàng đợi
          </button>
          <h1 className="text-2xl font-bold">Duyệt tài liệu</h1>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 space-y-4">
            <div className="bg-white dark:bg-slate-900 rounded-xl border border-border p-6 shadow-sm">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-xl font-bold">Nội dung đã chuẩn hóa (Markdown)</h2>
                {!isEditingMarkdown ? (
                  <button 
                    onClick={() => setIsEditingMarkdown(true)}
                    className="flex items-center gap-1.5 font-medium text-sm bg-primary/10 text-primary hover:bg-primary/20 px-3 py-1.5 rounded transition-colors"
                  >
                    <Edit3 size={16} /> Chỉnh sửa
                  </button>
                ) : (
                  <div className="flex gap-2">
                    <button 
                      onClick={() => setIsEditingMarkdown(false)}
                      className="flex items-center gap-1.5 font-medium text-sm bg-slate-100 hover:bg-slate-200 text-slate-700 px-3 py-1.5 rounded transition-colors"
                      disabled={isSavingMarkdown}
                    >
                      <X size={16} /> Hủy
                    </button>
                    <button 
                      onClick={handleSaveMarkdown}
                      className="flex items-center gap-1.5 font-medium text-sm bg-primary text-white hover:bg-primary/90 px-3 py-1.5 rounded transition-colors"
                      disabled={isSavingMarkdown}
                    >
                      {isSavingMarkdown ? <Clock size={16} className="motion-safe:animate-spin" /> : <Save size={16} />} 
                      {isSavingMarkdown ? 'Đang lưu...' : 'Lưu lại'}
                    </button>
                  </div>
                )}
              </div>
              
              {!isEditingMarkdown ? (
                <div className="prose prose-sm dark:prose-invert max-w-none max-h-[600px] overflow-y-auto pr-2 border-l-4 border-primary/20 pl-4">
                  <MarkdownRenderer documentId={selectedDoc?.id}>{markdownContent}</MarkdownRenderer>
                </div>
              ) : (
                <textarea
                  className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg p-4 text-sm font-mono h-[600px] focus:ring-2 focus:ring-primary outline-none"
                  value={editedMarkdown}
                  onChange={(e) => setEditedMarkdown(e.target.value)}
                  placeholder="Nhập nội dung markdown..."
                />
              )}
            </div>
          </div>
          
          <div className="space-y-4">
            <div className="bg-white dark:bg-slate-900 rounded-xl border border-border p-6 shadow-sm">
              <h3 className="font-semibold text-lg mb-3">Thông tin bản gốc</h3>
              <div className="space-y-2 text-sm text-muted-foreground">
                <p><span className="font-medium text-foreground">Tiêu đề:</span> {selectedDoc.title}</p>
                <p><span className="font-medium text-foreground">File gốc:</span> {selectedDoc.metadata?.filename || selectedDoc.original_file_path?.split('/').pop() || 'N/A'}</p>
                <p><span className="font-medium text-foreground">Thời gian upload:</span> {new Date(selectedDoc.created_at).toLocaleString()}</p>
              </div>
              <button 
                onClick={handleDownloadOriginal}
                className="mt-4 w-full flex items-center justify-center gap-2 bg-slate-100 hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 text-foreground py-2 rounded-lg text-sm transition-colors"
              >
                <Download size={16} /> Tải bản gốc để đối chiếu
              </button>
            </div>

            <div className="bg-white dark:bg-slate-900 rounded-xl border border-border p-6 shadow-sm">
              <h3 className="font-semibold text-lg mb-3">Quyết định</h3>
              <textarea 
                className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg p-3 text-sm min-h-[100px] mb-4 focus:ring-2 focus:ring-primary outline-none"
                placeholder="Nhập nhận xét hoặc lý do (bắt buộc nếu Không duyệt)..."
                value={reviewNote}
                onChange={(e) => setReviewNote(e.target.value)}
              />
              <div className="flex flex-col gap-2">
                <button 
                  onClick={() => handleAction('APPROVE')}
                  className="w-full flex items-center justify-center gap-2 bg-green-500 hover:bg-green-600 text-white py-2.5 rounded-lg text-sm font-medium transition-colors"
                >
                  <CheckCircle size={18} /> Xác minh
                </button>
                <button 
                  onClick={() => handleAction('DENY')}
                  className="w-full flex items-center justify-center gap-2 bg-red-500 hover:bg-red-600 text-white py-2.5 rounded-lg text-sm font-medium transition-colors"
                >
                  <XCircle size={18} /> Không duyệt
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
            <input type="text" placeholder="Tìm kiếm tài liệu chờ duyệt..." className="w-full pl-9 pr-4 py-2 rounded-lg bg-white dark:bg-slate-900 border border-border focus:ring-2 focus:ring-primary outline-none text-sm" />
          </div>
          <div className="text-sm text-muted-foreground">
            Hiển thị <span className="font-medium text-foreground">{documents.length}</span> tài liệu
          </div>
        </div>

        {isLoading ? (
          <div className="p-12 text-center text-muted-foreground">Đang tải danh sách...</div>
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
