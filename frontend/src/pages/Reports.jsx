import React, { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import { useSearchParams } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import {
  FileText, Download, Calendar, Activity, Map, Search,
  Clock, CheckCircle2, AlertTriangle, Play, Pause, Trash2,
  Plus, X, RefreshCw, Eye, Sparkles, Filter, ChevronRight,
  Send, Users, Mail, Bell, ShieldAlert, Check, Layers, MapPin
} from 'lucide-react';
import toast from 'react-hot-toast';
import api from '../lib/api';
import { downloadFile } from '../lib/downloadFile';
import { cn } from '../lib/utils';
import {
  REPORT_CATEGORIES,
  CATEGORY_COLORS,
  DATA_PERIODS,
  FREQUENCIES
} from '../lib/reportCatalog';

export default function Reports() {
  const [searchParams, setSearchParams] = useSearchParams();

  const userRole = localStorage.getItem('userRole') || 'FARMER';
  const isAdmin = userRole === 'ADMIN';
  const isManager = userRole === 'FARM_MANAGER';
  const canManageSchedule = isAdmin || isManager;

  // Dynamic farm selection with auto-fallback for admin/manager without default farm
  const [farms, setFarms] = useState([]);
  const [selectedFarmId, setSelectedFarmId] = useState(() => {
    const stored = localStorage.getItem('farmId');
    return (stored && stored !== 'undefined' && stored !== 'null') ? stored : '';
  });

  const effectiveFarmId = (selectedFarmId && selectedFarmId !== 'undefined' && selectedFarmId !== 'null')
    ? selectedFarmId
    : (farms[0]?.id || '');

  // Active section tab: 'library' (Thư viện báo cáo) or 'schedules' (Gửi định kỳ)
  const activeSection = canManageSchedule && searchParams.get('section') === 'schedules' ? 'schedules' : 'library';
  const changeSection = section => setSearchParams(previous => {
    const next = new URLSearchParams(previous);
    next.set('tab', 'reports'); next.set('section', section);
    return next;
  });

  // ── 1. REPORT LIBRARY STATES ──────────────────────────────────────────────
  const [catalog, setCatalog] = useState([]);
  const [loadingCatalog, setLoadingCatalog] = useState(false);
  const [selectedCategory, setSelectedCategory] = useState('ALL');
  const [searchQuery, setSearchQuery] = useState('');

  // Report Preview Modal State
  const [previewModalOpen, setPreviewModalOpen] = useState(false);
  const [selectedReport, setSelectedReport] = useState(null);
  const [previewData, setPreviewData] = useState(null);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [isExporting, setIsExporting] = useState(false);
  const previewRequestRef = useRef(0);
  const previewPeriodRef = useRef(null);
  const openedReportCodeRef = useRef(null);

  // ── 2. SCHEDULE MANAGEMENT STATES ─────────────────────────────────────────
  const [schedules, setSchedules] = useState([]);
  const [loadingSchedules, setLoadingSchedules] = useState(false);
  const [scheduleModalOpen, setScheduleModalOpen] = useState(false);
  const [usersList, setUsersList] = useState([]);
  const [userSearch, setUserSearch] = useState('');
  const [submittingSchedule, setSubmittingSchedule] = useState(false);

  const [scheduleForm, setScheduleForm] = useState({
    report_code: 'TQ-01',
    data_period: 'PREVIOUS_WEEK',
    frequency: 'WEEKLY',
    channels: ['IN_APP'],
    recipient_ids: [],
  });

  // Schedule Executions History Modal
  const [execHistoryModalOpen, setExecHistoryModalOpen] = useState(false);
  const [selectedScheduleForExec, setSelectedScheduleForExec] = useState(null);
  const [executions, setExecutions] = useState([]);
  const [loadingExecutions, setLoadingExecutions] = useState(false);

  // ── FETCH CATALOG ─────────────────────────────────────────────────────────
  const fetchCatalog = useCallback(async () => {
    try {
      setLoadingCatalog(true);
      const res = await api.get('/reports/catalog');
      const items = Array.isArray(res) ? res : (res?.data || []);
      setCatalog(items);
    } catch (err) {
      console.error('Error fetching report catalog:', err);
      toast.error('Không thể tải danh mục báo cáo');
    } finally {
      setLoadingCatalog(false);
    }
  }, []);

  // ── FETCH FARMS ───────────────────────────────────────────────────────────
  const fetchFarms = useCallback(async () => {
    try {
      const res = await api.get('/farms?limit=100');
      const farmList = Array.isArray(res) ? res : (res?.data || []);
      setFarms(farmList);
      if (farmList.length > 0) {
        const stored = localStorage.getItem('farmId');
        const found = farmList.find(f => f.id === stored);
        const resolvedId = found ? found.id : farmList[0].id;
        setSelectedFarmId(prev => {
          const current = farmList.some(farm => farm.id === prev) ? prev : resolvedId;
          localStorage.setItem('farmId', current);
          return current;
        });
      }
    } catch (err) {
      console.error('Error fetching farms in Reports:', err);
    }
  }, []);

  useEffect(() => {
    fetchFarms();
  }, [fetchFarms]);

  // ── FETCH SCHEDULES ───────────────────────────────────────────────────────
  const fetchSchedules = useCallback(async () => {
    const activeId = effectiveFarmId;
    if (!activeId || !canManageSchedule) return;
    try {
      setLoadingSchedules(true);
      const res = await api.get(`/reports/schedules?farm_id=${activeId}`);
      const items = Array.isArray(res) ? res : (res?.data || []);
      setSchedules(items);
    } catch (err) {
      console.error('Error fetching schedules:', err);
    } finally {
      setLoadingSchedules(false);
    }
  }, [effectiveFarmId, canManageSchedule]);

  // Fetch active users for schedule recipients
  const fetchUsers = useCallback(async () => {
    try {
      const res = await api.get(isAdmin ? '/users?is_active=true&page_size=100' : `/farms/${effectiveFarmId}/users?limit=100`);
      const items = Array.isArray(res) ? res : (res?.items || res?.data?.items || res?.data || []);
      setUsersList(items);
    } catch (err) {
      console.error('Error fetching users:', err);
    }
  }, [isAdmin, effectiveFarmId]);

  useEffect(() => {
    fetchCatalog();
  }, [fetchCatalog]);

  useEffect(() => {
    if (activeSection === 'schedules') {
      fetchSchedules();
      fetchUsers();
    }
  }, [activeSection, fetchSchedules, fetchUsers]);

  // ── PREVIEW REPORT ────────────────────────────────────────────────────────
  const handleOpenPreview = async (report) => {
    const targetFarmId = effectiveFarmId;
    if (!targetFarmId) { toast.error('Vui lòng chọn nông trại để xem báo cáo'); return; }
    const request = ++previewRequestRef.current;
    const end = new Date();
    const start = new Date(end); start.setDate(start.getDate() - 30);
    const period = { from_date: start.toISOString(), to_date: end.toISOString() };
    previewPeriodRef.current = null;
    setSelectedReport(report);
    setPreviewData(null);
    setPreviewModalOpen(true);
    try {
      setLoadingPreview(true);
      const res = await api.post('/reports/generate', {
        farm_id: targetFarmId,
        report_code: report.code,
        ...period,
      });
      const data = res?.report_code ? res : (res?.data || res);
      if (request === previewRequestRef.current) {
        previewPeriodRef.current = period;
        setPreviewData(data);
      }
    } catch (err) {
      if (request !== previewRequestRef.current) return;
      console.error('Error generating report preview:', err);
      let msg = 'Không thể tạo bản xem trước báo cáo';
      const detail = err.response?.data?.detail;
      if (typeof detail === 'string') {
        msg = detail;
      } else if (Array.isArray(detail) && detail[0]?.msg) {
        msg = detail[0].msg;
      } else if (err.message && !err.response) {
        msg = `Lỗi mạng hoặc máy chủ: ${err.message}`;
      }
      toast.error(msg);
      setPreviewData(null);
    } finally {
      if (request === previewRequestRef.current) setLoadingPreview(false);
    }
  };

  useEffect(() => {
    const code = searchParams.get('code');
    if (!code || !effectiveFarmId || !catalog.length || openedReportCodeRef.current === `${effectiveFarmId}:${code}`) return;
    const report = catalog.find(item => item.code === code);
    if (report) { openedReportCodeRef.current = `${effectiveFarmId}:${code}`; handleOpenPreview(report); }
  }, [searchParams, catalog, effectiveFarmId]);

  // ── EXPORT REPORT (PDF, EXCEL, CSV) ───────────────────────────────────────
  const handleExport = async (format) => {
    if (isExporting || loadingPreview || !previewData || !previewPeriodRef.current || previewData.status !== 'AVAILABLE' || userRole === 'FARMER') return;
    try {
      setIsExporting(true);
      await downloadFile(api, '/reports/catalog/export', `${selectedReport.code}.${format === 'EXCEL' ? 'xlsx' : format.toLowerCase()}`, {
        method: 'post', data: { farm_id: previewData.farm_id || effectiveFarmId, report_code: selectedReport.code, ...previewPeriodRef.current, format },
      });
      toast.success(`Xuất tệp ${format} thành công`);
    } catch (error) { toast.error(error.message || 'Không thể xuất báo cáo'); }
    finally { setIsExporting(false); }
  };

  // ── SCHEDULE ACTIONS ──────────────────────────────────────────────────────
  const handleCreateSchedule = async (e) => {
    e.preventDefault();
    const targetFarmId = effectiveFarmId;
    if (!targetFarmId) {
      toast.error('Vui lòng chọn Farm trước khi tạo lịch');
      return;
    }
    if (scheduleForm.channels.length === 0) { toast.error('Vui lòng chọn ít nhất một kênh nhận báo cáo'); return; }
    if (scheduleForm.recipient_ids.length === 0) {
      toast.error('Vui lòng chọn ít nhất một người nhận báo cáo');
      return;
    }

    const matchedDef = catalog.find(r => r.code === scheduleForm.report_code);
    try {
      setSubmittingSchedule(true);
      await api.post('/reports/schedules', {
        report_code: scheduleForm.report_code,
        report_name: matchedDef?.name || scheduleForm.report_code,
        farm_id: targetFarmId,
        data_period: scheduleForm.data_period,
        frequency: scheduleForm.frequency,
        channels: scheduleForm.channels,
        recipient_ids: scheduleForm.recipient_ids,
      });

      toast.success('Đã thiết lập lịch gửi báo cáo thành công!');
      setScheduleModalOpen(false);
      fetchSchedules();
    } catch (err) {
      const msg = err.response?.data?.detail || 'Có lỗi khi tạo lịch';
      toast.error(msg);
    } finally {
      setSubmittingSchedule(false);
    }
  };

  const handleToggleScheduleStatus = async (sch) => {
    const nextStatus = sch.status === 'ACTIVE' ? 'PAUSED' : 'ACTIVE';
    try {
      await api.put(`/reports/schedules/${sch.id}`, { status: nextStatus });
      setSchedules(prev => prev.map(s => s.id === sch.id ? { ...s, status: nextStatus } : s));
      toast.success(`Đã chuyển lịch sang trạng thái ${nextStatus === 'ACTIVE' ? 'Hoạt động' : 'Tạm dừng'}`);
    } catch (err) {
      toast.error('Không thể cập nhật trạng thái');
    }
  };

  const handleDeleteSchedule = async (schId) => {
    if (!window.confirm('Bạn có chắc chắn muốn xóa lịch gửi này?')) return;
    try {
      await api.delete(`/reports/schedules/${schId}`);
      setSchedules(prev => prev.filter(s => s.id !== schId));
      toast.success('Đã xóa lịch gửi báo cáo');
    } catch (err) {
      toast.error('Không thể xóa lịch');
    }
  };

  const handleRunNow = async (sch) => {
    try {
      toast.loading(`Đang khởi chạy báo cáo ${sch.report_code}...`, { id: 'run-now' });
      const result = await api.post(`/reports/schedules/${sch.id}/run-now`);
      const execution = result?.data || result;
      if (execution.status !== 'SUCCESS') throw new Error(execution.error_detail || 'Thực thi báo cáo chưa thành công');
      toast.success(`Đã hoàn thành và phát hành báo cáo ${sch.report_code}!`, { id: 'run-now' });
      fetchSchedules();
    } catch (err) {
      toast.error(err.message || 'Lỗi khi thực thi lịch gửi', { id: 'run-now' });
    }
  };

  const handleViewExecutions = async (sch) => {
    setSelectedScheduleForExec(sch);
    setExecHistoryModalOpen(true);
    try {
      setLoadingExecutions(true);
      const res = await api.get(`/reports/schedules/${sch.id}/executions`);
      const items = Array.isArray(res) ? res : (res?.data || []);
      setExecutions(items);
    } catch (err) {
      toast.error('Không thể tải lịch sử thực thi');
    } finally {
      setLoadingExecutions(false);
    }
  };

  // Filter Catalog
  const filteredCatalog = useMemo(() => {
    return catalog.filter((r) => {
      const matchesCategory = selectedCategory === 'ALL' || r.category === selectedCategory;
      const q = searchQuery.toLowerCase().trim();
      const matchesQuery = !q || r.code?.toLowerCase().includes(q) || r.name?.toLowerCase().includes(q) || r.description?.toLowerCase().includes(q);
      return matchesCategory && matchesQuery;
    });
  }, [catalog, selectedCategory, searchQuery]);

  // Filter Users in Schedule Modal
  const filteredUsers = useMemo(() => {
    if (!userSearch.trim()) return usersList;
    const q = userSearch.toLowerCase();
    return usersList.filter(u => u.email?.toLowerCase().includes(q) || u.full_name?.toLowerCase().includes(q));
  }, [usersList, userSearch]);

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Header & Section Navigation */}
      <div className="bg-card/70 backdrop-blur-md border border-border/60 rounded-2xl p-6 shadow-sm">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-12 h-12 rounded-2xl bg-primary/10 text-primary flex items-center justify-center font-bold">
              <FileText size={24} />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-2xl font-bold tracking-tight text-foreground">
                  Hệ thống Báo cáo Canh tác
                </h1>
                <span className="px-2.5 py-0.5 rounded-full text-xs font-bold bg-primary/10 text-primary border border-primary/20">
                  23 Mẫu chuẩn
                </span>
              </div>
              <p className="text-xs text-muted-foreground mt-0.5">
                Thư viện 23 mẫu báo cáo nông nghiệp chuyên sâu và hệ thống gửi định kỳ đa kênh tự động
              </p>
            </div>
          </div>

          {/* Actions: Farm Selector & Section Navigation */}
          <div className="flex flex-wrap items-center gap-3">
            {farms.length > 0 && (
              <div className="flex items-center gap-2 bg-muted/60 hover:bg-muted/90 transition-colors px-3 py-1.5 rounded-xl border border-border/60 shadow-2xs">
                <MapPin size={15} className="text-primary shrink-0" />
                <span className="text-xs text-muted-foreground font-semibold hidden md:inline">Trang trại:</span>
                <select
                  value={effectiveFarmId}
                  onChange={(e) => {
                    const newId = e.target.value;
                    ++previewRequestRef.current;
                    setPreviewModalOpen(false); setPreviewData(null);
                    setSelectedFarmId(newId);
                    localStorage.setItem('farmId', newId);
                    toast.success('Đã chọn nông trại');
                  }}
                  className="bg-transparent text-xs font-bold text-foreground focus:outline-none cursor-pointer pr-1"
                >
                  {farms.map((f) => (
                    <option key={f.id} value={f.id} className="bg-card text-foreground">
                      {f.name} {f.crop_type ? `(${f.crop_type})` : ''}
                    </option>
                  ))}
                </select>
              </div>
            )}

            {/* Section Selector */}
            <div className="flex items-center gap-2 bg-muted/60 p-1.5 rounded-xl border border-border/50">
              <button
                onClick={() => changeSection('library')}
                className={cn(
                  "flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold transition-all cursor-pointer",
                  activeSection === 'library'
                    ? "bg-card text-foreground shadow-sm font-bold"
                    : "text-muted-foreground hover:text-foreground"
                )}
              >
                <Layers size={14} />
                <span>Thư viện báo cáo</span>
              </button>

              {canManageSchedule && (
                <button
                  onClick={() => changeSection('schedules')}
                  className={cn(
                    "flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold transition-all cursor-pointer",
                    activeSection === 'schedules'
                      ? "bg-card text-foreground shadow-sm font-bold"
                      : "text-muted-foreground hover:text-foreground"
                  )}
                >
                  <Clock size={14} />
                  <span>Gửi định kỳ ({schedules.length})</span>
                </button>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* ── SECTION A: REPORT LIBRARY ────────────────────────────────────── */}
      {activeSection === 'library' && (
        <div className="space-y-6">
          {/* Categories & Search */}
          <div className="bg-card border border-border/60 rounded-2xl p-4 shadow-sm space-y-4">
            {/* Category Pills */}
            <div className="flex items-center gap-2 overflow-x-auto pb-1 no-scrollbar">
              {REPORT_CATEGORIES.map((cat) => (
                <button
                  key={cat.id}
                  onClick={() => setSelectedCategory(cat.id)}
                  className={cn(
                    "px-3.5 py-1.5 rounded-xl text-xs font-medium transition-all whitespace-nowrap cursor-pointer",
                    selectedCategory === cat.id
                      ? "bg-primary text-primary-foreground font-bold shadow-sm"
                      : "bg-muted/40 text-muted-foreground hover:bg-muted hover:text-foreground border border-border/40"
                  )}
                >
                  {cat.label}
                </button>
              ))}
            </div>

            {/* Search */}
            <div className="relative w-full max-w-md">
              <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
              <input
                type="text"
                placeholder="Tìm theo mã (TQ-01, SX-01...) hoặc tên báo cáo..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full pl-9 pr-4 py-2 rounded-xl text-xs bg-muted/40 border border-border/50 focus:outline-none focus:ring-2 focus:ring-primary/20"
              />
            </div>
          </div>

          {/* Report Cards Grid */}
          {loadingCatalog ? (
            <div className="p-16 text-center bg-card rounded-2xl border border-border/60">
              <RefreshCw size={28} className="animate-spin text-primary mx-auto mb-2" />
              <p className="text-xs text-muted-foreground">Đang tải 23 mẫu báo cáo...</p>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {filteredCatalog.map((report) => {
                const catColor = CATEGORY_COLORS[report.category] || 'bg-muted text-foreground';
                const isAvailable = report.status === 'AVAILABLE';

                return (
                  <motion.div
                    key={report.code}
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    className="bg-card border border-border/60 hover:border-primary/40 rounded-2xl p-5 shadow-sm hover:shadow-md transition-all flex flex-col justify-between"
                  >
                    <div>
                      {/* Badges Header */}
                      <div className="flex items-center justify-between gap-2 mb-2.5">
                        <span className="font-mono text-xs font-black px-2.5 py-1 rounded-lg bg-primary/10 text-primary border border-primary/20">
                          {report.code}
                        </span>
                        <div className="flex items-center gap-1.5">
                          <span className={cn("px-2 py-0.5 rounded-full text-[10px] font-semibold border", catColor)}>
                            {report.category_label || report.category}
                          </span>
                          <span className={cn(
                            "px-2 py-0.5 rounded-full text-[10px] font-semibold border",
                            isAvailable
                              ? "bg-emerald-500/10 text-emerald-500 border-emerald-500/20"
                              : "bg-amber-500/10 text-amber-500 border-amber-500/20"
                          )}>
                            {isAvailable ? 'Sẵn sàng' : 'Chưa đủ dữ liệu'}
                          </span>
                        </div>
                      </div>

                      {/* Title & Desc */}
                      <h3 className="text-sm font-bold text-foreground line-clamp-1 mb-1">
                        {report.name}
                      </h3>
                      <p className="text-xs text-muted-foreground line-clamp-2 leading-relaxed">
                        {report.description}
                      </p>

                      {/* Source & Metrics */}
                      <div className="mt-3 pt-3 border-t border-border/40 text-[11px] text-muted-foreground space-y-1">
                        <div>
                          <strong>Nguồn:</strong> {report.data_source}
                        </div>
                        {report.dependency_note && (
                          <div className="text-amber-500 font-medium text-[10px]">
                            ⚠️ {report.dependency_note}
                          </div>
                        )}
                      </div>
                    </div>

                    {/* Actions */}
                    <div className="mt-4 pt-3 border-t border-border/40 flex items-center justify-between gap-2">
                      <button
                        onClick={() => handleOpenPreview(report)}
                        className="flex-1 flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl text-xs font-semibold bg-primary text-primary-foreground hover:opacity-90 transition-opacity cursor-pointer shadow-sm shadow-primary/20"
                      >
                        <Eye size={13} />
                        <span>Xem trước</span>
                      </button>

                      {isAvailable && (
                        <div className="flex items-center gap-1">
                          <button
                            onClick={() => { setSelectedReport(report); handleExport('PDF'); }}
                            className="p-2 rounded-xl border border-border/60 hover:bg-muted text-muted-foreground hover:text-foreground text-xs"
                            title="Tải PDF"
                          >
                            PDF
                          </button>
                          <button
                            onClick={() => { setSelectedReport(report); handleExport('EXCEL'); }}
                            className="p-2 rounded-xl border border-border/60 hover:bg-muted text-muted-foreground hover:text-foreground text-xs"
                            title="Tải Excel"
                          >
                            XLS
                          </button>
                        </div>
                      )}
                    </div>
                  </motion.div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* ── SECTION B: REPORT SCHEDULING (PHASE 6) ───────────────────────── */}
      {activeSection === 'schedules' && canManageSchedule && (
        <div className="space-y-6">
          {/* Actions Bar */}
          <div className="bg-card border border-border/60 rounded-2xl p-4 flex flex-col sm:flex-row items-center justify-between gap-3 shadow-sm">
            <div>
              <h2 className="text-sm font-bold text-foreground">Danh sách Lịch gửi Báo cáo Tự động</h2>
              <p className="text-xs text-muted-foreground">Tự động tổng hợp và chuyển giao báo cáo định kỳ qua Email và Thông báo ứng dụng</p>
            </div>
            <button
              onClick={() => setScheduleModalOpen(true)}
              className="flex items-center gap-1.5 px-4 py-2.5 rounded-xl text-xs font-bold bg-primary text-primary-foreground shadow-sm shadow-primary/20 hover:opacity-90 transition-opacity cursor-pointer whitespace-nowrap"
            >
              <Plus size={15} />
              <span>Thiết lập lịch mới</span>
            </button>
          </div>

          {/* Schedules Table */}
          {loadingSchedules ? (
            <div className="p-16 text-center bg-card rounded-2xl border border-border/60">
              <RefreshCw size={24} className="animate-spin text-primary mx-auto mb-2" />
              <p className="text-xs text-muted-foreground">Đang tải danh sách lịch gửi...</p>
            </div>
          ) : schedules.length === 0 ? (
            <div className="p-16 text-center bg-card rounded-2xl border border-border/60">
              <Clock size={40} className="text-muted-foreground/30 mx-auto mb-3" />
              <h3 className="text-base font-semibold text-foreground">Chưa có lịch gửi tự động nào</h3>
              <p className="text-xs text-muted-foreground mt-1 max-w-sm mx-auto">
                Nhấn "Thiết lập lịch mới" để kích hoạt gửi định kỳ hằng ngày, tuần hoặc tháng.
              </p>
            </div>
          ) : (
            <div className="bg-card border border-border/60 rounded-2xl overflow-hidden shadow-sm">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-muted/40 border-b border-border/50 text-muted-foreground font-semibold">
                    <tr>
                      <th className="p-4">Báo cáo</th>
                      <th className="p-4">Kỳ số liệu</th>
                      <th className="p-4">Tần suất</th>
                      <th className="p-4">Kênh gửi</th>
                      <th className="p-4">Người nhận</th>
                      <th className="p-4">Lần chạy cuối</th>
                      <th className="p-4">Trạng thái</th>
                      <th className="p-4 text-right">Thao tác</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/40">
                    {schedules.map((sch) => {
                      const isActive = sch.status === 'ACTIVE';
                      return (
                        <tr key={sch.id} className="hover:bg-muted/20 transition-colors">
                          <td className="p-4">
                            <span className="font-mono font-bold text-primary mr-1.5">{sch.report_code}</span>
                            <span className="font-medium text-foreground">{sch.report_name}</span>
                          </td>
                          <td className="p-4 text-muted-foreground">
                            {DATA_PERIODS.find(p => p.value === sch.data_period)?.label || sch.data_period}
                          </td>
                          <td className="p-4 text-muted-foreground">
                            {FREQUENCIES.find(f => f.value === sch.frequency)?.label || sch.frequency}
                          </td>
                          <td className="p-4">
                            <div className="flex items-center gap-1.5">
                              {sch.channels?.includes('IN_APP') && (
                                <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-blue-500/10 text-blue-500 border border-blue-500/20">
                                  In-App
                                </span>
                              )}
                              {sch.channels?.includes('EMAIL') && (
                                <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-500/10 text-emerald-500 border border-emerald-500/20">
                                  Email
                                </span>
                              )}
                            </div>
                          </td>
                          <td className="p-4 text-muted-foreground">
                            {sch.recipient_ids?.length || 0} người nhận
                          </td>
                          <td className="p-4 text-muted-foreground text-[11px]">
                            {sch.last_run_at ? new Date(sch.last_run_at).toLocaleString('vi-VN') : 'Chưa chạy'}
                          </td>
                          <td className="p-4">
                            <span className={cn(
                              "px-2 py-0.5 rounded-full text-[10px] font-semibold border",
                              isActive
                                ? "bg-emerald-500/10 text-emerald-500 border-emerald-500/20"
                                : "bg-muted text-muted-foreground"
                            )}>
                              {isActive ? 'Hoạt động' : 'Tạm dừng'}
                            </span>
                          </td>
                          <td className="p-4 text-right">
                            <div className="flex items-center justify-end gap-1.5">
                              <button
                                onClick={() => handleRunNow(sch)}
                                className="p-1.5 rounded-lg border border-primary/20 text-primary hover:bg-primary/10 text-xs font-semibold"
                                title="Chạy ngay"
                              >
                                <Play size={13} />
                              </button>
                              <button
                                onClick={() => handleToggleScheduleStatus(sch)}
                                className="p-1.5 rounded-lg border border-border/60 hover:bg-muted text-muted-foreground"
                                title={isActive ? 'Tạm dừng' : 'Kích hoạt'}
                              >
                                {isActive ? <Pause size={13} /> : <Play size={13} />}
                              </button>
                              <button
                                onClick={() => handleViewExecutions(sch)}
                                className="p-1.5 rounded-lg border border-border/60 hover:bg-muted text-muted-foreground"
                                title="Lịch sử gửi"
                              >
                                <Clock size={13} />
                              </button>
                              <button
                                onClick={() => handleDeleteSchedule(sch.id)}
                                className="p-1.5 rounded-lg border border-danger/20 text-danger hover:bg-danger/10"
                                title="Xóa lịch"
                              >
                                <Trash2 size={13} />
                              </button>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* ── MODAL 1: REPORT PREVIEW MODAL ─────────────────────────────────── */}
      <AnimatePresence>
        {previewModalOpen && selectedReport && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="bg-card border border-border/60 rounded-2xl w-full max-w-4xl max-h-[90vh] overflow-hidden flex flex-col shadow-2xl"
            >
              {/* Modal Header */}
              <div className="p-5 border-b border-border/50 flex items-center justify-between">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-black px-2 py-0.5 rounded bg-primary/10 text-primary">
                      {selectedReport.code}
                    </span>
                    <h3 className="text-base font-bold text-foreground">{selectedReport.name}</h3>
                  </div>
                  <p className="text-xs text-muted-foreground mt-0.5">
                    Nông trại: <strong>{previewData?.farm_name || 'Đang xác định'}</strong> • Kỳ: {previewData?.from_date || 'N/A'} - {previewData?.to_date || 'N/A'}
                  </p>
                </div>
                <button
                  onClick={() => setPreviewModalOpen(false)}
                  className="p-1.5 rounded-xl text-muted-foreground hover:bg-muted"
                >
                  <X size={18} />
                </button>
              </div>

              {/* Modal Body */}
              <div className="flex-1 overflow-y-auto p-6 space-y-5 custom-scrollbar">
                {loadingPreview ? (
                  <div className="py-20 text-center">
                    <RefreshCw size={28} className="animate-spin text-primary mx-auto mb-2" />
                    <p className="text-xs text-muted-foreground">Đang tổng hợp dữ liệu báo cáo...</p>
                  </div>
                ) : !previewData ? (
                  <div className="py-12 text-center text-xs text-muted-foreground">
                    Không có dữ liệu cho báo cáo này.
                  </div>
                ) : previewData.status === 'DATA_PENDING' ? (
                  /* DATA PENDING NOTICE (ZERO FAKE DATA) */
                  <div className="p-6 rounded-2xl bg-amber-500/10 border border-amber-500/30 text-amber-500 space-y-3">
                    <div className="flex items-center gap-2 font-bold text-sm">
                      <ShieldAlert size={20} />
                      <span>Trạng thái: Chưa đủ dữ liệu thực tế (DATA_PENDING)</span>
                    </div>
                    <p className="text-xs leading-relaxed text-foreground">
                      {previewData.dependency_note}
                    </p>
                    <div className="text-[11px] text-muted-foreground border-t border-amber-500/20 pt-2">
                      💡 <em>Hệ thống Smart Farm tuân thủ nguyên tắc không tạo số liệu giả lập trong môi trường sản xuất. Báo cáo sẽ tự động hiển thị số liệu ngay sau khi module nghiệp vụ nguồn phát sinh dữ liệu thật.</em>
                    </div>
                  </div>
                ) : (
                  <>
                    {/* Summary KPIs */}
                    {Object.keys(previewData.summary_kpis || {}).length > 0 && (
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                        {Object.entries(previewData.summary_kpis).map(([kpiName, kpiVal]) => (
                          <div key={kpiName} className="p-3.5 rounded-xl bg-muted/20 border border-border/50">
                            <span className="text-[10px] text-muted-foreground block mb-0.5">{kpiName}</span>
                            <span className="text-base font-bold text-foreground">{String(kpiVal)}</span>
                          </div>
                        ))}
                      </div>
                    )}

                    {/* Table View */}
                    {previewData.table_rows?.length > 0 && (
                      <div className="border border-border/50 rounded-xl overflow-hidden">
                        <table className="w-full text-xs text-left">
                          <thead className="bg-muted/40 border-b border-border/50 font-semibold text-muted-foreground">
                            <tr>
                              {previewData.table_headers?.map((h, i) => (
                                <th key={i} className="p-3">{h}</th>
                              ))}
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-border/40">
                            {previewData.table_rows.map((row, idx) => (
                              <tr key={idx} className="hover:bg-muted/20">
                                {previewData.table_headers?.map((h, cIdx) => (
                                  <td key={cIdx} className="p-3 text-foreground">{row[h] ?? '-'}</td>
                                ))}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </>
                )}
              </div>

              {/* Modal Footer */}
              <div className="p-4 border-t border-border/50 bg-muted/20 flex items-center justify-between">
                <span className="text-[11px] text-muted-foreground">
                  Khởi tạo: {previewData?.generated_at || 'Mới đây'}
                </span>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => handleExport('PDF')}
                    disabled={isExporting || loadingPreview || !previewData || previewData.status !== 'AVAILABLE' || userRole === 'FARMER'}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-card border border-border/60 hover:bg-muted disabled:opacity-40"
                  >
                    <Download size={13} />
                    <span>Tải PDF</span>
                  </button>
                  <button
                    onClick={() => handleExport('EXCEL')}
                    disabled={isExporting || loadingPreview || !previewData || previewData.status !== 'AVAILABLE' || userRole === 'FARMER'}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-card border border-border/60 hover:bg-muted disabled:opacity-40"
                  >
                    <Download size={13} />
                    <span>Tải Excel</span>
                  </button>
                </div>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* ── MODAL 2: CREATE SCHEDULE MODAL ───────────────────────────────── */}
      <AnimatePresence>
        {scheduleModalOpen && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="bg-card border border-border/60 rounded-2xl w-full max-w-lg overflow-hidden shadow-2xl"
            >
              <div className="p-5 border-b border-border/50 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Clock size={18} className="text-primary" />
                  <h3 className="text-base font-bold text-foreground">Thiết lập Lịch gửi Báo cáo Định kỳ</h3>
                </div>
                <button onClick={() => setScheduleModalOpen(false)} className="p-1.5 rounded-xl text-muted-foreground hover:bg-muted">
                  <X size={18} />
                </button>
              </div>

              <form onSubmit={handleCreateSchedule} className="p-6 space-y-4 text-xs">
                {/* 1. Chọn báo cáo */}
                <div>
                  <label className="block font-semibold text-foreground mb-1">
                    1. Mẫu báo cáo <span className="text-danger">*</span>
                  </label>
                  <select
                    value={scheduleForm.report_code}
                    onChange={(e) => setScheduleForm({ ...scheduleForm, report_code: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl bg-muted/30 border border-border/60 text-foreground"
                  >
                    {catalog.map(r => (
                      <option key={r.code} value={r.code}>
                        [{r.code}] {r.name} ({r.category_label})
                      </option>
                    ))}
                  </select>
                </div>

                {/* 2. Kỳ số liệu & 3. Tần suất */}
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block font-semibold text-foreground mb-1">2. Kỳ số liệu</label>
                    <select
                      value={scheduleForm.data_period}
                      onChange={(e) => setScheduleForm({ ...scheduleForm, data_period: e.target.value })}
                      className="w-full px-3 py-2 rounded-xl bg-muted/30 border border-border/60 text-foreground"
                    >
                      {DATA_PERIODS.map(p => (
                        <option key={p.value} value={p.value}>{p.label}</option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="block font-semibold text-foreground mb-1">3. Tần suất gửi</label>
                    <select
                      value={scheduleForm.frequency}
                      onChange={(e) => setScheduleForm({ ...scheduleForm, frequency: e.target.value })}
                      className="w-full px-3 py-2 rounded-xl bg-muted/30 border border-border/60 text-foreground"
                    >
                      {FREQUENCIES.map(f => (
                        <option key={f.value} value={f.value}>{f.label}</option>
                      ))}
                    </select>
                  </div>
                </div>

                {/* 4. Chọn người nhận */}
                <div>
                  <div className="flex items-center justify-between mb-1">
                    <label className="font-semibold text-foreground">
                      4. Người nhận <span className="text-danger">*</span> ({scheduleForm.recipient_ids.length} đã chọn)
                    </label>
                  </div>
                  <input
                    type="text"
                    placeholder="Tìm tên hoặc email..."
                    value={userSearch}
                    onChange={(e) => setUserSearch(e.target.value)}
                    className="w-full px-3 py-1.5 rounded-lg bg-muted/40 border border-border/50 text-xs mb-2"
                  />
                  <div className="max-h-36 overflow-y-auto custom-scrollbar border border-border/50 rounded-xl p-2 space-y-1">
                    {filteredUsers.map(user => {
                      const isSelected = scheduleForm.recipient_ids.includes(user.id);
                      return (
                        <div
                          key={user.id}
                          onClick={() => {
                            const next = isSelected
                              ? scheduleForm.recipient_ids.filter(id => id !== user.id)
                              : [...scheduleForm.recipient_ids, user.id];
                            setScheduleForm({ ...scheduleForm, recipient_ids: next });
                          }}
                          className={cn(
                            "flex items-center justify-between p-2 rounded-lg cursor-pointer transition-colors",
                            isSelected ? "bg-primary/10 text-primary" : "hover:bg-muted/40 text-foreground"
                          )}
                        >
                          <div>
                            <span className="font-semibold block">{user.full_name || user.email}</span>
                            <span className="text-[10px] text-muted-foreground">{user.email} • {user.role}</span>
                          </div>
                          {isSelected && <Check size={14} className="text-primary" />}
                        </div>
                      );
                    })}
                  </div>
                </div>

                {/* 5. Kênh phát hành */}
                <div>
                  <label className="block font-semibold text-foreground mb-1.5">5. Kênh phát hành</label>
                  <div className="flex items-center gap-4">
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={scheduleForm.channels.includes('IN_APP')}
                        onChange={(e) => {
                          const next = e.target.checked
                            ? [...scheduleForm.channels, 'IN_APP']
                            : scheduleForm.channels.filter(c => c !== 'IN_APP');
                          setScheduleForm({ ...scheduleForm, channels: next });
                        }}
                      />
                      <span>Thông báo ứng dụng (In-App)</span>
                    </label>

                    <label className="flex items-center gap-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={scheduleForm.channels.includes('EMAIL')}
                        onChange={(e) => {
                          const next = e.target.checked
                            ? [...scheduleForm.channels, 'EMAIL']
                            : scheduleForm.channels.filter(c => c !== 'EMAIL');
                          setScheduleForm({ ...scheduleForm, channels: next });
                        }}
                      />
                      <span>Email / Gmail</span>
                    </label>
                  </div>
                </div>

                {/* Submit */}
                <div className="pt-2">
                  <button
                    type="submit"
                    disabled={submittingSchedule}
                    className="w-full py-2.5 rounded-xl font-bold bg-primary text-primary-foreground hover:opacity-90 transition-opacity disabled:opacity-50 cursor-pointer shadow-sm shadow-primary/20"
                  >
                    {submittingSchedule ? 'Đang lưu lịch...' : 'Lưu lịch gửi báo cáo'}
                  </button>
                </div>
              </form>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* ── MODAL 3: EXECUTION HISTORY MODAL ─────────────────────────────── */}
      <AnimatePresence>
        {execHistoryModalOpen && selectedScheduleForExec && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="bg-card border border-border/60 rounded-2xl w-full max-w-2xl overflow-hidden shadow-2xl"
            >
              <div className="p-5 border-b border-border/50 flex items-center justify-between">
                <div>
                  <h3 className="text-base font-bold text-foreground">
                    Lịch sử thực thi: {selectedScheduleForExec.report_code}
                  </h3>
                  <p className="text-xs text-muted-foreground">{selectedScheduleForExec.report_name}</p>
                </div>
                <button onClick={() => setExecHistoryModalOpen(false)} className="p-1.5 rounded-xl text-muted-foreground hover:bg-muted">
                  <X size={18} />
                </button>
              </div>

              <div className="p-5 max-h-[60vh] overflow-y-auto custom-scrollbar space-y-3">
                {loadingExecutions ? (
                  <p className="text-xs text-muted-foreground text-center py-6">Đang tải lịch sử...</p>
                ) : executions.length === 0 ? (
                  <p className="text-xs text-muted-foreground text-center py-6">Chưa có lượt thực thi nào được ghi nhận</p>
                ) : (
                  executions.map((ex) => (
                    <div key={ex.id} className="p-3.5 rounded-xl bg-muted/20 border border-border/50 space-y-1.5 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-foreground">
                          {new Date(ex.executed_at).toLocaleString('vi-VN')}
                        </span>
                        <span className={cn(
                          "px-2 py-0.5 rounded-full text-[10px] font-bold border",
                          ex.status === 'SUCCESS' ? "bg-emerald-500/10 text-emerald-500 border-emerald-500/20" : "bg-danger/10 text-danger border-danger/20"
                        )}>
                          {ex.status}
                        </span>
                      </div>
                      <div className="flex items-center justify-between text-muted-foreground text-[11px]">
                        <span>Người nhận: <strong>{ex.recipient_count}</strong></span>
                        <span>Kênh: <strong>{ex.channels_delivered?.join(', ')}</strong></span>
                      </div>
                      {ex.error_detail && (
                        <p className="text-danger text-[10px]">{ex.error_detail}</p>
                      )}
                    </div>
                  ))
                )}
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </div>
  );
}
