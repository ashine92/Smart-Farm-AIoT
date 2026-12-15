import React, { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  AreaChart, Area, BarChart, Bar, LineChart, Line, XAxis, YAxis,
  CartesianGrid, Tooltip, ResponsiveContainer, ReferenceLine, Legend
} from 'recharts';
import {
  Thermometer, Droplets, Sun, Activity, AlertTriangle, ShieldCheck,
  ShieldAlert, Zap, Wind, CloudRain, Power, RefreshCw, Clock, Filter,
  Layers, ChevronRight, CheckCircle2, AlertOctagon, Sparkles, Sprout,
  Calendar, MapPin, Cpu, Compass, Info, SlidersHorizontal, Check, X,
  Search, Battery, Wifi, Gauge
} from 'lucide-react';
import { cn } from '../lib/utils';
import api from '../lib/api';
import {requestPumpControl} from '../lib/pumpControl';
import toast from 'react-hot-toast';
import FarmLocationModal from './FarmLocationModal';
import FarmLocationMap from './FarmLocationMap';

// ---------------------------------------------------------------------------
// Helpers & Formatters
// ---------------------------------------------------------------------------

function formatTimestamp(ts) {
  if (!ts) return '--';
  const d = new Date(ts);
  if (isNaN(d.getTime())) return String(ts);
  return d.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit', second: '2-digit' }) +
    ' ' + d.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit' });
}

function formatChartTime(ts, range) {
  if (!ts) return '';
  const d = new Date(ts);
  if (isNaN(d.getTime())) return '';
  if (range === '1h' || range === '6h' || range === '24h') {
    return d.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
  }
  return d.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit' });
}

function formatDuration(sec) {
  if (!sec || sec <= 0) return '0 phút';
  const s = Math.round(sec);
  const hours = Math.floor(s / 3600);
  const minutes = Math.floor((s % 3600) / 60);
  if (hours > 0) {
    return `${hours} giờ ${minutes} phút`;
  }
  return `${minutes} phút`;
}

// ---------------------------------------------------------------------------
// Sensor KPI Definitions & Defaults (B2)
// ---------------------------------------------------------------------------

export const DEFAULT_VISIBLE_KEYS = [
  'sht_temp',
  'sht_hum',
  'soil_temp',
  'moisture',
  'ph',
  'conductivity',
  'salinity',
];

export const EXCLUDED_TELEMETRY_KEYS = new Set([
  'battery', 'voltage', 'bat', 'vbatt', 'pin',
  'rssi', 'signal',
  'iso_timestamp', 'isotimestamp',
  'devices_reported', 'devicesreported',
  'co2',
  'light', 'lux'
]);

export const SENSOR_META = {
  sht_temp: {
    label: 'Nhiệt độ không khí',
    unit: '°C',
    icon: Thermometer,
    color: 'text-amber-500',
    bg: 'bg-amber-500/10 border-amber-500/20',
    optimal: [24, 30],
    normal: [20, 35],
    eval: (v) => {
      if (v === null || v === undefined) return { label: 'Chưa có dữ liệu', color: 'bg-muted text-muted-foreground' };
      if (v >= 24 && v <= 30) return { label: 'Tối ưu (MD2)', color: 'bg-emerald-500/10 text-emerald-500 border-emerald-500/20' };
      if (v >= 20 && v <= 35) return { label: 'Bình thường', color: 'bg-blue-500/10 text-blue-500 border-blue-500/20' };
      return { label: 'Cảnh báo nhiệt', color: 'bg-rose-500/10 text-rose-500 border-rose-500/20' };
    }
  },
  sht_hum: {
    label: 'Độ ẩm không khí',
    unit: '%RH',
    icon: Droplets,
    color: 'text-blue-500',
    bg: 'bg-blue-500/10 border-blue-500/20',
    optimal: [65, 80],
    normal: [60, 85],
    eval: (v) => {
      if (v === null || v === undefined) return { label: 'Chưa có dữ liệu', color: 'bg-muted text-muted-foreground' };
      if (v >= 65 && v <= 80) return { label: 'Tối ưu', color: 'bg-emerald-500/10 text-emerald-500 border-emerald-500/20' };
      if (v >= 60 && v <= 85) return { label: 'Bình thường', color: 'bg-blue-500/10 text-blue-500 border-blue-500/20' };
      return { label: 'Độ ẩm bất thường', color: 'bg-amber-500/10 text-amber-500 border-amber-500/20' };
    }
  },
  soil_temp: {
    label: 'Nhiệt độ đất (Vùng rễ)',
    unit: '°C',
    icon: Thermometer,
    color: 'text-orange-500',
    bg: 'bg-orange-500/10 border-orange-500/20',
    optimal: [22, 28],
    normal: [18, 32],
    eval: (v) => {
      if (v === null || v === undefined) return { label: 'Chưa có dữ liệu', color: 'bg-muted text-muted-foreground' };
      if (v >= 22 && v <= 28) return { label: 'Tối ưu vùng rễ (MD2)', color: 'bg-emerald-500/10 text-emerald-500 border-emerald-500/20' };
      if (v >= 18 && v <= 32) return { label: 'Bình thường', color: 'bg-blue-500/10 text-blue-500 border-blue-500/20' };
      if (v > 32) return { label: 'Cảnh báo đất nóng', color: 'bg-rose-500/10 text-rose-500 border-rose-500/20' };
      return { label: 'Cảnh báo đất lạnh', color: 'bg-indigo-500/10 text-indigo-500 border-indigo-500/20' };
    }
  },
  moisture: {
    label: 'Độ ẩm đất (Vùng rễ)',
    unit: '%',
    icon: Sprout,
    color: 'text-emerald-500',
    bg: 'bg-emerald-500/10 border-emerald-500/20',
    optimal: [60, 75],
    normal: [50, 80],
    eval: (v) => {
      if (v === null || v === undefined) return { label: 'Chưa có dữ liệu', color: 'bg-muted text-muted-foreground' };
      if (v >= 60 && v <= 75) return { label: 'Độ ẩm tối ưu', color: 'bg-emerald-500/10 text-emerald-500 border-emerald-500/20' };
      if (v < 45) return { label: 'Cảnh báo khô hạn', color: 'bg-rose-500/10 text-rose-500 border-rose-500/20' };
      if (v > 80) return { label: 'Độ ẩm cao', color: 'bg-amber-500/10 text-amber-500 border-amber-500/20' };
      return { label: 'Bình thường', color: 'bg-blue-500/10 text-blue-500 border-blue-500/20' };
    }
  },
  ph: {
    label: 'Độ pH đất',
    unit: 'pH',
    icon: Activity,
    color: 'text-purple-500',
    bg: 'bg-purple-500/10 border-purple-500/20',
    optimal: [5.5, 6.0],
    normal: [5.0, 6.5],
    eval: (v) => {
      if (v === null || v === undefined) return { label: 'Chưa có dữ liệu', color: 'bg-muted text-muted-foreground' };
      if (v >= 5.5 && v <= 6.0) return { label: 'Tối ưu (Dứa MD2)', color: 'bg-emerald-500/10 text-emerald-500 border-emerald-500/20' };
      if (v >= 5.0 && v <= 6.5) return { label: 'Chấp nhận được', color: 'bg-blue-500/10 text-blue-500 border-blue-500/20' };
      if (v < 5.0) return { label: 'Đất chua (Cần vôi)', color: 'bg-amber-500/10 text-amber-500 border-amber-500/20' };
      return { label: 'Đất kiềm', color: 'bg-rose-500/10 text-rose-500 border-rose-500/20' };
    }
  },
  conductivity: {
    label: 'Độ dẫn điện đất (EC)',
    unit: 'µS/cm',
    icon: Zap,
    color: 'text-cyan-500',
    bg: 'bg-cyan-500/10 border-cyan-500/20',
    optimal: [600, 1200],
    normal: [500, 1500],
    eval: (v) => {
      if (v === null || v === undefined) return { label: 'Chưa có dữ liệu', color: 'bg-muted text-muted-foreground' };
      if (v >= 600 && v <= 1200) return { label: 'Dinh dưỡng tốt', color: 'bg-emerald-500/10 text-emerald-500 border-emerald-500/20' };
      if (v >= 500 && v <= 1500) return { label: 'Bình thường', color: 'bg-blue-500/10 text-blue-500 border-blue-500/20' };
      if (v < 500) return { label: 'Thiếu dinh dưỡng', color: 'bg-amber-500/10 text-amber-500 border-amber-500/20' };
      return { label: 'Dư thừa phân bón', color: 'bg-rose-500/10 text-rose-500 border-rose-500/20' };
    }
  },
  salinity: {
    label: 'Độ mặn đất (Salinity)',
    unit: 'g/L',
    icon: Compass,
    color: 'text-rose-500',
    bg: 'bg-rose-500/10 border-rose-500/20',
    optimal: [0, 0.3],
    normal: [0, 0.5],
    eval: (v) => {
      if (v === null || v === undefined) return { label: 'Chưa có dữ liệu', color: 'bg-muted text-muted-foreground' };
      if (v <= 0.3) return { label: 'An toàn (Đất ngọt)', color: 'bg-emerald-500/10 text-emerald-500 border-emerald-500/20' };
      if (v <= 0.5) return { label: 'Nhiễm mặn nhẹ', color: 'bg-amber-500/10 text-amber-500 border-amber-500/20' };
      return { label: 'Nguy cơ nhiễm mặn cao', color: 'bg-rose-500/10 text-rose-500 border-rose-500/20' };
    }
  },
  npk_n: {
    label: 'Hàm lượng Đạm (N)',
    unit: 'mg/kg',
    icon: Sprout,
    color: 'text-blue-500',
    bg: 'bg-blue-500/10 border-blue-500/20',
    optimal: [120, 200],
    normal: [80, 250],
    eval: (v) => {
      if (v === null || v === undefined) return { label: 'Chưa có dữ liệu', color: 'bg-muted text-muted-foreground' };
      if (v >= 120 && v <= 200) return { label: 'Đạm tối ưu', color: 'bg-emerald-500/10 text-emerald-500 border-emerald-500/20' };
      if (v < 120) return { label: 'Thiếu đạm (N)', color: 'bg-amber-500/10 text-amber-500 border-amber-500/20' };
      return { label: 'Dư thừa đạm', color: 'bg-blue-500/10 text-blue-500 border-blue-500/20' };
    }
  },
  npk_p: {
    label: 'Hàm lượng Lân (P)',
    unit: 'mg/kg',
    icon: Activity,
    color: 'text-emerald-500',
    bg: 'bg-emerald-500/10 border-emerald-500/20',
    optimal: [40, 80],
    normal: [30, 100],
    eval: (v) => {
      if (v === null || v === undefined) return { label: 'Chưa có dữ liệu', color: 'bg-muted text-muted-foreground' };
      if (v >= 40 && v <= 80) return { label: 'Lân tối ưu', color: 'bg-emerald-500/10 text-emerald-500 border-emerald-500/20' };
      if (v < 40) return { label: 'Thiếu lân (P)', color: 'bg-amber-500/10 text-amber-500 border-amber-500/20' };
      return { label: 'Dư thừa lân', color: 'bg-blue-500/10 text-blue-500 border-blue-500/20' };
    }
  },
  npk_k: {
    label: 'Hàm lượng Kali (K)',
    unit: 'mg/kg',
    icon: Zap,
    color: 'text-purple-500',
    bg: 'bg-purple-500/10 border-purple-500/20',
    optimal: [150, 250],
    normal: [100, 300],
    eval: (v) => {
      if (v === null || v === undefined) return { label: 'Chưa có dữ liệu', color: 'bg-muted text-muted-foreground' };
      if (v >= 150 && v <= 250) return { label: 'Kali tối ưu', color: 'bg-emerald-500/10 text-emerald-500 border-emerald-500/20' };
      if (v < 150) return { label: 'Thiếu kali (K)', color: 'bg-amber-500/10 text-amber-500 border-amber-500/20' };
      return { label: 'Dư thừa kali', color: 'bg-blue-500/10 text-blue-500 border-blue-500/20' };
    }
  },
  pump: {
    label: 'Trạng thái Máy Bơm',
    unit: '',
    icon: Power,
    color: 'text-emerald-500',
    bg: 'bg-emerald-500/10 border-emerald-500/20',
    optimal: [0, 1],
    normal: [0, 1],
    eval: (v) => {
      if (v === null || v === undefined) return { label: 'Không xác định', color: 'bg-muted text-muted-foreground' };
      if (v === 1 || v === true || v === '1' || v === 'ON') return { label: 'Đang chạy (ON)', color: 'bg-emerald-500/10 text-emerald-500 border-emerald-500/20' };
      return { label: 'Đang tắt (OFF)', color: 'bg-slate-500/10 text-slate-500 border-slate-500/20' };
    }
  }
};

