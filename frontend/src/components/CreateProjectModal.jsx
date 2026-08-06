import React, { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { X, FolderPlus } from 'lucide-react';
import api from '../lib/api';

export default function CreateProjectModal({ isOpen, onClose, onCreate }) {
  const [formData, setFormData] = useState({
    name: '',
    domain: 'agriculture',
    description: ''
  });

  const [isSubmitting, setIsSubmitting] = useState(false);

  if (!isOpen) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setIsSubmitting(true);
    try {
      // Dùng tag là mảng, backend yêu cầu mảng
      const payload = {
        ...formData,
        tags: [formData.domain]
      };
      const newProject = await api.post('/knowledge/projects', payload);
      onCreate(newProject);
      setFormData({ name: '', domain: 'agriculture', description: '' });
    } catch (error) {
      alert(error.message || 'Lỗi tạo dự án');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <AnimatePresence>
      <motion.div 
        initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
        className="fixed inset-0 bg-black/40 backdrop-blur-sm z-50 flex items-center justify-center p-4"
        onClick={onClose}
      >
        <motion.div 
          initial={{ scale: 0.95, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} exit={{ scale: 0.95, opacity: 0 }}
          className="glass-card w-full max-w-md overflow-hidden bg-white dark:bg-slate-900 border border-border" 
          onClick={e => e.stopPropagation()}
        >
          <div className="flex items-center justify-between p-4 border-b border-border/50 bg-slate-50 dark:bg-slate-800/50">
            <h2 className="font-bold text-lg flex items-center gap-2"><FolderPlus size={20} className="text-primary" /> Tạo Project mới</h2>
            <button className="p-1.5 rounded-md hover:bg-slate-200 dark:hover:bg-slate-700 text-muted-foreground transition-colors" onClick={onClose}>
              <X size={18} />
            </button>
          </div>
          
          <form onSubmit={handleSubmit} className="p-6 space-y-4">
            <div>
              <label className="block text-sm font-medium mb-1">Tên Project <span className="text-danger">*</span></label>
              <input 
                type="text" 
                required
                className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary focus:ring-1 focus:ring-primary transition-all"
                placeholder="VD: Kỹ thuật thâm canh dứa MD2 GlobalGAP"
                value={formData.name}
                onChange={e => setFormData({...formData, name: e.target.value})}
              />
            </div>
            
            <div>
              <label className="block text-sm font-medium mb-1">Lĩnh vực (Domain)</label>
              <select 
                className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary focus:ring-1 focus:ring-primary transition-all"
                value={formData.domain}
                onChange={e => setFormData({...formData, domain: e.target.value})}
              >
                <option value="agriculture">Nông nghiệp</option>
                <option value="hydroponics">Thuỷ canh</option>
                <option value="equipment">Thiết bị & Máy móc</option>
                <option value="other">Khác</option>
              </select>
            </div>
            
            <div>
              <label className="block text-sm font-medium mb-1">Mô tả</label>
              <textarea 
                className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary focus:ring-1 focus:ring-primary transition-all min-h-[80px]"
                placeholder="Mô tả ngắn gọn về project..."
                value={formData.description}
                onChange={e => setFormData({...formData, description: e.target.value})}
              />
            </div>
            
            <div className="pt-4 flex justify-end gap-2">
              <button type="button" onClick={onClose} disabled={isSubmitting} className="px-4 py-2 text-sm font-medium text-foreground hover:bg-slate-100 dark:hover:bg-slate-800 rounded-lg transition-colors disabled:opacity-50">
                Huỷ
              </button>
              <button type="submit" disabled={isSubmitting} className="px-4 py-2 text-sm font-medium text-white bg-primary hover:bg-primary/90 rounded-lg transition-colors shadow-sm disabled:opacity-50">
                {isSubmitting ? 'Đang tạo...' : 'Tạo Project'}
              </button>
            </div>
          </form>
        </motion.div>
      </motion.div>
    </AnimatePresence>
  );
}
