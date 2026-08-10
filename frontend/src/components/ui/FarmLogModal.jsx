import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { X, Save, ClipboardList } from 'lucide-react';

export default function FarmLogModal({ isOpen, onClose, onSave, batchId }) {
  const [formData, setFormData] = useState({
    activity_type: 'watering',
    description: '',
    resource_used: '',
    quantity: '',
    unit: 'L'
  });

  useEffect(() => {
    if (isOpen) {
      setFormData({
        activity_type: 'watering',
        description: '',
        resource_used: '',
        quantity: '',
        unit: 'L'
      });
    }
  }, [isOpen]);

  if (!isOpen) return null;

  return (
    <AnimatePresence>
      <motion.div 
        initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
        className="fixed inset-0 bg-black/50 backdrop-blur-sm z-50 flex items-center justify-center p-4"
        onClick={onClose}
      >
        <motion.div 
          initial={{ scale: 0.95, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} exit={{ scale: 0.95, opacity: 0 }}
          className="glass-card w-full max-w-lg bg-white dark:bg-slate-900 border border-border shadow-xl rounded-xl overflow-hidden flex flex-col max-h-[90vh]" 
          onClick={e => e.stopPropagation()}
        >
          {/* Header */}
          <div className="flex items-center justify-between p-4 border-b border-border bg-slate-50 dark:bg-slate-800/50">
            <h2 className="font-bold text-lg">Ghi Nhật ký Hoạt động</h2>
            <button className="p-1.5 rounded-md hover:bg-slate-200 dark:hover:bg-slate-700 transition-colors" onClick={onClose}>
              <X size={18} />
            </button>
          </div>
          
          {/* Body */}
          <div className="p-6 overflow-y-auto space-y-6">
            <div className="space-y-4">
              <h3 className="text-sm font-semibold text-primary uppercase tracking-wider flex items-center gap-2">
                <ClipboardList size={14} /> Thông tin Nhật ký
              </h3>
              
              <div className="grid grid-cols-1 gap-4">
                <div>
                  <label className="block text-xs font-medium text-muted-foreground mb-1">Loại Hoạt động</label>
                  <select 
                    value={formData.activity_type} onChange={e => setFormData({...formData, activity_type: e.target.value})}
                    className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                  >
                    <option value="watering">Tưới nước (Watering)</option>
                    <option value="fertilizing">Bón phân (Fertilizing)</option>
                    <option value="pest_treatment">Phòng sâu bệnh (Pest Treatment)</option>
                    <option value="planting">Gieo trồng (Planting)</option>
                    <option value="harvesting">Thu hoạch (Harvesting)</option>
                    <option value="observation">Theo dõi (Observation)</option>
                    <option value="maintenance">Bảo trì (Maintenance)</option>
                  </select>
                </div>
                
                <div>
                  <label className="block text-xs font-medium text-muted-foreground mb-1">Mô tả chi tiết</label>
                  <textarea 
                    value={formData.description} onChange={e => setFormData({...formData, description: e.target.value})}
                    className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                    placeholder="VD: Tưới nước buổi sáng"
                    rows={3}
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-muted-foreground mb-1">Tài nguyên sử dụng (Không bắt buộc)</label>
                  <input 
                    type="text" 
                    value={formData.resource_used} onChange={e => setFormData({...formData, resource_used: e.target.value})}
                    className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                    placeholder="VD: Phân NPK, Thuốc trừ sâu, Nước..."
                  />
                </div>

                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-medium text-muted-foreground mb-1">Số lượng</label>
                    <input 
                      type="number" 
                      value={formData.quantity} onChange={e => setFormData({...formData, quantity: e.target.value})}
                      className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                      placeholder="VD: 50"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-muted-foreground mb-1">Đơn vị</label>
                    <input 
                      type="text" 
                      value={formData.unit} onChange={e => setFormData({...formData, unit: e.target.value})}
                      className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                      placeholder="VD: L, kg, ml..."
                    />
                  </div>
                </div>
              </div>
            </div>
          </div>
          
          {/* Footer */}
          <div className="p-4 bg-slate-50 dark:bg-slate-800/50 border-t border-border flex justify-end gap-3 mt-auto">
            <button onClick={onClose} className="px-4 py-2 text-sm font-medium hover:bg-slate-200 dark:hover:bg-slate-700 rounded-lg transition-colors">
              Hủy
            </button>
            <button 
              onClick={() => {
                const payload = {
                  activity_type: formData.activity_type,
                  description: formData.description.trim(),
                  metadata: {
                    resource_used: formData.resource_used || null,
                    quantity: formData.quantity ? parseFloat(formData.quantity) : null,
                    unit: formData.unit || null,
                    batch_id: batchId
                  }
                };
                onSave(payload);
              }}
              className="bg-primary hover:bg-primary-hover text-white px-4 py-2 rounded-lg text-sm font-medium shadow-sm transition-colors flex items-center gap-2 disabled:opacity-50"
              disabled={!formData.activity_type || formData.description.trim().length === 0}
            >
              <Save size={16} /> Lưu Nhật ký
            </button>
          </div>
        </motion.div>
      </motion.div>
    </AnimatePresence>
  );
}