export default function FarmMonitoringDashboard({ farmId }) {
  // ── Filters & Controls State (B1) ─────────────────────────────────────────
  const [farms, setFarms] = useState([]);
  const [selectedFarmId, setSelectedFarmId] = useState(farmId || '');
  const [activeFarm, setActiveFarm] = useState(null);
  const [isLocationModalOpen, setIsLocationModalOpen] = useState(false);
  const [devices, setDevices] = useState([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState('all');
  const [timeRange, setTimeRange] = useState('24h'); // '1h' | '6h' | '24h' | '7d' | '30d' | 'custom'
  const [customStart, setCustomStart] = useState('');
  const [customEnd, setCustomEnd] = useState('');

  // ── Telemetry & Analytics State ──────────────────────────────────────────
  const [telemetryItems, setTelemetryItems] = useState([]);
  const [latestSensors, setLatestSensors] = useState({});
  const [pumpAnalytics, setPumpAnalytics] = useState(null);
  const [loadingTelemetry, setLoadingTelemetry] = useState(false);
  const [lastRefreshedAt, setLastRefreshedAt] = useState(new Date());
  const [telemetrySource, setTelemetrySource] = useState('thingsboard');

  // ── Microclimate Telemetry Log Table State (B7) ──────────────────────────
  const [logSearchQuery, setLogSearchQuery] = useState('');
  const [logStatusFilter, setLogStatusFilter] = useState('all');
  const [logPage, setLogPage] = useState(1);
  const LOG_PAGE_SIZE = 15;

  // ── Visible Telemetry Cue Keys & Modal State ─────────────────────────────
  const [visibleCueKeys, setVisibleCueKeys] = useState(() => {
    try {
      const saved = localStorage.getItem('smartfarm_cue_card_keys');
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed) && parsed.length > 0) {
          const filtered = parsed.filter(k => !EXCLUDED_TELEMETRY_KEYS.has(String(k).toLowerCase()));
          if (filtered.length > 0) return filtered;
        }
      }
    } catch (e) {
      console.error('Failed reading cue card keys from localStorage:', e);
    }
    return DEFAULT_VISIBLE_KEYS;
  });
  const [showConfigModal, setShowConfigModal] = useState(false);
  const [searchKeyQuery, setSearchKeyQuery] = useState('');
  const [tempSelectedKeys, setTempSelectedKeys] = useState(DEFAULT_VISIBLE_KEYS);

  const handleSaveVisibleKeys = (keys) => {
    setVisibleCueKeys(keys);
    try {
      localStorage.setItem('smartfarm_cue_card_keys', JSON.stringify(keys));
    } catch (e) {
      console.error('Failed saving cue card keys:', e);
    }
  };

  // ── Pump Control State (ThingsBoard RPC, 1-Click Direct + Anti-Bounce Latch) ──
  const [pumpPending, setPumpPending] = useState(false);
  const [pumpCommandState, setPumpCommandState] = useState(null); // { seq, action, phase, message, ackAt }
  const [pumpLatch, setPumpLatch] = useState(null); // { seq, target, baselineTs, issuedAt, expiresAt }
  const pumpLatchRef = useRef(null);
  const verifyTimersRef = useRef([]);
  const lastClickAtRef = useRef(0);
  const telemetryAbortRef = useRef(null);
  const telemetrySeqRef = useRef(0);
  const commandSeqRef = useRef(0);
  const commandQueueRef = useRef(Promise.resolve());
  const dashboardSessionRef = useRef(
    typeof crypto !== 'undefined' && crypto.randomUUID ? crypto.randomUUID() : `dash-${Date.now()}`
  );

  const updatePumpLatch = useCallback((nextLatch) => {
    pumpLatchRef.current = nextLatch;
    setPumpLatch(nextLatch);
  }, []);

  const clearVerifyTimers = useCallback(() => {
    verifyTimersRef.current.forEach((id) => clearTimeout(id));
    verifyTimersRef.current = [];
  }, []);

  // ── Weather & Water Balance State (Open-Meteo & FAO-56) ───────────────────
  const [weatherData, setWeatherData] = useState(null);
  const [currentWeather, setCurrentWeather] = useState(null);
  const [loadingWeather, setLoadingWeather] = useState(false);
  const [showFormulaDetails, setShowFormulaDetails] = useState(false);

  // ── 1. Fetch Farms List ──────────────────────────────────────────────────
  useEffect(() => {
    api.get('/farms?limit=50')
      .then(res => {
        const farmList = Array.isArray(res) ? res : (Array.isArray(res?.data) ? res.data : []);
        setFarms(farmList);
        if (farmList.length > 0) {
          const defaultId = farmId || localStorage.getItem('farmId') || farmList[0].id;
          const current = farmList.find(f => f.id === defaultId) || farmList[0];
          setSelectedFarmId(current.id);
          setActiveFarm(current);
          localStorage.setItem('farmId', current.id);
        }
      })
      .catch(err => console.error('Failed to load farms:', err));
  }, [farmId]);

  // Sync farm change
  const handleFarmChange = (newFarmId) => {
    setSelectedFarmId(newFarmId);
    localStorage.setItem('farmId', newFarmId);
    const f = farms.find(x => x.id === newFarmId);
    setActiveFarm(f || null);
    setSelectedDeviceId('all');
  };

  // ── 2. Fetch Telemetry History & Pump Runtime (B2, B3, B4, B5) ─────────────
  const fetchTelemetry = useCallback(async ({ silent = false } = {}) => {
    if (!selectedFarmId) return;
    telemetryAbortRef.current?.abort();
    const controller = new AbortController();
    telemetryAbortRef.current = controller;
    const seq = ++telemetrySeqRef.current;
    try {
      if (!silent) {
        setLoadingTelemetry(true);
      }
      const now = new Date();
      let fromDate = new Date();

      if (timeRange === '1h') fromDate.setHours(now.getHours() - 1);
      else if (timeRange === '6h') fromDate.setHours(now.getHours() - 6);
      else if (timeRange === '24h') fromDate.setHours(now.getHours() - 24);
      else if (timeRange === '7d') fromDate.setDate(now.getDate() - 7);
      else if (timeRange === '30d') fromDate.setDate(now.getDate() - 30);
      else if (timeRange === 'custom' && customStart && customEnd) {
        fromDate = new Date(customStart);
      } else {
        fromDate.setHours(now.getHours() - 24);
      }

      const toDate = (timeRange === 'custom' && customEnd) ? new Date(customEnd) : now;

      const params = new URLSearchParams({
        from: fromDate.toISOString(),
        to: toDate.toISOString(),
        limit: '500',
        farm_id: selectedFarmId,
      });

      if (selectedDeviceId !== 'all') {
        const isUuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(String(selectedDeviceId));
        params.append(isUuid ? 'device_id' : 'tb_device_id', selectedDeviceId);
      }

      const res = await api.get(`/hardware/history?${params.toString()}`, { signal: controller.signal });
      if (controller.signal.aborted || seq !== telemetrySeqRef.current) return;
      const data = res?.data || res;

      if (data) {
        if (data.source) {
          setTelemetrySource(data.source);
        }
        // Items are in reverse chronological order from backend, reverse for charts (left-to-right)
        const rawItems = Array.isArray(data.items) ? data.items : [];
        const chronological = [...rawItems].sort((a, b) => (a.timestamp || 0) - (b.timestamp || 0));
        setTelemetryItems(chronological);
        if (!silent) {
          setLogPage(1);
        }

        // Normalize latest readings, preserving all incoming ThingsBoard telemetry fields
        const latest = data.latest || {};
        const observedPumpRaw =
          latest.pump != null
            ? (Number(latest.pump) > 0.5 || latest.pump === true || latest.pump === 'ON' ? 1 : 0)
            : (data.pump_analytics?.current_status === 'ON' || data.pump_analytics?.last_known_state === 'ON'
              ? 1
              : data.pump_analytics?.current_status === 'OFF' || data.pump_analytics?.last_known_state === 'OFF'
                ? 0
                : null);

        let latestPumpSampleTs = latest.timestamp || 0;
        for (let i = chronological.length - 1; i >= 0; i--) {
          if (chronological[i]?.pump != null && chronological[i]?.timestamp) {
            latestPumpSampleTs = Math.max(latestPumpSampleTs, Number(chronological[i].timestamp));
            break;
          }
        }

        // Anti-bounce verification: only release latch once hardware reports a post-command
        // matching state (or latch window expires), preventing stale pre-RPC polls from bouncing UI.
        const activeLatch = pumpLatchRef.current;
        let effectivePumpNum = observedPumpRaw;
        if (activeLatch) {
          const targetNum = activeLatch.target ? 1 : 0;
          const nowMs = Date.now();
          const hasFreshHardwareConfirm =
            observedPumpRaw === targetNum &&
            (latestPumpSampleTs > activeLatch.baselineTs || nowMs - activeLatch.issuedAt >= 3500);

          if (hasFreshHardwareConfirm) {
            clearVerifyTimers();
            updatePumpLatch(null);
            setPumpCommandState((prev) => {
              if (!prev || prev.seq !== activeLatch.seq) return prev;
              const targetLabel = activeLatch.target ? 'ON' : 'OFF';
              return {
                ...prev,
                phase: 'observed',
                message: `Thiết bị đã xác nhận trạng thái ${targetLabel} ổn định qua telemetry.`,
              };
            });
          } else if (nowMs < activeLatch.expiresAt) {
            effectivePumpNum = targetNum;
          } else {
            updatePumpLatch(null);
          }
        }

        setLatestSensors({
          ...latest,
          sht_temp: latest.sht_temp ?? latest.temperature ?? latest.temp ?? null,
          sht_hum: latest.sht_hum ?? latest.humidity ?? latest.hum ?? null,
          moisture: latest.moisture ?? latest.soil_moisture ?? null,
          soil_temp: latest.soil_temp ?? latest.soil_temperature ?? latest.temperature ?? latest.sht_temp ?? null,
          ph: latest.ph ?? latest.pH ?? null,
          conductivity: latest.conductivity ?? latest.ec ?? null,
          salinity: latest.salinity ?? null,
          npk_n: latest.npk_n ?? latest.nitrogen ?? null,
          npk_p: latest.npk_p ?? latest.phosphorus ?? null,
          npk_k: latest.npk_k ?? latest.potassium ?? null,
          pump: effectivePumpNum ?? 0,
          raw_observed_pump: observedPumpRaw,
          latest_pump_ts: latestPumpSampleTs,
          light: latest.light ?? latest.lux ?? null,
          co2: latest.co2 ?? null,
          battery: latest.battery ?? latest.bat ?? latest.vbatt ?? null,
          rssi: latest.rssi ?? latest.signal ?? null,
          recorded_at: latest.recorded_at,
          timestamp: latest.timestamp,
        });

        if (Array.isArray(data.devices)) {
          setDevices(data.devices);
        }

        if (data.pump_analytics) {
          setPumpAnalytics(data.pump_analytics);
        }
      }
      setLastRefreshedAt(new Date());
    } catch (err) {
      if (err?.code === 'ERR_CANCELED' || controller.signal.aborted) return;
      console.error('Error fetching hardware telemetry:', err);
    } finally {
      if (!silent && seq === telemetrySeqRef.current) {
        setLoadingTelemetry(false);
      }
    }
  }, [selectedFarmId, selectedDeviceId, timeRange, customStart, customEnd, clearVerifyTimers, updatePumpLatch]);

  // ── 3. Fetch Weather & FAO-56 Water Balance (Open-Meteo) ───────────────────
  const fetchWeather = useCallback(async () => {
    if (!selectedFarmId) return;
    try {
      setLoadingWeather(true);
      const [balanceRes, currentRes] = await Promise.all([
        api.get(`/farms/${selectedFarmId}/weather/water-balance?past_days=14&forecast_days=7`).catch(() => null),
        api.get(`/farms/${selectedFarmId}/weather`).catch(() => null),
      ]);
      const balanceData = balanceRes?.data || balanceRes;
      setWeatherData(balanceData);
      const currData = currentRes?.data || currentRes;
      setCurrentWeather(currData);
    } catch (err) {
      console.error('Error fetching water balance & weather:', err);
    } finally {
      setLoadingWeather(false);
    }
  }, [selectedFarmId]);

  const handleLocationUpdated = (updatedFarm) => {
    setActiveFarm(updatedFarm);
    fetchWeather();
  };

  // Trigger loads + silent background sync (10s) + abort in-flight telemetry on change/unmount
  useEffect(() => {
    if (selectedFarmId) {
      fetchTelemetry({ silent: false });
      fetchWeather();
    }
    const pollTimer = selectedFarmId
      ? setInterval(() => {
          if (typeof document === 'undefined' || document.visibilityState !== 'hidden') {
            fetchTelemetry({ silent: true });
          }
        }, 10000)
      : null;
    return () => {
      if (pollTimer) clearInterval(pollTimer);
      clearVerifyTimers();
      telemetryAbortRef.current?.abort();
    };
  }, [selectedFarmId, fetchTelemetry, fetchWeather, clearVerifyTimers]);

  // Detect pump device for ThingsBoard control (respect selected station, else prefer actuator/active pump station)
  const pumpDevice = useMemo(() => {
    if (!devices.length) return null;

    if (selectedDeviceId !== 'all') {
      const matched = devices.find(
        d => String(d.id || d.tb_id) === String(selectedDeviceId) || String(d.tb_id) === String(selectedDeviceId)
      );
      if (matched) return matched;
    }

    const actuatorTypes = new Set(['actuator', 'pump', 'pump_controller', 'relay']);
    const scoreDevice = (d) => {
      const typeStr = String(d.device_type || '').toLowerCase();
      const isActuator = actuatorTypes.has(typeStr) ? 1000 : 0;
      const hasPump = d.has_pump ? 100 : 0;
      const isOnline = d.is_online ? 10 : 0;
      return isActuator + hasPump + isOnline;
    };

    const sorted = [...devices].sort((a, b) => {
      const diff = scoreDevice(b) - scoreDevice(a);
      if (diff !== 0) return diff;
      return (b.latest_ts || 0) - (a.latest_ts || 0);
    });

    return sorted[0] || null;
  }, [devices, selectedDeviceId]);

  const hasThingsBoardPump = useMemo(() => {
    return Boolean(
      pumpDevice?.tb_id ||
      pumpDevice?.metadata?.thingsboard_id ||
      pumpDevice?.metadata?.thingsboard_device_id ||
      pumpDevice?.metadata?.access_token ||
      pumpDevice?.id
    );
  }, [pumpDevice]);

  // Dynamic discovery of available telemetry keys from Thingsboard & Sensor Catalog
  const availableTelemetryKeys = useMemo(() => {
    const keys = new Set(Object.keys(SENSOR_META));

    // Scan keys present in latestSensors
    Object.keys(latestSensors).forEach(k => {
      if (!['timestamp', 'recorded_at', 'id', 'device_id', 'farm_id', 'latitude', 'longitude', 'status'].includes(k)) {
        // Normalize alias names
        if (k === 'temperature') keys.add('sht_temp');
        else if (k === 'humidity') keys.add('sht_hum');
        else if (k === 'soil_temperature') keys.add('soil_temp');
        else if (k === 'soil_moisture') keys.add('moisture');
        else if (k === 'ec') keys.add('conductivity');
        else keys.add(k);
      }
    });

    // Scan keys in historical telemetry items
    if (telemetryItems.length > 0) {
      Object.keys(telemetryItems[0]).forEach(k => {
        if (!['timestamp', 'timeLabel', 'recorded_at', 'id', 'device_id', 'farm_id'].includes(k)) {
          if (k === 'temperature') keys.add('sht_temp');
          else if (k === 'humidity') keys.add('sht_hum');
          else if (k === 'soil_temperature') keys.add('soil_temp');
          else if (k === 'soil_moisture') keys.add('moisture');
          else if (k === 'ec') keys.add('conductivity');
          else keys.add(k);
        }
      });
    }

    // Scan device metadata telemetry keys
    if (selectedDeviceId !== 'all') {
      const currentDev = devices.find(d => String(d.id || d.tb_id) === String(selectedDeviceId));
      if (currentDev?.metadata?.telemetry_keys && Array.isArray(currentDev.metadata.telemetry_keys)) {
        currentDev.metadata.telemetry_keys.forEach(k => keys.add(k));
      }
    }

    return Array.from(keys).filter(k => !EXCLUDED_TELEMETRY_KEYS.has(String(k).toLowerCase()));
  }, [latestSensors, telemetryItems, devices, selectedDeviceId]);

  // Helper to get metadata and fallback evaluation for any key
  const getMetricMeta = useCallback((key) => {
    if (SENSOR_META[key]) return SENSOR_META[key];

    const cleanLabel = key
      .replace(/_/g, ' ')
      .replace(/\b\w/g, l => l.toUpperCase());

    return {
      label: cleanLabel,
      unit: '',
      icon: Gauge,
      color: 'text-primary',
      bg: 'bg-primary/10 border-primary/20',
      optimal: [0, 100],
      normal: [0, 100],
      eval: (v) => {
        if (v === null || v === undefined) return { label: 'Chưa có dữ liệu', color: 'bg-muted text-muted-foreground' };
        return { label: 'ThingsBoard Live', color: 'bg-blue-500/10 text-blue-500 border-blue-500/20' };
      }
    };
  }, []);

  // Filtered keys for modal search
  const filteredKeys = useMemo(() => {
    const q = searchKeyQuery.toLowerCase().trim();
    if (!q) return availableTelemetryKeys;
    return availableTelemetryKeys.filter(k => {
      const meta = getMetricMeta(k);
      return (
        k.toLowerCase().includes(q) ||
        meta.label.toLowerCase().includes(q) ||
        (meta.unit && meta.unit.toLowerCase().includes(q))
      );
    });
  }, [availableTelemetryKeys, searchKeyQuery, getMetricMeta]);

  // Effective anti-bounce pump status (combines optimistic latch + hardware telemetry)
  const effectivePumpStatus = useMemo(() => {
    if (pumpLatch && Date.now() < pumpLatch.expiresAt) {
      return pumpLatch.target ? 'ON' : 'OFF';
    }
    if (pumpAnalytics?.current_status === 'ON') return 'ON';
    if (pumpAnalytics?.current_status === 'OFF') return 'OFF';
    if (pumpAnalytics?.current_status === 'STALE') {
      if (pumpAnalytics?.last_known_state === 'ON' || pumpAnalytics?.last_known_state === 'OFF') {
        return pumpAnalytics.last_known_state;
      }
      return 'STALE';
    }
    if (latestSensors.pump != null) {
      return Number(latestSensors.pump) > 0.5 ? 'ON' : 'OFF';
    }
    return 'OFF';
  }, [pumpLatch, pumpAnalytics, latestSensors.pump]);

  const effectivePumpIsOn = effectivePumpStatus === 'ON';

  const scheduleVerificationPolls = useCallback((expectedSeq) => {
    clearVerifyTimers();
    // Poll across instant RPC turnaround (1.2s-3s) and STM32 10s attribute-poll convergence (6s-11.5s)
    const delays = [1200, 3000, 6500, 11500];
    verifyTimersRef.current = delays.map((ms) =>
      setTimeout(() => {
        if (commandSeqRef.current === expectedSeq) {
          fetchTelemetry({ silent: true });
        }
      }, ms)
    );
  }, [clearVerifyTimers, fetchTelemetry]);

  // Handle 1-click pump toggle command with debounce, optimistic latch, and anti-bounce verification
  const handlePumpControl = (targetState) => {
    const desired = Boolean(targetState);
    const now = Date.now();

    // Prevent mechanical/touch bounce & duplicate clicks toward the same in-flight target
    if (pumpPending) return commandQueueRef.current;
    if (now - lastClickAtRef.current < 450) return commandQueueRef.current;
    if (pumpLatchRef.current && pumpLatchRef.current.target === desired && now < pumpLatchRef.current.expiresAt && now - pumpLatchRef.current.issuedAt < 2500) {
      return commandQueueRef.current;
    }
    lastClickAtRef.current = now;

    const action = desired ? 'on' : 'off';
    const cmdSeq = ++commandSeqRef.current;
    const stationName = pumpDevice?.name || 'Máy bơm nông trại';
    const resolvedDeviceId = pumpDevice?.id && pumpDevice.id !== 'None' ? pumpDevice.id : undefined;
    const resolvedTbId =
      pumpDevice?.tb_id ||
      pumpDevice?.metadata?.thingsboard_id ||
      pumpDevice?.metadata?.thingsboard_device_id ||
      undefined;

    const baselineTs = Number(latestSensors.latest_pump_ts || latestSensors.timestamp || 0);
    clearVerifyTimers();
    setPumpPending(true);

    // Latch target state immediately so badge, switch, and cue card flip cleanly in 1 click without bouncing
    updatePumpLatch({
      seq: cmdSeq,
      target: desired,
      baselineTs,
      issuedAt: now,
      expiresAt: now + 20000,
    });
    setLatestSensors((prev) => ({
      ...prev,
      pump: desired ? 1 : 0,
    }));
    setPumpCommandState({
      seq: cmdSeq,
      action,
      phase: 'sending',
      message: `Đang thực thi lệnh ${desired ? 'BẬT' : 'TẮT'} máy bơm...`,
    });

    commandQueueRef.current = commandQueueRef.current
      .catch(() => {})
      .then(async () => {
        try {
          const payload = {
            enabled: desired,
            device_id: resolvedDeviceId,
            tb_device_id: resolvedTbId,
            session_id: dashboardSessionRef.current,
          };

          // Direct 1-click operator control on Dashboard: auto-complete confirmation handshake without blocking browser alert
          const res = await requestPumpControl(api, payload, () => true);

          if (res.status === 'declined') {
            if (cmdSeq === commandSeqRef.current) {
              updatePumpLatch(null);
              setPumpCommandState({
                seq: cmdSeq,
                action,
                phase: 'declined',
                message: 'Đã hủy lệnh; chưa gửi tới thiết bị.',
              });
              fetchTelemetry({ silent: true });
            }
            return;
          }

          const ackAt = res.acknowledged_at ? Date.parse(res.acknowledged_at) : Date.now();
          if (cmdSeq === commandSeqRef.current) {
            updatePumpLatch({
              seq: cmdSeq,
              target: desired,
              baselineTs,
              issuedAt: now,
              expiresAt: Date.now() + 16000,
            });
            setPumpCommandState({
              seq: cmdSeq,
              action,
              phase: 'acknowledged',
              ackAt,
              serverSeq: res.command_seq,
              message: `Đã khóa lệnh ${desired ? 'BẬT' : 'TẮT'} đồng bộ ThingsBoard; đang xác nhận phản hồi phần cứng.`,
            });
            // Do NOT poll at +0ms (which reads stale pre-RPC telemetry); poll at +1.2s, +3s, +6.5s, +11.5s
            scheduleVerificationPolls(cmdSeq);
          }
          toast.success(`Đã ${desired ? 'BẬT' : 'TẮT'} máy bơm (${stationName})`);
        } catch (err) {
          console.error('Lỗi gửi lệnh máy bơm:', err?.response?.status || 'request_failed');
          const msg = err.response?.data?.detail || err.message || 'Lỗi gửi lệnh RPC';
          if (cmdSeq === commandSeqRef.current) {
            clearVerifyTimers();
            updatePumpLatch(null);
            setLatestSensors((prev) => ({
              ...prev,
              pump: prev.raw_observed_pump ?? (pumpAnalytics?.current_status === 'ON' ? 1 : 0),
            }));
            setPumpCommandState({
              seq: cmdSeq,
              action,
              phase: 'failed',
              message: `Gửi lệnh ${desired ? 'BẬT' : 'TẮT'} thất bại: ${msg}`,
            });
          }
          toast.error(`Không thể điều khiển máy bơm: ${msg}`);
        } finally {
          if (cmdSeq === commandSeqRef.current) {
            setPumpPending(false);
          }
        }
      });

    return commandQueueRef.current;
  };

  // Connectivity status calculation
  const connectivityStatus = useMemo(() => {
    const ts = latestSensors.timestamp;
    if (!ts) return { text: 'Ngoại tuyến', color: 'text-rose-500 bg-rose-500/10 border-rose-500/20', dot: 'bg-rose-500' };
    const diffMin = (Date.now() - ts) / (1000 * 60);
    if (diffMin <= 15) return { text: 'Trực tuyến (Live)', color: 'text-emerald-500 bg-emerald-500/10 border-emerald-500/20', dot: 'bg-emerald-500 animate-pulse' };
    if (diffMin <= 60) return { text: 'Chậm cập nhật', color: 'text-amber-500 bg-amber-500/10 border-amber-500/20', dot: 'bg-amber-500' };
    return { text: 'Offline', color: 'text-rose-500 bg-rose-500/10 border-rose-500/20', dot: 'bg-rose-500' };
  }, [latestSensors.timestamp]);

  // Format telemetry chart points (clean null values so no drop to 0)
  const chartData = useMemo(() => {
    return telemetryItems.map(it => {
      const ts = it.timestamp;
      return {
        timestamp: ts,
        timeLabel: formatChartTime(ts, timeRange),
        temp: it.temperature !== null && it.temperature !== undefined ? Number(it.temperature.toFixed(1)) : null,
        hum: it.humidity !== null && it.humidity !== undefined ? Number(it.humidity.toFixed(1)) : null,
        moisture: it.soil_moisture !== null && it.soil_moisture !== undefined ? Number(it.soil_moisture.toFixed(1)) : null,
        soil_temp: it.soil_temperature !== null && it.soil_temperature !== undefined ? Number(it.soil_temperature.toFixed(1)) : (it.soil_temp !== null && it.soil_temp !== undefined ? Number(it.soil_temp.toFixed(1)) : null),
        ph: it.ph !== null && it.ph !== undefined ? Number(it.ph.toFixed(2)) : null,
        ec: it.ec !== null && it.ec !== undefined ? Number(it.ec.toFixed(0)) : null,
        salinity: it.salinity !== null && it.salinity !== undefined ? Number(it.salinity.toFixed(2)) : null,
        npk_n: it.npk_n !== null && it.npk_n !== undefined ? Number(it.npk_n.toFixed(0)) : null,
        npk_p: it.npk_p !== null && it.npk_p !== undefined ? Number(it.npk_p.toFixed(0)) : null,
        npk_k: it.npk_k !== null && it.npk_k !== undefined ? Number(it.npk_k.toFixed(0)) : null,
        pump: it.pump !== null && it.pump !== undefined ? (it.pump > 0.5 ? 1 : 0) : 0,
      };
    });
  }, [telemetryItems, timeRange]);

  // FAO-56 Safety Interlock status (replaces legacy >=38% soil moisture lock)
  const fao56Safety = useMemo(() => {
    const safety = weatherData?.fao56_safety;
    const summary = weatherData?.summary;
    if (safety && typeof safety === 'object') {
      return safety;
    }
    if (summary) {
      const isSurplus = summary.balance_status === 'SURPLUS' || Number(summary.current_cumulative_balance_mm) > 15.0;
      return {
        locked: isSurplus,
        lock_code: isSurplus ? 'FAO56_EXCESS_WATER_LOCKOUT' : null,
        lock_reason: isSurplus
          ? `Cân bằng nước tích lũy thặng dư (+${summary.current_cumulative_balance_mm} mm > 15 mm, SURPLUS). Chặn bật bơm để phòng ngập úng.`
          : null,
        balance_status: summary.balance_status,
        cumulative_balance_mm: summary.current_cumulative_balance_mm,
        dr_mm: null,
        raw_mm: null,
        forecast_rain_48h_mm: null,
        decision_status: null,
      };
    }
    return null;
  }, [weatherData]);

  const isFao56Locked = Boolean(fao56Safety?.locked);

  // Today weather record from timeline
  const todayRecord = useMemo(() => {
    return (weatherData?.timeline || []).find(p => p.is_today) || (weatherData?.timeline || [])[0] || null;
  }, [weatherData]);

  return (
    <div className="space-y-6">
      {/* ── B1: HEADER & FILTERS BAR ───────────────────────────────────────── */}
      <div className="bg-card/70 backdrop-blur-md border border-border/60 rounded-2xl p-5 shadow-sm space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          {/* Title & Connectivity */}
          <div className="flex items-center gap-3">
            <div className="w-12 h-12 rounded-2xl bg-primary/10 text-primary flex items-center justify-center font-bold shadow-sm">
              <Activity size={24} />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-foreground">
                  Giám sát Nông trại & Vi khí hậu IoT
                </h1>
                <span className={cn("px-2.5 py-0.5 rounded-full text-xs font-semibold border flex items-center gap-1.5", connectivityStatus.color)}>
                  <span className={cn("w-2 h-2 rounded-full", connectivityStatus.dot)} />
                  {connectivityStatus.text}
                </span>
              </div>
              <p className="text-xs text-muted-foreground mt-0.5 flex items-center gap-2">
                <span>Cập nhật: {latestSensors.recorded_at || formatTimestamp(lastRefreshedAt)}</span>
                <span>•</span>
                <span>ThingsBoard Cloud (Telemetry Live Grounding)</span>
              </p>
            </div>
          </div>

          {/* Quick Actions */}
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                fetchTelemetry();
                fetchWeather();
                toast.success('Đang làm mới dữ liệu cảm biến & thời tiết...');
              }}
              disabled={loadingTelemetry || loadingWeather}
              className="flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold rounded-xl bg-card hover:bg-muted border border-border/60 text-foreground transition-all cursor-pointer shadow-sm"
            >
              <RefreshCw size={14} className={cn((loadingTelemetry || loadingWeather) && "animate-spin text-primary")} />
              <span>Làm mới</span>
            </button>
          </div>
        </div>

        {/* Filter Controls Row */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-3 pt-3 border-t border-border/40 items-end">
          {/* Farm Selector (4 cols) */}
          <div className="lg:col-span-4">
            <label className="block text-[11px] font-bold uppercase tracking-wider text-muted-foreground mb-1">
              Trang trại
            </label>
            <select
              value={selectedFarmId}
              onChange={(e) => handleFarmChange(e.target.value)}
              className="w-full px-3 py-1.5 text-xs rounded-xl border border-border bg-card text-foreground font-medium cursor-pointer shadow-sm focus:ring-1 focus:ring-primary"
            >
              {farms.map(f => (
                <option key={f.id} value={f.id}>{f.name}</option>
              ))}
            </select>
          </div>

          {/* Station / Device Selector + Config Cue Cards Button (4 cols) */}
          <div className="lg:col-span-4">
            <div className="flex items-center justify-between mb-1">
              <label className="block text-[11px] font-bold uppercase tracking-wider text-muted-foreground">
                Trạm quan trắc (Station)
              </label>
              <button
                type="button"
                onClick={() => {
                  setTempSelectedKeys(visibleCueKeys);
                  setSearchKeyQuery('');
                  setShowConfigModal(true);
                }}
                className="inline-flex items-center gap-1 text-[11px] font-semibold text-primary hover:text-primary/80 transition-colors cursor-pointer"
                title="Cấu hình chọn các key telemetry từ Thingsboard để hiển thị trên thẻ Cue Card"
              >
                <SlidersHorizontal size={12} />
                <span>Cấu hình chỉ số ({visibleCueKeys.length})</span>
              </button>
            </div>
            <div className="flex items-center gap-1.5">
              <select
                value={selectedDeviceId}
                onChange={(e) => setSelectedDeviceId(e.target.value)}
                className="flex-1 px-3 py-1.5 text-xs rounded-xl border border-border bg-card text-foreground font-medium cursor-pointer shadow-sm focus:ring-1 focus:ring-primary"
              >
                <option value="all">Tất cả các trạm ({devices.length})</option>
                {devices.map(d => (
                  <option key={d.id || d.tb_id} value={d.id || d.tb_id}>{d.name}</option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => {
                  setTempSelectedKeys(visibleCueKeys);
                  setSearchKeyQuery('');
                  setShowConfigModal(true);
                }}
                className="p-1.5 px-2.5 rounded-xl border border-border/80 bg-card hover:bg-muted text-foreground flex items-center gap-1.5 text-xs font-semibold shadow-sm transition-colors cursor-pointer shrink-0"
                title="Cấu hình thẻ đo Telemetry"
              >
                <SlidersHorizontal size={13} className="text-primary" />
                <span className="hidden sm:inline text-[11px]">Chỉ số</span>
                <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-primary/20 text-primary font-bold">
                  {visibleCueKeys.length}
                </span>
              </button>
            </div>
          </div>

          {/* Time Range Selector (4 cols) */}
          <div className="lg:col-span-4">
            <label className="block text-[11px] font-bold uppercase tracking-wider text-muted-foreground mb-1">
              Khoảng thời gian
            </label>
            <div className="flex bg-muted/50 p-1 rounded-xl border border-border/50 gap-1">
              {['1h', '6h', '24h', '7d', '30d', 'custom'].map((r) => (
                <button
                  key={r}
                  type="button"
                  onClick={() => setTimeRange(r)}
                  className={cn(
                    "flex-1 py-1 text-[11px] font-semibold rounded-lg transition-all cursor-pointer text-center",
                    timeRange === r
                      ? "bg-card text-foreground shadow-sm font-bold"
                      : "text-muted-foreground hover:text-foreground"
                  )}
                >
                  {r.toUpperCase()}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Custom Date Pickers */}
        {timeRange === 'custom' && (
          <div className="flex flex-wrap items-center gap-3 pt-2 text-xs border-t border-border/30">
            <span className="text-muted-foreground font-medium">Từ ngày:</span>
            <input
              type="datetime-local"
              value={customStart}
              onChange={(e) => setCustomStart(e.target.value)}
              className="px-2 py-1 rounded-lg border border-border bg-card text-foreground text-xs"
            />
            <span className="text-muted-foreground font-medium">Đến ngày:</span>
            <input
              type="datetime-local"
              value={customEnd}
              onChange={(e) => setCustomEnd(e.target.value)}
              className="px-2 py-1 rounded-lg border border-border bg-card text-foreground text-xs"
            />
            <button
              type="button"
              onClick={fetchTelemetry}
              className="px-3 py-1 bg-primary text-primary-foreground font-semibold rounded-lg text-xs hover:bg-primary/90 transition-colors"
            >
              Áp dụng
            </button>
          </div>
        )}
      </div>

      {/* ── B2: CURRENT SENSOR VALUES (DYNAMIC CUE CARDS FROM CONFIG) ──────── */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Layers size={15} className="text-primary" />
            <h2 className="text-xs font-bold uppercase tracking-wider text-muted-foreground">
              Thẻ Chỉ Số Quan Trắc Thời Gian Thực ({visibleCueKeys.length} chỉ số được ghim)
            </h2>
          </div>
          <button
            type="button"
            onClick={() => {
              setTempSelectedKeys(visibleCueKeys);
              setSearchKeyQuery('');
              setShowConfigModal(true);
            }}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-primary hover:text-primary/80 transition-colors cursor-pointer"
          >
            <SlidersHorizontal size={13} />
            <span>Tùy chọn chỉ số ThingsBoard</span>
          </button>
        </div>

        {visibleCueKeys.length === 0 ? (
          <div className="p-8 text-center bg-card/50 rounded-2xl border border-dashed border-border/80 text-muted-foreground">
            <SlidersHorizontal size={32} className="mx-auto mb-2 text-muted-foreground/60" />
            <p className="text-sm font-semibold">Chưa có chỉ số nào được chọn để hiển thị</p>
            <p className="text-xs text-muted-foreground mt-1">
              Bấm vào nút "Cấu hình chỉ số" ở phần trạm quan trắc để chọn các thông số telemetry từ ThingsBoard.
            </p>
            <button
              type="button"
              onClick={() => handleSaveVisibleKeys(DEFAULT_VISIBLE_KEYS)}
              className="mt-3 px-3 py-1.5 text-xs font-semibold rounded-lg bg-primary text-primary-foreground hover:bg-primary/90 transition-colors cursor-pointer"
            >
              Khôi phục 7 chỉ số mặc định
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-7 gap-3.5">
            {visibleCueKeys.map((key) => {
              const meta = getMetricMeta(key);
              const rawVal = latestSensors[key];
              const hasValue = rawVal !== null && rawVal !== undefined;
              let displayVal = '--';
              if (hasValue) {
                if (typeof rawVal === 'boolean') {
                  displayVal = rawVal ? 'ON' : 'OFF';
                } else if (typeof rawVal === 'number') {
                  if (key === 'ph' || key === 'salinity') {
                    displayVal = rawVal.toFixed(2);
                  } else if (key === 'npk_n' || key === 'npk_p' || key === 'npk_k' || key === 'conductivity' || key === 'co2' || key === 'light' || key === 'pump') {
                    displayVal = rawVal.toFixed(0);
                  } else {
                    displayVal = rawVal.toFixed(1);
                  }
                } else {
                  displayVal = String(rawVal);
                }
              }
              const Icon = meta.icon || Gauge;

              return (
                <motion.div
                  key={key}
                  initial={{ opacity: 0, scale: 0.98 }}
                  animate={{ opacity: 1, scale: 1 }}
                  className="bg-card/70 backdrop-blur-md border border-border/60 rounded-2xl p-4 shadow-sm hover:border-primary/40 transition-all flex flex-col justify-between"
                >
                  <div className="flex items-center justify-between">
                    <div className={cn("w-9 h-9 rounded-xl flex items-center justify-center font-bold", meta.bg)}>
                      <Icon size={18} className={meta.color} />
                    </div>
                  </div>

                  <div className="my-3">
                    <div className="text-2xl font-black text-foreground tracking-tight tabular-nums flex items-baseline gap-1">
                      <span>{displayVal}</span>
                      {hasValue && meta.unit && <span className="text-xs font-semibold text-muted-foreground">{meta.unit}</span>}
                    </div>
                    <div className="text-xs font-semibold text-foreground/80 mt-0.5">{meta.label}</div>
                  </div>

                  <div className="pt-2 border-t border-border/40 text-[10px] text-muted-foreground flex items-center justify-between">
                    <span>{meta.normal ? `Ngưỡng: ${meta.normal[0]} - ${meta.normal[1]} ${meta.unit}` : 'ThingsBoard Telemetry'}</span>
                    {hasValue ? (
                      <span className="text-emerald-500 font-medium flex items-center gap-1">
                        <CheckCircle2 size={11} /> Hợp lệ
                      </span>
                    ) : (
                      <span className="text-muted-foreground">Mất dữ liệu</span>
                    )}
                  </div>
                </motion.div>
              );
            })}
          </div>
        )}
      </div>

      {/* ── B3: PUMP MONITORING & RUNTIME ANALYSIS ─────────────────────────── */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Pump Status & Runtime Ratio KPI Card */}
        <div className="lg:col-span-4 bg-card/70 backdrop-blur-md rounded-2xl border border-border/60 p-5 shadow-sm space-y-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-foreground flex items-center gap-2">
                <Power size={18} className="text-primary" />
                <span>Giám sát & Phân tích Máy Bơm</span>
              </h2>
              {/* Status Badge */}
              <div className="flex items-center gap-1.5">
                {effectivePumpIsOn ? (
                  <span className="px-3 py-1 rounded-full text-xs font-bold bg-emerald-500/10 text-emerald-500 border border-emerald-500/20 flex items-center gap-1.5 animate-pulse">
                    <span className="w-2 h-2 rounded-full bg-emerald-500" /> BƠM ĐANG CHẠY (ON)
                  </span>
                ) : pumpAnalytics?.current_status === 'STALE' && !pumpLatch ? (
                  <span className="px-3 py-1 rounded-full text-xs font-bold bg-amber-500/10 text-amber-500 border border-amber-500/20 flex items-center gap-1.5">
                    <span className="w-2 h-2 rounded-full bg-amber-500" /> CHẬM TÍN HIỆU
                  </span>
                ) : (
                  <span className="px-3 py-1 rounded-full text-xs font-bold bg-muted text-muted-foreground border border-border flex items-center gap-1.5">
                    <span className="w-2 h-2 rounded-full bg-slate-400" /> ĐANG DỪNG (OFF)
                  </span>
                )}
              </div>
            </div>
          </div>

          {/* Runtime Ratio Progress & Metrics */}
          <div className="p-4 rounded-xl border border-border/50 bg-muted/20 space-y-3">
            <div className="flex items-baseline justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-muted-foreground">
                Tỷ lệ vận hành (Runtime Ratio)
              </span>
              <span className="text-2xl font-black text-primary tabular-nums">
                {pumpAnalytics?.runtime_ratio_pct !== undefined ? `${pumpAnalytics.runtime_ratio_pct}%` : '0.0%'}
              </span>
            </div>

            <div className="w-full h-3 bg-muted rounded-full overflow-hidden p-0.5 border border-border/40">
              <div
                className="h-full bg-gradient-to-r from-primary to-emerald-500 rounded-full transition-all duration-500"
                style={{ width: `${Math.min(100, Math.max(0, pumpAnalytics?.runtime_ratio_pct || 0))}%` }}
              />
            </div>

            <div className="grid grid-cols-2 gap-2 text-xs pt-1">
              <div>
                <span className="text-muted-foreground block text-[10px]">Thời gian bật thực:</span>
                <span className="font-bold text-foreground">
                  {formatDuration(pumpAnalytics?.on_duration_seconds)}
                </span>
              </div>
              <div>
                <span className="text-muted-foreground block text-[10px]">Tổng quan trắc:</span>
                <span className="font-bold text-foreground">
                  {formatDuration(pumpAnalytics?.observation_duration_seconds)}
                </span>
              </div>
            </div>
          </div>

          {/* FAO-56 Water Balance Safety Interlock Status */}
          {isFao56Locked ? (
            <div className="p-3 rounded-xl border flex items-start gap-2.5 text-xs bg-rose-500/10 border-rose-500/30 text-rose-600 dark:text-rose-400 font-semibold">
              <ShieldAlert size={18} className="shrink-0 text-rose-500 mt-0.5" />
              <div>
                <div className="font-bold">Khóa an toàn tưới theo FAO-56</div>
                <div className="text-[11px] opacity-90 mt-0.5 leading-relaxed">
                  {fao56Safety?.lock_reason || 'Tầng rễ đang bão hòa ẩm (Dr ≤ 0 mm / SURPLUS) hoặc dự báo mưa lớn ≥ 15 mm. Chặn lệnh BẬT bơm chống ngập úng (lệnh TẮT vẫn hoạt động).'}
                </div>
              </div>
            </div>
          ) : fao56Safety ? (
            <div className="p-2.5 rounded-xl border flex items-center gap-2.5 text-xs bg-emerald-500/10 border-emerald-500/25 text-emerald-700 dark:text-emerald-400">
              <ShieldCheck size={17} className="shrink-0 text-emerald-500" />
              <div className="min-w-0">
                <div className="font-bold">
                  Điều kiện an toàn FAO-56: Cho phép vận hành
                </div>
                <div className="text-[11px] opacity-90 truncate">
                  {fao56Safety.dr_mm != null
                    ? `Dr = ${fao56Safety.dr_mm} mm${fao56Safety.raw_mm != null ? ` / RAW = ${fao56Safety.raw_mm} mm` : ''}`
                    : `Cân bằng B(t) = ${fao56Safety.cumulative_balance_mm ?? 0} mm`}
                  {fao56Safety.forecast_rain_48h_mm != null ? ` • Mưa 48h: ${fao56Safety.forecast_rain_48h_mm} mm` : ''}
                  {fao56Safety.decision_status === 'IRRIGATION_RECOMMENDED' || fao56Safety.decision_status === 'POSSIBLE_WATER_STRESS' || fao56Safety.balance_status === 'DEFICIT'
                    ? ' • Khuyến nghị tưới bù ẩm'
                    : ''}
                </div>
              </div>
            </div>
          ) : null}

          {/* Pump Control Buttons via ThingsBoard */}
          <div className="pt-2 border-t border-border/40 space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-foreground">Điều khiển máy bơm (Thủ công):</span>
              <span className="text-[11px] text-muted-foreground font-mono truncate max-w-[160px]" title={pumpDevice?.tb_id || ''}>
                {pumpDevice?.name || 'Trạm ThingsBoard'}
              </span>
            </div>

            {hasThingsBoardPump ? (
              <div className="space-y-2">
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    disabled={pumpPending || isFao56Locked || (Boolean(pumpLatch) && effectivePumpIsOn)}
                    title={isFao56Locked ? (fao56Safety?.lock_reason || 'Đang khóa bật bơm theo điều kiện an toàn FAO-56') : 'Bật máy bơm'}
                    onClick={() => handlePumpControl(true)}
                    className={cn(
                      "flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl text-xs font-bold transition-all shadow-sm cursor-pointer disabled:opacity-55 disabled:cursor-not-allowed",
                      effectivePumpIsOn
                        ? "bg-emerald-600 text-white ring-2 ring-emerald-400/60"
                        : "bg-emerald-600 hover:bg-emerald-700 text-white"
                    )}
                  >
                    <Power size={14} />
                    <span>
                      {pumpPending && pumpCommandState?.action === 'on'
                        ? 'Đang BẬT...'
                        : effectivePumpIsOn
                          ? 'ĐANG BẬT'
                          : 'BẬT MÁY BƠM'}
                    </span>
                  </button>
                  <button
                    type="button"
                    disabled={pumpPending || (Boolean(pumpLatch) && !effectivePumpIsOn)}
                    onClick={() => handlePumpControl(false)}
                    className={cn(
                      "flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl text-xs font-bold transition-all shadow-sm cursor-pointer disabled:opacity-55 disabled:cursor-not-allowed",
                      !effectivePumpIsOn
                        ? "bg-rose-600 text-white ring-2 ring-rose-400/60"
                        : "bg-rose-600 hover:bg-rose-700 text-white"
                    )}
                  >
                    <Power size={14} />
                    <span>
                      {pumpPending && pumpCommandState?.action === 'off'
                        ? 'Đang TẮT...'
                        : !effectivePumpIsOn
                          ? 'ĐANG TẮT'
                          : 'TẮT MÁY BƠM'}
                    </span>
                  </button>
                </div>

                {pumpCommandState && (
                  <div className="rounded-lg border border-border/60 bg-muted/40 px-2.5 py-1.5 text-[11px] text-muted-foreground">
                    <span className="font-semibold text-foreground">
                      {pumpCommandState.phase === 'sending' || pumpCommandState.phase === 'queued' || pumpCommandState.phase === 'confirming'
                        ? 'Trạng thái lệnh: Đang gửi'
                        : pumpCommandState.phase === 'acknowledged'
                        ? 'Trạng thái lệnh: Đã đồng bộ ThingsBoard (chống dội)'
                        : pumpCommandState.phase === 'observed'
                        ? 'Trạng thái lệnh: Thiết bị đã xác nhận ổn định'
                        : pumpCommandState.phase === 'failed'
                        ? 'Trạng thái lệnh: Thất bại'
                        : 'Trạng thái lệnh: Đã hủy'}
                    </span>
                    <div className="mt-0.5 text-[10px]">{pumpCommandState.message}</div>
                  </div>
                )}
              </div>
            ) : (
              <div className="p-2.5 rounded-xl bg-muted/40 border border-border/50 text-[11px] text-muted-foreground flex items-center gap-2">
                <Info size={14} className="shrink-0 text-muted-foreground" />
                <span>Chưa có cấu hình máy bơm ThingsBoard RPC</span>
              </div>
            )}
          </div>
        </div>

        {/* Step Chart Timeline of Pump ON/OFF Transitions */}
        <div className="lg:col-span-8 bg-card/70 backdrop-blur-md rounded-2xl border border-border/60 p-5 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-foreground">Biểu đồ Trạng thái Đóng/Mở Bơm (Step Chart)</h2>
              <p className="text-xs text-muted-foreground">Lịch sử chuyển mạch ON (1) và OFF (0) theo mốc thời gian thực</p>
            </div>
            <span className="text-xs text-muted-foreground font-mono">
              {pumpAnalytics?.timeline?.length || 0} chuyển trạng thái
            </span>
          </div>

          <div className="h-52 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                <defs>
                  <linearGradient id="pumpStepGradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#10b981" stopOpacity={0.4} />
                    <stop offset="95%" stopColor="#10b981" stopOpacity={0.0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" vertical={false} opacity={0.15} />
                <XAxis dataKey="timeLabel" tick={{ fontSize: 10 }} interval="preserveStartEnd" />
                <YAxis domain={[0, 1.2]} ticks={[0, 1]} tickFormatter={(v) => v === 1 ? 'ON' : 'OFF'} tick={{ fontSize: 10 }} />
                <Tooltip
                  formatter={(v) => [v === 1 ? 'BẬT (ON)' : 'TẮT (OFF)', 'Máy Bơm']}
                  labelFormatter={(idx, payload) => {
                    if (payload && payload[0]) return formatTimestamp(payload[0].payload.timestamp);
                    return '';
                  }}
                />
                <Area
                  type="stepAfter"
                  dataKey="pump"
                  stroke="#10b981"
                  strokeWidth={2}
                  fill="url(#pumpStepGradient)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* ── B4: SENSOR TRENDS (3 DUAL-AXIS CHARTS) ────────────────────────── */}
      <div className="space-y-4">
        <div>
          <h2 className="text-lg font-bold text-foreground">Xu hướng Cảm biến Đa chiều (Dual-Axis Trends)</h2>
          <p className="text-xs text-muted-foreground">
            Đối chiếu tương quan vi khí hậu và môi trường đất rễ mà không bị nội suy đứt đoạn dữ liệu.
          </p>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Chart 1: Air Temp & Air Humidity */}
          <div className="bg-card/70 backdrop-blur-md rounded-2xl border border-border/60 p-4 shadow-sm space-y-3">
            <div className="flex items-center justify-between border-b border-border/40 pb-2">
              <span className="text-xs font-bold text-foreground">1. Nhiệt độ & Độ ẩm Không khí</span>
              <div className="flex items-center gap-3 text-[10px] font-semibold">
                <span className="text-amber-500">● Nhiệt độ (°C)</span>
                <span className="text-blue-500">● Độ ẩm (%)</span>
              </div>
            </div>
            <div className="h-60 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} opacity={0.15} />
                  <XAxis dataKey="timeLabel" tick={{ fontSize: 10 }} />
                  <YAxis yAxisId="left" domain={['auto', 'auto']} tick={{ fontSize: 10, fill: '#f59e0b' }} />
                  <YAxis yAxisId="right" orientation="right" domain={[0, 100]} tick={{ fontSize: 10, fill: '#3b82f6' }} />
                  <Tooltip
                    formatter={(v, name) => [v, name === 'temp' ? 'Nhiệt độ (°C)' : 'Độ ẩm (%RH)']}
                    labelFormatter={(idx, p) => p?.[0] ? formatTimestamp(p[0].payload.timestamp) : ''}
                  />
                  <Area yAxisId="left" type="monotone" dataKey="temp" stroke="#f59e0b" strokeWidth={2} fillOpacity={0.1} fill="#f59e0b" connectNulls={false} />
                  <Area yAxisId="right" type="monotone" dataKey="hum" stroke="#3b82f6" strokeWidth={2} fillOpacity={0.1} fill="#3b82f6" connectNulls={false} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Chart 2: Soil Moisture & Soil pH */}
          <div className="bg-card/70 backdrop-blur-md rounded-2xl border border-border/60 p-4 shadow-sm space-y-3">
            <div className="flex items-center justify-between border-b border-border/40 pb-2">
              <span className="text-xs font-bold text-foreground">2. Độ ẩm, Nhiệt độ đất & pH</span>
              <div className="flex items-center gap-2.5 text-[10px] font-semibold">
                <span className="text-emerald-500">● Độ ẩm (%)</span>
                <span className="text-orange-500">● T-đất (°C)</span>
                <span className="text-purple-500">● pH</span>
              </div>
            </div>
            <div className="h-60 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} opacity={0.15} />
                  <XAxis dataKey="timeLabel" tick={{ fontSize: 10 }} />
                  <YAxis yAxisId="left" domain={[0, 100]} tick={{ fontSize: 10, fill: '#10b981' }} />
                  <YAxis yAxisId="right" orientation="right" domain={[4, 9]} tick={{ fontSize: 10, fill: '#a855f7' }} />
                  <Tooltip
                    formatter={(v, name) => [
                      v,
                      name === 'moisture' ? 'Độ ẩm đất (%)' : (name === 'soil_temp' ? 'Nhiệt độ đất (°C)' : 'pH đất')
                    ]}
                    labelFormatter={(idx, p) => p?.[0] ? formatTimestamp(p[0].payload.timestamp) : ''}
                  />
                  <Area yAxisId="left" type="monotone" dataKey="moisture" stroke="#10b981" strokeWidth={2} fillOpacity={0.1} fill="#10b981" connectNulls={false} />
                  <Line yAxisId="right" type="monotone" dataKey="soil_temp" stroke="#f97316" strokeWidth={2} dot={false} connectNulls={false} />
                  <Line yAxisId="right" type="monotone" dataKey="ph" stroke="#a855f7" strokeWidth={1.5} strokeDasharray="3 3" dot={false} connectNulls={false} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Chart 3: Soil EC & Salinity */}
          <div className="bg-card/70 backdrop-blur-md rounded-2xl border border-border/60 p-4 shadow-sm space-y-3">
            <div className="flex items-center justify-between border-b border-border/40 pb-2">
              <span className="text-xs font-bold text-foreground">3. EC & Độ mặn Đất</span>
              <div className="flex items-center gap-3 text-[10px] font-semibold">
                <span className="text-cyan-500">● EC (µS/cm)</span>
                <span className="text-rose-500">● Độ mặn (g/L)</span>
              </div>
            </div>
            <div className="h-60 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} opacity={0.15} />
                  <XAxis dataKey="timeLabel" tick={{ fontSize: 10 }} />
                  <YAxis yAxisId="left" domain={['auto', 'auto']} tick={{ fontSize: 10, fill: '#06b6d4' }} />
                  <YAxis yAxisId="right" orientation="right" domain={[0, 'auto']} tick={{ fontSize: 10, fill: '#f43f5e' }} />
                  <Tooltip
                    formatter={(v, name) => [v, name === 'ec' ? 'EC (µS/cm)' : 'Độ mặn (g/L)']}
                    labelFormatter={(idx, p) => p?.[0] ? formatTimestamp(p[0].payload.timestamp) : ''}
                  />
                  <Area yAxisId="left" type="monotone" dataKey="ec" stroke="#06b6d4" strokeWidth={2} fillOpacity={0.1} fill="#06b6d4" connectNulls={false} />
                  <Line yAxisId="right" type="monotone" dataKey="salinity" stroke="#f43f5e" strokeWidth={2} dot={false} connectNulls={false} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      </div>

      {/* ── B5: N-P-K NUTRIENT MONITORING ─────────────────────────────────── */}
      <div className="bg-card/70 backdrop-blur-md rounded-2xl border border-border/60 p-5 shadow-sm space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-foreground">Giám sát Dinh dưỡng Khoáng N-P-K Đất</h2>
            <p className="text-xs text-muted-foreground">
              Định lượng hàm lượng Đạm (N), Lân (P), Kali (K) sẵn có theo tiêu chuẩn bón phân dứa MD2
            </p>
          </div>
          <div className="flex gap-3 text-xs">
            <span className="text-blue-500 font-semibold">● Đạm (N)</span>
            <span className="text-emerald-500 font-semibold">● Lân (P)</span>
            <span className="text-purple-500 font-semibold">● Kali (K)</span>
          </div>
        </div>

        {/* 3 KPI Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          {[
            { key: 'npk_n', label: 'Đạm (Nitrogen - N)', val: latestSensors.npk_n, unit: 'mg/kg', color: 'text-blue-500', bg: 'bg-blue-500/10', optimal: '120 - 200' },
            { key: 'npk_p', label: 'Lân (Phosphorus - P)', val: latestSensors.npk_p, unit: 'mg/kg', color: 'text-emerald-500', bg: 'bg-emerald-500/10', optimal: '40 - 80' },
            { key: 'npk_k', label: 'Kali (Potassium - K)', val: latestSensors.npk_k, unit: 'mg/kg', color: 'text-purple-500', bg: 'bg-purple-500/10', optimal: '150 - 250' },
          ].map(item => (
            <div key={item.key} className="p-3.5 rounded-xl border border-border/50 bg-muted/20 flex items-center justify-between">
              <div>
                <span className="text-xs font-semibold text-muted-foreground block">{item.label}</span>
                <div className="text-xl font-black text-foreground mt-0.5 tabular-nums">
                  {item.val !== null && item.val !== undefined ? `${Number(item.val).toFixed(0)} ${item.unit}` : '--'}
                </div>
                <span className="text-[10px] text-muted-foreground">Ngưỡng tối ưu: {item.optimal} mg/kg</span>
              </div>
              <div className={cn("w-10 h-10 rounded-xl flex items-center justify-center font-bold text-base", item.bg, item.color)}>
                {item.key.replace('npk_', '').toUpperCase()}
              </div>
            </div>
          ))}
        </div>

        {/* 3-Series Combined Line Chart */}
        <div className="h-56 w-full pt-2">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} opacity={0.15} />
              <XAxis dataKey="timeLabel" tick={{ fontSize: 10 }} />
              <YAxis domain={['auto', 'auto']} tick={{ fontSize: 10 }} />
              <Tooltip
                formatter={(v, name) => [
                  `${v} mg/kg`,
                  name === 'npk_n' ? 'Đạm (N)' : (name === 'npk_p' ? 'Lân (P)' : 'Kali (K)')
                ]}
                labelFormatter={(idx, p) => p?.[0] ? formatTimestamp(p[0].payload.timestamp) : ''}
              />
              <Line type="monotone" dataKey="npk_n" stroke="#3b82f6" strokeWidth={2} dot={false} connectNulls={false} />
              <Line type="monotone" dataKey="npk_p" stroke="#10b981" strokeWidth={2} dot={false} connectNulls={false} />
              <Line type="monotone" dataKey="npk_k" stroke="#a855f7" strokeWidth={2} dot={false} connectNulls={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* ── B6: FARM GEOLOCATION MAP & WEATHER (OPEN-METEO & FAO-56) ──────── */}
      <FarmLocationMap
        farm={activeFarm}
        farms={farms}
        onLocationUpdated={handleLocationUpdated}
        onFarmChange={handleFarmChange}
        currentWeather={currentWeather}
        loadingWeather={loadingWeather}
        onRefreshWeather={fetchWeather}
      />

      {/* ── B6.1: METEOROLOGICAL WEATHER METRICS (OPEN-METEO) ─────────────── */}
      <div className="bg-card/70 backdrop-blur-md rounded-2xl border border-border/60 p-5 shadow-sm space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-border/40 pb-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base sm:text-lg font-bold text-foreground flex items-center gap-2">
                <Sun size={20} className="text-amber-500" />
                <span>Thời tiết & Dữ liệu Khí tượng (Open-Meteo)</span>
              </h2>
              <span className="text-[11px] font-medium px-2.5 py-0.5 rounded-full bg-blue-500/10 text-blue-600 dark:text-blue-400 border border-blue-500/20 flex items-center gap-1">
                <Clock size={11} />
                Thời gian ghi nhận: {formatTimestamp(currentWeather?.current?.observed_at || weatherData?.fetched_at || lastRefreshedAt)}
              </span>
            </div>
            <p className="text-xs text-muted-foreground mt-0.5">
              Các chỉ số khí tượng thời gian thực & dự báo phục vụ phương trình bốc thoát hơi nước chuẩn FAO-56 Penman-Monteith.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div className="text-xs text-muted-foreground font-mono flex items-center gap-1.5 bg-muted/40 px-2.5 py-1 rounded-lg border border-border/40">
              <MapPin size={13} className="text-primary" />
              <span>
                {activeFarm?.latitude && activeFarm?.longitude
                  ? `${Number(activeFarm.latitude).toFixed(4)}°B, ${Number(activeFarm.longitude).toFixed(4)}°Đ`
                  : 'Chưa cấu hình GPS'}
              </span>
            </div>
            <button
              type="button"
              onClick={() => setIsLocationModalOpen(true)}
              className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg text-xs font-semibold bg-primary/10 text-primary hover:bg-primary/20 border border-primary/20 transition cursor-pointer shadow-sm"
            >
              <MapPin size={12} />
              <span>Chỉnh sửa vị trí</span>
            </button>
          </div>
        </div>

        {/* 6 Meteorological Parameters Grid */}
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          {/* 1. Nhiệt độ */}
          <div className="p-3.5 rounded-xl border border-border/50 bg-muted/20 space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold text-muted-foreground uppercase">Nhiệt độ (T)</span>
              <Thermometer size={16} className="text-amber-500" />
            </div>
            <div>
              <div className="text-xl font-bold text-foreground">
                {currentWeather?.current?.temperature_c != null
                  ? `${currentWeather.current.temperature_c}°C`
                  : (todayRecord?.tmax_c != null ? `${todayRecord.tmax_c}°C` : '28.5°C')}
              </div>
              <div className="text-[10px] text-muted-foreground mt-0.5">
                Min: {todayRecord?.tmin_c ?? 24}°C • Max: {todayRecord?.tmax_c ?? 32}°C
              </div>
            </div>
            <div className="text-[9px] text-muted-foreground pt-1 border-t border-border/40">
              Áp suất hơi bão hòa es(T)
            </div>
          </div>

          {/* 2. Độ ẩm tương đối */}
          <div className="p-3.5 rounded-xl border border-border/50 bg-muted/20 space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold text-muted-foreground uppercase">Độ ẩm (RH)</span>
              <Droplets size={16} className="text-blue-500" />
            </div>
            <div>
              <div className="text-xl font-bold text-foreground">
                {currentWeather?.current?.humidity_pct != null
                  ? `${currentWeather.current.humidity_pct}%`
                  : (todayRecord?.rhmean_pct != null ? `${todayRecord.rhmean_pct}%` : '75%')}
              </div>
              <div className="text-[10px] text-muted-foreground mt-0.5">
                Độ ẩm tương đối trung bình
              </div>
            </div>
            <div className="text-[9px] text-muted-foreground pt-1 border-t border-border/40">
              Áp suất hơi thực tế ea
            </div>
          </div>

          {/* 3. Tốc độ gió 2m */}
          <div className="p-3.5 rounded-xl border border-border/50 bg-muted/20 space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold text-muted-foreground uppercase">Tốc độ gió (u₂)</span>
              <Wind size={16} className="text-cyan-500" />
            </div>
            <div>
              <div className="text-xl font-bold text-foreground">
                {currentWeather?.current?.wind_speed_2m_ms != null
                  ? `${currentWeather.current.wind_speed_2m_ms} m/s`
                  : (todayRecord?.wind_speed_2m_ms != null ? `${todayRecord.wind_speed_2m_ms} m/s` : '2.0 m/s')}
              </div>
              <div className="text-[10px] text-muted-foreground mt-0.5">
                Đo tại độ cao chuẩn 2m
              </div>
            </div>
            <div className="text-[9px] text-muted-foreground pt-1 border-t border-border/40">
              Khí động học bốc thoát
            </div>
          </div>

          {/* 4. Bức xạ mặt trời */}
          <div className="p-3.5 rounded-xl border border-border/50 bg-muted/20 space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold text-muted-foreground uppercase">Bức xạ (Rs)</span>
              <Sun size={16} className="text-amber-500" />
            </div>
            <div>
              <div className="text-xl font-bold text-foreground">
                {currentWeather?.current?.solar_radiation_mj_m2 != null
                  ? `${currentWeather.current.solar_radiation_mj_m2} MJ/m²`
                  : (todayRecord?.solar_radiation_mj_m2 != null ? `${todayRecord.solar_radiation_mj_m2} MJ/m²` : '18.2 MJ/m²')}
              </div>
              <div className="text-[10px] text-muted-foreground mt-0.5">
                Bức xạ sóng ngắn ngày
              </div>
            </div>
            <div className="text-[9px] text-muted-foreground pt-1 border-t border-border/40">
              Bức xạ thuần bề mặt Rn
            </div>
          </div>

          {/* 5. Lượng mưa */}
          <div className="p-3.5 rounded-xl border border-border/50 bg-muted/20 space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold text-muted-foreground uppercase">Lượng mưa (P)</span>
              <CloudRain size={16} className="text-blue-500" />
            </div>
            <div>
              <div className="text-xl font-bold text-foreground">
                {currentWeather?.current?.rain_mm != null
                  ? `${currentWeather.current.rain_mm} mm`
                  : (todayRecord?.rain_mm != null ? `${todayRecord.rain_mm} mm` : '0.0 mm')}
              </div>
              <div className="text-[10px] text-muted-foreground mt-0.5">
                Mưa ngày thực nhận
              </div>
            </div>
            <div className="text-[9px] text-muted-foreground pt-1 border-t border-border/40">
              Bổ sung nước tầng rễ Zr
            </div>
          </div>

          {/* 6. Khí áp bề mặt */}
          <div className="p-3.5 rounded-xl border border-border/50 bg-muted/20 space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold text-muted-foreground uppercase">Khí áp (Patm)</span>
              <Compass size={16} className="text-purple-500" />
            </div>
            <div>
              <div className="text-xl font-bold text-foreground">
                {currentWeather?.current?.pressure_hpa != null
                  ? `${currentWeather.current.pressure_hpa} hPa`
                  : '1013.2 hPa'}
              </div>
              <div className="text-[10px] text-muted-foreground mt-0.5">
                Áp suất khí quyển mặt đất
              </div>
            </div>
            <div className="text-[9px] text-muted-foreground pt-1 border-t border-border/40">
              Hằng số tâm lý ẩm γ
            </div>
          </div>
        </div>
      </div>

      {/* ── B6.2: CÂN BẰNG NƯỚC & QUYẾT ĐỊNH TƯỚI FAO-56 ─────────────── */}
      <div className="bg-card/70 backdrop-blur-md rounded-2xl border border-border/60 p-5 shadow-sm space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-base sm:text-lg font-bold text-foreground flex items-center gap-2">
                <CloudRain size={20} className="text-primary" />
                <span>Cân bằng Nước Vùng Rễ & Dự báo Nhu cầu Tưới (FAO-56)</span>
              </h2>
            </div>
            <p className="text-xs text-muted-foreground mt-0.5">
              Mô hình cân bằng ẩm: B(t) = Σ [P(d) - ETo(d)]. Phản ánh lượng mưa thực tế so với nhu cầu bốc thoát hơi nước.
            </p>
          </div>

          <div className="flex items-center gap-2">
            {/* Toggle Show Calculation Details Button */}
            <button
              type="button"
              onClick={() => setShowFormulaDetails(!showFormulaDetails)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-border text-xs font-semibold bg-card hover:bg-muted text-foreground transition-all cursor-pointer shadow-2xs"
            >
              <Info size={14} className="text-primary" />
              <span>{showFormulaDetails ? 'Ẩn cách tính' : 'Xem công thức & cách tính'}</span>
            </button>

            {weatherData?.summary && (
              <span className={cn(
                "px-3 py-1.5 rounded-xl text-xs font-bold border",
                weatherData.summary.balance_status === 'DEFICIT'
                  ? "bg-rose-500/10 text-rose-500 border-rose-500/20"
                  : weatherData.summary.balance_status === 'SURPLUS'
                    ? "bg-amber-500/10 text-amber-500 border-amber-500/20"
                    : "bg-emerald-500/10 text-emerald-500 border-emerald-500/20"
              )}>
                {weatherData.summary.balance_status === 'DEFICIT' ? '⚠️ Thâm hụt ẩm' : (weatherData.summary.balance_status === 'SURPLUS' ? '🌧️ Thặng dư nước' : '✅ Cân bằng tối ưu')}
              </span>
            )}
          </div>
        </div>

        {/* Expandable Calculation & Methodology Box */}
        <AnimatePresence>
          {showFormulaDetails && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: 'auto' }}
              exit={{ opacity: 0, height: 0 }}
              className="p-4 rounded-xl border border-primary/20 bg-primary/5 space-y-3 text-xs leading-relaxed overflow-hidden"
            >
              <div className="font-bold text-foreground text-sm flex items-center gap-2">
                <Sparkles size={16} className="text-primary" />
                <span>Phương pháp & Công thức Cân bằng Nước FAO-56 (Penman-Monteith)</span>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3 pt-1">
                <div className="p-3 rounded-lg bg-card border border-border/60 space-y-1.5">
                  <div className="font-bold text-foreground text-xs">1. Bốc thoát chuẩn (ET₀)</div>
                  <p className="text-[11px] text-muted-foreground leading-relaxed">
                    Tính theo phương trình Penman-Monteith FAO-56 kết hợp 5 thông số khí tượng Open-Meteo: Nhiệt độ (T), Bức xạ thuần (Rn), Tốc độ gió 2m (u₂), Áp suất hơi bão hòa (es) và thực tế (ea).
                  </p>
                </div>
                <div className="p-3 rounded-lg bg-card border border-border/60 space-y-1.5">
                  <div className="font-bold text-foreground text-xs">2. Nhu cầu nước dứa MD2 (ETc)</div>
                  <p className="text-[11px] text-muted-foreground leading-relaxed">
                    <span className="font-mono font-semibold text-primary">ETc = Kc × ET₀</span> với hệ số cây trồng Kc = 0.30 - 0.50 (thực vật CAM dứa MD2 đóng khí khổng ban ngày, lượng bốc thoát thực tế thấp 1.5 - 2.5 mm/ngày).
                  </p>
                </div>
                <div className="p-3 rounded-lg bg-card border border-border/60 space-y-1.5">
                  <div className="font-bold text-foreground text-xs">3. Ngưỡng cạn kiệt & Kích hoạt tưới</div>
                  <p className="text-[11px] text-muted-foreground leading-relaxed">
                    Ngưỡng nước dễ tiêu <span className="font-mono font-semibold text-emerald-600 dark:text-emerald-400">RAW = p × TAW ≈ 25 mm</span>. Kích hoạt tưới khi cạn kiệt Dr ≥ RAW. Tự động hoãn tưới nếu dự báo mưa 24h tới ≥ 15 mm.
                  </p>
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Summary Badges Row */}
        {weatherData?.summary && (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 p-3.5 rounded-xl bg-muted/20 border border-border/50 text-xs">
            <div>
              <span className="text-muted-foreground block text-[10px]">Mưa 14 ngày qua (P):</span>
              <span className="font-bold text-blue-500 text-sm">{weatherData.summary.past_rain_total_mm} mm</span>
            </div>
            <div>
              <span className="text-muted-foreground block text-[10px]">Bốc thoát 14 ngày qua (ETo):</span>
              <span className="font-bold text-amber-500 text-sm">{weatherData.summary.past_eto_total_mm} mm</span>
            </div>
            <div>
              <span className="text-muted-foreground block text-[10px]">Cân bằng hiện tại:</span>
              <span className={cn("font-bold text-sm", weatherData.summary.current_cumulative_balance_mm < 0 ? "text-rose-500" : "text-emerald-500")}>
                {weatherData.summary.current_cumulative_balance_mm > 0 ? '+' : ''}{weatherData.summary.current_cumulative_balance_mm} mm
              </span>
            </div>
            <div>
              <span className="text-muted-foreground block text-[10px]">Dự báo mưa 7 ngày tới:</span>
              <span className="font-bold text-cyan-500 text-sm">{weatherData.summary.forecast_rain_total_mm} mm</span>
            </div>
          </div>
        )}

        {/* 2 Charts Grid: Grouped Bar (P vs ETo) & Cumulative Balance Line */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Chart 1: Grouped Bar Chart (Precipitation P vs ETo) with Today Reference Line */}
          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs font-semibold">
              <span className="text-foreground">Lượng mưa (P) vs Bốc thoát hơi nước (ETo)</span>
              <div className="flex gap-3 text-[10px]">
                <span className="text-blue-500">■ Mưa P (mm)</span>
                <span className="text-amber-500">■ Bốc thoát ETo (mm)</span>
              </div>
            </div>
            <div className="h-60 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={weatherData?.timeline || []} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} opacity={0.15} />
                  <XAxis dataKey="date" tick={{ fontSize: 9 }} tickFormatter={(d) => d.slice(5)} />
                  <YAxis tick={{ fontSize: 10 }} />
                  <Tooltip
                    formatter={(v, name) => [`${v} mm`, name === 'rain_mm' ? 'Lượng mưa (P)' : 'Bốc thoát (ETo)']}
                    labelFormatter={(d) => `Ngày: ${d}`}
                  />
                  {/* Vertical Reference Line at Today */}
                  {weatherData?.timeline?.find(p => p.is_today) && (
                    <ReferenceLine
                      x={weatherData.timeline.find(p => p.is_today)?.date}
                      stroke="#10b981"
                      strokeWidth={2}
                      strokeDasharray="4 4"
                      label={{ value: 'Hôm nay', fill: '#10b981', fontSize: 10, position: 'top' }}
                    />
                  )}
                  <Bar dataKey="rain_mm" fill="#3b82f6" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="et0_mm" fill="#f59e0b" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Chart 2: Cumulative Water Balance Line Chart B(t) with Zero Reference */}
          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs font-semibold">
              <span className="text-foreground">Đường Cân bằng Nước Tích lũy B(t)</span>
              <span className="text-[10px] text-muted-foreground">Trên 0: Thặng dư • Dưới 0: Thâm hụt ẩm</span>
            </div>
            <div className="h-60 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={weatherData?.timeline || []} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <defs>
                    <linearGradient id="balanceGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#10b981" stopOpacity={0.3} />
                      <stop offset="95%" stopColor="#f43f5e" stopOpacity={0.1} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} opacity={0.15} />
                  <XAxis dataKey="date" tick={{ fontSize: 9 }} tickFormatter={(d) => d.slice(5)} />
                  <YAxis tick={{ fontSize: 10 }} />
                  <Tooltip
                    formatter={(v) => [`${v} mm`, 'Cân bằng tích lũy B(t)']}
                    labelFormatter={(d) => `Ngày: ${d}`}
                  />
                  <ReferenceLine y={0} stroke="#64748b" strokeWidth={1.5} />
                  {weatherData?.timeline?.find(p => p.is_today) && (
                    <ReferenceLine
                      x={weatherData.timeline.find(p => p.is_today)?.date}
                      stroke="#10b981"
                      strokeWidth={2}
                      strokeDasharray="4 4"
                    />
                  )}
                  <Area
                    type="monotone"
                    dataKey="cumulative_balance"
                    stroke="#0284c7"
                    strokeWidth={2.5}
                    fill="url(#balanceGrad)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>

        {/* 7-Day Forecast Weather & Irrigation Decision Table */}
        <div className="space-y-3 pt-2 border-t border-border/40">
          <div className="flex items-center justify-between">
            <div className="text-xs font-bold uppercase tracking-wider text-muted-foreground">
              Bảng Khuyến nghị Tưới 7 Ngày Tới (Forecast Decision Table)
            </div>
            <span className="text-[11px] text-muted-foreground">
              Cập nhật đồng bộ Open-Meteo
            </span>
          </div>

          <div className="overflow-x-auto rounded-xl border border-border/60 bg-card">
            <table className="w-full text-left text-xs">
              <thead className="bg-muted/40 border-b border-border/60 text-muted-foreground font-semibold">
                <tr>
                  <th className="py-2.5 px-3">Ngày</th>
                  <th className="py-2.5 px-3">Nhiệt độ (Min - Max)</th>
                  <th className="py-2.5 px-3">Mưa dự báo (P)</th>
                  <th className="py-2.5 px-3">Bốc thoát (ETo)</th>
                  <th className="py-2.5 px-3">Cân bằng ngày</th>
                  <th className="py-2.5 px-3">Khuyến nghị tưới</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/40">
                {(weatherData?.timeline || []).filter(p => p.is_forecast).slice(0, 7).map((day) => {
                  const isDeficit = day.daily_balance < 0;
                  return (
                    <tr key={day.date} className="hover:bg-muted/20 transition-colors">
                      <td className="py-2.5 px-3 font-semibold text-foreground font-mono">{day.date}</td>
                      <td className="py-2.5 px-3 text-muted-foreground font-mono">
                        <span className="text-blue-500 font-semibold">{day.tmin_c}°C</span> - <span className="text-amber-500 font-semibold">{day.tmax_c}°C</span>
                      </td>
                      <td className="py-2.5 px-3 font-mono text-blue-500 font-semibold">{day.rain_mm} mm</td>
                      <td className="py-2.5 px-3 font-mono text-amber-500 font-semibold">{day.et0_mm} mm</td>
                      <td className={cn("py-2.5 px-3 font-mono font-bold", isDeficit ? "text-rose-500" : "text-emerald-500")}>
                        {day.daily_balance > 0 ? '+' : ''}{day.daily_balance} mm
                      </td>
                      <td className="py-2.5 px-3">
                        {day.rain_mm >= 10 ? (
                          <span className="text-amber-600 dark:text-amber-400 font-medium">Hoãn tưới (Dự báo mưa lớn)</span>
                        ) : isDeficit && Math.abs(day.daily_balance) >= 2.5 ? (
                          <span className="text-blue-600 dark:text-blue-400 font-medium">Tưới nhỏ giọt (30 phút)</span>
                        ) : (
                          <span className="text-slate-600 dark:text-slate-400">Không cần tưới (Độ ẩm ổn định)</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* ── B7: NHẬT KÝ GHI LOG DỮ LIỆU VI KHÍ HẬU & QUAN TRẮC IOT ──────────── */}
      {(() => {
        const reversedLogs = [...telemetryItems].reverse().map((row, idx) => {
          const airTemp = row.sht_temp ?? row.temperature ?? null;
          const airHum = row.sht_hum ?? row.humidity ?? null;
          const soilTemp = row.soil_temp ?? row.soil_temperature ?? null;
          const soilMoist = row.soil_moisture ?? row.moisture ?? null;
          const phVal = row.ph ?? row.pH ?? null;
          const ecVal = row.ec ?? row.conductivity ?? null;
          const nVal = row.npk_n ?? row.nitrogen ?? null;
          const pVal = row.npk_p ?? row.phosphorus ?? null;
          const kVal = row.npk_k ?? row.potassium ?? null;
          const pumpOn = row.pump === 1 || row.pump === true || row.pump > 0.5;
          const stationLabel = Array.isArray(row.devices_reported) && row.devices_reported.length > 0
            ? row.devices_reported.join(', ')
            : (devices[0]?.name || 'Trạm quan trắc IoT');
          const timeStr = row.recorded_at || formatTimestamp(row.timestamp);

          let statusKey = 'normal';
          let statusLabel = 'Bình thường';
          let statusClass = 'bg-blue-500/10 text-blue-600 dark:text-blue-400 border-blue-500/20';

          if (
            (airTemp !== null && (airTemp > 35 || airTemp < 18)) ||
            (soilMoist !== null && (soilMoist < 22 || soilMoist > 85)) ||
            (phVal !== null && (phVal < 4.5 || phVal > 7.0))
          ) {
            statusKey = 'warning';
            statusLabel = 'Cảnh báo ngưỡng';
            statusClass = 'bg-rose-500/10 text-rose-600 dark:text-rose-400 border-rose-500/20';
          } else if (
            airTemp !== null && airTemp >= 24 && airTemp <= 31 &&
            (soilMoist === null || (soilMoist >= 45 && soilMoist <= 75))
          ) {
            statusKey = 'optimal';
            statusLabel = 'Tối ưu (MD2)';
            statusClass = 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20';
          }

          return {
            key: `${row.timestamp || idx}-${idx}`,
            timeStr,
            stationLabel,
            airTemp,
            airHum,
            soilTemp,
            soilMoist,
            phVal,
            ecVal,
            nVal,
            pVal,
            kVal,
            pumpOn,
            statusKey,
            statusLabel,
            statusClass,
          };
        });

        const filteredLogs = reversedLogs.filter((item) => {
          if (logStatusFilter !== 'all' && item.statusKey !== logStatusFilter) return false;
          if (logSearchQuery.trim()) {
            const q = logSearchQuery.toLowerCase().trim();
            return (
              String(item.timeStr).toLowerCase().includes(q) ||
              String(item.stationLabel).toLowerCase().includes(q) ||
              String(item.statusLabel).toLowerCase().includes(q)
            );
          }
          return true;
        });

        const totalPages = Math.max(1, Math.ceil(filteredLogs.length / LOG_PAGE_SIZE));
        const safePage = Math.min(logPage, totalPages);
        const pageItems = filteredLogs.slice((safePage - 1) * LOG_PAGE_SIZE, safePage * LOG_PAGE_SIZE);

        const handleExportCsv = () => {
          if (filteredLogs.length === 0) {
            toast.error('Không có bản ghi nhật ký vi khí hậu nào để xuất CSV.');
            return;
          }
          const headers = [
            'Thoi gian ghi nhan',
            'Tram quan trac',
            'Nhiet do KK (C)',
            'Do am KK (%RH)',
            'Nhiet do dat (C)',
            'Do am dat (%)',
            'pH dat',
            'EC (uS/cm)',
            'N (mg/kg)',
            'P (mg/kg)',
            'K (mg/kg)',
            'May bom',
            'Danh gia vi khi hau',
          ];
          const csvRows = [
            headers.join(','),
            ...filteredLogs.map((r) => [
              `"${r.timeStr}"`,
              `"${r.stationLabel}"`,
              r.airTemp != null ? r.airTemp.toFixed(1) : '',
              r.airHum != null ? r.airHum.toFixed(1) : '',
              r.soilTemp != null ? r.soilTemp.toFixed(1) : '',
              r.soilMoist != null ? r.soilMoist.toFixed(1) : '',
              r.phVal != null ? r.phVal.toFixed(2) : '',
              r.ecVal != null ? r.ecVal.toFixed(0) : '',
              r.nVal != null ? r.nVal.toFixed(0) : '',
              r.pVal != null ? r.pVal.toFixed(0) : '',
              r.kVal != null ? r.kVal.toFixed(0) : '',
              r.pumpOn ? 'ON' : 'OFF',
              `"${r.statusLabel}"`,
            ].join(',')),
          ];
          const blob = new Blob(['\uFEFF' + csvRows.join('\n')], { type: 'text/csv;charset=utf-8;' });
          const url = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          a.download = `nhat-ky-vi-khi-hau-${selectedFarmId ? selectedFarmId.slice(0, 8) : 'farm'}-${timeRange}.csv`;
          a.click();
          URL.revokeObjectURL(url);
          toast.success(`Đã xuất ${filteredLogs.length} bản ghi nhật ký vi khí hậu ra tệp CSV!`);
        };

        return (
          <div className="bg-card/70 backdrop-blur-md rounded-2xl border border-border/60 p-5 shadow-sm space-y-4">
            <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 border-b border-border/40 pb-3">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-base sm:text-lg font-bold text-foreground flex items-center gap-2">
                    <Clock size={19} className="text-primary" />
                    <span>Nhật ký Ghi Log Dữ liệu Vi khí hậu & Quan trắc IoT</span>
                  </h2>
                  <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20">
                    Đã lưu: {filteredLogs.length} bản ghi ({telemetrySource === 'postgresql_fallback' ? 'PostgreSQL Storage' : 'ThingsBoard ⇄ PostgreSQL Sync'})
                  </span>
                </div>
                <p className="text-xs text-muted-foreground mt-0.5">
                  Toàn bộ chuỗi dữ liệu vi khí hậu (Nhiệt độ, Độ ẩm KK, Nhiệt độ/Độ ẩm đất, pH, EC, NPK, Trạng thái bơm) được ghi log tự động vào bảng <code className="px-1 py-0.5 rounded bg-muted font-mono text-[11px]">public.telemetry</code> và đối chiếu ngưỡng sinh trưởng dứa MD2.
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <div className="relative">
                  <Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" />
                  <input
                    type="text"
                    value={logSearchQuery}
                    onChange={(e) => {
                      setLogSearchQuery(e.target.value);
                      setLogPage(1);
                    }}
                    placeholder="Tìm theo giờ, trạm, trạng thái..."
                    className="pl-8 pr-3 py-1.5 text-xs rounded-xl border border-border bg-card text-foreground w-48 sm:w-56 focus:ring-1 focus:ring-primary outline-none"
                  />
                </div>

                <select
                  value={logStatusFilter}
                  onChange={(e) => {
                    setLogStatusFilter(e.target.value);
                    setLogPage(1);
                  }}
                  className="px-3 py-1.5 text-xs rounded-xl border border-border bg-card text-foreground font-medium cursor-pointer"
                >
                  <option value="all">Tất cả trạng thái ({reversedLogs.length})</option>
                  <option value="optimal">Tối ưu MD2</option>
                  <option value="warning">Cảnh báo vượt ngưỡng</option>
                  <option value="normal">Bình thường</option>
                </select>

                <button
                  type="button"
                  onClick={handleExportCsv}
                  className="px-3 py-1.5 text-xs font-semibold rounded-xl bg-primary/10 text-primary hover:bg-primary/20 border border-primary/20 transition cursor-pointer"
                >
                  Xuất CSV ({filteredLogs.length})
                </button>
              </div>
            </div>

            <div className="overflow-x-auto rounded-xl border border-border/60 bg-card">
              <table className="w-full text-left text-xs">
                <thead className="bg-muted/40 border-b border-border/60 text-muted-foreground font-semibold">
                  <tr>
                    <th className="py-2.5 px-3 whitespace-nowrap">Thời gian ghi log</th>
                    <th className="py-2.5 px-3 whitespace-nowrap">Trạm quan trắc</th>
                    <th className="py-2.5 px-3 whitespace-nowrap">T-Không khí</th>
                    <th className="py-2.5 px-3 whitespace-nowrap">Ẩm KK</th>
                    <th className="py-2.5 px-3 whitespace-nowrap">T-Đất (Rễ)</th>
                    <th className="py-2.5 px-3 whitespace-nowrap">Ẩm đất</th>
                    <th className="py-2.5 px-3 whitespace-nowrap">pH đất</th>
                    <th className="py-2.5 px-3 whitespace-nowrap">EC (µS/cm)</th>
                    <th className="py-2.5 px-3 whitespace-nowrap">N - P - K (mg/kg)</th>
                    <th className="py-2.5 px-3 whitespace-nowrap">Máy bơm</th>
                    <th className="py-2.5 px-3 whitespace-nowrap">Đánh giá Vi khí hậu</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/40 font-mono text-[11px]">
                  {pageItems.length === 0 ? (
                    <tr>
                      <td colSpan={11} className="py-8 text-center text-muted-foreground font-sans">
                        Chưa có bản ghi nhật ký vi khí hậu nào trong khung thời gian hoặc bộ lọc đã chọn.
                      </td>
                    </tr>
                  ) : (
                    pageItems.map((row) => (
                      <tr key={row.key} className="hover:bg-muted/20 transition-colors">
                        <td className="py-2 px-3 font-semibold text-foreground whitespace-nowrap">{row.timeStr}</td>
                        <td className="py-2 px-3 font-sans font-medium text-foreground/90 whitespace-nowrap">{row.stationLabel}</td>
                        <td className="py-2 px-3 text-amber-500 font-semibold whitespace-nowrap">
                          {row.airTemp != null ? `${Number(row.airTemp).toFixed(1)}°C` : '--'}
                        </td>
                        <td className="py-2 px-3 text-blue-500 font-semibold whitespace-nowrap">
                          {row.airHum != null ? `${Number(row.airHum).toFixed(1)}%` : '--'}
                        </td>
                        <td className="py-2 px-3 text-orange-500 font-semibold whitespace-nowrap">
                          {row.soilTemp != null ? `${Number(row.soilTemp).toFixed(1)}°C` : '--'}
                        </td>
                        <td className="py-2 px-3 text-emerald-500 font-bold whitespace-nowrap">
                          {row.soilMoist != null ? `${Number(row.soilMoist).toFixed(1)}%` : '--'}
                        </td>
                        <td className="py-2 px-3 text-purple-500 font-semibold whitespace-nowrap">
                          {row.phVal != null ? Number(row.phVal).toFixed(2) : '--'}
                        </td>
                        <td className="py-2 px-3 text-cyan-500 font-semibold whitespace-nowrap">
                          {row.ecVal != null ? Number(row.ecVal).toFixed(0) : '--'}
                        </td>
                        <td className="py-2 px-3 text-muted-foreground whitespace-nowrap">
                          {row.nVal != null || row.pVal != null || row.kVal != null
                            ? `${row.nVal != null ? Number(row.nVal).toFixed(0) : '--'} / ${row.pVal != null ? Number(row.pVal).toFixed(0) : '--'} / ${row.kVal != null ? Number(row.kVal).toFixed(0) : '--'}`
                            : '--'}
                        </td>
                        <td className="py-2 px-3 whitespace-nowrap">
                          <span className={cn(
                            "px-2 py-0.5 rounded-full text-[10px] font-bold border",
                            row.pumpOn
                              ? "bg-emerald-500/10 text-emerald-500 border-emerald-500/20"
                              : "bg-muted text-muted-foreground border-border"
                          )}>
                            {row.pumpOn ? 'ON' : 'OFF'}
                          </span>
                        </td>
                        <td className="py-2 px-3 font-sans whitespace-nowrap">
                          <span className={cn("px-2 py-0.5 rounded-md text-[10px] font-semibold border", row.statusClass)}>
                            {row.statusLabel}
                          </span>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {filteredLogs.length > LOG_PAGE_SIZE && (
              <div className="flex items-center justify-between text-xs text-muted-foreground pt-1">
                <span>
                  Hiển thị {(safePage - 1) * LOG_PAGE_SIZE + 1} – {Math.min(safePage * LOG_PAGE_SIZE, filteredLogs.length)} trên tổng số {filteredLogs.length} bản ghi log
                </span>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    disabled={safePage <= 1}
                    onClick={() => setLogPage((p) => Math.max(1, p - 1))}
                    className="px-2.5 py-1 rounded-lg border border-border bg-card hover:bg-muted disabled:opacity-40 cursor-pointer"
                  >
                    Trước
                  </button>
                  <span className="px-2 font-semibold text-foreground">
                    Trang {safePage} / {totalPages}
                  </span>
                  <button
                    type="button"
                    disabled={safePage >= totalPages}
                    onClick={() => setLogPage((p) => Math.min(totalPages, p + 1))}
                    className="px-2.5 py-1 rounded-lg border border-border bg-card hover:bg-muted disabled:opacity-40 cursor-pointer"
                  >
                    Sau
                  </button>
                </div>
              </div>
            )}
          </div>
        );
      })()}

      {/* ── CẤU HÌNH CHỈ SỐ TELEMETRY THINGSBOARD MODAL ───────────────────── */}
      {showConfigModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4 overflow-y-auto">
          <div className="bg-card border border-border rounded-2xl shadow-2xl max-w-2xl w-full max-h-[90vh] flex flex-col overflow-hidden animate-in fade-in zoom-in-95 duration-150">
            {/* Modal Header */}
            <div className="p-4 sm:p-5 border-b border-border flex items-center justify-between bg-muted/30">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-xl bg-primary/10 text-primary flex items-center justify-center shrink-0">
                  <SlidersHorizontal size={20} />
                </div>
                <div>
                  <h3 className="text-base font-bold text-foreground">
                    Cấu hình Thẻ Chỉ Số Đo (ThingsBoard Telemetry)
                  </h3>
                  <p className="text-xs text-muted-foreground mt-0.5">
                    Chọn các khóa telemetry từ trạm quan trắc để ghim hiển thị lên các thẻ Cue Card
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setShowConfigModal(false)}
                className="p-1.5 rounded-lg text-muted-foreground hover:text-foreground hover:bg-muted transition-colors cursor-pointer"
              >
                <X size={18} />
              </button>
            </div>

            {/* Search & Bulk Actions */}
            <div className="p-4 border-b border-border/60 bg-card space-y-3">
              <div className="relative">
                <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                <input
                  type="text"
                  placeholder="Tìm kiếm key telemetry, tên chỉ số (vd: soil, temp, NPK, pH...)"
                  value={searchKeyQuery}
                  onChange={(e) => setSearchKeyQuery(e.target.value)}
                  className="w-full pl-9 pr-3 py-2 text-xs rounded-xl border border-border bg-muted/40 focus:bg-card focus:border-primary text-foreground outline-none transition-all"
                />
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setTempSelectedKeys(availableTelemetryKeys);
                    }}
                    className="px-2.5 py-1 rounded-lg bg-muted hover:bg-muted/80 text-foreground font-medium transition-colors cursor-pointer"
                  >
                    Chọn tất cả ({availableTelemetryKeys.length})
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setTempSelectedKeys(DEFAULT_VISIBLE_KEYS);
                    }}
                    className="px-2.5 py-1 rounded-lg bg-muted hover:bg-muted/80 text-foreground font-medium transition-colors cursor-pointer"
                  >
                    Mặc định (7 chỉ số)
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setTempSelectedKeys([]);
                    }}
                    className="px-2.5 py-1 rounded-lg text-rose-500 hover:bg-rose-500/10 font-medium transition-colors cursor-pointer"
                  >
                    Bỏ chọn tất cả
                  </button>
                </div>
                <span className="text-xs text-muted-foreground font-semibold">
                  Đang chọn: <span className="text-primary font-bold">{tempSelectedKeys.length}</span> / {availableTelemetryKeys.length}
                </span>
              </div>
            </div>

            {/* Keys Grid List */}
            <div className="p-4 overflow-y-auto max-h-[420px] space-y-2">
              {filteredKeys.length === 0 ? (
                <div className="py-8 text-center text-xs text-muted-foreground">
                  Không tìm thấy chỉ số telemetry nào khớp với từ khóa tìm kiếm.
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  {filteredKeys.map((key) => {
                    const meta = getMetricMeta(key);
                    const isSelected = tempSelectedKeys.includes(key);
                    const rawVal = latestSensors[key];
                    const hasVal = rawVal !== null && rawVal !== undefined;
                    const displayVal = hasVal
                      ? (typeof rawVal === 'number' ? rawVal.toFixed(key === 'ph' || key === 'salinity' ? 2 : 1) : String(rawVal))
                      : '--';
                    const Icon = meta.icon || Gauge;

                    return (
                      <div
                        key={key}
                        onClick={() => {
                          setTempSelectedKeys(prev =>
                            prev.includes(key) ? prev.filter(k => k !== key) : [...prev, key]
                          );
                        }}
                        className={cn(
                          "flex items-center justify-between p-3 rounded-xl border cursor-pointer transition-all select-none",
                          isSelected
                            ? "border-primary bg-primary/5 shadow-xs"
                            : "border-border/60 hover:border-border hover:bg-muted/30"
                        )}
                      >
                        <div className="flex items-center gap-2.5 min-w-0">
                          <div className={cn(
                            "w-4 h-4 rounded flex items-center justify-center border transition-colors shrink-0",
                            isSelected
                              ? "bg-primary border-primary text-primary-foreground"
                              : "border-muted-foreground/40 bg-background"
                          )}>
                            {isSelected && <Check size={12} strokeWidth={3} />}
                          </div>
                          <div className={cn("w-8 h-8 rounded-lg flex items-center justify-center shrink-0", meta.bg)}>
                            <Icon size={16} className={meta.color} />
                          </div>
                          <div className="min-w-0">
                            <div className="text-xs font-bold text-foreground truncate">{meta.label}</div>
                            <div className="text-[10px] font-mono text-muted-foreground flex items-center gap-1.5 truncate">
                              <span>key: {key}</span>
                              {meta.unit && <span>• {meta.unit}</span>}
                            </div>
                          </div>
                        </div>
                        <div className="text-right shrink-0 pl-2">
                          <span className="text-xs font-semibold text-foreground/80 font-mono">
                            {displayVal} {hasVal && meta.unit}
                          </span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Modal Footer */}
            <div className="p-4 border-t border-border bg-muted/20 flex items-center justify-between gap-3">
              <button
                type="button"
                onClick={() => {
                  setTempSelectedKeys(DEFAULT_VISIBLE_KEYS);
                }}
                className="px-3 py-2 text-xs font-medium text-muted-foreground hover:text-foreground transition-colors cursor-pointer"
              >
                Khôi phục mặc định
              </button>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setShowConfigModal(false)}
                  className="px-4 py-2 text-xs font-semibold rounded-xl border border-border hover:bg-muted text-foreground transition-colors cursor-pointer"
                >
                  Hủy
                </button>
                <button
                  type="button"
                  onClick={() => {
                    handleSaveVisibleKeys(tempSelectedKeys);
                    setShowConfigModal(false);
                    toast.success(`Đã lưu cấu hình: hiển thị ${tempSelectedKeys.length} thẻ chỉ số.`);
                  }}
                  className="px-4 py-2 text-xs font-semibold rounded-xl bg-primary text-primary-foreground hover:bg-primary/90 transition-colors shadow-sm cursor-pointer"
                >
                  Áp dụng ({tempSelectedKeys.length} chỉ số)
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ── Farm Geographic Coordinates & Leaflet Map Modal ── */}
      <FarmLocationModal
        isOpen={isLocationModalOpen}
        onClose={() => setIsLocationModalOpen(false)}
        farm={activeFarm}
        onLocationUpdated={handleLocationUpdated}
      />
    </div>
  );
}

