import React, { useState, useEffect, useCallback } from 'react';
import { useOutletContext } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Users, Plus, Search, Filter, Edit3, Shield, UserCheck, UserX,
  X, Loader2, ChevronLeft, ChevronRight, AlertCircle, Check, MapPin
} from 'lucide-react';
import { cn } from '../lib/utils';
import api from '../lib/api';
import toast from 'react-hot-toast';

const ROLES = [
  { value: 'ADMIN', label: 'Admin', color: 'text-red-500 bg-red-500/10 border-red-500/20' },
  { value: 'FARM_MANAGER', label: 'Farm Manager', color: 'text-blue-500 bg-blue-500/10 border-blue-500/20' },
  { value: 'FARMER', label: 'Farmer', color: 'text-emerald-500 bg-emerald-500/10 border-emerald-500/20' },
  { value: 'AGRICULTURAL_EXPERT', label: 'Agri Expert', color: 'text-amber-500 bg-amber-500/10 border-amber-500/20' },
];

const getRoleBadge = (role) => {
  const r = ROLES.find(r => r.value === role);
  if (!r) return { label: role, color: 'text-slate-500 bg-slate-500/10 border-slate-500/20' };
  return r;
};

const STATUS_OPTIONS = [
  { value: '', label: 'Tất cả' },
  { value: 'true', label: 'Active' },
  { value: 'false', label: 'Inactive' },
];

// ── User Form Modal ─────────────────────────────────────────────────────

function UserFormModal({ isOpen, onClose, onSubmit, user, isLoading }) {
  const isEdit = !!user;
  const [form, setForm] = useState({
    username: '', email: '', full_name: '', password: '', role: 'FARMER',
  });
  const [errors, setErrors] = useState({});

  useEffect(() => {
    if (user) {
      setForm({
        username: user.username || '',
        email: user.email || '',
        full_name: user.full_name || '',
        password: '',
        role: user.role || 'FARMER',
      });
    } else {
      setForm({ username: '', email: '', full_name: '', password: '', role: 'FARMER' });
    }
    setErrors({});
  }, [user, isOpen]);

  const validate = () => {
    const errs = {};
    if (!form.username || form.username.length < 3) errs.username = 'Tối thiểu 3 ký tự';
    if (!form.email || !/\S+@\S+\.\S+/.test(form.email)) errs.email = 'Email không hợp lệ';
    if (!form.full_name) errs.full_name = 'Bắt buộc';
    if (!isEdit && (!form.password || form.password.length < 8)) errs.password = 'Tối thiểu 8 ký tự';
    setErrors(errs);
    return Object.keys(errs).length === 0;
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!validate()) return;
    const payload = { ...form };
    if (isEdit) {
      delete payload.password;
      delete payload.role; // role changed via separate endpoint
    }
    onSubmit(payload);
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
          className="glass-card w-full max-w-lg overflow-hidden"
          onClick={e => e.stopPropagation()}
        >
          <div className="flex items-center justify-between p-5 border-b border-border/50 bg-slate-50 dark:bg-slate-800/50">
            <h2 className="font-bold text-lg">{isEdit ? 'Cập nhật người dùng' : 'Thêm người dùng mới'}</h2>
            <button className="p-1.5 rounded-md hover:bg-slate-200 dark:hover:bg-slate-700 text-muted-foreground" onClick={onClose}>
              <X size={18} />
            </button>
          </div>
          <form onSubmit={handleSubmit} className="p-5 space-y-4">
            <div>
              <label className="block text-sm font-medium mb-1.5">Username</label>
              <input
                type="text" value={form.username}
                onChange={e => setForm(f => ({ ...f, username: e.target.value }))}
                className={cn("w-full h-10 px-3 rounded-lg border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-primary/50", errors.username && "border-red-500")}
                disabled={isEdit}
              />
              {errors.username && <p className="text-xs text-red-500 mt-1">{errors.username}</p>}
            </div>
            <div>
              <label className="block text-sm font-medium mb-1.5">Email</label>
              <input
                type="email" value={form.email}
                onChange={e => setForm(f => ({ ...f, email: e.target.value }))}
                className={cn("w-full h-10 px-3 rounded-lg border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-primary/50", errors.email && "border-red-500")}
              />
              {errors.email && <p className="text-xs text-red-500 mt-1">{errors.email}</p>}
            </div>
            <div>
              <label className="block text-sm font-medium mb-1.5">Họ và tên</label>
              <input
                type="text" value={form.full_name}
                onChange={e => setForm(f => ({ ...f, full_name: e.target.value }))}
                className={cn("w-full h-10 px-3 rounded-lg border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-primary/50", errors.full_name && "border-red-500")}
              />
              {errors.full_name && <p className="text-xs text-red-500 mt-1">{errors.full_name}</p>}
            </div>
            {!isEdit && (
              <>
                <div>
                  <label className="block text-sm font-medium mb-1.5">Mật khẩu</label>
                  <input
                    type="password" value={form.password}
                    onChange={e => setForm(f => ({ ...f, password: e.target.value }))}
                    className={cn("w-full h-10 px-3 rounded-lg border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-primary/50", errors.password && "border-red-500")}
                  />
                  {errors.password && <p className="text-xs text-red-500 mt-1">{errors.password}</p>}
                </div>
                <div>
                  <label className="block text-sm font-medium mb-1.5">Role</label>
                  <select
                    value={form.role}
                    onChange={e => setForm(f => ({ ...f, role: e.target.value }))}
                    className="w-full h-10 px-3 rounded-lg border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-primary/50"
                  >
                    {ROLES.map(r => <option key={r.value} value={r.value}>{r.label}</option>)}
                  </select>
                </div>
              </>
            )}
            <div className="flex justify-end gap-3 pt-2">
              <button type="button" onClick={onClose} className="px-4 py-2 rounded-lg text-sm font-medium text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors">
                Hủy
              </button>
              <button type="submit" disabled={isLoading} className="px-5 py-2 rounded-lg text-sm font-medium bg-primary text-primary-foreground shadow-sm hover:opacity-90 transition-opacity flex items-center gap-2 disabled:opacity-50">
                {isLoading && <Loader2 size={14} className="motion-safe:animate-spin" />}
                {isEdit ? 'Cập nhật' : 'Tạo'}
              </button>
            </div>
          </form>
        </motion.div>
      </motion.div>
    </AnimatePresence>
  );
}

