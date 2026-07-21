import React, { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { Database, Plus, FolderOpen, FileText, ChevronRight } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import CreateProjectModal from '../components/CreateProjectModal';
import { format } from 'date-fns';
import api from '../lib/api';

const DOMAIN_LABELS = {
  agriculture: 'Nông nghiệp',
  hydroponics: 'Thuỷ canh',
  equipment: 'Thiết bị & Máy móc',
  other: 'Khác'
};

export default function KnowledgeBase() {
  const [projects, setProjects] = useState([]);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const navigate = useNavigate();

  const fetchProjects = async () => {
    try {
      const data = await api.get('/knowledge/projects');
      setProjects(data || []);
    } catch (error) {
      console.error('Lỗi tải danh sách dự án:', error);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchProjects();
  }, []);

  const handleCreateProject = (newProject) => {
    setProjects([newProject, ...projects]);
    setIsModalOpen(false);
  };

  return (
    <div className="max-w-6xl mx-auto pb-12">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-8">
        <motion.div initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }}>
          <h1 className="text-3xl font-bold flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-purple-500/10 text-purple-500 flex items-center justify-center">
              <Database size={24} />
            </div>
            Knowledge Base
          </h1>
          <p className="text-muted-foreground mt-2">Quản lý tài liệu và kiến thức (RAG) cho AI Assistant.</p>
        </motion.div>
        
        <motion.button 
          initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }}
          className="flex items-center gap-2 bg-primary hover:bg-primary/90 text-white px-4 py-2.5 rounded-xl font-medium transition-all shadow-sm shadow-primary/20"
          onClick={() => setIsModalOpen(true)}
        >
          <Plus size={18} /> Tạo Project mới
        </motion.button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {isLoading ? (
          <div className="col-span-full py-12 text-center text-muted-foreground">
            Đang tải dữ liệu...
          </div>
        ) : projects.map((project, index) => (
          <motion.div
            key={project.id}
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: index * 0.1 }}
            className="glass-card rounded-2xl border border-border/50 hover:border-primary/50 transition-all hover:shadow-lg bg-white dark:bg-slate-800/50 cursor-pointer group flex flex-col"
            onClick={() => navigate(`/knowledge/${project.id}`, { state: { project } })}
          >
            <div className="p-5 flex-1">
              <div className="flex justify-between items-start mb-3">
                <div className="w-10 h-10 rounded-lg bg-slate-100 dark:bg-slate-800 flex items-center justify-center text-muted-foreground group-hover:text-primary group-hover:bg-primary/10 transition-colors">
                  <FolderOpen size={20} />
                </div>
                <span className="text-xs font-medium bg-slate-100 dark:bg-slate-800 text-muted-foreground px-2 py-1 rounded-md">
                  {DOMAIN_LABELS[project.domain] || project.domain}
                </span>
              </div>
              <h3 className="font-bold text-lg mb-2 line-clamp-1 group-hover:text-primary transition-colors">{project.name}</h3>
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
        ))}
      </div>

      {!isLoading && projects.length === 0 && (
        <div className="text-center py-20 bg-slate-50 dark:bg-slate-800/30 rounded-2xl border border-dashed border-border">
          <FolderOpen size={48} className="mx-auto text-muted-foreground/50 mb-4" />
          <h3 className="text-lg font-bold mb-1">Chưa có Project nào</h3>
          <p className="text-sm text-muted-foreground mb-4">Hãy tạo project đầu tiên để bắt đầu lưu trữ kiến thức.</p>
          <button 
            className="text-primary font-medium hover:underline"
            onClick={() => setIsModalOpen(true)}
          >
            + Tạo Project mới
          </button>
        </div>
      )}

      <CreateProjectModal 
        isOpen={isModalOpen} 
        onClose={() => setIsModalOpen(false)} 
        onCreate={handleCreateProject}
      />
    </div>
  );
}
