import React, { useState } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import { ArrowLeft, UploadCloud, FileText, Trash2, CheckCircle2 } from 'lucide-react';
import { format } from 'date-fns';

export default function ProjectDetail() {
  const { id } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  
  // Get project from router state or use fallback
  const [project, setProject] = useState(location.state?.project || {
    id,
    name: 'Project Details',
    domain: 'unknown',
    description: '',
    documents: []
  });

  const [isUploading, setIsUploading] = useState(false);

  const handleUploadClick = () => {
    setIsUploading(true);
    // Simulate upload delay
    setTimeout(() => {
      const newDoc = {
        id: `doc_${Date.now()}`,
        filename: `tai-lieu-moi-${Math.floor(Math.random() * 100)}.pdf`,
        size: '1.5MB',
        uploaded_at: new Date().toISOString(),
        status: 'embedded'
      };
      setProject(prev => ({
        ...prev,
        document_count: (prev.document_count || 0) + 1,
        documents: [newDoc, ...(prev.documents || [])]
      }));
      setIsUploading(false);
    }, 1500);
  };

  const handleDeleteDoc = (docId) => {
    if (confirm('Bạn có chắc chắn muốn xoá tài liệu này khỏi RAG?')) {
      setProject(prev => ({
        ...prev,
        document_count: Math.max(0, prev.document_count - 1),
        documents: prev.documents.filter(d => d.id !== docId)
      }));
    }
  };

  return (
    <div className="max-w-5xl mx-auto pb-12">
      <button 
        onClick={() => navigate('/knowledge')}
        className="flex items-center gap-2 text-sm font-medium text-muted-foreground hover:text-foreground mb-6 transition-colors"
      >
        <ArrowLeft size={16} /> Quay lại danh sách
      </button>

      <div className="glass-card rounded-2xl p-6 border border-border/50 bg-white dark:bg-slate-900 mb-8">
        <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-3 mb-2">
              <h1 className="text-2xl font-bold">{project.name}</h1>
              <span className="text-xs font-medium bg-slate-100 dark:bg-slate-800 text-muted-foreground px-2 py-1 rounded-md">
                {project.domain}
              </span>
            </div>
            <p className="text-muted-foreground">{project.description}</p>
          </div>
          <button 
            onClick={handleUploadClick}
            disabled={isUploading}
            className="flex items-center gap-2 bg-primary hover:bg-primary/90 text-white px-4 py-2.5 rounded-xl font-medium transition-all shadow-sm shadow-primary/20 whitespace-nowrap disabled:opacity-50"
          >
            {isUploading ? (
              <><div className="w-4 h-4 rounded-full border-2 border-white border-t-transparent animate-spin" /> Đang tải lên...</>
            ) : (
              <><UploadCloud size={18} /> Upload Tài liệu</>
            )}
          </button>
        </div>
      </div>

      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-lg font-bold flex items-center gap-2">
          <FileText size={20} className="text-blue-500" /> Danh sách Tài liệu ({(project.documents || []).length})
        </h2>
      </div>

      <div className="bg-white dark:bg-slate-900 border border-border/50 rounded-2xl overflow-hidden shadow-sm">
        {(project.documents && project.documents.length > 0) ? (
          <div className="divide-y divide-border/50">
            {project.documents.map((doc, idx) => (
              <motion.div 
                key={doc.id}
                initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: idx * 0.05 }}
                className="flex items-center justify-between p-4 hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors"
              >
                <div className="flex items-center gap-4">
                  <div className="w-10 h-10 rounded-lg bg-blue-500/10 text-blue-500 flex items-center justify-center">
                    <FileText size={20} />
                  </div>
                  <div>
                    <h4 className="font-semibold text-sm mb-0.5">{doc.filename}</h4>
                    <div className="flex items-center gap-3 text-xs text-muted-foreground">
                      <span>{doc.size}</span>
                      <span>•</span>
                      <span>{format(new Date(doc.uploaded_at), 'dd/MM/yyyy HH:mm')}</span>
                      <span>•</span>
                      <span className="flex items-center gap-1 text-success">
                        <CheckCircle2 size={12} /> Đã nhúng (Embedded)
                      </span>
                    </div>
                  </div>
                </div>
                <button 
                  onClick={() => handleDeleteDoc(doc.id)}
                  className="p-2 text-muted-foreground hover:text-danger hover:bg-danger/10 rounded-lg transition-colors"
                  title="Xoá tài liệu"
                >
                  <Trash2 size={18} />
                </button>
              </motion.div>
            ))}
          </div>
        ) : (
          <div className="p-12 text-center text-muted-foreground">
            <FileText size={40} className="mx-auto mb-3 opacity-20" />
            <p>Chưa có tài liệu nào trong Project này.</p>
          </div>
        )}
      </div>
    </div>
  );
}
