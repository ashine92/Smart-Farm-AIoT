import React, { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Bell, Send, CheckCheck, Filter, Search, ShieldAlert,
  AlertTriangle, Info, CheckCircle2, Users, MapPin,
  Calendar, ExternalLink, RefreshCw, Eye, Sparkles, Mail
} from 'lucide-react';
import { cn } from '../lib/utils';
import api from '../lib/api';
import toast from 'react-hot-toast';
import EmailAlerts from './EmailAlerts.jsx';
import NotificationSettings from '../components/NotificationSettings.jsx';
import { Sliders } from 'lucide-react';

const EVENT_TYPE_LABELS = {
  SYSTEM: { label: 'Hệ thống', color: 'bg-blue-500/10 text-blue-500 border-blue-500/20' },
  REPORT: { label: 'Báo cáo', color: 'bg-purple-500/10 text-purple-500 border-purple-500/20' },
  IOT_ALERT: { label: 'Cảnh báo IoT', color: 'bg-amber-500/10 text-amber-500 border-amber-500/20' },
  FARM_OPERATION: { label: 'Vận hành', color: 'bg-emerald-500/10 text-emerald-500 border-emerald-500/20' },
  FINANCIAL: { label: 'Tài chính', color: 'bg-green-500/10 text-green-500 border-green-500/20' },
  AI_CAMERA: { label: 'Camera AI', color: 'bg-rose-500/10 text-rose-500 border-rose-500/20' },
  TRACEABILITY: { label: 'Truy xuất', color: 'bg-cyan-500/10 text-cyan-500 border-cyan-500/20' },
};

const SEVERITY_CONFIG = {
  CRITICAL: { label: 'Nghiêm trọng', icon: ShieldAlert, color: 'text-red-500 bg-red-500/10 border-red-500/20' },
  WARNING: { label: 'Cảnh báo', icon: AlertTriangle, color: 'text-amber-500 bg-amber-500/10 border-amber-500/20' },
  INFO: { label: 'Thông tin', icon: Info, color: 'text-blue-500 bg-blue-500/10 border-blue-500/20' },
};

