import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { X, Save, Package } from 'lucide-react';

export default function BatchFormModal({ isOpen, onClose, onSave, initialData }) {
  const [formData, setFormData] = useState({
    batch_code: '',
    name: '',
    crop: '',
    farm: 'Main Farm',
    harvest_date: '',
    status: 'Growing'
  });

  useEffect(() => {
    if (initialData) {
      setFormData(initialData);
    } else {
      setFormData({
        batch_code: `B-${Math.random().toString(36).substr(2, 6).toUpperCase()}`,
        name: '',
        crop: '',
        farm: 'Main Farm',
        harvest_date: new Date().toISOString().split('T')[0],
        status: 'Growing'
      });
    }
  }, [initialData, isOpen]);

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
            <h2 className="font-bold text-lg">{initialData ? 'Edit Batch' : 'Create New Batch'}</h2>
            <button className="p-1.5 rounded-md hover:bg-slate-200 dark:hover:bg-slate-700 transition-colors" onClick={onClose}>
              <X size={18} />
            </button>
          </div>
          
          {/* Body */}
          <div className="p-6 overflow-y-auto space-y-6">
            <div className="space-y-4">
              <h3 className="text-sm font-semibold text-primary uppercase tracking-wider flex items-center gap-2">
                <Package size={14} /> Batch Info
              </h3>
              <div className="grid grid-cols-1 gap-4">
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-medium text-muted-foreground mb-1">Batch Code</label>
                    <input 
                      type="text" 
                      value={formData.batch_code} onChange={e => setFormData({...formData, batch_code: e.target.value})}
                      className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary uppercase"
                      placeholder="e.g. L01"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-muted-foreground mb-1">Status</label>
                    <select 
                      value={formData.status} onChange={e => setFormData({...formData, status: e.target.value})}
                      className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                    >
                      <option>Seeding</option>
                      <option>Growing</option>
                      <option>Harvesting</option>
                      <option>Packaging</option>
                      <option>Shipping</option>
                      <option>Delivered</option>
                    </select>
                  </div>
                </div>
                
                <div>
                  <label className="block text-xs font-medium text-muted-foreground mb-1">Batch Name</label>
                  <input 
                    type="text" 
                    value={formData.name} onChange={e => setFormData({...formData, name: e.target.value})}
                    className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                    placeholder="e.g. Dứa MD2 Vụ Mùa 2026"
                  />
                </div>

                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-medium text-muted-foreground mb-1">Crop Type</label>
                    <input 
                      type="text" 
                      value={formData.crop} onChange={e => setFormData({...formData, crop: e.target.value})}
                      className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                      placeholder="e.g. Dứa MD2 (Pineapple)"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-muted-foreground mb-1">Estimated Harvest Date</label>
                    <input 
                      type="date" 
                      value={formData.harvest_date} onChange={e => setFormData({...formData, harvest_date: e.target.value})}
                      className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                    />
                  </div>
                </div>
              </div>
            </div>
          </div>
          
          {/* Footer */}
          <div className="p-4 bg-slate-50 dark:bg-slate-800/50 border-t border-border flex justify-end gap-3 mt-auto">
            <button onClick={onClose} className="px-4 py-2 text-sm font-medium hover:bg-slate-200 dark:hover:bg-slate-700 rounded-lg transition-colors">
              Cancel
            </button>
            <button 
              onClick={() => {
                // Ensure standard timeline events exist if new
                const defaultTimeline = formData.timeline_events || [
                  { id: 1, step: 'Created', description: 'Batch initialized', event_date: new Date().toISOString(), is_completed: true, icon_type: 'Sprout' }
                ];
                onSave({ ...formData, created_date: formData.created_date || new Date().toISOString(), timeline_events: defaultTimeline });
                onClose();
              }}
              className="bg-primary hover:bg-primary-hover text-white px-4 py-2 rounded-lg text-sm font-medium shadow-sm transition-colors flex items-center gap-2"
              disabled={!formData.name || !formData.batch_code}
            >
              <Save size={16} /> {initialData ? 'Update Batch' : 'Create Batch'}
            </button>
          </div>
        </motion.div>
      </motion.div>
    </AnimatePresence>
  );
}
