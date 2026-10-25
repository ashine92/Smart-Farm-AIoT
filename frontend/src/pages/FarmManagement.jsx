import React, { useState, useEffect, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Map, Edit3, Save, X, Search, Loader2, Info, MapPin, Plus,
  ChevronLeft, Sprout, Maximize2, Calendar, AlertTriangle, ShieldAlert
} from 'lucide-react';
import { cn } from '../lib/utils';
import api from '../lib/api';
import toast from 'react-hot-toast';

// ── Farm Form Modal (Create / Edit) ─────────────────────────────────────

function FarmModal({ isOpen, onClose, farm, onSuccess }) {
  const emptyForm = { name: '', location: '', latitude: '', longitude: '', area_m2: '', crop_type: 'pineapple', description: '' };
  const [form, setForm] = useState(emptyForm);
  const [errors, setErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);

  const isEdit = !!(farm && farm.id);

  useEffect(() => {
    if (isOpen) {
      if (farm && farm.id) {
        setForm({
          name: farm.name || '',
          location: farm.location || '',
          latitude: farm.latitude ?? '',
          longitude: farm.longitude ?? '',
          area_m2: farm.area_m2 ?? '',
          crop_type: farm.crop_type || 'pineapple',
          description: farm.description || '',
        });
      } else {
        setForm(emptyForm);
      }
      setErrors({});
    }
  }, [farm, isOpen]);

  const validate = () => {
    const e = {};
    if (!form.name.trim()) e.name = 'Tên nông trại không được để trống';
    if (form.name.trim().length > 100) e.name = 'Tên tối đa 100 ký tự';
    if (!form.location.trim()) e.location = 'Vị trí không được để trống';
    if (form.latitude !== '' && (isNaN(form.latitude) || form.latitude < -90 || form.latitude > 90)) e.latitude = 'Vĩ độ phải từ -90 đến 90';
    if (form.longitude !== '' && (isNaN(form.longitude) || form.longitude < -180 || form.longitude > 180)) e.longitude = 'Kinh độ phải từ -180 đến 180';
    if (form.area_m2 !== '' && (isNaN(form.area_m2) || parseFloat(form.area_m2) <= 0)) e.area_m2 = 'Diện tích phải lớn hơn 0';
    setErrors(e);
    return Object.keys(e).length === 0;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!validate()) return;
    setSubmitting(true);
    try {
      const payload = {
        name: form.name.trim(),
        location: form.location.trim(),
        crop_type: form.crop_type || 'pineapple',
        description: form.description?.trim() || null,
        latitude: form.latitude !== '' ? parseFloat(form.latitude) : null,
        longitude: form.longitude !== '' ? parseFloat(form.longitude) : null,
        area_m2: form.area_m2 !== '' ? parseFloat(form.area_m2) : null,
      };
      if (isEdit) {
        await api.put(`/farms/${farm.id}`, payload);
        toast.success('Cập nhật Nông trại thành công!');
      } else {
        await api.post('/farms/', payload);
        toast.success('Thêm Nông trại mới thành công!');
      }
      onSuccess();
      onClose();
    } catch (err) {
      toast.error(err.message || 'Lỗi xử lý Nông trại');
    } finally {
      setSubmitting(false);
    }
  };

  const setField = (key, value) => {
    setForm(f => ({ ...f, [key]: value }));
    if (errors[key]) setErrors(e => ({ ...e, [key]: undefined }));
  };

  if (!isOpen) return null;

  return (
    <AnimatePresence>
      <motion.div
        initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
        className="fixed inset-0 bg-black/40 backdrop-blur-sm z-50 flex items-center justify-center p-4"
        onClick={onClose}
      >
        <motion.div
          initial={{ scale: 0.95, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} exit={{ scale: 0.95, opacity: 0 }}
          className="glass-card w-full max-w-lg overflow-hidden max-h-[90vh] flex flex-col"
          onClick={e => e.stopPropagation()}
        >
          <div className="flex items-center justify-between p-5 border-b border-border/50 bg-slate-50 dark:bg-slate-800/50">
            <h2 className="font-bold text-lg flex items-center gap-2">
              {isEdit ? <><Edit3 size={18} /> Chỉnh sửa Nông trại</> : <><Plus size={18} /> Thêm Nông trại mới</>}
            </h2>
            <button className="p-1.5 rounded-md hover:bg-slate-200 dark:hover:bg-slate-700 text-muted-foreground" onClick={onClose}>
              <X size={18} />
            </button>
          </div>
          <form onSubmit={handleSubmit} className="p-5 space-y-4 overflow-y-auto flex-1">
            {/* Name */}
            <div>
              <label className="block text-sm font-medium mb-1.5">Tên Nông trại <span className="text-danger">*</span></label>
              <input
                type="text" value={form.name}
                onChange={e => setField('name', e.target.value)}
                className={cn("w-full h-10 px-3 rounded-lg border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-primary/50", errors.name && "border-danger")}
                placeholder="VD: Nông trại Dứa Tiền Giang"
              />
              {errors.name && <p className="text-xs text-danger mt-1">{errors.name}</p>}
            </div>
            {/* Location */}
            <div>
              <label className="block text-sm font-medium mb-1.5">Vị trí <span className="text-danger">*</span></label>
              <input
                type="text" value={form.location}
                onChange={e => setField('location', e.target.value)}
                className={cn("w-full h-10 px-3 rounded-lg border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-primary/50", errors.location && "border-danger")}
                placeholder="VD: Xã Tân Phước, Tiền Giang"
              />
              {errors.location && <p className="text-xs text-danger mt-1">{errors.location}</p>}
            </div>
            {/* Lat / Lng */}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-sm font-medium mb-1.5">Vĩ độ (Latitude)</label>
                <input
                  type="number" step="any" value={form.latitude}
                  onChange={e => setField('latitude', e.target.value)}
                  className={cn("w-full h-10 px-3 rounded-lg border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-primary/50", errors.latitude && "border-danger")}
                  placeholder="VD: 10.35"
                />
                {errors.latitude && <p className="text-xs text-danger mt-1">{errors.latitude}</p>}
              </div>
              <div>
                <label className="block text-sm font-medium mb-1.5">Kinh độ (Longitude)</label>
                <input
                  type="number" step="any" value={form.longitude}
                  onChange={e => setField('longitude', e.target.value)}
                  className={cn("w-full h-10 px-3 rounded-lg border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-primary/50", errors.longitude && "border-danger")}
                  placeholder="VD: 106.64"
                />
                {errors.longitude && <p className="text-xs text-danger mt-1">{errors.longitude}</p>}
              </div>
            </div>
            {/* Area + Crop Type */}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-sm font-medium mb-1.5">Diện tích (m²)</label>
                <input
                  type="number" step="any" value={form.area_m2}
                  onChange={e => setField('area_m2', e.target.value)}
                  className={cn("w-full h-10 px-3 rounded-lg border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-primary/50", errors.area_m2 && "border-danger")}
                  placeholder="VD: 50000"
                />
                {errors.area_m2 && <p className="text-xs text-danger mt-1">{errors.area_m2}</p>}
              </div>
              <div>
                <label className="block text-sm font-medium mb-1.5">Loại cây trồng</label>
                <input
                  type="text" value={form.crop_type}
                  onChange={e => setField('crop_type', e.target.value)}
                  className="w-full h-10 px-3 rounded-lg border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-primary/50"
                  placeholder="VD: pineapple"
                />
              </div>
            </div>
            {/* Description */}
            <div>
              <label className="block text-sm font-medium mb-1.5">Mô tả chi tiết</label>
              <textarea
                value={form.description}
                onChange={e => setField('description', e.target.value)}
                className="w-full h-24 p-3 rounded-lg border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-primary/50 resize-none"
                placeholder="Ghi chú thêm về nông trại..."
              />
            </div>
            {/* Submit */}
            <div className="flex justify-end gap-3 pt-4 border-t border-border/50">
              <button type="button" onClick={onClose} className="px-4 py-2 rounded-lg text-sm font-medium text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors">
                Hủy
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="px-5 py-2 rounded-lg text-sm font-medium bg-primary text-primary-foreground shadow-sm hover:opacity-90 transition-opacity flex items-center gap-2 disabled:opacity-50"
              >
                {submitting ? <Loader2 size={16} className="motion-safe:animate-spin" /> : <Save size={16} />}
                {isEdit ? 'Lưu thay đổi' : 'Tạo Nông trại'}
              </button>
            </div>
          </form>
        </motion.div>
      </motion.div>
    </AnimatePresence>
  );
}


