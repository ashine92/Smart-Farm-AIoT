import React, { useState, useEffect, useMemo, useRef, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import {
  AreaChart, Area, LineChart, Line, BarChart, Bar,
  XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  ReferenceLine, Legend, ComposedChart
} from 'recharts';
import {
  Activity, AlertCircle, AlertTriangle, ArrowRight, ArrowUpRight,
  BarChart3, Bot, Calendar, Check, CheckCircle2, ChevronDown, Clock,
  Cpu, Download, Droplets, ExternalLink, Eye, FileSpreadsheet, FileText,
  Filter, Flame, Info, Layers, Loader2, RefreshCw, ShieldAlert, Sparkles,
  Sprout, Sun, Thermometer, TrendingDown, TrendingUp, Waves, Wrench, X, Zap
} from 'lucide-react';
import * as XLSX from 'xlsx';
import toast from 'react-hot-toast';

import { cn } from '../lib/utils';
import api from '../lib/api';
import useStore from '../store/useStore';

// Agronomic target thresholds for MD2 Pineapple
const MD2_LIMITS = {
  soil_moisture: { min: 60, max: 75, warnLow: 50, warnHigh: 80, unit: '%' },
  temperature: { min: 22, max: 32, warnLow: 18, warnHigh: 34, unit: '°C' },
  soil_temperature: { min: 22, max: 30, warnLow: 20, warnHigh: 32, unit: '°C' },
  humidity: { min: 65, max: 80, warnLow: 50, warnHigh: 88, unit: '%' },
  ph: { min: 5.0, max: 6.0, warnLow: 4.5, warnHigh: 6.5, unit: 'pH' },
  ec: { min: 0.8, max: 1.8, warnLow: 0.4, warnHigh: 2.2, unit: 'mS/cm' },
};

export default function FarmAnalytics({ embedded = false, farmId = null, onSwitchTab = null }) {
  const navigate = useNavigate();

  // ── Filters & Scoping ──────────────────────────────────────────────────
  const [farms, setFarms] = useState([]);
  const [selectedFarmId, setSelectedFarmId] = useState(() => farmId || localStorage.getItem('farmId') || '');
  const [devices, setDevices] = useState([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState('ALL');
  const [timePreset, setTimePreset] = useState('7d'); // '24h' | '7d' | '30d' | 'custom'
  const [customFrom, setCustomFrom] = useState('');
  const [customTo, setCustomTo] = useState('');

  // Synchronize with incoming farmId prop
  useEffect(() => {
    if (farmId && farmId !== selectedFarmId) {
      setSelectedFarmId(farmId);
    }
  }, [farmId]);

  // ── Active Sub-Tab ─────────────────────────────────────────────────────
  // 'overview' | 'sensor' | 'irrigation' | 'anomalies' | 'ai'
  const [activeTab, setActiveTab] = useState('overview');

  // ── Data States ────────────────────────────────────────────────────────
  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);
  const [lastUpdated, setLastUpdated] = useState(null);

  const [overviewData, setOverviewData] = useState(null);
  const [detailData, setDetailData] = useState(null);
  const [aiInsightsData, setAiInsightsData] = useState(null);
  const [fao56Rec, setFao56Rec] = useState(null);

  // ── Sensor Tab Metric Selection ────────────────────────────────────────
  const [visibleMetrics, setVisibleMetrics] = useState({
    soil_moisture: true,
    soil_temperature: true,
    temperature: true,
    humidity: false,
    ph: false,
    ec: false,
    light: false,
  });

  // ── FAO-56 Scenario Modal State ────────────────────────────────────────
  const [isScenarioModalOpen, setIsScenarioModalOpen] = useState(false);
  const [scenarioDurationMin, setScenarioDurationMin] = useState(30);
  const [scenarioResult, setScenarioResult] = useState(null);
  const [scenarioLoading, setScenarioLoading] = useState(false);

  // ── Anomaly Filter ─────────────────────────────────────────────────────
  const [anomalySeverityFilter, setAnomalySeverityFilter] = useState('ALL');

  const abortControllerRef = useRef(null);

  // Calculate actual Date objects based on preset
  const calculateDateRange = useCallback(() => {
    const to = new Date();
    let from = new Date();
    if (timePreset === '24h') {
      from = new Date(to.getTime() - 24 * 60 * 60 * 1000);
    } else if (timePreset === '7d') {
      from = new Date(to.getTime() - 7 * 24 * 60 * 60 * 1000);
    } else if (timePreset === '30d') {
      from = new Date(to.getTime() - 30 * 24 * 60 * 60 * 1000);
    } else if (timePreset === 'custom' && customFrom && customTo) {
      from = new Date(customFrom);
      to.setTime(new Date(customTo).getTime());
    } else {
      from = new Date(to.getTime() - 7 * 24 * 60 * 60 * 1000);
    }
    return { from, to };
  }, [timePreset, customFrom, customTo]);

  // Load farms accessible by the user
  useEffect(() => {
    api.get('/farms?limit=50')
      .then(res => {
        const farmList = res.data || [];
        setFarms(farmList);
        if (farmList.length > 0) {
          const current = farmList.find(f => f.id === selectedFarmId) || farmList[0];
          setSelectedFarmId(current.id);
          localStorage.setItem('farmId', current.id);
        }
      })
      .catch(err => {
        console.error('Không thể tải danh sách nông trại:', err);
      });
  }, []);

  // Load devices for the selected farm
  useEffect(() => {
    if (!selectedFarmId) return;
    api.get(`/devices/?farm_id=${selectedFarmId}`)
      .then(res => {
        setDevices(res.data || []);
      })
      .catch(err => console.error('Không thể tải danh sách thiết bị:', err));
  }, [selectedFarmId]);

  // Fetch all analytics data with AbortController
  const fetchData = useCallback(async (isRefreshAction = false) => {
    if (!selectedFarmId) return;

    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    const controller = new AbortController();
    abortControllerRef.current = controller;

    if (isRefreshAction) setIsRefreshing(true);
    else setIsLoading(true);
    setErrorMsg(null);

    const { from, to } = calculateDateRange();
    const params = {
      farm_id: selectedFarmId,
      from: from.toISOString(),
      to: to.toISOString(),
      limit: 800,
    };

    try {
      // 1. Fetch Overview & Detail in parallel
      const [resOverview, resDetail, resFao] = await Promise.allSettled([
        api.get('/analytics/overview', { params, signal: controller.signal }),
        api.get('/analytics/detail', { params, signal: controller.signal }),
        api.get(`/irrigation/recommendation/${selectedFarmId}`, { signal: controller.signal }),
      ]);

      if (resOverview.status === 'fulfilled' && resOverview.value?.data) {
        setOverviewData(resOverview.value.data);
      }
      if (resDetail.status === 'fulfilled' && resDetail.value?.data) {
        setDetailData(resDetail.value.data);
      }
      if (resFao.status === 'fulfilled' && resFao.value?.data) {
        setFao56Rec(resFao.value.data);
      }

      // 2. Fetch AI Insights
      try {
        const aiRes = await api.post('/analytics/ai-insights', {
          farm_id: selectedFarmId,
          from: from.toISOString(),
          to: to.toISOString(),
        }, { signal: controller.signal });
        if (aiRes?.data) {
          setAiInsightsData(aiRes.data);
        }
      } catch (aiErr) {
        console.debug('AI insights fetch fallback:', aiErr);
      }

      setLastUpdated(new Date());
    } catch (err) {
      if (err.name !== 'CanceledError' && err.message !== 'canceled') {
        console.error('Lỗi khi tải dữ liệu phân tích:', err);
        setErrorMsg('Không thể tải dữ liệu phân tích từ máy chủ. Vui lòng thử lại.');
      }
    } finally {
      setIsLoading(false);
      setIsRefreshing(false);
    }
  }, [selectedFarmId, calculateDateRange]);

  // Trigger fetch whenever farm or timePreset changes
  useEffect(() => {
    fetchData();
    return () => {
      if (abortControllerRef.current) abortControllerRef.current.abort();
    };
  }, [fetchData]);

  // Run 3-scenario comparison modal
  const handleRunScenarioSimulation = async () => {
    if (!selectedFarmId) return;
    setScenarioLoading(true);
    try {
      const res = await api.post('/irrigation/scenarios', {
        farm_id: selectedFarmId,
        custom_duration_minutes: scenarioDurationMin,
      });
      if (res?.data) {
        setScenarioResult(res.data);
      }
    } catch (err) {
      console.error('Lỗi mô phỏng kịch bản:', err);
      toast.error('Không thể thực hiện mô phỏng kịch bản tưới.');
    } finally {
      setScenarioLoading(false);
    }
  };

  // Export full Excel report
  const handleExportExcel = () => {
    try {
      const wb = XLSX.utils.book_new();

      // Sheet 1: Raw Telemetry
      const rawPoints = (detailData?.items || []).map(item => ({
        'Thời gian': item.recorded_at || item.iso_timestamp,
        'Nhiệt độ khí (°C)': item.temperature,
        'Độ ẩm khí (%)': item.humidity,
        'Độ ẩm đất (%)': item.soil_moisture,
        'Nhiệt độ đất (°C)': item.soil_temperature,
        'pH đất': item.ph,
        'EC (mS/cm)': item.ec,
        'Đạm N (mg/kg)': item.npk_n,
        'Lân P (mg/kg)': item.npk_p,
        'Kali K (mg/kg)': item.npk_k,
        'Trạng thái bơm': item.pump === 1 ? 'BẬT' : 'TẮT',
      }));
      const wsRaw = XLSX.utils.json_to_sheet(rawPoints);
      XLSX.utils.book_append_sheet(wb, wsRaw, 'Dữ liệu cảm biến');

      // Sheet 2: Irrigation Events
      const irrEvents = (detailData?.irrigation_events || []).map(e => ({
        'Mã sự kiện': e.id,
        'Bắt đầu': e.start_time,
        'Kết thúc': e.end_time,
        'Thời lượng (phút)': e.duration_minutes,
        'Độ ẩm trước (%)': e.moisture_before,
        'Độ ẩm sau (%)': e.moisture_after,
        'Mức tăng độ ẩm (%)': e.moisture_change,
        'Lượng nước ước tính (Lít)': e.estimated_volume_liters,
      }));
      const wsIrr = XLSX.utils.json_to_sheet(irrEvents);
      XLSX.utils.book_append_sheet(wb, wsIrr, 'Lịch sử tưới');

      // Sheet 3: Anomalies
      const anomPoints = (detailData?.anomalies || []).map(a => ({
        'Mã bất thường': a.id,
        'Thời gian': a.timestamp,
        'Thiết bị': a.device_name,
        'Loại sự kiện': a.type_label,
        'Mức độ': a.severity,
        'Giá trị đo': `${a.observed_value ?? '--'} ${a.unit}`,
        'Quy tắc': a.threshold_description,
        'Mô tả': a.message,
      }));
      const wsAnom = XLSX.utils.json_to_sheet(anomPoints);
      XLSX.utils.book_append_sheet(wb, wsAnom, 'Cảnh báo bất thường');

      XLSX.writeFile(wb, `Bao_Cao_Phan_Tich_Nong_Nghiep_${selectedFarmId.slice(0, 8)}.xlsx`);
      toast.success('Xuất file Excel thành công!');
    } catch (err) {
      console.error('Lỗi xuất file Excel:', err);
      toast.error('Không thể xuất file Excel.');
    }
  };

  // Seamless navigation to AI Assistant tab with context prefilled
  const handleAskAI = () => {
    const activeFarmName = farms.find(f => f.id === selectedFarmId)?.name || 'Nông trại hiện tại';
    const contextPrompt = `Tôi đang xem tab Phân tích trang trại của ${activeFarmName}.\n` +
      `- Độ ẩm đất: ${overviewData?.metrics?.soil_moisture?.mean ?? '--'}% (Trạng thái: ${overviewData?.metrics?.soil_moisture?.status_label ?? 'Chưa rõ'})\n` +
      `- Nhiệt độ không khí: ${overviewData?.metrics?.temperature?.mean ?? '--'}°C\n` +
      `- Số cảnh báo bất thường: ${overviewData?.anomaly_count ?? 0}\n` +
      `- Khuyến nghị FAO-56: ${fao56Rec?.recommendation_status ?? 'Chưa tính toán'}\n\n` +
      `Hãy giải thích các rủi ro nông học và đề xuất phương án canh tác tối ưu cho dứa MD2 trong giai đoạn này.`;

    localStorage.setItem('initial_chat_prompt', contextPrompt);
    navigate('/app/chat');
  };

  // Filtered anomalies by severity
  const filteredAnomalies = useMemo(() => {
    const list = detailData?.anomalies || [];
    if (anomalySeverityFilter === 'ALL') return list;
    return list.filter(a => a.severity === anomalySeverityFilter);
  }, [detailData, anomalySeverityFilter]);

  // Formatted chart points
  const chartPoints = useMemo(() => {
    const items = detailData?.items || [];
    return items.map(item => {
      const d = new Date(item.timestamp || item.iso_timestamp);
      const timeStr = !isNaN(d.getTime())
        ? `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
        : item.recorded_at;
      return {
        ...item,
        timeLabel: timeStr,
      };
    }).reverse(); // Ascending order for time-series charts
  }, [detailData]);

  const activeFarmObj = farms.find(f => f.id === selectedFarmId);

  return (
    <div className="space-y-6 pb-12">
      {/* ── TOP HEADER & SHARED FILTER BAR ──────────────────────────────── */}
      <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-4 border-b border-border/40 pb-4">
        {!embedded ? (
          <div>
            <div className="flex items-center gap-2.5">
              <div className="p-2.5 rounded-xl bg-primary/10 text-primary">
                <BarChart3 size={24} />
              </div>
              <div>
                <h1 className="text-2xl font-bold tracking-tight text-foreground">
                  Phân tích Trang trại (Farm Analytics)
                </h1>
                <p className="text-xs text-muted-foreground mt-0.5">
                  Dữ liệu cảm biến thực tế, cân bằng nước FAO-56 & phát hiện bất thường cho dứa MD2
                </p>
              </div>
            </div>
          </div>
        ) : (
          <div>
            <h2 className="text-base font-bold text-foreground flex items-center gap-2">
              <BarChart3 size={18} className="text-primary" />
              <span>Phân Tích Chuyên Sâu & Cân Bằng Nước FAO-56</span>
            </h2>
            <p className="text-xs text-muted-foreground mt-0.5">
              Thống kê đa chiều, chuỗi thời gian, phát hiện bất thường & khuyến nghị tưới dứa MD2
            </p>
          </div>
        )}

        {/* Global Filter Toolbar */}
        <div className="flex flex-wrap items-center gap-2.5">
          {/* Farm Selector */}
          <div className="relative">
            <select
              value={selectedFarmId}
              onChange={(e) => {
                setSelectedFarmId(e.target.value);
                localStorage.setItem('farmId', e.target.value);
              }}
              className="bg-card border border-border/70 text-foreground text-xs font-semibold px-3 py-2 rounded-xl shadow-sm focus:outline-none focus:ring-1 focus:ring-primary appearance-none pr-8 cursor-pointer"
            >
              {farms.map(f => (
                <option key={f.id} value={f.id}>{f.name}</option>
              ))}
            </select>
            <ChevronDown size={14} className="absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none text-muted-foreground" />
          </div>

          {/* Device Selector */}
          <div className="relative">
            <select
              value={selectedDeviceId}
              onChange={(e) => setSelectedDeviceId(e.target.value)}
              className="bg-card border border-border/70 text-foreground text-xs font-semibold px-3 py-2 rounded-xl shadow-sm focus:outline-none focus:ring-1 focus:ring-primary appearance-none pr-8 cursor-pointer"
            >
              <option value="ALL">Tất cả thiết bị ({devices.length})</option>
              {devices.map(d => (
                <option key={d.id} value={d.id}>{d.name}</option>
              ))}
            </select>
            <ChevronDown size={14} className="absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none text-muted-foreground" />
          </div>

          {/* Time Preset Buttons */}
          <div className="flex bg-muted/60 p-1 rounded-xl border border-border/60 text-xs font-semibold">
            {[
              { id: '24h', label: '24 giờ' },
              { id: '7d', label: '7 ngày' },
              { id: '30d', label: '30 ngày' },
              { id: 'custom', label: 'Tùy chỉnh' },
            ].map(p => (
              <button
                key={p.id}
                onClick={() => setTimePreset(p.id)}
                className={cn(
                  "px-3 py-1.5 rounded-lg transition-all",
                  timePreset === p.id
                    ? "bg-primary text-white shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                )}
              >
                {p.label}
              </button>
            ))}
          </div>

          {/* Custom Date Pickers */}
          {timePreset === 'custom' && (
            <div className="flex items-center gap-1.5 text-xs">
              <input
                type="date"
                value={customFrom}
                onChange={e => setCustomFrom(e.target.value)}
                className="bg-card border border-border px-2 py-1.5 rounded-lg text-foreground focus:ring-1 focus:ring-primary"
              />
              <span className="text-muted-foreground">→</span>
              <input
                type="date"
                value={customTo}
                onChange={e => setCustomTo(e.target.value)}
                className="bg-card border border-border px-2 py-1.5 rounded-lg text-foreground focus:ring-1 focus:ring-primary"
              />
            </div>
          )}

          {/* Refresh Action */}
          <button
            onClick={() => fetchData(true)}
            disabled={isRefreshing || isLoading}
            className="p-2 rounded-xl bg-card border border-border/70 hover:bg-muted text-muted-foreground hover:text-foreground transition-colors shadow-sm disabled:opacity-50"
            title="Làm mới dữ liệu"
          >
            <RefreshCw size={15} className={cn(isRefreshing && "animate-spin text-primary")} />
          </button>

          {/* Export Excel */}
          <button
            onClick={handleExportExcel}
            className="flex items-center gap-1.5 bg-card hover:bg-muted border border-border/70 text-foreground text-xs font-semibold px-3 py-2 rounded-xl shadow-sm transition-colors"
          >
            <Download size={14} className="text-primary" />
            <span className="hidden sm:inline">Xuất Excel</span>
          </button>
        </div>
      </div>

      {/* ── METADATA & DATA STATUS BAR ─────────────────────────────────── */}
      <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-muted-foreground bg-muted/30 px-4 py-2.5 rounded-xl border border-border/40">
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-1.5">
            <span className={cn(
              "w-2 h-2 rounded-full",
              overviewData?.total_data_points > 0 ? "bg-emerald-500 animate-pulse" : "bg-amber-500"
            )} />
            <span className="font-medium text-foreground">
              {overviewData?.total_data_points > 0 ? 'Dữ liệu kết nối ThingsBoard' : 'Chưa có bản ghi mới'}
            </span>
          </div>
          <span>Tổng số điểm: <strong className="text-foreground font-semibold">{overviewData?.total_data_points ?? 0}</strong></span>
          <span>Chất lượng dữ liệu: <strong className="text-foreground font-semibold">{overviewData?.data_quality_pct ?? 0}%</strong></span>
        </div>

        <div className="flex items-center gap-3">
          {lastUpdated && (
            <span className="flex items-center gap-1">
              <Clock size={12} /> Cập nhật: {lastUpdated.toLocaleTimeString()}
            </span>
          )}
          <span className="text-muted-foreground/60">|</span>
          <span className="text-[11px] bg-primary/10 text-primary font-medium px-2 py-0.5 rounded-md">
            Chuẩn dứa MD2 (FAO-56)
          </span>
        </div>
      </div>

      {/* ── SUB-TAB NAVIGATION ─────────────────────────────────────────── */}
      <div className="flex border-b border-border/60 gap-2 overflow-x-auto pb-1 text-sm font-semibold">
        {[
          { id: 'overview', label: '1. Tổng quan', icon: Activity, count: null },
          { id: 'sensor', label: '2. Phân tích Cảm biến', icon: TrendingUp, count: null },
          { id: 'irrigation', label: '3. Tưới tiêu & FAO-56', icon: Droplets, badge: 'Trọng tâm' },
          { id: 'anomalies', label: '4. Phát hiện Bất thường', icon: ShieldAlert, count: overviewData?.anomaly_count },
          { id: 'ai', label: '5. Phân tích Thông minh AI', icon: Sparkles, count: null },
        ].map(tab => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={cn(
              "flex items-center gap-2 px-4 py-2.5 rounded-t-xl transition-all border-b-2 whitespace-nowrap",
              activeTab === tab.id
                ? "border-primary text-primary bg-primary/5 font-bold"
                : "border-transparent text-muted-foreground hover:text-foreground hover:bg-muted/30"
            )}
          >
            <tab.icon size={16} />
            <span>{tab.label}</span>
            {tab.badge && (
              <span className="text-[10px] bg-primary/20 text-primary px-1.5 py-0.5 rounded-md uppercase font-extrabold">
                {tab.badge}
              </span>
            )}
            {tab.count != null && tab.count > 0 && (
              <span className="text-[10px] bg-rose-500/20 text-rose-600 dark:text-rose-400 px-1.5 py-0.2 rounded-full font-bold">
                {tab.count}
              </span>
            )}
          </button>
        ))}
      </div>

      {/* ── ERROR STATE ────────────────────────────────────────────────── */}
      {errorMsg && (
        <div className="p-4 rounded-xl bg-destructive/10 border border-destructive/30 text-destructive flex items-center justify-between gap-3 text-sm">
          <div className="flex items-center gap-2">
            <AlertCircle size={18} />
            <span>{errorMsg}</span>
          </div>
          <button
            onClick={() => fetchData(true)}
            className="px-3 py-1 bg-destructive text-white rounded-lg text-xs font-semibold hover:bg-destructive/90"
          >
            Thử lại
          </button>
        </div>
      )}

      {/* ── LOADING SKELETON ───────────────────────────────────────────── */}
      {isLoading && (
        <div className="space-y-6 animate-pulse">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {[1, 2, 3, 4].map(i => (
              <div key={i} className="h-32 bg-muted/40 rounded-xl border border-border/40" />
            ))}
          </div>
          <div className="h-96 bg-muted/40 rounded-xl border border-border/40" />
        </div>
      )}

      {/* ── TAB 1: OVERVIEW (TỔNG QUAN) ─────────────────────────────────── */}
      {!isLoading && activeTab === 'overview' && (
        <div className="space-y-6">
          {/* Agronomic KPI Grid */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {/* Soil Moisture */}
            <div className="glass-card p-5">
              <div className="flex items-start justify-between">
                <div>
                  <div className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">Độ ẩm đất trung bình</div>
                  <div className="text-3xl font-extrabold text-foreground mt-2 tabular-nums">
                    {overviewData?.metrics?.soil_moisture?.mean != null
                      ? `${overviewData.metrics.soil_moisture.mean}%`
                      : '--'}
                  </div>
                </div>
                <div className="p-2.5 rounded-xl bg-blue-500/10 text-blue-500">
                  <Droplets size={22} />
                </div>
              </div>
              <div className="mt-3 pt-3 border-t border-border/40 flex items-center justify-between text-xs">
                <span className="text-muted-foreground">
                  Min: <strong className="text-foreground">{overviewData?.metrics?.soil_moisture?.min ?? '--'}%</strong> • Max: <strong className="text-foreground">{overviewData?.metrics?.soil_moisture?.max ?? '--'}%</strong>
                </span>
                <span className={cn(
                  "font-bold px-2 py-0.5 rounded-md text-[11px]",
                  overviewData?.metrics?.soil_moisture?.status === 'OPTIMAL' ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400" :
                  overviewData?.metrics?.soil_moisture?.status === 'WARNING' ? "bg-amber-500/10 text-amber-600 dark:text-amber-400" :
                  "bg-rose-500/10 text-rose-600 dark:text-rose-400"
                )}>
                  {overviewData?.metrics?.soil_moisture?.status_label || 'Chưa đủ mẫu'}
                </span>
              </div>
            </div>

            {/* Air Temperature */}
            <div className="glass-card p-5">
              <div className="flex items-start justify-between">
                <div>
                  <div className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">Nhiệt độ không khí</div>
                  <div className="text-3xl font-extrabold text-foreground mt-2 tabular-nums">
                    {overviewData?.metrics?.temperature?.mean != null
                      ? `${overviewData.metrics.temperature.mean}°C`
                      : '--'}
                  </div>
                </div>
                <div className="p-2.5 rounded-xl bg-amber-500/10 text-amber-500">
                  <Thermometer size={22} />
                </div>
              </div>
              <div className="mt-3 pt-3 border-t border-border/40 flex items-center justify-between text-xs">
                <span className="text-muted-foreground">
                  Min: <strong className="text-foreground">{overviewData?.metrics?.temperature?.min ?? '--'}°C</strong> • Max: <strong className="text-foreground">{overviewData?.metrics?.temperature?.max ?? '--'}°C</strong>
                </span>
                <span className={cn(
                  "font-bold px-2 py-0.5 rounded-md text-[11px]",
                  overviewData?.metrics?.temperature?.status === 'OPTIMAL' ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400" : "bg-amber-500/10 text-amber-600 dark:text-amber-400"
                )}>
                  {overviewData?.metrics?.temperature?.status_label || 'Chưa đủ mẫu'}
                </span>
              </div>
            </div>

            {/* Soil Temperature */}
            <div className="glass-card p-5">
              <div className="flex items-start justify-between">
                <div>
                  <div className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">Nhiệt độ vùng rễ (Đất)</div>
                  <div className="text-3xl font-extrabold text-foreground mt-2 tabular-nums">
                    {overviewData?.metrics?.soil_temperature?.mean != null
                      ? `${overviewData.metrics.soil_temperature.mean}°C`
                      : '--'}
                  </div>
                </div>
                <div className="p-2.5 rounded-xl bg-orange-500/10 text-orange-500">
                  <Flame size={22} />
                </div>
              </div>
              <div className="mt-3 pt-3 border-t border-border/40 flex items-center justify-between text-xs">
                <span className="text-muted-foreground">
                  Min: <strong className="text-foreground">{overviewData?.metrics?.soil_temperature?.min ?? '--'}°C</strong> • Max: <strong className="text-foreground">{overviewData?.metrics?.soil_temperature?.max ?? '--'}°C</strong>
                </span>
                <span className="font-bold px-2 py-0.5 rounded-md text-[11px] bg-emerald-500/10 text-emerald-600 dark:text-emerald-400">
                  {overviewData?.metrics?.soil_temperature?.status_label || 'Chưa đủ mẫu'}
                </span>
              </div>
            </div>

            {/* Air Humidity */}
            <div className="glass-card p-5">
              <div className="flex items-start justify-between">
                <div>
                  <div className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">Độ ẩm không khí</div>
                  <div className="text-3xl font-extrabold text-foreground mt-2 tabular-nums">
                    {overviewData?.metrics?.humidity?.mean != null
                      ? `${overviewData.metrics.humidity.mean}%`
                      : '--'}
                  </div>
                </div>
                <div className="p-2.5 rounded-xl bg-sky-500/10 text-sky-500">
                  <Waves size={22} />
                </div>
              </div>
              <div className="mt-3 pt-3 border-t border-border/40 flex items-center justify-between text-xs">
                <span className="text-muted-foreground">
                  Độ lệch chuẩn: <strong className="text-foreground">±{overviewData?.metrics?.humidity?.std_dev ?? 0}%</strong>
                </span>
                <span className="font-bold px-2 py-0.5 rounded-md text-[11px] bg-emerald-500/10 text-emerald-600 dark:text-emerald-400">
                  {overviewData?.metrics?.humidity?.status_label || 'Chưa đủ mẫu'}
                </span>
              </div>
            </div>

            {/* Soil pH & EC */}
            <div className="glass-card p-5">
              <div className="flex items-start justify-between">
                <div>
                  <div className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">pH & EC Đất</div>
                  <div className="text-2xl font-extrabold text-foreground mt-2 tabular-nums">
                    {overviewData?.metrics?.ph?.mean != null ? `${overviewData.metrics.ph.mean} pH` : '--'}
                    <span className="text-sm font-semibold text-muted-foreground ml-2">
                      | {overviewData?.metrics?.ec?.mean != null ? `${overviewData.metrics.ec.mean} mS/cm` : '--'}
                    </span>
                  </div>
                </div>
                <div className="p-2.5 rounded-xl bg-emerald-500/10 text-emerald-500">
                  <Sprout size={22} />
                </div>
              </div>
              <div className="mt-3 pt-3 border-t border-border/40 flex items-center justify-between text-xs text-muted-foreground">
                <span>Ngưỡng chuẩn: pH 5.0–6.0</span>
                <span className="text-primary font-bold">Thích hợp MD2</span>
              </div>
            </div>

            {/* Irrigation Runtime & Cycles */}
            <div className="glass-card p-5">
              <div className="flex items-start justify-between">
                <div>
                  <div className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">Hoạt động máy bơm</div>
                  <div className="text-2xl font-extrabold text-foreground mt-2 tabular-nums">
                    {overviewData?.pump_summary?.event_count ?? 0} chu kỳ
                    <span className="text-sm font-semibold text-muted-foreground ml-2">
                      ({overviewData?.pump_summary?.total_runtime_minutes ?? 0} phút)
                    </span>
                  </div>
                </div>
                <div className="p-2.5 rounded-xl bg-indigo-500/10 text-indigo-500">
                  <Zap size={22} />
                </div>
              </div>
              <div className="mt-3 pt-3 border-t border-border/40 flex items-center justify-between text-xs text-muted-foreground">
                <span>Ước tính: <strong className="text-foreground">{(overviewData?.pump_summary?.total_estimated_volume_liters ?? 0).toLocaleString()} L</strong></span>
                <span className="text-[10px] text-muted-foreground italic">(5 m³/h danh định)</span>
              </div>
            </div>

            {/* Anomaly Alerts */}
            <div className="glass-card p-5">
              <div className="flex items-start justify-between">
                <div>
                  <div className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">Cảnh báo bất thường</div>
                  <div className="text-3xl font-extrabold text-foreground mt-2 tabular-nums">
                    {overviewData?.anomaly_count ?? 0}
                  </div>
                </div>
                <div className={cn(
                  "p-2.5 rounded-xl",
                  (overviewData?.anomaly_count ?? 0) > 0 ? "bg-rose-500/10 text-rose-500" : "bg-emerald-500/10 text-emerald-500"
                )}>
                  <ShieldAlert size={22} />
                </div>
              </div>
              <div className="mt-3 pt-3 border-t border-border/40 flex items-center justify-between text-xs">
                <span className="text-muted-foreground">Lọc theo quy tắc Rule-based</span>
                <button
                  onClick={() => setActiveTab('anomalies')}
                  className="text-primary font-bold flex items-center gap-1 hover:underline"
                >
                  Xem chi tiết <ArrowRight size={12} />
                </button>
              </div>
            </div>

            {/* FAO-56 Quick Recommendation */}
            <div className="glass-card p-5 bg-gradient-to-br from-primary/10 via-card to-card border-primary/30">
              <div className="flex items-start justify-between">
                <div>
                  <div className="text-xs font-semibold text-primary uppercase tracking-wider">Khuyến nghị FAO-56</div>
                  <div className="text-xl font-extrabold text-foreground mt-2">
                    {fao56Rec?.recommendation_status === 'IRRIGATION_RECOMMENDED' ? 'Cần tưới bù ẩm' :
                     fao56Rec?.recommendation_status === 'NO_IRRIGATION_NEEDED' ? 'Đất đủ ẩm' :
                     fao56Rec?.recommendation_status === 'INSUFFICIENT_DATA' ? 'Chưa đủ dữ liệu' : 'Tối ưu'}
                  </div>
                </div>
                <div className="p-2.5 rounded-xl bg-primary text-white">
                  <Droplets size={22} />
                </div>
              </div>
              <div className="mt-3 pt-3 border-t border-border/40 flex items-center justify-between text-xs">
                <span className="text-muted-foreground">
                  ET₀: <strong className="text-foreground">{fao56Rec?.et0_mm_day ?? 0} mm</strong> • ETc: <strong className="text-foreground">{fao56Rec?.etc_mm_day ?? 0} mm</strong>
                </span>
                <button
                  onClick={() => setActiveTab('irrigation')}
                  className="text-primary font-bold flex items-center gap-1 hover:underline"
                >
                  Mô hình <ArrowRight size={12} />
                </button>
              </div>
            </div>
          </div>

          {/* Quick Summary Agronomic Callout */}
          <div className="glass-card p-6 border-l-4 border-l-primary flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <Bot size={18} className="text-primary" />
                <h3 className="font-bold text-base text-foreground">Tổng kết nông học dứa MD2</h3>
              </div>
              <p className="text-xs text-muted-foreground leading-relaxed max-w-3xl">
                {aiInsightsData?.environment_summary || 'Hệ thống đang đối chiếu dữ liệu vi khí hậu và độ ẩm đất tầng rễ (10–30 cm). Cây dứa MD2 là giống mọng nước quang hợp CAM, mức thoát hơi nước ban ngày thấp hơn cây thông thường (Kc = 0.30–0.50).'}
              </p>
            </div>
            <div className="flex items-center gap-3">
              <button
                onClick={handleAskAI}
                className="bg-primary hover:bg-primary-hover text-white text-xs font-bold px-4 py-2.5 rounded-xl shadow-md shadow-primary/20 transition-all flex items-center gap-1.5 whitespace-nowrap"
              >
                <Sparkles size={14} /> Hỏi Trợ lý AI về kết quả
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ── TAB 2: SENSOR ANALYTICS (PHÂN TÍCH CẢM BIẾN) ────────────────── */}
      {!isLoading && activeTab === 'sensor' && (
        <div className="space-y-6">
          {/* Chart Controls & Metric Toggles */}
          <div className="glass-card p-5 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h3 className="text-base font-bold text-foreground">Biểu đồ Lịch sử Telemetry Chuỗi thời gian</h3>
                <p className="text-xs text-muted-foreground mt-0.5">
                  Theo dõi biến động và so sánh trực quan với ngưỡng an toàn sinh lý dứa MD2
                </p>
              </div>

              {/* Metric Selectors */}
              <div className="flex flex-wrap items-center gap-2">
                {[
                  { key: 'soil_moisture', label: 'Độ ẩm đất (%)', color: '#3B82F6' },
                  { key: 'temperature', label: 'Nhiệt độ khí (°C)', color: '#F59E0B' },
                  { key: 'soil_temperature', label: 'Nhiệt độ đất (°C)', color: '#EF4444' },
                  { key: 'humidity', label: 'Độ ẩm khí (%)', color: '#06B6D4' },
                  { key: 'ph', label: 'pH', color: '#10B981' },
                  { key: 'ec', label: 'EC (mS/cm)', color: '#8B5CF6' },
                ].map(m => (
                  <button
                    key={m.key}
                    onClick={() => setVisibleMetrics(prev => ({ ...prev, [m.key]: !prev[m.key] }))}
                    className={cn(
                      "text-xs font-semibold px-2.5 py-1 rounded-lg border transition-all flex items-center gap-1.5",
                      visibleMetrics[m.key]
                        ? "bg-card border-current shadow-sm"
                        : "bg-muted/40 text-muted-foreground border-transparent opacity-60"
                    )}
                    style={{ color: visibleMetrics[m.key] ? m.color : undefined }}
                  >
                    <span className="w-2 h-2 rounded-full" style={{ backgroundColor: m.color }} />
                    {m.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Time-series Chart */}
            <div className="h-[420px] w-full pt-2">
              {chartPoints.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={chartPoints} margin={{ top: 15, right: 15, left: -10, bottom: 0 }}>
                    <defs>
                      <linearGradient id="gradSoilMoisture" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#3B82F6" stopOpacity={0.25} />
                        <stop offset="95%" stopColor="#3B82F6" stopOpacity={0.0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} opacity={0.6} />
                    <XAxis
                      dataKey="timeLabel"
                      stroke="hsl(var(--muted-foreground))"
                      tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                      minTickGap={40}
                    />
                    {/* Left Axis: Percentages & pH */}
                    <YAxis
                      yAxisId="left"
                      domain={['auto', 'auto']}
                      stroke="hsl(var(--muted-foreground))"
                      tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                    />
                    {/* Right Axis: Temperatures */}
                    <YAxis
                      yAxisId="right"
                      orientation="right"
                      domain={['auto', 'auto']}
                      stroke="hsl(var(--muted-foreground))"
                      tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: 'hsl(var(--card))',
                        borderColor: 'hsl(var(--border))',
                        borderRadius: '12px',
                        boxShadow: '0 4px 12px rgba(0,0,0,0.1)',
                        fontSize: '12px',
                      }}
                      labelStyle={{ color: 'hsl(var(--foreground))', fontWeight: 600, marginBottom: '4px' }}
                    />
                    <Legend wrapperStyle={{ fontSize: '11px', paddingTop: '10px' }} />

                    {/* Reference threshold lines for MD2 */}
                    {visibleMetrics.soil_moisture && (
                      <>
                        <ReferenceLine yAxisId="left" y={MD2_LIMITS.soil_moisture.min} stroke="#10B981" strokeDasharray="4 4" label={{ value: 'Độ ẩm tối thiểu (60%)', fill: '#10B981', fontSize: 10, position: 'insideTopLeft' }} />
                        <ReferenceLine yAxisId="left" y={MD2_LIMITS.soil_moisture.max} stroke="#10B981" strokeDasharray="4 4" label={{ value: 'Độ ẩm tối đa (75%)', fill: '#10B981', fontSize: 10, position: 'insideTopLeft' }} />
                      </>
                    )}

                    {visibleMetrics.soil_moisture && (
                      <Area
                        yAxisId="left"
                        type="monotone"
                        dataKey="soil_moisture"
                        name="Độ ẩm đất (%)"
                        stroke="#3B82F6"
                        strokeWidth={2.5}
                        fill="url(#gradSoilMoisture)"
                        connectNulls={false}
                      />
                    )}
                    {visibleMetrics.temperature && (
                      <Line
                        yAxisId="right"
                        type="monotone"
                        dataKey="temperature"
                        name="Nhiệt độ khí (°C)"
                        stroke="#F59E0B"
                        strokeWidth={2}
                        dot={false}
                        connectNulls={false}
                      />
                    )}
                    {visibleMetrics.soil_temperature && (
                      <Line
                        yAxisId="right"
                        type="monotone"
                        dataKey="soil_temperature"
                        name="Nhiệt độ đất (°C)"
                        stroke="#EF4444"
                        strokeWidth={2}
                        dot={false}
                        connectNulls={false}
                      />
                    )}
                    {visibleMetrics.humidity && (
                      <Line
                        yAxisId="left"
                        type="monotone"
                        dataKey="humidity"
                        name="Độ ẩm khí (%)"
                        stroke="#06B6D4"
                        strokeWidth={1.8}
                        dot={false}
                        connectNulls={false}
                      />
                    )}
                    {visibleMetrics.ph && (
                      <Line
                        yAxisId="left"
                        type="monotone"
                        dataKey="ph"
                        name="pH đất"
                        stroke="#10B981"
                        strokeWidth={1.8}
                        dot={false}
                        connectNulls={false}
                      />
                    )}
                    {visibleMetrics.ec && (
                      <Line
                        yAxisId="left"
                        type="monotone"
                        dataKey="ec"
                        name="EC đất (mS/cm)"
                        stroke="#8B5CF6"
                        strokeWidth={1.8}
                        dot={false}
                        connectNulls={false}
                      />
                    )}
                  </ComposedChart>
                </ResponsiveContainer>
              ) : (
                <div className="h-full flex flex-col items-center justify-center text-muted-foreground">
                  <Activity size={32} className="opacity-30 mb-2" />
                  <p className="text-sm">Chưa có dữ liệu cảm biến trong khoảng thời gian này.</p>
                </div>
              )}
            </div>
          </div>

          {/* Statistics Table */}
          <div className="glass-card p-5 overflow-hidden">
            <h3 className="text-base font-bold text-foreground mb-3">Thống kê Phân tích Thông số Cảm biến</h3>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-muted/50 text-muted-foreground uppercase text-[10px] tracking-wider border-b border-border">
                  <tr>
                    <th className="py-2.5 px-3 font-semibold">Chỉ số cảm biến</th>
                    <th className="py-2.5 px-3 font-semibold">Đơn vị</th>
                    <th className="py-2.5 px-3 font-semibold">Trung bình</th>
                    <th className="py-2.5 px-3 font-semibold">Min</th>
                    <th className="py-2.5 px-3 font-semibold">Max</th>
                    <th className="py-2.5 px-3 font-semibold">Độ lệch chuẩn (σ)</th>
                    <th className="py-2.5 px-3 font-semibold">Mẫu hợp lệ</th>
                    <th className="py-2.5 px-3 font-semibold">Đánh giá MD2</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/40">
                  {[
                    { key: 'soil_moisture', name: 'Độ ẩm đất (Vùng rễ)' },
                    { key: 'soil_temperature', name: 'Nhiệt độ đất' },
                    { key: 'temperature', name: 'Nhiệt độ không khí' },
                    { key: 'humidity', name: 'Độ ẩm không khí' },
                    { key: 'ph', name: 'Độ chua (pH)' },
                    { key: 'ec', name: 'Độ dẫn điện (EC)' },
                  ].map(row => {
                    const st = detailData?.metrics_stats?.[row.key];
                    return (
                      <tr key={row.key} className="hover:bg-muted/20 transition-colors">
                        <td className="py-2.5 px-3 font-semibold text-foreground">{row.name}</td>
                        <td className="py-2.5 px-3 text-muted-foreground">{st?.unit || '--'}</td>
                        <td className="py-2.5 px-3 font-bold text-foreground tabular-nums">{st?.mean ?? '--'}</td>
                        <td className="py-2.5 px-3 tabular-nums">{st?.min ?? '--'}</td>
                        <td className="py-2.5 px-3 tabular-nums">{st?.max ?? '--'}</td>
                        <td className="py-2.5 px-3 tabular-nums">±{st?.std_dev ?? 0}</td>
                        <td className="py-2.5 px-3 tabular-nums">{st?.valid_count ?? 0} / {st?.sample_count ?? 0}</td>
                        <td className="py-2.5 px-3">
                          <span className={cn(
                            "px-2 py-0.5 rounded text-[11px] font-bold",
                            st?.status === 'OPTIMAL' ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400" :
                            st?.status === 'WARNING' ? "bg-amber-500/10 text-amber-600 dark:text-amber-400" :
                            st?.status === 'CRITICAL' ? "bg-rose-500/10 text-rose-600 dark:text-rose-400" :
                            "bg-muted text-muted-foreground"
                          )}>
                            {st?.status_label || 'Chưa đủ mẫu'}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Statistical Correlation Matrix */}
          <div className="glass-card p-5">
            <div className="flex items-center justify-between mb-3">
              <div>
                <h3 className="text-base font-bold text-foreground">Phân tích Tương quan Thống kê (Pearson Correlation)</h3>
                <p className="text-xs text-muted-foreground mt-0.5">
                  Khảo sát mối liên kết đồng biến/nghịch biến giữa các biến số khí tượng và ẩm độ đất
                </p>
              </div>
              <span className="text-[11px] bg-muted px-2.5 py-1 rounded-lg text-muted-foreground">
                Tối thiểu 5 điểm đo đồng bộ
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mt-4">
              {(detailData?.correlations || []).map((c, i) => (
                <div key={i} className="p-4 rounded-xl border border-border/60 bg-muted/20 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-foreground">
                      {c.label_x} ⟷ {c.label_y}
                    </span>
                    <span className={cn(
                      "px-2 py-0.5 rounded text-xs font-extrabold tabular-nums",
                      c.pearson_r != null
                        ? Math.abs(c.pearson_r) >= 0.5 ? "bg-primary/20 text-primary" : "bg-muted text-foreground"
                        : "bg-muted text-muted-foreground"
                    )}>
                      {c.pearson_r != null ? `r = ${c.pearson_r}` : 'Không đủ mẫu'}
                    </span>
                  </div>
                  <p className="text-xs text-muted-foreground leading-relaxed">
                    {c.interpretation}
                  </p>
                  <div className="text-[11px] text-muted-foreground/80 pt-1">
                    Số cặp mẫu đo đồng bộ: <strong>{c.sample_count}</strong>
                  </div>
                </div>
              ))}
            </div>

            <div className="mt-4 p-3 rounded-lg bg-muted/40 text-[11px] text-muted-foreground flex items-center gap-2">
              <Info size={14} className="text-primary shrink-0" />
              <span>
                <strong>Khuyến cáo khoa học:</strong> Hệ số tương quan Pearson thể hiện mức độ liên hệ tuyến tính thống kê, không chứng minh quan hệ nhân quả. Cần phối hợp với mô hình nông học để đánh giá tác động.
              </span>
            </div>
          </div>
        </div>
      )}

      {/* ── TAB 3: IRRIGATION ANALYTICS & FAO-56 (TƯỚI TIÊU & FAO-56) ───── */}
      {!isLoading && activeTab === 'irrigation' && (
        <div className="space-y-6">
          {/* Safety Guardrail Banner */}
          <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-800 dark:text-amber-300 flex items-start gap-3 text-xs leading-relaxed">
            <ShieldAlert size={18} className="shrink-0 text-amber-500 mt-0.5" />
            <div>
              <strong className="font-bold">Quy chuẩn An toàn Zero-Trust:</strong> Tab Phân tích trang trại chỉ cung cấp thông tin khoa học, tính toán cân bằng nước và khuyến nghị hỗ trợ ra quyết định. 
              Mô-đun này <strong>tuyệt đối không tự động kích hoạt máy bơm</strong>. Mọi thao tác điều khiển thiết bị phần cứng phải được thực hiện có chủ đích với xác thực 2 bước tại tab <strong>Quản lý thiết bị</strong>.
            </div>
          </div>

          {/* FAO-56 Scientific Parameters & Water Balance Cards */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {/* ET0 & ETc */}
            <div className="glass-card p-5 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-muted-foreground uppercase">Bốc thoát hơi nước FAO-56</span>
                <Droplets size={18} className="text-primary" />
              </div>
              <div className="space-y-1">
                <div className="flex justify-between items-baseline">
                  <span className="text-xs text-muted-foreground">ET₀ (Tham chiếu):</span>
                  <span className="text-lg font-bold text-foreground tabular-nums">{fao56Rec?.et0_mm_day ?? 0} mm/ngày</span>
                </div>
                <div className="flex justify-between items-baseline">
                  <span className="text-xs text-muted-foreground">ETc (Dứa MD2):</span>
                  <span className="text-lg font-extrabold text-primary tabular-nums">{fao56Rec?.etc_mm_day ?? 0} mm/ngày</span>
                </div>
                <div className="text-[11px] text-muted-foreground/80 mt-1 italic">
                  Hệ số Kc = 0.30–0.50 (thực vật CAM hạn chế thoát hơi nước ban ngày).
                </div>
              </div>
            </div>

            {/* Root-zone Water Deficit */}
            <div className="glass-card p-5 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-muted-foreground uppercase">Cán cân nước tầng rễ</span>
                <Waves size={18} className="text-blue-500" />
              </div>
              <div className="space-y-1">
                <div className="flex justify-between items-baseline">
                  <span className="text-xs text-muted-foreground">Thiếu hụt Dr:</span>
                  <span className="text-lg font-bold text-foreground tabular-nums">{fao56Rec?.soil_water_deficit_mm ?? 0} mm</span>
                </div>
                <div className="flex justify-between items-baseline">
                  <span className="text-xs text-muted-foreground">Mưa hiệu quả:</span>
                  <span className="text-lg font-bold text-foreground tabular-nums">{fao56Rec?.effective_rainfall_mm ?? 0} mm</span>
                </div>
                <div className="text-[11px] text-muted-foreground/80 mt-1">
                  Đất thịt (Loam) • Độ sâu rễ Zr = 0.35 m
                </div>
              </div>
            </div>

            {/* Scientific Recommendation Summary */}
            <div className="glass-card p-5 space-y-3 bg-gradient-to-br from-primary/10 via-card to-card border-primary/30">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-primary uppercase">Khuyến nghị tưới ròng</span>
                <Sparkles size={18} className="text-primary" />
              </div>
              <div>
                <div className="text-2xl font-extrabold text-foreground">
                  {fao56Rec?.recommendation_status === 'IRRIGATION_RECOMMENDED' ? 'Cần tưới bổ sung' :
                   fao56Rec?.recommendation_status === 'NO_IRRIGATION_NEEDED' ? 'Độ ẩm đảm bảo' : 'Chưa cần tưới'}
                </div>
                <div className="text-xs text-muted-foreground mt-1">
                  Lượng nước: <strong className="text-foreground">{fao56Rec?.recommended_irrigation_liters?.toLocaleString() ?? 0} Lít</strong> ({fao56Rec?.estimated_duration_minutes ?? 0} phút)
                </div>
              </div>
              <button
                onClick={() => {
                  setIsScenarioModalOpen(true);
                  handleRunScenarioSimulation();
                }}
                className="w-full text-center text-xs font-bold py-2 bg-primary text-white rounded-lg hover:bg-primary-hover transition-colors shadow-sm"
              >
                Mô phỏng 3 Kịch bản Tưới (Scenarios)
              </button>
            </div>
          </div>

          {/* Combined Chart: Soil Moisture vs Pump Activation */}
          <div className="glass-card p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-base font-bold text-foreground">Phản hồi Độ ẩm Đất sau các Lần vận hành Bơm</h3>
                <p className="text-xs text-muted-foreground mt-0.5">
                  Đồng bộ trạng thái bật/tắt của máy bơm với đường phản hồi độ ẩm đất vùng rễ
                </p>
              </div>
              <div className="flex items-center gap-3 text-xs">
                <span className="flex items-center gap-1.5"><span className="w-3 h-3 bg-blue-500 rounded-sm" /> Độ ẩm đất (%)</span>
                <span className="flex items-center gap-1.5"><span className="w-3 h-3 bg-indigo-500/30 border border-indigo-500 rounded-sm" /> Khoảng thời gian bơm BẬT</span>
              </div>
            </div>

            <div className="h-[320px] w-full">
              {chartPoints.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={chartPoints} margin={{ top: 10, right: 10, left: -10, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} opacity={0.6} />
                    <XAxis dataKey="timeLabel" stroke="hsl(var(--muted-foreground))" tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }} minTickGap={40} />
                    <YAxis yAxisId="moisture" domain={[0, 100]} stroke="hsl(var(--muted-foreground))" tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }} />
                    <YAxis yAxisId="pump" orientation="right" domain={[0, 1]} hide />
                    <Tooltip
                      contentStyle={{ backgroundColor: 'hsl(var(--card))', borderColor: 'hsl(var(--border))', borderRadius: '12px', fontSize: '12px' }}
                    />
                    <Bar yAxisId="pump" dataKey="pump" name="Bơm (1=Bật)" fill="#6366F1" opacity={0.3} barSize={20} />
                    <Line yAxisId="moisture" type="monotone" dataKey="soil_moisture" name="Độ ẩm đất (%)" stroke="#3B82F6" strokeWidth={2.5} dot={false} connectNulls />
                    <ReferenceLine yAxisId="moisture" y={60} stroke="#10B981" strokeDasharray="4 4" />
                    <ReferenceLine yAxisId="moisture" y={75} stroke="#10B981" strokeDasharray="4 4" />
                  </ComposedChart>
                </ResponsiveContainer>
              ) : (
                <div className="h-full flex items-center justify-center text-xs text-muted-foreground">
                  Chưa ghi nhận sự kiện tưới trong khoảng thời gian đã chọn.
                </div>
              )}
            </div>
          </div>

          {/* Actual Irrigation Events Table */}
          <div className="glass-card p-5 overflow-hidden">
            <div className="flex items-center justify-between mb-3">
              <div>
                <h3 className="text-base font-bold text-foreground">Nhật ký Chu kỳ Vận hành Máy Bơm Thực tế</h3>
                <p className="text-xs text-muted-foreground mt-0.5">
                  Trích xuất từ trạng thái báo về (Reported state) của thiết bị trên ThingsBoard
                </p>
              </div>
              <div className="text-xs text-muted-foreground font-semibold">
                Tổng số lần tưới: <strong className="text-foreground">{detailData?.irrigation_events?.length ?? 0}</strong>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-muted/50 text-muted-foreground uppercase text-[10px] tracking-wider border-b border-border">
                  <tr>
                    <th className="py-2.5 px-3 font-semibold">Lần tưới</th>
                    <th className="py-2.5 px-3 font-semibold">Thời điểm bắt đầu</th>
                    <th className="py-2.5 px-3 font-semibold">Thời điểm kết thúc</th>
                    <th className="py-2.5 px-3 font-semibold">Thời lượng</th>
                    <th className="py-2.5 px-3 font-semibold">Độ ẩm trước tưới</th>
                    <th className="py-2.5 px-3 font-semibold">Độ ẩm sau tưới</th>
                    <th className="py-2.5 px-3 font-semibold">Mức tăng ẩm (Δ)</th>
                    <th className="py-2.5 px-3 font-semibold">Lượng nước ước tính</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/40">
                  {(detailData?.irrigation_events || []).length > 0 ? (
                    detailData.irrigation_events.map((ev, i) => (
                      <tr key={ev.id || i} className="hover:bg-muted/20 transition-colors">
                        <td className="py-2.5 px-3 font-bold text-primary">{ev.id}</td>
                        <td className="py-2.5 px-3 text-foreground">{ev.start_time}</td>
                        <td className="py-2.5 px-3 text-foreground">{ev.end_time}</td>
                        <td className="py-2.5 px-3 font-bold text-foreground tabular-nums">{ev.duration_minutes} phút</td>
                        <td className="py-2.5 px-3 tabular-nums">{ev.moisture_before != null ? `${ev.moisture_before}%` : '--'}</td>
                        <td className="py-2.5 px-3 tabular-nums">{ev.moisture_after != null ? `${ev.moisture_after}%` : '--'}</td>
                        <td className="py-2.5 px-3 tabular-nums font-bold text-emerald-600 dark:text-emerald-400">
                          {ev.moisture_change != null ? `+${ev.moisture_change}%` : '--'}
                        </td>
                        <td className="py-2.5 px-3 font-medium text-foreground tabular-nums">
                          {ev.estimated_volume_liters?.toLocaleString()} L
                        </td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan={8} className="py-8 text-center text-muted-foreground">
                        Không ghi nhận chu kỳ bơm nào trong khoảng thời gian đã chọn.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            <div className="mt-3 text-[11px] text-muted-foreground/80 italic">
              * Lưu ý: Thể tích nước tưới được ước tính dựa trên công suất danh định 5.0 m³/h do chưa lắp đặt cảm biến đo lưu lượng dòng chảy (Flow meter) tại lô trồng.
            </div>
          </div>
        </div>
      )}

      {/* ── TAB 4: ANOMALY DETECTION (PHÁT HIỆN BẤT THƯỜNG) ─────────────── */}
      {!isLoading && activeTab === 'anomalies' && (
        <div className="space-y-6">
          {/* Anomaly Summary Counters */}
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
            <div className="glass-card p-4 flex items-center justify-between">
              <div>
                <div className="text-xs font-semibold text-muted-foreground">Tổng số bất thường</div>
                <div className="text-2xl font-bold text-foreground mt-1 tabular-nums">
                  {detailData?.anomalies?.length ?? 0}
                </div>
              </div>
              <ShieldAlert size={22} className="text-muted-foreground" />
            </div>

            <div className="glass-card p-4 flex items-center justify-between">
              <div>
                <div className="text-xs font-semibold text-rose-600 dark:text-rose-400">Nghiêm trọng (Critical)</div>
                <div className="text-2xl font-bold text-rose-600 dark:text-rose-400 mt-1 tabular-nums">
                  {(detailData?.anomalies || []).filter(a => a.severity === 'CRITICAL').length}
                </div>
              </div>
              <AlertTriangle size={22} className="text-rose-500" />
            </div>

            <div className="glass-card p-4 flex items-center justify-between">
              <div>
                <div className="text-xs font-semibold text-amber-600 dark:text-amber-400">Cảnh báo (Warning)</div>
                <div className="text-2xl font-bold text-amber-600 dark:text-amber-400 mt-1 tabular-nums">
                  {(detailData?.anomalies || []).filter(a => a.severity === 'WARNING').length}
                </div>
              </div>
              <AlertCircle size={22} className="text-amber-500" />
            </div>

            <div className="glass-card p-4 flex items-center justify-between">
              <div>
                <div className="text-xs font-semibold text-blue-600 dark:text-blue-400">Cửa sổ Debounce</div>
                <div className="text-2xl font-bold text-blue-600 dark:text-blue-400 mt-1">30 phút</div>
              </div>
              <Clock size={22} className="text-blue-500" />
            </div>
          </div>

          {/* Filter Bar */}
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Filter size={15} className="text-muted-foreground" />
              <span className="text-xs font-bold text-foreground">Bộ lọc mức độ:</span>
              <div className="flex bg-muted/60 p-1 rounded-xl text-xs font-semibold">
                {['ALL', 'CRITICAL', 'WARNING'].map(sev => (
                  <button
                    key={sev}
                    onClick={() => setAnomalySeverityFilter(sev)}
                    className={cn(
                      "px-3 py-1 rounded-lg transition-all",
                      anomalySeverityFilter === sev
                        ? "bg-primary text-white shadow-sm"
                        : "text-muted-foreground hover:text-foreground"
                    )}
                  >
                    {sev === 'ALL' ? 'Tất cả' : sev === 'CRITICAL' ? 'Nghiêm trọng' : 'Cảnh báo'}
                  </button>
                ))}
              </div>
            </div>

            <button
              onClick={() => {
                if (onSwitchTab) onSwitchTab('devices');
                else navigate('/app/dashboard?tab=devices');
              }}
              className="text-xs text-primary font-bold hover:underline flex items-center gap-1 cursor-pointer"
            >
              Kiểm tra thiết bị tại Quản lý thiết bị <ArrowRight size={13} />
            </button>
          </div>

          {/* Anomaly Event List */}
          <div className="space-y-3">
            {filteredAnomalies.length > 0 ? (
              filteredAnomalies.map(anom => (
                <div
                  key={anom.id}
                  className={cn(
                    "p-4 rounded-xl border transition-all flex flex-col sm:flex-row sm:items-center justify-between gap-3",
                    anom.severity === 'CRITICAL'
                      ? "bg-rose-500/5 border-rose-500/30"
                      : "bg-amber-500/5 border-amber-500/30"
                  )}
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className={cn(
                        "text-[10px] font-extrabold px-2 py-0.5 rounded uppercase tracking-wider",
                        anom.severity === 'CRITICAL'
                          ? "bg-rose-500 text-white"
                          : "bg-amber-500 text-white"
                      )}>
                        {anom.severity}
                      </span>
                      <span className="text-xs font-bold text-foreground">{anom.type_label}</span>
                      <span className="text-xs text-muted-foreground">• Mã: <strong>{anom.id}</strong></span>
                      <span className="text-xs text-muted-foreground">• Thiết bị: <strong>{anom.device_name}</strong></span>
                    </div>
                    <p className="text-xs text-foreground/90 font-medium">
                      {anom.message}
                    </p>
                    <div className="text-[11px] text-muted-foreground">
                      Quy tắc kiểm tra: {anom.threshold_description}
                    </div>
                  </div>

                  <div className="flex items-center gap-3 sm:shrink-0 text-right">
                    <div className="text-xs text-muted-foreground font-mono">
                      {anom.timestamp}
                    </div>
                  </div>
                </div>
              ))
            ) : (
              <div className="glass-card p-12 text-center text-muted-foreground space-y-2">
                <CheckCircle2 size={40} className="mx-auto text-emerald-500 opacity-80" />
                <h4 className="text-base font-bold text-foreground">Không ghi nhận bất thường nào</h4>
                <p className="text-xs max-w-md mx-auto">
                  Tất cả giá trị cảm biến đều nằm trong giới hạn vật lý và ngưỡng an toàn nông học quy chuẩn cho dứa MD2 trong kỳ khảo sát.
                </p>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ── TAB 5: AI INSIGHTS (PHÂN TÍCH THÔNG MINH AI) ────────────────── */}
      {!isLoading && activeTab === 'ai' && (
        <div className="space-y-6">
          {/* Executive Header Callout */}
          <div className="glass-card p-6 bg-gradient-to-br from-primary/10 via-card to-card border-primary/20 space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="p-3 bg-primary text-white rounded-xl shadow-md shadow-primary/20">
                  <Bot size={24} />
                </div>
                <div>
                  <h3 className="text-lg font-bold text-foreground">Bản tin Trí tuệ Nông nghiệp (AI Agronomic Briefing)</h3>
                  <p className="text-xs text-muted-foreground">
                    Tổng hợp từ kết quả tính toán định lượng vi khí hậu, cân bằng nước FAO-56 & phát hiện bất thường
                  </p>
                </div>
              </div>

              <button
                onClick={handleAskAI}
                className="bg-primary hover:bg-primary-hover text-white text-xs font-bold px-4 py-2.5 rounded-xl shadow-md shadow-primary/20 transition-all flex items-center gap-2 whitespace-nowrap"
              >
                <Sparkles size={15} /> Thảo luận sâu với Trợ lý AI
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {/* Environment Summary */}
            <div className="glass-card p-5 space-y-3">
              <div className="flex items-center gap-2 text-primary font-bold text-sm">
                <Activity size={16} /> 1. Tóm tắt Diễn biến Môi trường
              </div>
              <p className="text-xs text-foreground/90 leading-relaxed font-medium">
                {aiInsightsData?.environment_summary || 'Chưa có đủ bản tin vi khí hậu trong khoảng thời gian đã chọn.'}
              </p>
            </div>

            {/* Notable Trends */}
            <div className="glass-card p-5 space-y-3">
              <div className="flex items-center gap-2 text-primary font-bold text-sm">
                <TrendingUp size={16} /> 2. Những Thay đổi & Xu hướng Đáng chú ý
              </div>
              <ul className="space-y-2 text-xs text-foreground/90 font-medium">
                {(aiInsightsData?.notable_trends || []).map((t, idx) => (
                  <li key={idx} className="flex items-start gap-2">
                    <span className="text-primary font-bold">•</span>
                    <span>{t}</span>
                  </li>
                ))}
              </ul>
            </div>

            {/* Anomalies to Check */}
            <div className="glass-card p-5 space-y-3">
              <div className="flex items-center gap-2 text-rose-600 dark:text-rose-400 font-bold text-sm">
                <AlertTriangle size={16} /> 3. Bất thường & Rủi ro Cần kiểm tra
              </div>
              <ul className="space-y-2 text-xs text-foreground/90 font-medium">
                {(aiInsightsData?.anomalies_detected || []).map((a, idx) => (
                  <li key={idx} className="flex items-start gap-2">
                    <span className="text-rose-500 font-bold">•</span>
                    <span>{a}</span>
                  </li>
                ))}
              </ul>
            </div>

            {/* Irrigation Evaluation */}
            <div className="glass-card p-5 space-y-3">
              <div className="flex items-center gap-2 text-blue-600 dark:text-blue-400 font-bold text-sm">
                <Droplets size={16} /> 4. Đánh giá Nhu cầu Tưới Khoa học (FAO-56)
              </div>
              <p className="text-xs text-foreground/90 leading-relaxed font-medium">
                {aiInsightsData?.irrigation_evaluation || 'Dữ liệu khí tượng chưa hoàn chỉnh để tính toán đầy đủ chu trình cân bằng nước.'}
              </p>
            </div>
          </div>

          {/* Action Recommendations */}
          <div className="glass-card p-5 space-y-3 border-l-4 border-l-emerald-500">
            <div className="flex items-center gap-2 text-emerald-600 dark:text-emerald-400 font-bold text-sm">
              <CheckCircle2 size={16} /> 5. Khuyến nghị Hành động Kỹ thuật Nông nghiệp
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mt-2">
              {(aiInsightsData?.action_recommendations || []).map((rec, idx) => (
                <div key={idx} className="p-3 bg-muted/40 rounded-xl text-xs font-medium text-foreground flex items-start gap-2">
                  <span className="text-emerald-600 dark:text-emerald-400 font-bold">✔</span>
                  <span>{rec}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Scientific Evidence & Limitations */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 text-xs text-muted-foreground">
            <div className="glass-card p-4 space-y-2">
              <div className="font-bold text-foreground flex items-center gap-1.5">
                <Info size={14} className="text-primary" /> Bằng chứng Dữ liệu & Cơ sở Khoa học
              </div>
              <ul className="space-y-1 list-disc list-inside">
                {(aiInsightsData?.evidence_and_data_sources || []).map((ev, idx) => (
                  <li key={idx}>{ev}</li>
                ))}
              </ul>
            </div>

            <div className="glass-card p-4 space-y-2">
              <div className="font-bold text-foreground flex items-center gap-1.5">
                <AlertCircle size={14} className="text-amber-500" /> Giới hạn Áp dụng & Dữ liệu Cần bổ sung
              </div>
              <ul className="space-y-1 list-disc list-inside">
                {(aiInsightsData?.limitations_and_missing_data || []).map((lim, idx) => (
                  <li key={idx}>{lim}</li>
                ))}
              </ul>
            </div>
          </div>

          {/* Cross-module Navigation Quick Actions */}
          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
            <div className="flex items-center gap-2">
              <button
                onClick={() => {
                  if (onSwitchTab) onSwitchTab('devices');
                  else navigate('/app/dashboard?tab=devices');
                }}
                className="px-4 py-2 bg-card hover:bg-muted border border-border text-xs font-semibold rounded-xl transition-colors flex items-center gap-1.5 cursor-pointer"
              >
                <Cpu size={14} className="text-primary" /> Đi đến Quản lý Thiết bị
              </button>
              <button
                onClick={() => navigate('/app/reports')}
                className="px-4 py-2 bg-card hover:bg-muted border border-border text-xs font-semibold rounded-xl transition-colors flex items-center gap-1.5"
              >
                <FileText size={14} className="text-primary" /> Đi đến Báo cáo Nông trại
              </button>
            </div>

            <button
              onClick={handleAskAI}
              className="px-5 py-2.5 bg-primary hover:bg-primary-hover text-white text-xs font-bold rounded-xl shadow-md shadow-primary/20 transition-all flex items-center gap-2"
            >
              <Sparkles size={15} /> Bắt đầu Hội thoại Trợ lý AI
            </button>
          </div>
        </div>
      )}

      {/* ── 3-SCENARIO SIMULATION MODAL (FAO-56) ─────────────────────────── */}
      <AnimatePresence>
        {isScenarioModalOpen && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm">
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="bg-card border border-border rounded-2xl shadow-xl w-full max-w-3xl overflow-hidden flex flex-col max-h-[90vh]"
            >
              <div className="p-5 border-b border-border flex items-center justify-between bg-muted/20">
                <div className="flex items-center gap-2.5">
                  <div className="p-2 bg-primary/10 text-primary rounded-xl">
                    <Droplets size={20} />
                  </div>
                  <div>
                    <h3 className="font-bold text-base text-foreground">Mô phỏng 3 Kịch bản Cân bằng Nước Tầng Rễ (FAO-56)</h3>
                    <p className="text-xs text-muted-foreground">So sánh tác động của: Không tưới vs Theo FAO-56 vs Tùy chỉnh người dùng</p>
                  </div>
                </div>
                <button
                  onClick={() => setIsScenarioModalOpen(false)}
                  className="p-1.5 text-muted-foreground hover:text-foreground rounded-lg hover:bg-muted transition-colors"
                >
                  <X size={18} />
                </button>
              </div>

              <div className="p-6 overflow-y-auto space-y-6">
                {/* Custom input control */}
                <div className="p-4 bg-muted/30 rounded-xl border border-border/60 flex flex-wrap items-center justify-between gap-4">
                  <div className="text-xs space-y-0.5">
                    <div className="font-bold text-foreground">Thiết lập thời lượng kịch bản C (Tùy chỉnh):</div>
                    <div className="text-muted-foreground">Công suất bơm: 5.0 m³/h • Diện tích lô trồng: {activeFarmObj?.area_m2 ? `${activeFarmObj.area_m2} m²` : '5,000 m² (mặc định)'}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    <input
                      type="number"
                      min="5"
                      max="180"
                      value={scenarioDurationMin}
                      onChange={e => setScenarioDurationMin(Number(e.target.value))}
                      className="w-20 px-3 py-1.5 bg-card border border-border rounded-lg text-xs font-bold text-foreground focus:ring-1 focus:ring-primary text-center"
                    />
                    <span className="text-xs text-muted-foreground font-semibold">phút</span>
                    <button
                      onClick={handleRunScenarioSimulation}
                      disabled={scenarioLoading}
                      className="px-3.5 py-1.5 bg-primary text-white text-xs font-bold rounded-lg hover:bg-primary-hover transition-colors flex items-center gap-1.5 disabled:opacity-50"
                    >
                      {scenarioLoading && <Loader2 size={12} className="animate-spin" />}
                      Mô phỏng lại
                    </button>
                  </div>
                </div>

                {/* 3 Scenario Result Cards */}
                {scenarioResult?.scenarios && (
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    {scenarioResult.scenarios.map((sc, i) => (
                      <div
                        key={sc.scenario_id || i}
                        className={cn(
                          "p-4 rounded-xl border flex flex-col justify-between space-y-4",
                          sc.scenario_id === 'B_FAO56_RECOMMENDED'
                            ? "bg-primary/5 border-primary/40 shadow-sm"
                            : "bg-card border-border/70"
                        )}
                      >
                        <div className="space-y-2">
                          <div className="flex items-center justify-between">
                            <span className="text-xs font-extrabold text-foreground">{sc.title}</span>
                            <span className={cn(
                              "text-[10px] font-bold px-2 py-0.5 rounded",
                              sc.status_color === 'emerald' ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400" :
                              sc.status_color === 'rose' ? "bg-rose-500/10 text-rose-600 dark:text-rose-400" :
                              "bg-amber-500/10 text-amber-600 dark:text-amber-400"
                            )}>
                              {sc.status_label}
                            </span>
                          </div>
                          <p className="text-[11px] text-muted-foreground leading-relaxed">
                            {sc.description}
                          </p>
                        </div>

                        <div className="space-y-1.5 pt-2 border-t border-border/40 text-xs">
                          <div className="flex justify-between">
                            <span className="text-muted-foreground">Lượng nước cấp:</span>
                            <strong className="text-foreground">{sc.applied_water_mm} mm</strong>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-muted-foreground">Thể tích nước:</span>
                            <strong className="text-foreground">{sc.applied_water_liters ? `${sc.applied_water_liters.toLocaleString()} L` : '--'}</strong>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-muted-foreground">Độ thiếu hụt Dr:</span>
                            <strong className="text-foreground">{sc.final_depletion_dr_mm} mm</strong>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-muted-foreground">Hệ số căng thẳng Ks:</span>
                            <strong className={cn(
                              sc.water_stress_ks === 1.0 ? "text-emerald-600 font-bold" : "text-rose-500 font-bold"
                            )}>
                              {sc.water_stress_ks}
                            </strong>
                          </div>
                          {sc.deep_percolation_mm > 0 && (
                            <div className="flex justify-between text-amber-600 dark:text-amber-400">
                              <span>Thấm sâu (Rửa trôi):</span>
                              <strong>{sc.deep_percolation_mm} mm</strong>
                            </div>
                          )}
                          {sc.warning && (
                            <div className="text-[11px] text-rose-500 font-medium pt-1">
                              ⚠️ {sc.warning}
                            </div>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="p-4 border-t border-border bg-muted/20 flex items-center justify-between text-xs text-muted-foreground">
                <span>Mô hình: FAO-56 Dual Crop Coefficient (Allen et al. 1998)</span>
                <button
                  onClick={() => setIsScenarioModalOpen(false)}
                  className="px-4 py-2 bg-card border border-border rounded-xl font-bold text-foreground hover:bg-muted"
                >
                  Đóng
                </button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </div>
  );
}