// ── Role Change Modal ───────────────────────────────────────────────────

function RoleChangeModal({ isOpen, onClose, user, onSubmit, isLoading }) {
  const [selectedRole, setSelectedRole] = useState('');

  useEffect(() => {
    if (user) setSelectedRole(user.role);
  }, [user, isOpen]);

  if (!isOpen || !user) return null;

  return (
    <AnimatePresence>
      <motion.div
        initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
        className="fixed inset-0 bg-black/40 backdrop-blur-sm z-50 flex items-center justify-center p-4"
        onClick={onClose}
      >
        <motion.div
          initial={{ scale: 0.95, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} exit={{ scale: 0.95, opacity: 0 }}
          className="glass-card w-full max-w-sm overflow-hidden"
          onClick={e => e.stopPropagation()}
        >
          <div className="p-5 border-b border-border/50 bg-slate-50 dark:bg-slate-800/50">
            <h2 className="font-bold text-lg">Phân quyền</h2>
            <p className="text-sm text-muted-foreground mt-1">{user.full_name} ({user.username})</p>
          </div>
          <div className="p-5 space-y-2">
            {ROLES.map(r => (
              <button
                key={r.value}
                onClick={() => setSelectedRole(r.value)}
                className={cn(
                  "w-full flex items-center justify-between px-4 py-3 rounded-lg border text-sm font-medium transition-colors",
                  selectedRole === r.value
                    ? "border-primary bg-primary/5 text-primary"
                    : "border-border hover:bg-slate-50 dark:hover:bg-slate-800"
                )}
              >
                <div className="flex items-center gap-3">
                  <Shield size={16} />
                  <span>{r.label}</span>
                </div>
                {selectedRole === r.value && <Check size={16} />}
              </button>
            ))}
          </div>
          <div className="p-5 border-t border-border/50 flex justify-end gap-3">
            <button onClick={onClose} className="px-4 py-2 rounded-lg text-sm font-medium text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors">
              Hủy
            </button>
            <button
              onClick={() => onSubmit(selectedRole)}
              disabled={isLoading || selectedRole === user.role}
              className="px-5 py-2 rounded-lg text-sm font-medium bg-primary text-primary-foreground shadow-sm hover:opacity-90 transition-opacity flex items-center gap-2 disabled:opacity-50"
            >
              {isLoading && <Loader2 size={14} className="motion-safe:animate-spin" />}
              Xác nhận
            </button>
          </div>
        </motion.div>
      </motion.div>
    </AnimatePresence>
  );
}

// ── Farm Assignment Modal ───────────────────────────────────────────────

function FarmAssignmentModal({ isOpen, onClose, user, farms, isLoading, onSubmit }) {
  const [selectedFarms, setSelectedFarms] = useState([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (user && isOpen) {
      setLoading(true);
      api.get(`/users/${user.id}/farms`)
        .then(res => setSelectedFarms(res.data?.farm_ids || []))
        .catch(err => toast.error('Lỗi khi tải danh sách nông trại'))
        .finally(() => setLoading(false));
    }
  }, [user, isOpen]);

  if (!isOpen || !user) return null;

  const toggleFarm = (farmId) => {
    if (selectedFarms.includes(farmId)) {
      setSelectedFarms(prev => prev.filter(id => id !== farmId));
    } else {
      setSelectedFarms(prev => [...prev, farmId]);
    }
  };

  const handleSubmit = () => {
    onSubmit(selectedFarms);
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
          className="glass-card w-full max-w-sm overflow-hidden"
          onClick={e => e.stopPropagation()}
        >
          <div className="p-5 border-b border-border/50 bg-slate-50 dark:bg-slate-800/50">
            <h2 className="font-bold text-lg">Phân công Nông trại</h2>
            <p className="text-sm text-muted-foreground mt-1">{user.full_name}</p>
          </div>
          <div className="p-5 space-y-2 max-h-[300px] overflow-y-auto custom-scrollbar">
            {loading ? (
              <div className="flex justify-center p-4"><Loader2 className="animate-spin text-primary" /></div>
            ) : farms.length === 0 ? (
              <p className="text-sm text-center text-muted-foreground">Không có nông trại nào</p>
            ) : (
              farms.map(f => (
                <button
                  key={f.id}
                  onClick={() => toggleFarm(f.id)}
                  className={cn(
                    "w-full flex items-center justify-between px-4 py-3 rounded-lg border text-sm font-medium transition-colors",
                    selectedFarms.includes(f.id)
                      ? "border-primary bg-primary/5 text-primary"
                      : "border-border hover:bg-slate-50 dark:hover:bg-slate-800"
                  )}
                >
                  <div className="flex items-center gap-3">
                    <MapPin size={16} />
                    <span>{f.name}</span>
                  </div>
                  {selectedFarms.includes(f.id) && <Check size={16} />}
                </button>
              ))
            )}
          </div>
          <div className="p-5 border-t border-border/50 flex justify-end gap-3">
            <button onClick={onClose} className="px-4 py-2 rounded-lg text-sm font-medium text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors">
              Hủy
            </button>
            <button
              onClick={handleSubmit}
              disabled={isLoading || loading}
              className="px-5 py-2 rounded-lg text-sm font-medium bg-primary text-primary-foreground shadow-sm hover:opacity-90 transition-opacity flex items-center gap-2 disabled:opacity-50"
            >
              {isLoading && <Loader2 size={14} className="motion-safe:animate-spin" />}
              Xác nhận
            </button>
          </div>
        </motion.div>
      </motion.div>
    </AnimatePresence>
  );
}

// ── Main Page ───────────────────────────────────────────────────────────

export default function UserManagement() {
  const { t } = useOutletContext();

  const [users, setUsers] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize] = useState(20);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

  // Modal states
  const [showForm, setShowForm] = useState(false);
  const [editUser, setEditUser] = useState(null);
  const [showRoleModal, setShowRoleModal] = useState(false);
  const [roleTargetUser, setRoleTargetUser] = useState(null);
  const [showFarmModal, setShowFarmModal] = useState(false);
  const [farmTargetUser, setFarmTargetUser] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  
  const [allFarms, setAllFarms] = useState([]);

  const fetchUsers = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      params.set('page', page);
      params.set('page_size', pageSize);
      if (search) params.set('search', search);
      if (roleFilter) params.set('role', roleFilter);
      if (statusFilter !== '') params.set('is_active', statusFilter);

      const res = await api.get(`/users?${params.toString()}`);
      // PaginatedResponse structure is returned directly as res
      setUsers(res.items || []);
      setTotal(res.total || 0);
      setTotalPages(res.total_pages || 1);
    } catch (err) {
      toast.error(err.message || 'Không thể tải danh sách người dùng');
    } finally {
      setLoading(false);
    }
  }, [page, pageSize, search, roleFilter, statusFilter]);

  useEffect(() => {
    fetchUsers();
    api.get('/farms?limit=100').then(res => setAllFarms(res.data || [])).catch(() => {});
  }, [fetchUsers]);

  // Debounced search
  const [searchInput, setSearchInput] = useState('');
  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(searchInput);
      setPage(1);
    }, 400);
    return () => clearTimeout(timer);
  }, [searchInput]);

  // ── Handlers ────────────────────────────────────────────────────────

  const handleCreateUser = async (formData) => {
    setSubmitting(true);
    try {
      await api.post('/users', formData);
      toast.success('Tạo người dùng thành công');
      setShowForm(false);
      fetchUsers();
    } catch (err) {
      toast.error(err.message || 'Lỗi khi tạo người dùng');
    } finally {
      setSubmitting(false);
    }
  };

  const handleUpdateUser = async (formData) => {
    setSubmitting(true);
    try {
      await api.patch(`/users/${editUser.id}`, formData);
      toast.success('Cập nhật thành công');
      setShowForm(false);
      setEditUser(null);
      fetchUsers();
    } catch (err) {
      toast.error(err.message || 'Lỗi khi cập nhật');
    } finally {
      setSubmitting(false);
    }
  };

  const handleToggleStatus = async (user) => {
    try {
      const newStatus = !user.is_active;
      await api.patch(`/users/${user.id}/status`, { is_active: newStatus });
      toast.success(newStatus ? 'Đã kích hoạt tài khoản' : 'Đã vô hiệu hóa tài khoản');
      fetchUsers();
    } catch (err) {
      toast.error(err.message || 'Lỗi khi thay đổi trạng thái');
    }
  };

  const handleRoleChange = async (newRole) => {
    setSubmitting(true);
    try {
      await api.patch(`/users/${roleTargetUser.id}/role`, { role: newRole });
      toast.success(`Đã đổi role thành ${newRole}`);
      setShowRoleModal(false);
      setRoleTargetUser(null);
      fetchUsers();
    } catch (err) {
      toast.error(err.message || 'Lỗi khi thay đổi role');
    } finally {
      setSubmitting(false);
    }
  };

  const handleFarmAssignment = async (farmIds) => {
    setSubmitting(true);
    try {
      await api.put(`/users/${farmTargetUser.id}/farms`, { farm_ids: farmIds });
      toast.success('Đã cập nhật phân công nông trại');
      setShowFarmModal(false);
      setFarmTargetUser(null);
    } catch (err) {
      toast.error(err.message || 'Lỗi khi phân công');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold flex items-center gap-3">
            <div className="p-2 bg-primary/10 rounded-xl text-primary">
              <Users size={22} />
            </div>
            Quản lý Người dùng
          </h2>
          <p className="text-sm text-muted-foreground mt-1">{total} người dùng</p>
        </div>
        <button
          onClick={() => { setEditUser(null); setShowForm(true); }}
          className="flex items-center gap-2 px-4 py-2.5 bg-primary text-primary-foreground rounded-xl text-sm font-medium shadow-sm hover:opacity-90 transition-opacity active:opacity-95"
        >
          <Plus size={16} />
          Thêm người dùng
        </button>
      </div>

      {/* Filters */}
      <div className="glass-card p-4">
        <div className="flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
            <input
              type="text"
              placeholder="Tìm kiếm theo tên, email..."
              value={searchInput}
              onChange={e => setSearchInput(e.target.value)}
              className="w-full h-10 pl-10 pr-4 rounded-lg border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-primary/50"
            />
          </div>
          <select
            value={roleFilter}
            onChange={e => { setRoleFilter(e.target.value); setPage(1); }}
            className="h-10 px-3 rounded-lg border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-primary/50 min-w-[140px]"
          >
            <option value="">Tất cả Role</option>
            {ROLES.map(r => <option key={r.value} value={r.value}>{r.label}</option>)}
          </select>
          <select
            value={statusFilter}
            onChange={e => { setStatusFilter(e.target.value); setPage(1); }}
            className="h-10 px-3 rounded-lg border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-primary/50 min-w-[140px]"
          >
            {STATUS_OPTIONS.map(s => <option key={s.value} value={s.value}>{s.label}</option>)}
          </select>
        </div>
      </div>

      {/* Table */}
      <div className="glass-card overflow-hidden">
        {loading ? (
          <div className="flex items-center justify-center py-20">
            <Loader2 size={24} className="animate-spin text-primary" />
          </div>
        ) : users.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-20 text-muted-foreground">
            <AlertCircle size={40} className="mb-3 opacity-40" />
            <p className="font-medium">Không tìm thấy người dùng</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border/50 bg-slate-50 dark:bg-slate-800/30">
                  <th className="text-left font-semibold px-5 py-3 text-muted-foreground">Người dùng</th>
                  <th className="text-left font-semibold px-5 py-3 text-muted-foreground">Email</th>
                  <th className="text-left font-semibold px-5 py-3 text-muted-foreground">Role</th>
                  <th className="text-center font-semibold px-5 py-3 text-muted-foreground">Trạng thái</th>
                  <th className="text-right font-semibold px-5 py-3 text-muted-foreground">Hành động</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u, idx) => {
                  const badge = getRoleBadge(u.role);
                  return (
                    <motion.tr
                      key={u.id}
                      initial={{ opacity: 0, y: 10 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ delay: idx * 0.03 }}
                      className="border-b border-border/30 last:border-0 hover:bg-slate-50 dark:hover:bg-slate-800/30 transition-colors"
                    >
                      <td className="px-5 py-3.5">
                        <div className="flex items-center gap-3">
                          <div className="w-9 h-9 rounded-full bg-primary/10 text-primary flex items-center justify-center text-xs font-bold">
                            {u.username?.slice(0, 2)?.toUpperCase()}
                          </div>
                          <div>
                            <div className="font-medium">{u.full_name}</div>
                            <div className="text-xs text-muted-foreground">@{u.username}</div>
                          </div>
                        </div>
                      </td>
                      <td className="px-5 py-3.5 text-muted-foreground">{u.email}</td>
                      <td className="px-5 py-3.5">
                        <span className={cn("inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border", badge.color)}>
                          <Shield size={12} />
                          {badge.label}
                        </span>
                      </td>
                      <td className="px-5 py-3.5 text-center">
                        <span className={cn(
                          "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold",
                          u.is_active
                            ? "text-emerald-600 bg-emerald-500/10"
                            : "text-slate-500 bg-slate-500/10"
                        )}>
                          <span className={cn("w-1.5 h-1.5 rounded-full", u.is_active ? "bg-emerald-500" : "bg-slate-400")} />
                          {u.is_active ? 'Active' : 'Inactive'}
                        </span>
                      </td>
                      <td className="px-5 py-3.5">
                        <div className="flex items-center justify-end gap-1.5">
                          <button
                            onClick={() => { setEditUser(u); setShowForm(true); }}
                            className="p-2 rounded-lg text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-foreground transition-colors"
                            title="Chỉnh sửa"
                          >
                            <Edit3 size={15} />
                          </button>
                          {u.role === 'FARM_MANAGER' && (
                            <button
                              onClick={() => { setFarmTargetUser(u); setShowFarmModal(true); }}
                              className="p-2 rounded-lg text-muted-foreground hover:bg-emerald-50 dark:hover:bg-emerald-500/10 hover:text-emerald-500 transition-colors"
                              title="Phân công nông trại"
                            >
                              <MapPin size={15} />
                            </button>
                          )}
                          <button
                            onClick={() => { setRoleTargetUser(u); setShowRoleModal(true); }}
                            className="p-2 rounded-lg text-muted-foreground hover:bg-blue-50 dark:hover:bg-blue-500/10 hover:text-blue-500 transition-colors"
                            title="Phân quyền"
                          >
                            <Shield size={15} />
                          </button>
                          <button
                            onClick={() => handleToggleStatus(u)}
                            className={cn(
                              "p-2 rounded-lg transition-colors",
                              u.is_active
                                ? "text-muted-foreground hover:bg-red-50 dark:hover:bg-red-500/10 hover:text-red-500"
                                : "text-muted-foreground hover:bg-emerald-50 dark:hover:bg-emerald-500/10 hover:text-emerald-500"
                            )}
                            title={u.is_active ? 'Vô hiệu hóa' : 'Kích hoạt'}
                          >
                            {u.is_active ? <UserX size={15} /> : <UserCheck size={15} />}
                          </button>
                        </div>
                      </td>
                    </motion.tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {/* Pagination */}
        {totalPages > 1 && (
          <div className="flex items-center justify-between px-5 py-3 border-t border-border/50 bg-slate-50/50 dark:bg-slate-800/20">
            <span className="text-xs text-muted-foreground">
              Trang {page}/{totalPages} · {total} người dùng
            </span>
            <div className="flex items-center gap-1.5">
              <button
                onClick={() => setPage(p => Math.max(1, p - 1))}
                disabled={page <= 1}
                className="p-1.5 rounded-md hover:bg-slate-200 dark:hover:bg-slate-700 disabled:opacity-30 transition-colors"
              >
                <ChevronLeft size={16} />
              </button>
              <button
                onClick={() => setPage(p => Math.min(totalPages, p + 1))}
                disabled={page >= totalPages}
                className="p-1.5 rounded-md hover:bg-slate-200 dark:hover:bg-slate-700 disabled:opacity-30 transition-colors"
              >
                <ChevronRight size={16} />
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Modals */}
      <UserFormModal
        isOpen={showForm}
        onClose={() => { setShowForm(false); setEditUser(null); }}
        onSubmit={editUser ? handleUpdateUser : handleCreateUser}
        user={editUser}
        isLoading={submitting}
      />
      <RoleChangeModal
        isOpen={showRoleModal}
        onClose={() => { setShowRoleModal(false); setRoleTargetUser(null); }}
        user={roleTargetUser}
        onSubmit={handleRoleChange}
        isLoading={submitting}
      />
      <FarmAssignmentModal
        isOpen={showFarmModal}
        onClose={() => { setShowFarmModal(false); setFarmTargetUser(null); }}
        user={farmTargetUser}
        farms={allFarms}
        onSubmit={handleFarmAssignment}
        isLoading={submitting}
      />
    </div>
  );
}