// ── Farm Detail Panel ───────────────────────────────────────────────────

function FarmDetailPanel({ farm, onClose, canEdit, onEdit }) {
  if (!farm) return null;

  return (
    <motion.div
      initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 20 }}
      className="glass-card overflow-hidden"
    >
      <div className="flex items-center justify-between p-5 border-b border-border/50 bg-slate-50 dark:bg-slate-800/50">
        <button onClick={onClose} className="p-1.5 rounded-md hover:bg-slate-200 dark:hover:bg-slate-700 text-muted-foreground">
          <ChevronLeft size={18} />
        </button>
        <h3 className="font-bold text-lg flex-1 ml-3 truncate">{farm.name}</h3>
        {canEdit && (
          <button onClick={() => onEdit(farm)} className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium bg-primary/10 text-primary hover:bg-primary/20 transition-colors">
            <Edit3 size={14} /> Chỉnh sửa
          </button>
        )}
      </div>
      <div className="p-5 space-y-5">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <InfoItem icon={MapPin} label="Vị trí" value={farm.location || '—'} />
          <InfoItem icon={Maximize2} label="Diện tích" value={farm.area_m2 ? `${farm.area_m2.toLocaleString()} m²` : '—'} />
          <InfoItem icon={Sprout} label="Cây trồng" value={farm.crop_type || '—'} />
          <InfoItem icon={Calendar} label="Ngày tạo" value={farm.created_at ? new Date(farm.created_at).toLocaleDateString('vi-VN') : '—'} />
        </div>
        {(farm.latitude || farm.longitude) && (
          <div className="p-3 bg-slate-50 dark:bg-slate-800/50 rounded-lg text-sm text-muted-foreground">
            <span className="font-medium text-foreground">Tọa độ GPS:</span>{' '}
            {farm.latitude ?? '—'}, {farm.longitude ?? '—'}
          </div>
        )}
        {farm.description && (
          <div>
            <h4 className="text-sm font-semibold mb-1.5">Mô tả</h4>
            <p className="text-sm text-muted-foreground whitespace-pre-wrap">{farm.description}</p>
          </div>
        )}
      </div>
    </motion.div>
  );
}

