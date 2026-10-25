import React, { useState, useEffect, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Users, Search, UserCheck, UserX, UserPlus, Loader2, AlertCircle, Shield } from 'lucide-react';
import { cn } from '../lib/utils';
import api from '../lib/api';
import toast from 'react-hot-toast';

export default function Staff() {
  const defaultFarmId = localStorage.getItem('farmId');
  const userRole = localStorage.getItem('userRole');
  
  const [farms, setFarms] = useState([]);
  const [activeFarm, setActiveFarm] = useState(null);
  
  const [activeTab, setActiveTab] = useState('assigned'); // 'assigned' or 'available'
  
  const [users, setUsers] = useState([]);
  const [availableFarmers, setAvailableFarmers] = useState([]);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState('');
  
  const [submitting, setSubmitting] = useState(false);

  // 1. Fetch farms assigned to the manager
  useEffect(() => {
    api.get('/farms?limit=50').then(res => {
      const list = res.data || [];
      setFarms(list);
      if (list.length > 0) {
        const current = list.find(f => f.id === defaultFarmId) || list[0];
        setActiveFarm(current);
      }
    }).catch(() => toast.error('Không thể tải danh sách nông trại'));
  }, [defaultFarmId]);

  // 2. Fetch farmers for the active farm
  const fetchUsers = useCallback(async () => {
    if (!activeFarm) return;
    setLoading(true);
    try {
      const res = await api.get(`/farms/${activeFarm.id}/users`);
      setUsers(res.data || []);
      
      if (activeTab === 'available') {
        const resAvail = await api.get(`/farms/${activeFarm.id}/available-farmers`);
        setAvailableFarmers(resAvail.data || []);
      }
    } catch (err) {
      toast.error('Lỗi tải dữ liệu');
    } finally {
      setLoading(false);
    }
  }, [activeFarm, activeTab]);

  useEffect(() => {
    fetchUsers();
  }, [fetchUsers]);

  const handleAssignFarmer = async (userId) => {
    if (!confirm('Bạn có muốn gán nông dân này vào nông trại hiện tại?')) return;
    setSubmitting(true);
    try {
      await api.put(`/farms/${activeFarm.id}/users/${userId}`);
      toast.success('Gán Nông dân thành công!');
      fetchUsers();
    } catch (err) {
      toast.error(err.message || 'Lỗi khi gán Nông dân');
    } finally {
      setSubmitting(false);
    }
  };

  const handleUnassignFarmer = async (userId) => {
    if (!confirm('Bạn có chắc chắn muốn gỡ nông dân này khỏi nông trại?')) return;
    setSubmitting(true);
    try {
      await api.delete(`/farms/${activeFarm.id}/users/${userId}`);
      toast.success('Gỡ Nông dân thành công!');
      fetchUsers();
    } catch (err) {
      toast.error(err.message || 'Lỗi khi gỡ Nông dân');
    } finally {
      setSubmitting(false);
    }
  };

  if (userRole !== 'FARM_MANAGER' && userRole !== 'ADMIN') {
    return <div className="p-10 text-center text-muted-foreground">Bạn không có quyền truy cập trang này.</div>;
  }

  const listToDisplay = activeTab === 'assigned' ? users : availableFarmers;
  const filteredUsers = listToDisplay.filter(u => 
    u.full_name.toLowerCase().includes(search.toLowerCase()) || 
    u.username.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold flex items-center gap-3">
            <div className="p-2 bg-emerald-500/10 rounded-xl text-emerald-500">
              <Users size={22} />
            </div>
            Quản lý Nhân công
          </h2>
          <p className="text-sm text-muted-foreground mt-1">Quản lý và điều phối Nông dân (Farmers) cho các nông trại</p>
        </div>
        
        <div className="flex items-center gap-3">
          {farms.length > 0 && (
            <select
              value={activeFarm?.id || ''}
              onChange={(e) => setActiveFarm(farms.find(f => f.id === e.target.value))}
              className="h-10 px-4 rounded-xl border border-border bg-background text-sm font-medium focus:outline-none focus:ring-2 focus:ring-primary/50 shadow-sm"
            >
              {farms.map(f => (
                <option key={f.id} value={f.id}>{f.name}</option>
              ))}
            </select>
          )}
        </div>
      </div>

      <div className="glass-card overflow-hidden">
        <div className="p-4 border-b border-border/50 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex bg-slate-100 dark:bg-slate-800/50 p-1 rounded-xl w-full sm:w-auto">
            <button
              onClick={() => setActiveTab('assigned')}
              className={cn(
                "flex-1 sm:flex-none flex items-center justify-center gap-2 px-4 py-2 rounded-lg text-sm font-semibold transition-colors",
                activeTab === 'assigned' ? "bg-white dark:bg-slate-700 shadow-sm text-primary" : "text-muted-foreground hover:text-foreground"
              )}
            >
              <UserCheck size={16} /> Đang làm tại Farm ({users.length})
            </button>
            <button
              onClick={() => setActiveTab('available')}
              className={cn(
                "flex-1 sm:flex-none flex items-center justify-center gap-2 px-4 py-2 rounded-lg text-sm font-semibold transition-colors",
                activeTab === 'available' ? "bg-white dark:bg-slate-700 shadow-sm text-amber-500" : "text-muted-foreground hover:text-foreground"
              )}
            >
              <Users size={16} /> Nông dân tự do (Rảnh)
            </button>
          </div>

          <div className="relative w-full sm:w-64">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
            <input
              type="text"
              placeholder="Tìm kiếm..."
              value={search}
              onChange={e => setSearch(e.target.value)}
              className="w-full h-9 pl-9 pr-4 rounded-lg border border-border/50 bg-slate-50 dark:bg-slate-800/50 text-sm focus:outline-none focus:ring-1 focus:ring-primary/50"
            />
          </div>
        </div>

        {loading ? (
          <div className="flex items-center justify-center py-20">
            <Loader2 size={24} className="animate-spin text-primary" />
          </div>
        ) : filteredUsers.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-20 text-muted-foreground">
            <AlertCircle size={40} className="mb-3 opacity-40" />
            <p className="font-medium">
              {activeTab === 'assigned' 
                ? 'Chưa có nông dân nào ở trang trại này.' 
                : 'Không có nông dân nào đang rảnh trên hệ thống.'}
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border/50 bg-slate-50 dark:bg-slate-800/30">
                  <th className="text-left font-semibold px-5 py-3 text-muted-foreground">Tên / Username</th>
                  <th className="text-left font-semibold px-5 py-3 text-muted-foreground">Email</th>
                  <th className="text-left font-semibold px-5 py-3 text-muted-foreground">Role</th>
                  <th className="text-center font-semibold px-5 py-3 text-muted-foreground">Trạng thái</th>
                  <th className="text-right font-semibold px-5 py-3 text-muted-foreground">Hành động</th>
                </tr>
              </thead>
              <tbody>
                {filteredUsers.map((u, idx) => (
                  <motion.tr
                    key={u.id}
                    initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: idx * 0.03 }}
                    className="border-b border-border/30 last:border-0 hover:bg-slate-50 dark:hover:bg-slate-800/30 transition-colors"
                  >
                    <td className="px-5 py-3.5">
                      <div className="flex items-center gap-3">
                        <div className={cn(
                          "w-9 h-9 rounded-full flex items-center justify-center text-xs font-bold",
                          activeTab === 'assigned' ? "bg-emerald-500/10 text-emerald-500" : "bg-amber-500/10 text-amber-500"
                        )}>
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
                      <span className={cn(
                        "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium border",
                        activeTab === 'assigned' 
                          ? "text-emerald-600 bg-emerald-500/10 border-emerald-500/20" 
                          : "text-amber-600 bg-amber-500/10 border-amber-500/20"
                      )}>
                        <Shield size={12} /> Farmer
                      </span>
                    </td>
                    <td className="px-5 py-3.5 text-center">
                      {activeTab === 'assigned' ? (
                        <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold text-emerald-600 bg-emerald-500/10">
                          <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                          Đang bận
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold text-amber-600 bg-amber-500/10">
                          <span className="w-1.5 h-1.5 rounded-full bg-amber-500 motion-safe:animate-pulse" />
                          Đang rảnh
                        </span>
                      )}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      {activeTab === 'assigned' ? (
                        <button
                          onClick={() => handleUnassignFarmer(u.id)}
                          disabled={submitting}
                          className="px-3 py-1.5 text-xs font-semibold text-red-600 bg-red-500/10 hover:bg-red-500/20 rounded-md transition-colors disabled:opacity-50"
                          title="Gỡ nông dân khỏi trang trại"
                        >
                          Gỡ bỏ
                        </button>
                      ) : (
                        <button
                          onClick={() => handleAssignFarmer(u.id)}
                          disabled={submitting || !activeFarm}
                          className="px-3 py-1.5 text-xs font-semibold text-emerald-600 bg-emerald-500/10 hover:bg-emerald-500/20 rounded-md transition-colors disabled:opacity-50 flex items-center gap-1 ml-auto"
                          title="Gán nông dân này vào trang trại hiện tại"
                        >
                          <UserPlus size={14} /> Gán vào Farm
                        </button>
                      )}
                    </td>
                  </motion.tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
