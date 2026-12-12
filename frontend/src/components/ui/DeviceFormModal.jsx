import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { X, Save, Server, Radio, MapPin, CheckCircle2, AlertTriangle, RefreshCw, Activity } from 'lucide-react';
import api from '../../lib/api';
import toast from 'react-hot-toast';
import { deviceMetadataForSave, deviceControlProfile } from '../../lib/deviceControlConfig';

export default function DeviceFormModal({ isOpen, onClose, onSave, initialData, farms = [], currentFarmId = '' }) {
  const [formData, setFormData] = useState({
    name: '',
    device_type: 'sensor_node',
    protocol: 'MQTT',
    farm_id: '',
    thingsboard_id: '',
    thingsboard_access_token: '',
  });

  const [availableFarms, setAvailableFarms] = useState([]);
  const [tbStatus, setTbStatus] = useState({
    checked: false,
    loading: false,
    online: false,
    lastSeen: null,
    error: null,
  });
  const [validationError, setValidationError] = useState('');
  const [controlProfile, setControlProfile] = useState('keep');
  const [saving, setSaving] = useState(false);

  // Fetch or set available farms
  useEffect(() => {
    if (farms && farms.length > 0) {
      setAvailableFarms(farms);
    } else if (isOpen) {
      api.get('/farms?limit=100')
        .then(res => {
          const farmList = res.data || [];
          setAvailableFarms(farmList);
        })
        .catch(err => {
          console.error('Không thể lấy danh sách trang trại:', err);
        });
    }
  }, [farms, isOpen]);

  // Sync initialData or set defaults
  useEffect(() => {
    setValidationError('');
    setControlProfile(deviceControlProfile(initialData?.metadata));
    setTbStatus({
      checked: false,
      loading: false,
      online: false,
      lastSeen: null,
      error: null,
    });

    if (initialData) {
      const selectedFarm = initialData.farm_id || initialData.metadata?.farm_id || currentFarmId || (availableFarms[0]?.id || '');
      setFormData({
        name: initialData.name || '',
        device_type: initialData.device_type || 'sensor_node',
        protocol: initialData.metadata?.protocol || 'MQTT',
        farm_id: selectedFarm,
        thingsboard_id: initialData.metadata?.thingsboard_id || '',
        thingsboard_access_token: initialData.metadata?.thingsboard_access_token || '',
      });
      if (initialData.status) {
        setTbStatus(prev => ({
          ...prev,
          checked: true,
          online: initialData.status === 'online',
        }));
      }
    } else {
      const defaultFarm = currentFarmId || (availableFarms[0]?.id || '');
      setFormData({
        name: '',
        device_type: 'sensor_node',
        protocol: 'MQTT',
        farm_id: defaultFarm,
        thingsboard_id: '',
        thingsboard_access_token: '',
      });
    }
  }, [initialData, isOpen, currentFarmId]);

  useEffect(() => {
    if (isOpen && availableFarms.length) setFormData(previous => previous.farm_id ? previous : {...previous,farm_id:currentFarmId || availableFarms[0].id});
  }, [availableFarms,isOpen,currentFarmId]);

  if (!isOpen) return null;

  // Check connection to ThingsBoard (token validity & online status only)
  const handleCheckThingsBoard = async () => {
    if (!formData.thingsboard_id.trim() || !formData.thingsboard_access_token.trim()) {
      toast.error('Vui lòng nhập ThingsBoard Device ID và Access Token trước!');
      return;
    }

    setTbStatus(prev => ({ ...prev, loading: true, error: null }));
    setValidationError('');

    try {
      const response = await api.post('/devices/thingsboard/lookup', {
        device_id: formData.thingsboard_id.trim(),
        access_token: formData.thingsboard_access_token.trim(),
      });

      const tbData = response?.data;
      const isOnline = Boolean(tbData?.online);

      setTbStatus({
        checked: true,
        verified: true,
        loading: false,
        online: isOnline,
        lastSeen: tbData?.last_seen || null,
        error: null,
      });

      toast.success(`Kết nối ThingsBoard thành công! (Trạng thái: ${isOnline ? 'Online' : 'Offline'})`);
    } catch (err) {
      const errMsg = err?.response?.data?.message || err?.response?.data?.detail || err.message || 'Không thể kiểm tra ThingsBoard';
      setTbStatus({
        checked: true,
        loading: false,
        online: false,
        lastSeen: null,
        error: errMsg,
      });
      toast.error(errMsg);
    }
  };

  const handleSubmit = async () => {
    if (saving) return;
    setValidationError('');

    // Bắt buộc nhập tên hiển thị thủ công từ đầu
    if (!formData.name.trim()) {
      setValidationError('Tên hiển thị là bắt buộc. Vui lòng nhập tên cho thiết bị!');
      toast.error('Vui lòng nhập Tên hiển thị!');
      return;
    }

    if (!formData.thingsboard_id.trim()) {
      setValidationError('Vui lòng nhập ThingsBoard Device ID.');
      toast.error('Vui lòng nhập ThingsBoard Device ID.');
      return;
    }

    if (!formData.thingsboard_access_token.trim()) {
      setValidationError('Vui lòng nhập ThingsBoard Access Token.');
      toast.error('Vui lòng nhập ThingsBoard Access Token.');
      return;
    }

    if (!formData.farm_id) {
      setValidationError('Vui lòng chọn Farm (Trang trại) cho thiết bị.');
      toast.error('Vui lòng chọn Farm (Trang trại).');
      return;
    }

    const payload = {
      name: formData.name.trim(),
      device_type: formData.device_type,
      farm_id: formData.farm_id,
      status: tbStatus.online ? 'online' : 'offline',
      is_active: Boolean(tbStatus.online),
      thingsboard_id: formData.thingsboard_id.trim(),
      thingsboard_access_token: formData.thingsboard_access_token.trim(),
      metadata: deviceMetadataForSave(initialData?.metadata, {
        protocol: formData.protocol,
        farm_id: formData.farm_id,
        thingsboard_id: formData.thingsboard_id.trim(),
        thingsboard_access_token: formData.thingsboard_access_token.trim(),
        thingsboard_online: tbStatus.online,
        last_seen: tbStatus.lastSeen,
      }, controlProfile),
    };

    setSaving(true);
    try {
      await onSave(payload, tbStatus);
      onClose();
    } catch (error) {
      setValidationError(error?.response?.data?.detail || error.message || 'Không lưu được thiết bị.');
    } finally { setSaving(false); }
  };

  return (
    <AnimatePresence>
      <motion.div 
        initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
        className="fixed inset-0 bg-black/60 backdrop-blur-sm z-50 flex items-center justify-center p-4"
        onClick={onClose}
      >
        <motion.div 
          initial={{ scale: 0.95, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} exit={{ scale: 0.95, opacity: 0 }}
          className="glass-card w-full max-w-lg bg-white dark:bg-slate-900 border border-border shadow-2xl rounded-2xl overflow-hidden flex flex-col max-h-[92vh]" 
          onClick={e => e.stopPropagation()}
        >
          {/* Header */}
          <div className="flex items-center justify-between p-4 px-6 border-b border-border bg-slate-50 dark:bg-slate-800/50">
            <div>
              <h2 className="font-bold text-lg">{initialData ? 'Chỉnh sửa Thiết Bị' : 'Thêm Thiết Bị Mới'}</h2>
              <p className="text-xs text-muted-foreground mt-0.5">Nhập thông tin thiết bị và cấu hình kết nối ThingsBoard</p>
            </div>
            <button className="p-1.5 rounded-lg hover:bg-slate-200 dark:hover:bg-slate-700 transition-colors" onClick={onClose}>
              <X size={18} />
            </button>
          </div>
          
          {/* Body */}
          <div className="p-6 overflow-y-auto space-y-5">
            
            {/* General Info Section */}
            <div className="space-y-4">
              <h3 className="text-xs font-semibold text-primary flex items-center gap-2">
                <Server size={14} /> Thông tin chung
              </h3>

              {/* Tên hiển thị (Bắt buộc nhập thủ công từ đầu) */}
              <div>
                <label className="block text-xs font-medium text-foreground mb-1">
                  Tên hiển thị <span className="text-danger">*</span>
                </label>
                <input 
                  type="text" 
                  value={formData.name} 
                  onChange={e => {
                    setFormData({ ...formData, name: e.target.value });
                    setValidationError('');
                  }}
                  className={`w-full bg-slate-50 dark:bg-slate-800 border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary ${
                    validationError && !formData.name.trim() ? 'border-danger focus:ring-danger' : 'border-border'
                  }`}
                  placeholder="Nhập tên thiết bị (ví dụ: Cảm biến độ ẩm Lô Dứa A1, Máy bơm 1...)"
                />
                {validationError && !formData.name.trim() && (
                  <p className="text-xs text-danger mt-1 flex items-center gap-1">
                    <AlertTriangle size={12} /> {validationError}
                  </p>
                )}
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {/* Device Type */}
                <div>
                  <label className="block text-xs font-medium text-foreground mb-1">
                    Loại thiết bị <span className="text-danger">*</span>
                  </label>
                  <select 
                    value={formData.device_type} 
                    onChange={e => setFormData({ ...formData, device_type: e.target.value })}
                    className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                  >
                    <option value="sensor_node">Sensor Node (Cảm biến)</option>
                    <option value="actuator">Actuator / Pump (Máy bơm / Van)</option>
                    <option value="camera">Camera Vườn Dứa</option>
                    <option value="gateway">Gateway Cận Biên</option>
                  </select>
                </div>

                {/* Farm selection */}
                <div>
                  <label className="block text-xs font-medium text-foreground mb-1 flex items-center gap-1">
                    <MapPin size={12} className="text-primary" /> Farm (Trang trại) <span className="text-danger">*</span>
                  </label>
                  <select 
                    value={formData.farm_id} 
                    onChange={e => setFormData({ ...formData, farm_id: e.target.value })}
                    className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                  >
                    {availableFarms.length === 0 ? (
                      <option value="">Không có trang trại được phân quyền</option>
                    ) : (
                      availableFarms.map(f => (
                        <option key={f.id} value={f.id}>
                          {f.name} {f.location ? `(${f.location})` : ''}
                        </option>
                      ))
                    )}
                  </select>
                  <p className="text-[10px] text-muted-foreground mt-0.5">
                    Lấy trực tiếp từ các trang trại tài khoản có quyền truy cập
                  </p>
                </div>
              </div>
            </div>

            <div className="space-y-2 pt-4 border-t border-border/50">
              <label htmlFor="pump-control-profile" className="block text-sm font-semibold">Điều khiển bơm</label>
              <select id="pump-control-profile" value={controlProfile} onChange={e => setControlProfile(e.target.value)} className="w-full border border-border rounded-lg px-3 py-2 bg-background text-sm">
                <option value="keep">Giữ cấu hình điều khiển hiện tại</option>
                <option value="stm32_pump_boolean_v1">Đã xác minh trạm dùng contract bơm STM32 boolean v1</option>
                <option value="none">Gỡ khai báo điều khiển bơm (giữ telemetry)</option>
              </select>
              <p className="text-xs text-muted-foreground">Chỉ chọn sau khi xác minh đúng trạm, ThingsBoard ID và firmware. Profile này hỗ trợ bật/tắt, chưa bảo đảm tự dừng theo phút. Có telemetry không đồng nghĩa có điều khiển. Lưu cấu hình không gửi lệnh.</p>
            </div>
            {/* Communication & ThingsBoard Section */}
            <div className="space-y-4 pt-4 border-t border-border/50">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold text-primary flex items-center gap-2">
                  <Radio size={14} /> Kết nối ThingsBoard
                </h3>
                <button
                  type="button"
                  onClick={handleCheckThingsBoard}
                  disabled={tbStatus.loading || !formData.thingsboard_id.trim() || !formData.thingsboard_access_token.trim()}
                  className="px-3 py-1 text-xs font-medium bg-primary/10 text-primary border border-primary/20 rounded-lg hover:bg-primary/20 disabled:opacity-40 disabled:cursor-not-allowed flex items-center gap-1.5 transition-colors"
                >
                  <RefreshCw size={12} className={tbStatus.loading ? 'motion-safe:animate-spin' : ''} />
                  {tbStatus.loading ? 'Đang kiểm tra...' : 'Kiểm tra kết nối'}
                </button>
              </div>

              <div>
                <label className="block text-xs font-medium text-foreground mb-1">
                  ThingsBoard Device ID <span className="text-danger">*</span>
                </label>
                <input
                  type="text"
                  value={formData.thingsboard_id}
                  onChange={e => {
                    setFormData({ ...formData, thingsboard_id: e.target.value });
                    setTbStatus(prev => ({ ...prev, checked: false }));
                  }}
                  className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary font-mono text-xs"
                  placeholder="UUID thiết bị từ ThingsBoard"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-foreground mb-1">
                  ThingsBoard Access Token <span className="text-danger">*</span>
                </label>
                <input
                  type="password"
                  value={formData.thingsboard_access_token}
                  onChange={e => {
                    setFormData({ ...formData, thingsboard_access_token: e.target.value });
                    setTbStatus(prev => ({ ...prev, checked: false }));
                  }}
                  className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary font-mono text-xs"
                  placeholder="Mã Access Token của thiết bị"
                />
              </div>

              {/* ThingsBoard Verification Feedback */}
              {tbStatus.checked && (
                <div className={`p-3 rounded-lg text-xs border flex items-start gap-2 ${
                  tbStatus.error 
                    ? 'bg-danger/10 border-danger/20 text-danger' 
                    : 'bg-emerald-500/10 border-emerald-500/20 text-emerald-600 dark:text-emerald-400'
                }`}>
                  {tbStatus.error ? (
                    <AlertTriangle size={15} className="shrink-0 mt-0.5" />
                  ) : (
                    <CheckCircle2 size={15} className="shrink-0 mt-0.5" />
                  )}
                  <div>
                    {tbStatus.error ? (
                      <span>{tbStatus.error}</span>
                    ) : (
                      <span>
                        {tbStatus.verified ? 'Xác thực Access Token thành công! ' : 'Trạng thái đã lưu; chưa kiểm tra token trong lần mở này. '}Trạng thái cảm biến: <strong>{tbStatus.online ? 'Online' : 'Offline'}</strong>.
                      </span>
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Active Status (Read-Only, Inferred from ThingsBoard) */}
            <div className="pt-4 border-t border-border/50">
              <div className="bg-slate-50 dark:bg-slate-800/60 p-4 rounded-xl border border-border/60 flex items-center justify-between">
                <div>
                  <div className="flex items-center gap-1.5 font-semibold text-xs text-foreground">
                    <Activity size={14} className="text-primary" /> Trạng thái hoạt động (Active Status)
                  </div>
                  <p className="text-[11px] text-muted-foreground mt-0.5">
                    Đồng bộ tự động từ ThingsBoard qua tín hiệu cảm biến (người dùng không chỉnh sửa thủ công).
                  </p>
                </div>
                
                <div>
                  {tbStatus.checked ? (
                    tbStatus.online ? (
                      <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-emerald-500/10 text-emerald-500 border border-emerald-500/20 shadow-sm">
                        <span className="w-2 h-2 rounded-full bg-emerald-500 motion-safe:animate-pulse" /> Online
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-slate-500/10 text-slate-400 border border-slate-500/20 shadow-sm">
                        <span className="w-2 h-2 rounded-full bg-slate-400" /> Offline
                      </span>
                    )
                  ) : (
                    <span className="inline-flex items-center gap-1 px-3 py-1 rounded-full text-xs font-medium bg-blue-500/10 text-blue-400 border border-blue-500/20">
                      Tự động xác định
                    </span>
                  )}
                </div>
              </div>
            </div>

          </div>
          
          {/* Footer */}
          {validationError && formData.name.trim() && <p role="alert" className="px-6 py-2 text-sm text-danger border-t border-danger/20">{validationError}</p>}
          <div className="p-4 px-6 bg-slate-50 dark:bg-slate-800/50 border-t border-border flex justify-end gap-3 mt-auto">
            <button 
              type="button" 
              onClick={onClose} 
              className="px-4 py-2 text-sm font-medium hover:bg-slate-200 dark:hover:bg-slate-700 rounded-xl transition-colors"
            >
              Hủy
            </button>
            <button 
              type="button"
              className="px-5 py-2 bg-primary text-primary-foreground text-sm font-medium rounded-xl hover:bg-primary/90 flex items-center gap-2 transition-colors shadow-md shadow-primary/20 disabled:opacity-50 disabled:cursor-not-allowed"
              onClick={handleSubmit}
              disabled={saving || !formData.name.trim() || !formData.thingsboard_id.trim() || !formData.thingsboard_access_token.trim()}
            >
              <Save size={16} /> Lưu Thiết Bị
            </button>
          </div>
        </motion.div>
      </motion.div>
    </AnimatePresence>
  );
}