function InfoItem({ icon: Icon, label, value }) {
  return (
    <div className="flex items-start gap-3">
      <div className="p-2 bg-primary/10 rounded-lg text-primary shrink-0"><Icon size={16} /></div>
      <div>
        <p className="text-xs text-muted-foreground font-medium">{label}</p>
        <p className="text-sm font-semibold mt-0.5">{value}</p>
      </div>
    </div>
  );
}

// ── Error State Component ───────────────────────────────────────────────

function ErrorState({ code, message, onRetry }) {
  const is403 = code === 403;
  return (
    <div className="flex flex-col items-center justify-center py-20 text-muted-foreground">
      {is403 ? <ShieldAlert size={48} className="mb-3 text-danger opacity-60" /> : <AlertTriangle size={48} className="mb-3 opacity-40" />}
      <p className="font-medium text-lg mb-1">{is403 ? 'Không có quyền truy cập' : 'Đã xảy ra lỗi'}</p>
      <p className="text-sm mb-4">{message || (is403 ? 'Bạn không được phép truy cập trang này.' : 'Vui lòng thử lại sau.')}</p>
      {onRetry && (
        <button onClick={onRetry} className="px-4 py-2 bg-primary text-primary-foreground rounded-lg text-sm font-medium hover:opacity-90 transition-opacity">
          Thử lại
        </button>
      )}
    </div>
  );
}


// ── Main Page Component ─────────────────────────────────────────────────