function formatRelativeTime(dateString) {
  if (!dateString) return '';
  const date = new Date(dateString);
  const now = new Date();
  const diffSec = Math.floor((now - date) / 1000);
  if (diffSec < 60) return 'Vừa xong';
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin} phút trước`;
  const diffHours = Math.floor(diffMin / 60);
  if (diffHours < 24) return `${diffHours} giờ trước`;
  const diffDays = Math.floor(diffHours / 24);
  if (diffDays < 7) return `${diffDays} ngày trước`;
  return date.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric' });
}

export default function Notifications() {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();

  const userRole = localStorage.getItem('userRole') || 'FARMER';
  const isAdmin = userRole === 'ADMIN';

  // Active section tab: 'inbox' or 'broadcast'
  const requestedTab = searchParams.get('tab') || (searchParams.has('code') && searchParams.has('state') ? 'email' : null);
  const activeTab = ['inbox', 'email', 'settings', ...(isAdmin ? ['broadcast'] : [])].includes(requestedTab) ? requestedTab : 'inbox';

  // ── Inbox States ──────────────────────────────────────────────────────────
  const [notifications, setNotifications] = useState([]);
  const [loading, setLoading] = useState(false);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [selectedType, setSelectedType] = useState('ALL');
  const [searchQuery, setSearchQuery] = useState('');
  const [unreadCount, setUnreadCount] = useState(0);
  const readingIds = useRef(new Set());

  // ── Broadcast Admin States ────────────────────────────────────────────────
  const [history, setHistory] = useState([]);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [broadcastForm, setBroadcastForm] = useState({
    title: '',
    message: '',
    event_type: 'SYSTEM',
    severity: 'INFO',
    audience_type: 'ALL',
    target_role: 'FARM_MANAGER',
    target_farm_id: '',
    channels: ['IN_APP'],
    action_url: '',
  });
  const [farms, setFarms] = useState([]);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [showPreview, setShowPreview] = useState(false);

  // Fetch Inbox notifications
  const fetchNotifications = useCallback(async () => {
    try {
      setLoading(true);
      const params = new URLSearchParams();
      if (unreadOnly) params.append('unread_only', 'true');
      if (selectedType !== 'ALL') params.append('event_type', selectedType);
      params.append('limit', '50');

      const res = await api.get(`/notifications?${params.toString()}`);
      const items = Array.isArray(res) ? res : (res?.data || []);
      setNotifications(items);

      const countRes = await api.get('/notifications/unread-count');
      const count = countRes?.unread_count ?? countRes?.data?.unread_count ?? 0;
      setUnreadCount(count);
    } catch (err) {
      console.error('Error fetching notifications:', err);
    } finally {
      setLoading(false);
    }
  }, [unreadOnly, selectedType]);

  // Fetch Broadcast history & auxiliary data for Admin
  const fetchBroadcastHistory = useCallback(async () => {
    if (!isAdmin) return;
    try {
      setLoadingHistory(true);
      const [histRes, farmsRes] = await Promise.all([
        api.get('/notifications/admin/broadcasts'),
        api.get('/farms?limit=100').catch(() => []),
      ]);
      const histList = Array.isArray(histRes) ? histRes : (histRes?.data || []);
      const farmList = Array.isArray(farmsRes) ? farmsRes : (farmsRes?.data || []);
      setHistory(histList);
      setFarms(farmList);
      if (farmList.length > 0 && !broadcastForm.target_farm_id) {
        setBroadcastForm(prev => ({ ...prev, target_farm_id: farmList[0].id }));
      }
    } catch (err) {
      console.error('Error fetching broadcast data:', err);
    } finally {
      setLoadingHistory(false);
    }
  }, [isAdmin, broadcastForm.target_farm_id]);

  useEffect(() => {
    if (activeTab === 'inbox') {
      fetchNotifications();
    } else if (activeTab === 'broadcast' && isAdmin) {
      fetchBroadcastHistory();
    }
  }, [activeTab, fetchNotifications, fetchBroadcastHistory, isAdmin]);

  // Mark single as read
  const handleMarkAsRead = async notif => {
    if (readingIds.current.has(notif.id)) return;
    readingIds.current.add(notif.id);
    try {
      if (!notif.read_at) {
        await api.post(`/notifications/${notif.id}/read`);
        setNotifications(previous => unreadOnly
          ? previous.filter(item => item.id !== notif.id)
          : previous.map(item => item.id === notif.id ? { ...item, read_at: new Date().toISOString() } : item));
        setUnreadCount(previous => Math.max(0, previous - 1));
      }
      if (notif.metadata_json?.action_url) {
        const target = new URL(notif.metadata_json.action_url, window.location.origin);
        if (target.origin === window.location.origin) navigate(target.pathname + target.search + target.hash);
        else if (['http:', 'https:'].includes(target.protocol)) window.location.assign(target.href);
      }
    } catch (error) { toast.error(error.message || 'Không thể đánh dấu đã đọc'); }
    finally { readingIds.current.delete(notif.id); }
  };

  const handleMarkAllRead = async () => {
    try {
      await api.post('/notifications/mark-all-read');
      setNotifications(previous => unreadOnly ? [] : previous.map(item => ({ ...item, read_at: item.read_at || new Date().toISOString() })));
      setUnreadCount(0);
      toast.success('Đã đánh dấu tất cả thông báo là đã đọc');
    } catch (error) { toast.error(error.message || 'Có lỗi khi cập nhật trạng thái'); }
  };

  // Handle Admin broadcast submission
  const handleSendBroadcast = async (e) => {
    e?.preventDefault();
    if (!broadcastForm.title.trim() || !broadcastForm.message.trim()) {
      toast.error('Vui lòng nhập tiêu đề và nội dung thông báo');
      return;
    }
    if (broadcastForm.channels.length === 0) {
      toast.error('Vui lòng chọn ít nhất một kênh nhận');
      return;
    }

    try {
      setIsSubmitting(true);
      const payload = {
        title: broadcastForm.title,
        message: broadcastForm.message,
        event_type: broadcastForm.event_type,
        severity: broadcastForm.severity,
        audience_type: broadcastForm.audience_type,
        target_role: broadcastForm.audience_type === 'ROLE' ? broadcastForm.target_role : null,
        target_farm_id: broadcastForm.audience_type === 'FARM' ? broadcastForm.target_farm_id : null,
        channels: broadcastForm.channels,
        action_url: broadcastForm.action_url ? broadcastForm.action_url : null,
      };

      const res = await api.post('/notifications/admin/broadcast', payload);
      const count = res?.recipient_count ?? res?.data?.recipient_count ?? 0;
      toast.success(`Đã phát hành thông báo tới ${count} người dùng!`);

      // Reset form
      setBroadcastForm(prev => ({
        ...prev,
        title: '',
        message: '',
        action_url: '',
      }));
      setShowPreview(false);
      fetchBroadcastHistory();
    } catch (err) {
      const msg = err.response?.data?.detail || 'Lỗi khi phát hành thông báo';
      toast.error(msg);
    } finally {
      setIsSubmitting(false);
    }
  };

  // Filter inbox list by search
  const filteredNotifications = useMemo(() => {
    return notifications.filter(n => {
      if (!searchQuery.trim()) return true;
      const q = searchQuery.toLowerCase();
      return (
        n.title?.toLowerCase().includes(q) ||
        n.message?.toLowerCase().includes(q)
      );
    });
  }, [notifications, searchQuery]);

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="agri-page-heading">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-12 h-12 rounded-2xl bg-primary/10 text-primary flex items-center justify-center font-bold">
              <Bell size={24} />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-2xl font-bold tracking-tight text-foreground">
                  Trung tâm Thông báo
                </h1>
                {unreadCount > 0 && (
                  <span className="px-2.5 py-0.5 rounded-full text-xs font-bold bg-danger text-danger-foreground">
                    {unreadCount} mới
                  </span>
                )}
              </div>
              <p className="text-xs text-muted-foreground mt-0.5">
                Cập nhật tức thời các thông báo hệ thống, báo cáo canh tác và cảnh báo thiết bị
              </p>
            </div>
          </div>

          {/* Tab Selector */}
          <div className="agri-tabs flex flex-wrap items-center gap-2 min-w-0">
            <button
              onClick={() => setSearchParams({ tab: 'inbox' })}
              className={cn(
                "flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold transition-all cursor-pointer",
                activeTab === 'inbox'
                  ? "bg-card text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              )}
            >
              <Bell size={14} />
              <span>Hộp thư của tôi</span>
              {unreadCount > 0 && (
                <span className="w-2 h-2 rounded-full bg-danger animate-pulse" />
              )}
            </button>

            {isAdmin && (
              <button
                onClick={() => setSearchParams({ tab: 'broadcast' })}
                className={cn(
                  "flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold transition-all cursor-pointer",
                  activeTab === 'broadcast'
                    ? "bg-card text-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                )}
              >
                <Send size={14} />
                <span>Quản lý phát hành (Admin)</span>
              </button>
            )}

            <button
              onClick={() => setSearchParams({ tab: 'settings' })}
              className={cn(
                "flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold transition-all cursor-pointer",
                activeTab === 'settings'
                  ? "bg-card text-foreground shadow-sm font-bold"
                  : "text-muted-foreground hover:text-foreground"
              )}
            >
              <Sliders size={14} />
              <span>Cấu hình thông báo</span>
            </button>

            <button
              onClick={() => setSearchParams({ tab: 'email' })}
              className={cn(
                "flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold transition-all cursor-pointer",
                activeTab === 'email'
                  ? "bg-card text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              )}
            >
              <Mail size={14} />
              <span>Cảnh báo Email</span>
            </button>
          </div>
        </div>
      </div>

      {/* ── TAB 1: INBOX ─────────────────────────────────────────────────── */}
      {activeTab === 'inbox' && (
        <div className="space-y-4">
          {/* Controls Bar */}
          <div className="bg-card border border-border/60 rounded-2xl p-4 flex flex-col md:flex-row items-center justify-between gap-3 shadow-sm">
            {/* Search */}
            <div className="relative w-full md:w-80">
              <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
              <input
                type="text"
                placeholder="Tìm kiếm thông báo..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full pl-9 pr-4 py-2 rounded-xl text-xs bg-muted/40 border border-border/50 focus:outline-none focus:ring-2 focus:ring-primary/20"
              />
            </div>

            {/* Type Filters & Actions */}
            <div className="flex items-center gap-2 w-full md:w-auto overflow-x-auto pb-1 md:pb-0">
              <select
                value={selectedType}
                onChange={(e) => setSelectedType(e.target.value)}
                className="text-xs bg-muted/40 border border-border/50 rounded-xl px-3 py-2 text-foreground focus:outline-none"
              >
                <option value="ALL">Tất cả loại sự kiện</option>
                {Object.entries(EVENT_TYPE_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>{v.label}</option>
                ))}
              </select>

              <button
                onClick={() => setUnreadOnly(!unreadOnly)}
                className={cn(
                  "px-3 py-2 rounded-xl text-xs font-medium border transition-colors cursor-pointer whitespace-nowrap",
                  unreadOnly
                    ? "bg-primary text-primary-foreground border-primary"
                    : "bg-muted/40 text-muted-foreground border-border/50 hover:bg-muted"
                )}
              >
                Chưa đọc
              </button>

              <button
                onClick={handleMarkAllRead}
                disabled={unreadCount === 0}
                className="flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-semibold bg-primary/10 text-primary border border-primary/20 hover:bg-primary/20 transition-colors disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer whitespace-nowrap"
              >
                <CheckCheck size={14} />
                <span>Đọc tất cả</span>
              </button>

              <button
                onClick={fetchNotifications}
                className="p-2 rounded-xl text-muted-foreground hover:bg-muted border border-border/50 transition-colors cursor-pointer"
                title="Làm mới"
              >
                <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
              </button>
            </div>
          </div>

          {/* Notifications List */}
          {loading ? (
            <div className="p-12 text-center bg-card rounded-2xl border border-border/60">
              <RefreshCw size={24} className="animate-spin text-primary mx-auto mb-2" />
              <p className="text-xs text-muted-foreground">Đang tải thông báo...</p>
            </div>
          ) : filteredNotifications.length === 0 ? (
            <div className="p-16 text-center bg-card rounded-2xl border border-border/60">
              <Bell size={44} className="text-muted-foreground/30 mx-auto mb-3" />
              <h3 className="text-base font-semibold text-foreground">Không có thông báo nào</h3>
              <p className="text-xs text-muted-foreground mt-1 max-w-sm mx-auto">
                {unreadOnly ? "Bạn đã xem hết các thông báo mới!" : "Hiện chưa có thông báo nào được gửi đến bạn."}
              </p>
            </div>
          ) : (
            <div className="space-y-2.5">
              {filteredNotifications.map((notif) => {
                const typeConfig = EVENT_TYPE_LABELS[notif.event_type] || { label: notif.event_type, color: 'bg-muted text-foreground' };
                const sevConfig = SEVERITY_CONFIG[notif.severity] || SEVERITY_CONFIG.INFO;
                const SevIcon = sevConfig.icon;
                const isUnread = !notif.read_at;

                return (
                  <motion.div
                    key={notif.id}
                    initial={{ opacity: 0, y: 5 }}
                    animate={{ opacity: 1, y: 0 }}
                    onClick={() => handleMarkAsRead(notif)}
                    className={cn(
                      "p-4 rounded-2xl border transition-all cursor-pointer flex items-start gap-4",
                      isUnread
                        ? "bg-primary/5 border-primary/30 shadow-sm hover:border-primary/50"
                        : "bg-card border-border/50 hover:border-border/80 opacity-85 hover:opacity-100"
                    )}
                  >
                    {/* Severity / Type Icon */}
                    <div className={cn("w-10 h-10 rounded-xl flex items-center justify-center shrink-0 border", sevConfig.color)}>
                      <SevIcon size={20} />
                    </div>

                    {/* Content */}
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap mb-1">
                        <span className={cn("px-2 py-0.5 rounded-full text-[10px] font-semibold border", typeConfig.color)}>
                          {typeConfig.label}
                        </span>
                        <span className={cn("px-2 py-0.5 rounded-full text-[10px] font-semibold border", sevConfig.color)}>
                          {sevConfig.label}
                        </span>
                        <span className="text-[11px] text-muted-foreground ml-auto">
                          {formatRelativeTime(notif.created_at)}
                        </span>
                        {isUnread && (
                          <span className="w-2 h-2 rounded-full bg-danger animate-pulse" />
                        )}
                      </div>

                      <h4 className="text-sm font-bold text-foreground truncate">
                        {notif.title}
                      </h4>
                      <p className="text-xs text-muted-foreground mt-1 whitespace-pre-line leading-relaxed">
                        {notif.message}
                      </p>

                      {/* Action URL or meta */}
                      <div className="mt-3 flex items-center gap-3">
                        {notif.metadata_json?.action_url && (
                          <span className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline">
                            <span>Mở liên kết</span>
                            <ExternalLink size={12} />
                          </span>
                        )}
                        {notif.deliveries?.some(d => d.channel === 'EMAIL') && (
                          <span className="inline-flex items-center gap-1 text-[10px] text-muted-foreground">
                            <Mail size={12} />
                            <span>Đã gửi Email</span>
                          </span>
                        )}
                      </div>
                    </div>
                  </motion.div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* ── TAB 2: ADMIN BROADCAST MANAGEMENT ────────────────────────────── */}
      {activeTab === 'broadcast' && isAdmin && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Left: Compose Broadcast (7 cols) */}
          <div className="lg:col-span-7 bg-card border border-border/60 rounded-2xl p-6 shadow-sm space-y-5">
            <div className="flex items-center justify-between border-b border-border/50 pb-3">
              <div>
                <h2 className="text-base font-bold text-foreground">Phát hành Thông báo Hệ thống</h2>
                <p className="text-xs text-muted-foreground">Chỉ Quản trị viên được phép gửi thông báo tới người dùng</p>
              </div>
              <button
                type="button"
                onClick={() => setShowPreview(!showPreview)}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium border border-border/60 hover:bg-muted transition-colors cursor-pointer"
              >
                <Eye size={14} />
                <span>{showPreview ? 'Ẩn xem trước' : 'Xem trước'}</span>
              </button>
            </div>

            <form onSubmit={handleSendBroadcast} className="space-y-4">
              {/* Title */}
              <div>
                <label className="block text-xs font-semibold text-foreground mb-1">
                  Tiêu đề thông báo <span className="text-danger">*</span>
                </label>
                <input
                  type="text"
                  required
                  placeholder="VD: Bảo trì hệ thống cảm biến định kỳ..."
                  value={broadcastForm.title}
                  onChange={(e) => setBroadcastForm({ ...broadcastForm, title: e.target.value })}
                  className="w-full px-3.5 py-2.5 rounded-xl text-xs bg-muted/30 border border-border/60 focus:outline-none focus:ring-2 focus:ring-primary/20"
                />
              </div>

              {/* Event Type & Severity */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-foreground mb-1">Loại thông báo</label>
                  <select
                    value={broadcastForm.event_type}
                    onChange={(e) => setBroadcastForm({ ...broadcastForm, event_type: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl text-xs bg-muted/30 border border-border/60 text-foreground focus:outline-none"
                  >
                    {Object.entries(EVENT_TYPE_LABELS).map(([k, v]) => (
                      <option key={k} value={k}>{v.label}</option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-foreground mb-1">Mức độ nghiêm trọng</label>
                  <select
                    value={broadcastForm.severity}
                    onChange={(e) => setBroadcastForm({ ...broadcastForm, severity: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl text-xs bg-muted/30 border border-border/60 text-foreground focus:outline-none"
                  >
                    <option value="INFO">Thông tin (Info)</option>
                    <option value="WARNING">Cảnh báo (Warning)</option>
                    <option value="CRITICAL">Nghiêm trọng (Critical)</option>
                  </select>
                </div>
              </div>

              {/* Audience Scope */}
              <div className="bg-muted/20 border border-border/50 rounded-xl p-4 space-y-3">
                <label className="block text-xs font-semibold text-foreground">
                  Phạm vi người nhận <span className="text-danger">*</span>
                </label>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                  {[
                    { id: 'ALL', label: 'Tất cả người dùng' },
                    { id: 'ROLE', label: 'Theo nhóm vai trò' },
                    { id: 'FARM', label: 'Theo nông trại' },
                  ].map((aud) => (
                    <button
                      key={aud.id}
                      type="button"
                      onClick={() => setBroadcastForm({ ...broadcastForm, audience_type: aud.id })}
                      className={cn(
                        "px-3 py-2 rounded-xl text-xs font-medium border text-center transition-all cursor-pointer",
                        broadcastForm.audience_type === aud.id
                          ? "bg-primary text-primary-foreground border-primary font-bold shadow-sm"
                          : "bg-card text-muted-foreground border-border/60 hover:bg-muted"
                      )}
                    >
                      {aud.label}
                    </button>
                  ))}
                </div>

                {/* Conditional Sub-selectors */}
                {broadcastForm.audience_type === 'ROLE' && (
                  <div className="pt-2">
                    <label className="block text-[11px] text-muted-foreground mb-1">Chọn vai trò nhận:</label>
                    <select
                      value={broadcastForm.target_role}
                      onChange={(e) => setBroadcastForm({ ...broadcastForm, target_role: e.target.value })}
                      className="w-full px-3 py-2 rounded-xl text-xs bg-card border border-border/60 text-foreground focus:outline-none"
                    >
                      <option value="ADMIN">Quản trị viên (Admin)</option>
                      <option value="FARM_MANAGER">Quản lý trang trại (Farm Manager)</option>
                      <option value="FARMER">Nông dân (Farmer)</option>
                      <option value="AGRICULTURAL_EXPERT">Chuyên gia nông nghiệp (Agri Expert)</option>
                    </select>
                  </div>
                )}

                {broadcastForm.audience_type === 'FARM' && (
                  <div className="pt-2">
                    <label className="block text-[11px] text-muted-foreground mb-1">Chọn nông trại nhận:</label>
                    <select
                      value={broadcastForm.target_farm_id}
                      onChange={(e) => setBroadcastForm({ ...broadcastForm, target_farm_id: e.target.value })}
                      className="w-full px-3 py-2 rounded-xl text-xs bg-card border border-border/60 text-foreground focus:outline-none"
                    >
                      {farms.map((f) => (
                        <option key={f.id} value={f.id}>{f.name} ({f.location || 'N/A'})</option>
                      ))}
                    </select>
                  </div>
                )}
              </div>

              {/* Delivery Channels */}
              <div>
                <label className="block text-xs font-semibold text-foreground mb-2">Kênh phát hành</label>
                <div className="flex items-center gap-4">
                  <label className="flex items-center gap-2 text-xs text-foreground cursor-pointer">
                    <input
                      type="checkbox"
                      checked={broadcastForm.channels.includes('IN_APP')}
                      onChange={(e) => {
                        const next = e.target.checked
                          ? [...broadcastForm.channels, 'IN_APP']
                          : broadcastForm.channels.filter(c => c !== 'IN_APP');
                        setBroadcastForm({ ...broadcastForm, channels: next });
                      }}
                      className="rounded border-border"
                    />
                    <span>Thông báo ứng dụng (In-App)</span>
                  </label>

                  <label className="flex items-center gap-2 text-xs text-foreground cursor-pointer">
                    <input
                      type="checkbox"
                      checked={broadcastForm.channels.includes('EMAIL')}
                      onChange={(e) => {
                        const next = e.target.checked
                          ? [...broadcastForm.channels, 'EMAIL']
                          : broadcastForm.channels.filter(c => c !== 'EMAIL');
                        setBroadcastForm({ ...broadcastForm, channels: next });
                      }}
                      className="rounded border-border"
                    />
                    <span>Email / Gmail</span>
                  </label>
                </div>
              </div>

              {/* Action URL */}
              <div>
                <label className="block text-xs font-semibold text-foreground mb-1">
                  Liên kết chuyển hướng (Tùy chọn)
                </label>
                <input
                  type="text"
                  placeholder="/app/reports hoặc /app/dashboard"
                  value={broadcastForm.action_url}
                  onChange={(e) => setBroadcastForm({ ...broadcastForm, action_url: e.target.value })}
                  className="w-full px-3.5 py-2 rounded-xl text-xs bg-muted/30 border border-border/60 focus:outline-none"
                />
              </div>

              {/* Message Content */}
              <div>
                <label className="block text-xs font-semibold text-foreground mb-1">
                  Nội dung thông báo <span className="text-danger">*</span>
                </label>
                <textarea
                  required
                  rows={4}
                  placeholder="Nhập nội dung thông báo chi tiết..."
                  value={broadcastForm.message}
                  onChange={(e) => setBroadcastForm({ ...broadcastForm, message: e.target.value })}
                  className="w-full px-3.5 py-2.5 rounded-xl text-xs bg-muted/30 border border-border/60 focus:outline-none focus:ring-2 focus:ring-primary/20"
                />
              </div>

              {/* Submit */}
              <div className="pt-2">
                <button
                  type="submit"
                  disabled={isSubmitting}
                  className="w-full flex items-center justify-center gap-2 py-3 rounded-xl text-xs font-bold bg-primary text-primary-foreground shadow-lg shadow-primary/20 hover:opacity-95 transition-opacity disabled:opacity-50 cursor-pointer"
                >
                  {isSubmitting ? (
                    <>
                      <RefreshCw size={14} className="animate-spin" />
                      <span>Đang phát hành thông báo...</span>
                    </>
                  ) : (
                    <>
                      <Send size={14} />
                      <span>Phát hành ngay</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          </div>

          {/* Right: Live Preview & Delivery History (5 cols) */}
          <div className="lg:col-span-5 space-y-6">
            {/* Live Preview Card */}
            {showPreview && (
              <div className="bg-card border border-primary/40 rounded-2xl p-5 shadow-sm space-y-3">
                <div className="flex items-center gap-1.5 text-xs font-bold text-primary">
                  <Sparkles size={14} />
                  <span>Xem trước thông báo hiển thị cho người dùng</span>
                </div>

                <div className="p-3.5 rounded-xl bg-primary/5 border border-primary/20 space-y-2">
                  <div className="flex items-center gap-2">
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-blue-500/10 text-blue-500 border border-blue-500/20">
                      {broadcastForm.event_type}
                    </span>
                    <span className="text-[10px] text-muted-foreground ml-auto">Vừa xong</span>
                  </div>
                  <h4 className="text-xs font-bold text-foreground">
                    {broadcastForm.title || '(Chưa có tiêu đề)'}
                  </h4>
                  <p className="text-xs text-muted-foreground whitespace-pre-line">
                    {broadcastForm.message || '(Chưa có nội dung thông báo)'}
                  </p>
                </div>
              </div>
            )}

            {/* History Table */}
            <div className="bg-card border border-border/60 rounded-2xl p-5 shadow-sm space-y-4">
              <div className="flex items-center justify-between border-b border-border/50 pb-2">
                <h3 className="text-sm font-bold text-foreground">Lịch sử phát hành</h3>
                <button
                  onClick={fetchBroadcastHistory}
                  className="p-1.5 rounded-lg text-muted-foreground hover:bg-muted"
                  title="Làm mới"
                >
                  <RefreshCw size={13} className={loadingHistory ? "animate-spin" : ""} />
                </button>
              </div>

              {loadingHistory ? (
                <p className="text-xs text-muted-foreground text-center py-4">Đang tải lịch sử...</p>
              ) : history.length === 0 ? (
                <p className="text-xs text-muted-foreground text-center py-6">Chưa có thông báo nào được phát hành</p>
              ) : (
                <div className="space-y-3 max-h-[480px] overflow-y-auto custom-scrollbar pr-1">
                  {history.map((h, i) => (
                    <div key={i} className="p-3 rounded-xl bg-muted/20 border border-border/50 space-y-1.5">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-bold text-foreground truncate max-w-[200px]">
                          {h.title}
                        </span>
                        <span className="text-[10px] text-muted-foreground">
                          {formatRelativeTime(h.created_at)}
                        </span>
                      </div>

                      <div className="flex items-center justify-between text-[11px] text-muted-foreground">
                        <span>Đối tượng: <strong>{h.audience_type}</strong></span>
                        <span>Đã gửi: <strong>{h.total_recipients}</strong></span>
                      </div>

                      {/* Read rate bar */}
                      <div className="space-y-1">
                        <div className="flex items-center justify-between text-[10px] text-muted-foreground">
                          <span>Đã đọc: {h.read_count}/{h.total_recipients}</span>
                          <span className="font-semibold text-primary">{h.read_rate}%</span>
                        </div>
                        <div className="w-full h-1.5 bg-muted rounded-full overflow-hidden">
                          <div
                            className="h-full bg-primary rounded-full transition-all"
                            style={{ width: `${Math.min(100, h.read_rate)}%` }}
                          />
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* ── TAB: CẤU HÌNH THÔNG BÁO (NOTIFICATION SETTINGS) ──────────────── */}
      {activeTab === 'settings' && (
        <div className="mt-4">
          <NotificationSettings />
        </div>
      )}

      {/* ── TAB 3: EMAIL ALERTS ───────────────────────────────────────────── */}
      {activeTab === 'email' && (
        <div className="mt-4">
          <EmailAlerts />
        </div>
      )}
    </div>
  );
}
