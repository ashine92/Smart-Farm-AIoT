import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { X, Save, Server, Radio } from 'lucide-react';

export default function DeviceFormModal({ isOpen, onClose, onSave, initialData }) {
  const [formData, setFormData] = useState({
    name: '',
    device_type: 'sensor',
    protocol: 'MQTT',
    zone: 'Zone A',
    thingsboard_id: '',
    thingsboard_access_token: ''
  });

  useEffect(() => {
    if (initialData) {
      setFormData({
        ...initialData,
        protocol: initialData.metadata?.protocol || 'MQTT',
        zone: initialData.metadata?.zone || 'Zone A',
        thingsboard_id: initialData.metadata?.thingsboard_id || '',
        thingsboard_access_token: initialData.metadata?.thingsboard_access_token || ''
      });
    } else {
      setFormData({
        name: '',
        device_type: 'sensor_node',
        protocol: 'MQTT',
        zone: 'Zone A',
        thingsboard_id: '',
        thingsboard_access_token: ''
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
            <h2 className="font-bold text-lg">{initialData ? 'Edit Device' : 'Add New Device'}</h2>
            <button className="p-1.5 rounded-md hover:bg-slate-200 dark:hover:bg-slate-700 transition-colors" onClick={onClose}>
              <X size={18} />
            </button>
          </div>
          
          {/* Body */}
          <div className="p-6 overflow-y-auto space-y-6">
            <div className="space-y-4">
              <h3 className="text-sm font-semibold text-primary uppercase tracking-wider flex items-center gap-2">
                <Server size={14} /> General Info
              </h3>
              <div className="grid grid-cols-1 gap-4">
                <div>
                  <label className="block text-xs font-medium text-muted-foreground mb-1">Tên hiển thị</label>
                  <input 
                    type="text" 
                    value={formData.name} onChange={e => setFormData({...formData, name: e.target.value})}
                    className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                    placeholder="Sẽ tự lấy từ ThingsBoard nếu để trống"
                  />
                </div>
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-medium text-muted-foreground mb-1">Device Type</label>
                    <select 
                      value={formData.device_type} onChange={e => setFormData({...formData, device_type: e.target.value})}
                      className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                    >
                      <option value="sensor_node">Sensor Node</option>
                      <option value="actuator">Actuator / Pump</option>
                      <option value="camera">Camera</option>
                      <option value="gateway">Gateway</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-muted-foreground mb-1">Zone</label>
                    <select 
                      value={formData.zone} onChange={e => setFormData({...formData, zone: e.target.value})}
                      className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                    >
                      <option>Zone A</option>
                      <option>Zone B</option>
                      <option>Zone C</option>
                    </select>
                  </div>
                </div>
              </div>
            </div>

            <div className="space-y-4 pt-4 border-t border-border/50">
              <h3 className="text-sm font-semibold text-primary uppercase tracking-wider flex items-center gap-2">
                <Radio size={14} /> Communication
              </h3>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-muted-foreground mb-1">Protocol</label>
                  <select 
                    value={formData.protocol} onChange={e => setFormData({...formData, protocol: e.target.value})}
                    className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                  >
                    <option>MQTT</option>
                    <option>HTTP</option>
                    <option>LoRaWAN</option>
                    <option>Modbus</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-muted-foreground mb-1">ThingsBoard Device ID</label>
                  <input
                    type="text"
                    value={formData.thingsboard_id}
                    onChange={e => setFormData({...formData, thingsboard_id: e.target.value})}
                    className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                    placeholder="UUID của device"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-muted-foreground mb-1">ThingsBoard Access Token</label>
                <input
                  type="password"
                  value={formData.thingsboard_access_token}
                  onChange={e => setFormData({...formData, thingsboard_access_token: e.target.value})}
                  className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                  placeholder="Access token của device"
                />
              </div>
            </div>
            
            <div className="pt-4 border-t border-border/50 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-semibold">Active Status</h3>
                <p className="text-xs text-muted-foreground">Is the device currently active in the system?</p>
              </div>
              <div 
                className={`w-10 h-6 rounded-full p-1 cursor-pointer transition-colors relative shadow-inner ${formData.is_active ? 'bg-primary' : 'bg-slate-300 dark:bg-slate-700'}`}
                onClick={() => setFormData({...formData, is_active: !formData.is_active})}
              >
                <div className={`w-4 h-4 rounded-full bg-white shadow-sm transition-transform absolute top-1 ${formData.is_active ? 'translate-x-4' : 'translate-x-0'}`} />
              </div>
            </div>
          </div>
          
          {/* Footer */}
          <div className="p-4 bg-slate-50 dark:bg-slate-800/50 border-t border-border flex justify-end gap-3 mt-auto">
            <button onClick={onClose} className="px-4 py-2 text-sm font-medium hover:bg-slate-200 dark:hover:bg-slate-700 rounded-lg transition-colors">
              Cancel
            </button>
            <button 
              className="px-4 py-2 bg-primary text-primary-foreground text-sm font-medium rounded-lg hover:bg-primary/90 flex items-center gap-2 transition-colors"
              onClick={() => {
                const payload = {
                  name: formData.name || formData.thingsboard_id,
                  device_type: formData.device_type,
                  thingsboard_id: formData.thingsboard_id,
                  thingsboard_access_token: formData.thingsboard_access_token,
                  metadata: {
                    protocol: formData.protocol,
                    zone: formData.zone,
                    thingsboard_id: formData.thingsboard_id,
                    thingsboard_access_token: formData.thingsboard_access_token
                  }
                };
                onSave(payload);
                onClose();
              }}
              disabled={!formData.thingsboard_id || !formData.thingsboard_access_token}
            >
              <Save size={16} /> Save Device
            </button>
          </div>
        </motion.div>
      </motion.div>
    </AnimatePresence>
  );
}