export default function FarmManagement() {
  const userRole = localStorage.getItem('userRole');
  const canManage = userRole === 'FARM_MANAGER' || userRole === 'ADMIN';

  const [farms, setFarms] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null); // { code, message }
  const [search, setSearch] = useState('');

  const [editingFarm, setEditingFarm] = useState(null);
  const [showAddModal, setShowAddModal] = useState(false);
  const [selectedFarm, setSelectedFarm] = useState(null); // detail view

  const fetchFarms = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.get('/farms?limit=100');
      setFarms(res.data || []);
    } catch (err) {
      const status = err?.response?.status || err?.status;
      if (status === 403) {
        setError({ code: 403, message: 'Bạn không có quyền xem danh sách nông trại.' });
      } else {
        setError({ code: status || 500, message: err.message || 'Không thể tải danh sách nông trại' });
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchFarms();
  }, [fetchFarms]);

  const handleEdit = (farm) => {
    setSelectedFarm(null);
    setEditingFarm(farm);
  };

  const safeSearch = (search || '').toLowerCase();
  const filteredFarms = Array.isArray(farms) ? farms.filter(f => {
    const nameStr = (f.name || '').toLowerCase();
    const locStr = (f.location || '').toLowerCase();
    const cropStr = (f.crop_type || '').toLowerCase();
    return nameStr.includes(safeSearch) || locStr.includes(safeSearch) || cropStr.includes(safeSearch);
  }) : [];

  // If viewing detail
  if (selectedFarm) {
    return (
      <div className="space-y-6 pb-8">
        <FarmDetailPanel
          farm={selectedFarm}
          onClose={() => setSelectedFarm(null)}
          canEdit={canManage}
          onEdit={handleEdit}
        />
        <FarmModal
          isOpen={!!editingFarm}
          onClose={() => setEditingFarm(null)}
          farm={editingFarm}
          onSuccess={() => { fetchFarms(); setSelectedFarm(null); }}
        />
      </div>
    );
  }

  return (
    <div className="space-y-6 pb-8">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold flex items-center gap-3">
            <div className="p-2 bg-primary/10 rounded-xl text-primary">
              <Map size={22} />
            </div>
            Quản lý Nông trại
          </h2>
          <p className="text-sm text-muted-foreground mt-1">
            {canManage
              ? (userRole === 'ADMIN' ? 'Quản trị hệ thống trang trại' : 'Danh sách các nông trại được giao quản lý')
              : 'Thông tin nông trại của bạn'
            }
          </p>
        </div>
        {canManage && (
          <div className="flex items-center gap-3">
            <button
              onClick={() => setShowAddModal(true)}
              className="flex items-center gap-2 px-4 py-2.5 bg-primary text-primary-foreground rounded-xl text-sm font-medium shadow-sm hover:opacity-90 transition-opacity active:opacity-95"
            >
              <Plus size={16} />
              Thêm Nông trại
            </button>
          </div>
        )}
      </div>

      {/* Content */}
      <div className="glass-card overflow-hidden">
        {/* Search bar */}
        <div className="p-4 border-b border-border/50 flex items-center justify-between">
          <div className="relative w-full max-w-sm">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
            <input
              type="text"
              placeholder="Tìm theo tên, vị trí hoặc cây trồng..."
              value={search}
              onChange={e => setSearch(e.target.value)}
              className="w-full h-9 pl-9 pr-4 rounded-lg border border-border/50 bg-slate-50 dark:bg-slate-800/50 text-sm focus:outline-none focus:ring-1 focus:ring-primary/50"
            />
          </div>
          <span className="text-xs text-muted-foreground hidden sm:block">{filteredFarms.length} nông trại</span>
        </div>

        {/* States */}
        {loading ? (
          <div className="flex items-center justify-center py-20">
            <Loader2 size={24} className="animate-spin text-primary" />
          </div>
        ) : error ? (
          <ErrorState code={error.code} message={error.message} onRetry={fetchFarms} />
        ) : filteredFarms.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-20 text-muted-foreground">
            <Info size={40} className="mb-3 opacity-40" />
            <p className="font-medium">
              {farms.length === 0
                ? (canManage ? 'Chưa có nông trại nào. Hãy tạo nông trại mới!' : 'Bạn chưa được phân công nông trại nào.')
                : 'Không tìm thấy nông trại phù hợp.'
              }
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 p-4">
            {filteredFarms.map((farm, idx) => (
              <motion.div
                key={farm.id}
                initial={{ opacity: 0, scale: 0.95 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: idx * 0.05 }}
                className="border border-border/50 rounded-xl p-5 bg-white dark:bg-slate-900/50 hover:border-primary/30 transition-colors group relative cursor-pointer"
                onClick={() => setSelectedFarm(farm)}
              >
                {/* Edit button (only for ADMIN/MANAGER) */}
                {canManage && (
                  <div className="absolute top-4 right-4 flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                    <button
                      onClick={(e) => { e.stopPropagation(); handleEdit(farm); }}
                      className="p-1.5 text-muted-foreground hover:text-primary hover:bg-primary/10 rounded-lg transition-colors"
                      title="Chỉnh sửa"
                    >
                      <Edit3 size={16} />
                    </button>
                  </div>
                )}

                <h3 className="text-lg font-bold pr-12 mb-1 truncate" title={farm.name}>{farm.name}</h3>

                <div className="flex items-center gap-1.5 text-xs text-muted-foreground mb-4">
                  <Sprout size={12} />
                  <span className="capitalize">{farm.crop_type || 'N/A'}</span>
                </div>

                <div className="space-y-2 text-sm">
                  <div className="flex items-start gap-2 text-muted-foreground">
                    <MapPin size={14} className="mt-0.5 shrink-0" />
                    <span className="line-clamp-1">{farm.location || 'Chưa cập nhật'}</span>
                  </div>
                  <div className="flex items-center gap-2 text-muted-foreground">
                    <Maximize2 size={14} className="shrink-0" />
                    <span>{farm.area_m2 ? `${farm.area_m2.toLocaleString()} m²` : 'N/A'}</span>
                  </div>
                </div>

                {farm.description && (
                  <p className="mt-3 text-xs text-muted-foreground line-clamp-2 pt-3 border-t border-border/30">
                    {farm.description}
                  </p>
                )}
              </motion.div>
            ))}
          </div>
        )}
      </div>

      {/* Modal */}
      <FarmModal
        isOpen={!!editingFarm || showAddModal}
        onClose={() => { setEditingFarm(null); setShowAddModal(false); }}
        farm={editingFarm}
        onSuccess={fetchFarms}
      />
    </div>
  );
}
