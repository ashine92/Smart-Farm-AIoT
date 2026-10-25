import React, { useState, useEffect, useMemo } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { 
  AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer 
} from 'recharts';
import { 
  Thermometer, Droplets, Sun, Activity, Cpu, Zap, 
  Wind, CloudRain, ShieldCheck, Power,
  Clock, Loader2, Sparkles,
  Leaf, MapPin, Save, Edit3, Compass, Waves, Box, Layers,
  ChevronDown, ExternalLink, ArrowUpRight, CheckCircle2,
  AlertCircle, Info, RefreshCw, LayoutDashboard
} from 'lucide-react';
import { cn } from '../lib/utils';
import api from '../lib/api';
import { useTelemetryWebSocket } from '../hooks/useTelemetry';
import useStore from '../store/useStore';
import Irrigation3DSimulator from '../components/Irrigation3DSimulator';
import DeviceManagement from './DeviceManagement';
import FarmAnalytics from './FarmAnalytics';

export default function Dashboard() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const rawTab = searchParams.get('tab');
  const activeMainTab = (rawTab === 'devices' || rawTab === 'analytics') ? rawTab : 'monitoring';

  const handleMainTabChange = (newTab) => {
    setSearchParams({ tab: newTab });
  };

  const defaultFarmId = localStorage.getItem('farmId') || '';
  const username = localStorage.getItem('username') || 'Farm Manager';
  const userRole = localStorage.getItem('userRole') || 'FARMER';
  
  const [farms, setFarms] = useState([]);
  const [activeFarm, setActiveFarm] = useState(null);
  const [farmUsers, setFarmUsers] = useState([]);

  const devices = useStore(state => state.devices);
  const fetchDevices = useStore(state => state.fetchDevices);

  // 3D Simulator Modal state
  const [is3DModalOpen, setIs3DModalOpen] = useState(false);

  // Location & Weather state
  const [locationData, setLocationData] = useState(null);
  const [isEditingLocation, setIsEditingLocation] = useState(false);
  const [inputLat, setInputLat] = useState('');
  const [inputLon, setInputLon] = useState('');
  const [isSavingLocation, setIsSavingLocation] = useState(false);
  const [weatherData, setWeatherData] = useState(null);
  const [weatherLoading, setWeatherLoading] = useState(false);

  // Recommendation state
  const [recommendation, setRecommendation] = useState(null);
  const [recLoading, setRecLoading] = useState(false);

  // Telemetry History & Active Status
  const [realChartData, setRealChartData] = useState([]);
  const [historyLatest, setHistoryLatest] = useState(null);
  const [latestMerged, setLatestMerged] = useState(null);
  const [isDeviceTransmitting, setIsDeviceTransmitting] = useState(false);
  const [selectedChartMetric, setSelectedChartMetric] = useState('temp_hum'); // 'temp_hum' | 'soil' | 'all'

  // Fetch farms that the user has access to
  useEffect(() => {
    api.get('/farms?limit=50')
      .then(res => {
        const farmList = res.data || [];
        setFarms(farmList);
        if (farmList.length > 0) {
          const current = farmList.find(f => f.id === defaultFarmId) || farmList[0];
          setActiveFarm(current);
          localStorage.setItem('farmId', current.id);
        }
      })
      .catch(err => console.error('Failed to load farms', err));
  }, []);

  // Fetch farmers assigned to active farm
  useEffect(() => {
    if (activeFarm?.id && (userRole === 'FARM_MANAGER' || userRole === 'ADMIN')) {
      api.get(`/farms/${activeFarm.id}/users`)
        .then(res => setFarmUsers(res.data || []))
        .catch(err => console.error('Failed to load farm users', err));
    }
  }, [activeFarm, userRole]);

  const farmId = activeFarm?.id || defaultFarmId;

  // Fetch devices for the active farm
  useEffect(() => {
    if (farmId) {
      fetchDevices(farmId);
    }
  }, [farmId, fetchDevices]);

  // Load persisted Location, Weather, and Recommendation from Database
  const fetchLocationAndWeather = async (fId) => {
    if (!fId) return;
    try {
      // 1. Location
      const locRes = await api.get(`/farms/${fId}/location`);
      if (locRes?.data) {
        setLocationData(locRes.data);
        setInputLat(locRes.data.latitude != null ? String(locRes.data.latitude) : '');
        setInputLon(locRes.data.longitude != null ? String(locRes.data.longitude) : '');
      }

      // 2. Weather
      setWeatherLoading(true);
      const wRes = await api.get(`/farms/${fId}/weather`);
      if (wRes?.data) {
        setWeatherData(wRes.data);
      }
    } catch (e) {
      console.error('Lỗi khi tải thông tin vị trí / thời tiết:', e);
    } finally {
      setWeatherLoading(false);
    }

    // 3. Recommendation
    try {
      setRecLoading(true);
      const recRes = await api.get(`/irrigation/recommendation/${fId}`);
      if (recRes?.data) {
        setRecommendation(recRes.data);
      }
    } catch (e) {
      console.error('Lỗi khi tải khuyến nghị tưới tiêu:', e);
    } finally {
      setRecLoading(false);
    }
  };

  useEffect(() => {
    if (farmId) {
      fetchLocationAndWeather(farmId);
    }
  }, [farmId]);

  // Handle saving coordinates to database
  const handleSaveLocation = async (e) => {
    e.preventDefault();
    const lat = parseFloat(inputLat);
    const lon = parseFloat(inputLon);

    if (isNaN(lat) || lat < -90 || lat > 90) {
      alert('Vĩ độ (Latitude) không hợp lệ. Vui lòng nhập số trong khoảng [-90, 90].');
      return;
    }
    if (isNaN(lon) || lon < -180 || lon > 180) {
      alert('Kinh độ (Longitude) không hợp lệ. Vui lòng nhập số trong khoảng [-180, 180].');
      return;
    }

    setIsSavingLocation(true);
    try {
      const res = await api.put(`/farms/${farmId}/location`, {
        latitude: lat,
        longitude: lon,
      });
      if (res?.data) {
        setLocationData(res.data);
        setIsEditingLocation(false);
        await fetchLocationAndWeather(farmId);
      }
    } catch (err) {
      console.error('Lỗi khi lưu tọa độ:', err);
      alert('Không thể lưu tọa độ vào cơ sở dữ liệu. Vui lòng thử lại.');
    } finally {
      setIsSavingLocation(false);
    }
  };

  // Check if current farm has any device started (is_active) by user
  const farmDevices = devices.filter(d => (d.farm_id || d.metadata?.farm_id) === farmId);
  const hasStartedDevices = farmDevices.some(d => Boolean(d.is_active ?? d.metadata?.is_active));
  const isDashboardOnline = hasStartedDevices && isDeviceTransmitting;

  const { liveData, isConnected, isReconnecting, lastUpdated } = useTelemetryWebSocket(farmId);
  
  const formatDateTime = (ts, recordedAt) => {
    if (recordedAt && typeof recordedAt === 'string') {
      if (/^\d{2}-\d{2}-\d{4}\s+\d{2}:\d{2}:\d{2}$/.test(recordedAt.trim())) {
        return recordedAt;
      }
    }
    if (!ts) return '--';
    const d = new Date(ts);
    if (isNaN(d.getTime())) return '--';
    const vnDate = new Date(d.getTime() + (7 * 60 * 60 * 1000));
    const pad = (n) => String(n).padStart(2, '0');
    return `${pad(vnDate.getDate())}-${pad(vnDate.getMonth() + 1)}-${vnDate.getFullYear()} ${pad(vnDate.getHours())}:${pad(vnDate.getMinutes())}:${pad(vnDate.getSeconds())}`;
  };

  const snapshotTimestamp = isDashboardOnline
    ? (latestMerged?.recorded_at
        ? formatDateTime(latestMerged.timestamp || latestMerged.recorded_at, latestMerged.recorded_at)
        : (historyLatest?.recorded_at
            ? formatDateTime(historyLatest.timestamp || historyLatest.recorded_at, historyLatest.recorded_at)
            : (liveData?.timestamp ? formatDateTime(liveData.timestamp) : '--')))
    : '--';

  // Merged telemetry state
  const current = isDashboardOnline ? {
    temp: liveData?.temperature ?? (latestMerged?.temperature ?? (historyLatest?.temperature ?? null)),
    hum: liveData?.humidity ?? (latestMerged?.humidity ?? (historyLatest?.humidity ?? null)),
    soil: liveData?.soilMoisture ?? (latestMerged?.soil_moisture ?? (historyLatest?.soil_moisture ?? null)),
    soilTemp: liveData?.soilTemperature ?? (latestMerged?.soil_temperature ?? (historyLatest?.soil_temperature ?? null)),
    ph: liveData?.ph ?? (latestMerged?.ph ?? (historyLatest?.ph ?? null)),
    ec: liveData?.ec ?? (latestMerged?.ec ?? (historyLatest?.ec ?? null)),
    n: liveData?.n ?? (latestMerged?.npk_n ?? (historyLatest?.npk_n ?? null)),
    p: liveData?.p ?? (latestMerged?.npk_p ?? (historyLatest?.npk_p ?? null)),
    k: liveData?.k ?? (latestMerged?.npk_k ?? (historyLatest?.npk_k ?? null)),
    pump: liveData?.pump ?? (latestMerged?.pump ?? (historyLatest?.pump ?? null)),
  } : {
    temp: null,
    hum: null,
    soil: null,
    soilTemp: null,
    ph: null,
    ec: null,
    n: null,
    p: null,
    k: null,
    pump: null,
  };

  const formatValue = (value, unit = '') => value == null ? '--' : `${Number(value).toFixed(1)}${unit}`;
  const pumpIsOn = current.pump == null ? null : Number(current.pump) === 1;
  const [pumpCommandPending, setPumpCommandPending] = useState(false);

  const togglePump = async () => {
    if (pumpIsOn == null || pumpCommandPending) return;
    setPumpCommandPending(true);
    try {
      const response = await api.post('/devices/pump', { enabled: !pumpIsOn });
      const enabled = response?.data?.enabled;
      if (enabled != null) {
        useStore.getState().updateTelemetry({ ...useStore.getState().telemetry, pump: enabled ? 1 : 0 });
      }
    } catch (error) {
      console.error('Không thể điều khiển máy bơm:', error);
    } finally {
      setPumpCommandPending(false);
    }
  };

  // Agronomic threshold evaluations tailored for MD2 pineapple
  const getTempStatus = (t) => {
    if (t == null) return { label: 'Chờ kết nối', tone: 'neutral' };
    if (t >= 22 && t <= 32) return { label: 'Tối ưu (22–32°C)', tone: 'optimal' };
    if ((t >= 18 && t < 22) || (t > 32 && t <= 35)) return { label: 'Cảnh báo nhiệt', tone: 'warning' };
    return { label: 'Nguy hại (<18 hoặc >35°C)', tone: 'critical' };
  };

  const getHumStatus = (h) => {
    if (h == null) return { label: 'Chờ kết nối', tone: 'neutral' };
    if (h >= 60 && h <= 80) return { label: 'Tối ưu (60–80%)', tone: 'optimal' };
    if ((h >= 45 && h < 60) || (h > 80 && h <= 85)) return { label: 'Trung bình', tone: 'warning' };
    return { label: 'Nguy cơ thối nõn (>85%)', tone: 'critical' };
  };

  const getSoilStatus = (s) => {
    if (s == null) return { label: 'Chờ kết nối', tone: 'neutral' };
    if (s >= 50 && s <= 65) return { label: 'Chuẩn MD2 (50–65%)', tone: 'optimal' };
    if ((s >= 35 && s < 50) || (s > 65 && s <= 75)) return { label: 'Cần theo dõi tưới', tone: 'warning' };
    return { label: 'Khô hạn / Ngập úng', tone: 'critical' };
  };

  const getSoilTempStatus = (value) => {
    if (value == null) return { label: 'Chưa có dữ liệu', tone: 'neutral' };
    if (value >= 22 && value <= 30) return { label: 'Tối ưu (22–30°C)', tone: 'optimal' };
    if ((value >= 18 && value < 22) || (value > 30 && value <= 35)) return { label: 'Cần theo dõi', tone: 'warning' };
    return { label: 'Ngoài ngưỡng', tone: 'critical' };
  };

  const getEcStatus = (value) => {
    if (value == null) return { label: 'Chưa có dữ liệu', tone: 'neutral' };
    if (value >= 1.0 && value <= 3.0) return { label: 'Tối ưu (1.0–3.0 mS/cm)', tone: 'optimal' };
    if ((value >= 0.6 && value < 1.0) || (value > 3.0 && value <= 4.0)) return { label: 'Cần theo dõi', tone: 'warning' };
    return { label: 'Ngoài ngưỡng', tone: 'critical' };
  };

  const getPhStatus = (ph) => {
    if (ph == null) return { label: 'Chưa có dữ liệu', tone: 'neutral' };
    if (ph >= 4.5 && ph <= 5.5) return { label: 'Tối ưu (4.5–5.5)', tone: 'optimal' };
    if ((ph >= 4.0 && ph < 4.5) || (ph > 5.5 && ph <= 6.0)) return { label: 'Cần theo dõi', tone: 'warning' };
    return { label: 'Ngoài ngưỡng (4.0–6.0)', tone: 'critical' };
  };

  const getNStatus = (n) => {
    if (n == null) return { label: 'Chưa có dữ liệu', tone: 'neutral' };
    if (n >= 200 && n <= 400) return { label: 'Tối ưu (200–400 mg/kg)', tone: 'optimal' };
    if ((n >= 150 && n < 200) || (n > 400 && n <= 500)) return { label: 'Trung bình', tone: 'warning' };
    return { label: 'Ngoài ngưỡng', tone: 'critical' };
  };

  const getPStatus = (p) => {
    if (p == null) return { label: 'Chưa có dữ liệu', tone: 'neutral' };
    if (p >= 30 && p <= 80) return { label: 'Tối ưu (30–80 mg/kg)', tone: 'optimal' };
    if ((p >= 15 && p < 30) || (p > 80 && p <= 100)) return { label: 'Trung bình', tone: 'warning' };
    return { label: 'Ngoài ngưỡng', tone: 'critical' };
  };

  const getKStatus = (k) => {
    if (k == null) return { label: 'Chưa có dữ liệu', tone: 'neutral' };
    if (k >= 150 && k <= 350) return { label: 'Tối ưu (150–350 mg/kg)', tone: 'optimal' };
    if ((k >= 100 && k < 150) || (k > 350 && k <= 450)) return { label: 'Trung bình', tone: 'warning' };
    return { label: 'Ngoài ngưỡng', tone: 'critical' };
  };

  // Environmental chart time aggregation
  const [chartTimeRange, setChartTimeRange] = useState('24H');
  const tabConfig = {
    '24H': { rangeHours: 24, intervalMs: 60 * 60 * 1000, format: (d) => `${d.getHours().toString().padStart(2,'0')}:${d.getMinutes().toString().padStart(2,'0')}` },
    '3D':  { rangeHours: 72, intervalMs: 4 * 60 * 60 * 1000, format: (d) => `${d.getDate().toString().padStart(2,'0')}/${(d.getMonth()+1).toString().padStart(2,'0')} ${d.getHours().toString().padStart(2,'0')}:00` },
    '7D':  { rangeHours: 168, intervalMs: 12 * 60 * 60 * 1000, format: (d) => `${d.getDate().toString().padStart(2,'0')}/${(d.getMonth()+1).toString().padStart(2,'0')} ${d.getHours().toString().padStart(2,'0')}:00` },
  };

  const selectNearestPoints = (data, rangeHours, intervalMs, timeFormatter) => {
    if (!data.length) return [];
    const end = Date.now();
    const available = data
      .map((point) => ({ ...point, timestampMs: new Date(point.timestamp).getTime() }))
      .filter((point) => Number.isFinite(point.timestampMs))
      .sort((a, b) => a.timestampMs - b.timestampMs);
    const selected = [];
    const used = new Set();
    const pointCount = Math.ceil((rangeHours * 60 * 60 * 1000) / intervalMs);

    for (let index = 0; index < pointCount; index += 1) {
      const target = end - index * intervalMs;
      let nearestIndex = -1;
      let nearestDistance = Infinity;
      available.forEach((point, candidateIndex) => {
        if (used.has(candidateIndex)) return;
        const distance = Math.abs(point.timestampMs - target);
        if (distance < nearestDistance) {
          nearestDistance = distance;
          nearestIndex = candidateIndex;
        }
      });
      if (nearestIndex >= 0) {
        used.add(nearestIndex);
        const point = available[nearestIndex];
        const date = new Date(point.timestampMs);
        selected.push({
          ...point,
          timestamp: date.toISOString(),
          time: timeFormatter(date),
        });
      }
    }

    return selected
      .sort((a, b) => new Date(a.timestamp) - new Date(b.timestamp))
      .map(({ timestampMs, ...point }) => point);
  };

  const chartData = useMemo(() => {
    return selectNearestPoints(
      realChartData,
      tabConfig[chartTimeRange].rangeHours,
      tabConfig[chartTimeRange].intervalMs,
      tabConfig[chartTimeRange].format,
    );
  }, [realChartData, chartTimeRange]);

  // Fetch telemetry history from backend (fallback to /hardware/history with ISO timestamps)
  useEffect(() => {
    let isMounted = true;
    const fetchHistoryData = async () => {
      const cfg = tabConfig[chartTimeRange];
      const end = new Date();
      const start = new Date(end.getTime() - cfg.rangeHours * 60 * 60 * 1000);
      
      try {
        // Primary attempt: /hardware/history with from & to parameters
        let res;
        try {
          res = await api.get('/hardware/history', {
            params: {
              from: start.toISOString(),
              to: end.toISOString(),
              limit: 500,
              farm_id: farmId || undefined,
            },
          });
        } catch (e1) {
          // Fallback attempt: /telemetry/history
          res = await api.get('/telemetry/history', {
            params: {
              start: start.toISOString(),
              end: end.toISOString(),
              limit: 500,
              farm_id: farmId || undefined,
            },
          });
        }

        if (!isMounted) return;

        const responseData = res?.data?.data || res?.data || {};
        const records = Array.isArray(responseData) ? responseData : (responseData.items || []);
        const isDeviceActive = responseData?.is_device_active ?? (records.length > 0);
        setIsDeviceTransmitting(Boolean(isDeviceActive));

        if (responseData?.latest) {
          setLatestMerged(responseData.latest);
        }

        const validHistory = records
          .filter(r => r.temperature != null || r.humidity != null || r.soil_moisture != null)
          .map(r => {
            const d = new Date(r.timestamp || r.recorded_at);
            return {
              timestamp: r.timestamp || r.recorded_at,
              time: `${d.getHours().toString().padStart(2, '0')}:${d.getMinutes().toString().padStart(2, '0')}`,
              temp: r.temperature != null ? Number(r.temperature) : null,
              hum: r.humidity != null ? Number(r.humidity) : null,
              soil: r.soil_moisture != null ? Number(r.soil_moisture) : null,
            };
          });

        if (validHistory.length > 0) {
          setHistoryLatest(records[records.length - 1]);
        }
        setRealChartData(validHistory);
      } catch (err) {
        console.error('Lỗi tải lịch sử telemetry:', err);
      }
    };

    fetchHistoryData();
    const interval = setInterval(fetchHistoryData, 30000);
    return () => {
      isMounted = false;
      clearInterval(interval);
    };
  }, [chartTimeRange, farmId]);

  // Status tone helper for refined typography-based chips
  const renderToneBadge = (status) => {
    const toneStyles = {
      optimal: "text-emerald-700 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-950/40 border-emerald-200/60 dark:border-emerald-800/40",
      warning: "text-amber-800 dark:text-amber-400 bg-amber-50 dark:bg-amber-950/40 border-amber-200/60 dark:border-amber-800/40",
      critical: "text-rose-700 dark:text-rose-400 bg-rose-50 dark:bg-rose-950/40 border-rose-200/60 dark:border-rose-800/40",
      neutral: "text-slate-500 dark:text-slate-400 bg-slate-100 dark:bg-slate-800/60 border-slate-200/60 dark:border-slate-700/40",
    };
    const style = toneStyles[status.tone] || toneStyles.neutral;
    return (
      <span className={cn("inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium border tabular-nums", style)}>
        {status.label}
      </span>
    );
  };

  return (
    <div className="space-y-6 pb-16 max-w-[1600px] mx-auto">
      
      {/* ── A. EDITORIAL PAGE HEADER ────────────────────────────────────────── */}
      <header className="flex flex-col md:flex-row md:items-center justify-between gap-4 pt-1 pb-4 hairline-b">
        <div className="space-y-1">
          <div className="flex items-center gap-2.5">
            <span className="text-xs text-slate-600 dark:text-slate-400 font-medium flex items-center gap-1.5">
              <Compass size={13} className="text-slate-400 shrink-0" />
              {locationData?.is_configured ? (
                <span className="tabular-nums text-slate-700 dark:text-slate-300">
                  {locationData.latitude?.toFixed(4)}°N, {locationData.longitude?.toFixed(4)}°E
                </span>
              ) : (
                <span className="text-amber-600 dark:text-amber-400">Chưa cấu hình tọa độ</span>
              )}
            </span>
          </div>

          <div className="flex flex-wrap items-baseline gap-3">
            <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
              Bảng điều khiển Nông nghiệp
            </h1>

            {/* Farm Selector inline */}
            {(userRole === 'FARM_MANAGER' || userRole === 'ADMIN') && farms.length > 0 ? (
              <div className="relative inline-flex items-center">
                <select
                  value={activeFarm?.id || ''}
                  onChange={(e) => {
                    const f = farms.find(x => x.id === e.target.value);
                    if (f) {
                      setActiveFarm(f);
                      localStorage.setItem('farmId', f.id);
                    }
                  }}
                  className="appearance-none bg-slate-100/90 dark:bg-slate-800/90 text-slate-900 dark:text-slate-100 text-xs font-semibold pl-3 pr-7 py-1.5 rounded-lg border border-slate-200 dark:border-white/10 hover:border-slate-300 dark:hover:border-white/20 focus:outline-none focus:ring-1 focus:ring-emerald-600 cursor-pointer transition-colors"
                >
                  {farms.map(f => (
                    <option key={f.id} value={f.id}>{f.name}</option>
                  ))}
                </select>
                <ChevronDown size={13} className="absolute right-2 text-slate-400 pointer-events-none" />
              </div>
            ) : (
              <span className="text-xs font-semibold text-slate-700 dark:text-slate-300 bg-slate-100 dark:bg-slate-800 px-2.5 py-1 rounded-md">
                {activeFarm ? activeFarm.name : "Chưa chọn nông trại"}
              </span>
            )}
          </div>
        </div>

        {/* System telemetry telemetry sync strip */}
        <div className="flex items-center gap-3 self-start md:self-auto text-xs">
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-slate-50 dark:bg-slate-900 border border-slate-200/70 dark:border-white/10">
            <span className={cn(
              "w-2 h-2 rounded-full shrink-0",
              isDashboardOnline ? "bg-emerald-500 shadow-sm shadow-emerald-500/50" : (hasStartedDevices ? "bg-amber-400 motion-safe:animate-pulse" : "bg-slate-300 dark:bg-slate-600")
            )} />
            <span className="font-medium text-slate-700 dark:text-slate-300">
              {isDashboardOnline 
                ? 'Telemetry Live' 
                : (hasStartedDevices ? 'Đang kết nối trạm...' : 'Trạm IoT Tắt')}
            </span>
          </div>

          <div className="text-[11px] text-slate-500 dark:text-slate-400 tabular-nums hidden sm:flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-50/60 dark:bg-slate-900/60 border border-slate-200/50 dark:border-white/5">
            <Clock size={12} className="text-slate-400" />
            <span>Đo lúc: <strong className="text-slate-700 dark:text-slate-300">{snapshotTimestamp}</strong></span>
          </div>
        </div>
      </header>

      {/* ── UNIFIED MODULE TABS (Giám sát thời gian thực - Quản lý thiết bị - Phân tích trang trại) ── */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-200/80 dark:border-white/10 pb-4">
        <div className="inline-flex p-1 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200/80 dark:border-white/10 shadow-inner">
          <button
            type="button"
            onClick={() => handleMainTabChange('monitoring')}
            className={cn(
              "flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold transition-all cursor-pointer",
              activeMainTab === 'monitoring'
                ? "bg-white dark:bg-slate-800 text-slate-900 dark:text-white shadow-sm font-bold"
                : "text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
            )}
          >
            <LayoutDashboard size={15} className={activeMainTab === 'monitoring' ? "text-primary" : "text-slate-400"} />
            <span>Giám sát thời gian thực</span>
          </button>
          <button
            type="button"
            onClick={() => handleMainTabChange('devices')}
            className={cn(
              "flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold transition-all cursor-pointer",
              activeMainTab === 'devices'
                ? "bg-white dark:bg-slate-800 text-slate-900 dark:text-white shadow-sm font-bold"
                : "text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
            )}
          >
            <Cpu size={15} className={activeMainTab === 'devices' ? "text-primary" : "text-slate-400"} />
            <span>Quản lý thiết bị</span>
            {farmDevices.length > 0 && (
              <span className="px-1.5 py-0.2 rounded-full text-[10px] font-mono bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-400 font-bold">
                {farmDevices.length}
              </span>
            )}
          </button>
          <button
            type="button"
            onClick={() => handleMainTabChange('analytics')}
            className={cn(
              "flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold transition-all cursor-pointer",
              activeMainTab === 'analytics'
                ? "bg-white dark:bg-slate-800 text-slate-900 dark:text-white shadow-sm font-bold"
                : "text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
            )}
          >
            <Activity size={15} className={activeMainTab === 'analytics' ? "text-primary" : "text-slate-400"} />
            <span>Phân tích trang trại & FAO-56</span>
          </button>
        </div>

        <div className="text-xs text-slate-500 dark:text-slate-400 flex items-center gap-2">
          {activeMainTab === 'monitoring' && (
            <span className="tabular-nums">Giám sát vi khí hậu & điều khiển vận hành tức thời</span>
          )}
          {activeMainTab === 'devices' && (
            <span className="tabular-nums">Đồng bộ ThingsBoard, trạng thái trạm & quản lý phần cứng</span>
          )}
          {activeMainTab === 'analytics' && (
            <span className="tabular-nums">Thống kê đa chiều, tương quan Pearson & cân bằng ẩm độ FAO-56</span>
          )}
        </div>
      </div>

      {/* ── MODULE CONTENT SWITCHER ────────────────────────────────────────── */}
      {activeMainTab === 'monitoring' && (
        <div className="space-y-6">
          {/* ── B. PRIMARY ENVIRONMENT OVERVIEW (HERO METRIC CARDS) ─────────────── */}
          <section className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-[11px] tabular-nums text-slate-500 dark:text-slate-400 font-semibold">
                Chỉ Số Vi Khí Hậu Trọng Yếu (Primary Telemetry)
              </h2>
              <span className="text-[11px] text-slate-400 tabular-nums">
                {isDashboardOnline ? 'ThingsBoard IoT Cloud • Sync 30s' : 'Chưa có luồng dữ liệu'}
              </span>
            </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
          {/* 1. Soil Moisture (Primary for MD2 Pineapple) */}
          <div className="doppel-shell group">
            <div className="doppel-core p-4 flex flex-col justify-between h-full">
              <div className="flex items-start justify-between">
                <div>
                  <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-400">Độ ẩm đất</span>
                  <div className="flex items-baseline gap-1.5 mt-1.5">
                    <span className="text-3xl font-bold tabular-nums tracking-tight text-slate-900 dark:text-white tabular-nums">
                      {formatValue(current.soil)}
                    </span>
                    <span className="text-sm font-semibold text-slate-500 tabular-nums">%</span>
                  </div>
                </div>
                <div className="w-8 h-8 rounded-lg bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-400 border border-emerald-200/60 dark:border-emerald-800/40 flex items-center justify-center shrink-0">
                  <Activity size={16} />
                </div>
              </div>

              <div className="mt-4 pt-2.5 hairline-t flex items-center justify-between">
                {renderToneBadge(getSoilStatus(current.soil))}
                <span className="text-[10px] text-slate-400 tabular-nums">Tầng rễ 20-30cm</span>
              </div>
            </div>
          </div>

          {/* 2. Air Temperature */}
          <div className="doppel-shell group">
            <div className="doppel-core p-4 flex flex-col justify-between h-full">
              <div className="flex items-start justify-between">
                <div>
                  <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-400">Nhiệt độ không khí</span>
                  <div className="flex items-baseline gap-1.5 mt-1.5">
                    <span className="text-3xl font-bold tabular-nums tracking-tight text-slate-900 dark:text-white tabular-nums">
                      {formatValue(current.temp)}
                    </span>
                    <span className="text-sm font-semibold text-slate-500 tabular-nums">°C</span>
                  </div>
                </div>
                <div className="w-8 h-8 rounded-lg bg-rose-50 dark:bg-rose-950/40 text-rose-700 dark:text-rose-400 border border-rose-200/60 dark:border-rose-800/40 flex items-center justify-center shrink-0">
                  <Thermometer size={16} />
                </div>
              </div>

              <div className="mt-4 pt-2.5 hairline-t flex items-center justify-between">
                {renderToneBadge(getTempStatus(current.temp))}
                <span className="text-[10px] text-slate-400 tabular-nums">Cảm biến SHT30</span>
              </div>
            </div>
          </div>

          {/* 3. Air Humidity */}
          <div className="doppel-shell group">
            <div className="doppel-core p-4 flex flex-col justify-between h-full">
              <div className="flex items-start justify-between">
                <div>
                  <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-400">Độ ẩm không khí</span>
                  <div className="flex items-baseline gap-1.5 mt-1.5">
                    <span className="text-3xl font-bold tabular-nums tracking-tight text-slate-900 dark:text-white tabular-nums">
                      {formatValue(current.hum)}
                    </span>
                    <span className="text-sm font-semibold text-slate-500 tabular-nums">%</span>
                  </div>
                </div>
                <div className="w-8 h-8 rounded-lg bg-sky-50 dark:bg-sky-950/40 text-sky-700 dark:text-sky-400 border border-sky-200/60 dark:border-sky-800/40 flex items-center justify-center shrink-0">
                  <Droplets size={16} />
                </div>
              </div>

              <div className="mt-4 pt-2.5 hairline-t flex items-center justify-between">
                {renderToneBadge(getHumStatus(current.hum))}
                <span className="text-[10px] text-slate-400 tabular-nums">Đo bề mặt tán</span>
              </div>
            </div>
          </div>

          {/* 4. Pump Status & RPC Action */}
          <div className="doppel-shell group">
            <div className="doppel-core p-4 flex flex-col justify-between h-full">
              <div className="flex items-start justify-between">
                <div>
                  <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-400">Máy bơm tưới</span>
                  <div className="flex items-baseline gap-2 mt-1.5">
                    <span className={cn(
                      "text-xl font-bold tabular-nums tracking-tight tabular-nums",
                      pumpIsOn ? "text-emerald-600 dark:text-emerald-400" : "text-slate-500"
                    )}>
                      {pumpIsOn == null ? '--' : (pumpIsOn ? 'ĐANG BẬT' : 'TẠM DỪNG')}
                    </span>
                  </div>
                </div>
                <div className={cn(
                  "w-8 h-8 rounded-lg border flex items-center justify-center shrink-0",
                  pumpIsOn 
                    ? "bg-emerald-50 dark:bg-emerald-950/40 text-emerald-600 border-emerald-200/60 dark:border-emerald-800/40" 
                    : "bg-slate-100 dark:bg-slate-800 text-slate-500 border-slate-200 dark:border-white/10"
                )}>
                  <Power size={15} />
                </div>
              </div>

              <div className="mt-4 pt-2.5 hairline-t flex items-center gap-2">
                <button
                  type="button"
                  onClick={togglePump}
                  disabled={pumpIsOn == null || pumpCommandPending}
                  className={cn(
                    "flex-1 h-8 rounded-md text-xs font-semibold flex items-center justify-center gap-1.5 transition-colors cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed",
                    pumpIsOn 
                      ? "bg-rose-50 text-rose-700 hover:bg-rose-100 dark:bg-rose-950/50 dark:text-rose-300 dark:hover:bg-rose-900/60 border border-rose-200/70 dark:border-rose-800/40"
                      : "bg-slate-900 text-white hover:bg-slate-800 dark:bg-white dark:text-slate-900 dark:hover:bg-slate-100 shadow-sm"
                  )}
                >
                  {pumpCommandPending ? <Loader2 size={12} className="motion-safe:animate-spin" /> : <Power size={12} />}
                  <span>{pumpCommandPending ? 'Đang gửi...' : (pumpIsOn ? 'Tắt Bơm' : 'Bật Bơm')}</span>
                </button>
                <span className="text-[10px] text-slate-400 tabular-nums px-1">Relay</span>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ── C & D. TWO-COLUMN SPLIT: FARM AI DECISION (7) & WEATHER (5) ──────── */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
        
        {/* C. FARM AI RECOMMENDATION PANEL (7 Cols) */}
        <div className="lg:col-span-7 doppel-shell">
          <div className="doppel-core p-5 sm:p-6 flex flex-col justify-between h-full space-y-5">
            <div>
              {/* Header with Title and Recommendation Status */}
              <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3 pb-4 hairline-b">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-600 dark:bg-emerald-400"></span>
                    <h3 className="text-base font-bold text-slate-900 dark:text-white tracking-tight">
                      Quyết định Tưới Nông học MD2 (FAO-56)
                    </h3>
                    <span className="text-[10px] tabular-nums px-2 py-0.5 rounded bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-400 border border-emerald-200/60 dark:border-emerald-800/40 font-medium">
                      Dual Crop Kc
                    </span>
                  </div>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    Mô hình cân bằng nước vùng rễ dứa MD2 & bốc thoát hơi nước chuẩn Penman-Monteith
                  </p>
                </div>

                {/* Status Badge */}
                <div className={cn(
                  "px-3 py-1 rounded-md text-xs font-semibold border self-start sm:self-auto shrink-0",
                  recommendation?.recommendation_status === 'IRRIGATION_RECOMMENDED'
                    ? "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/40 dark:text-rose-400 dark:border-rose-900/50"
                    : recommendation?.recommendation_status === 'POSSIBLE_WATER_STRESS'
                    ? "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/40 dark:text-amber-400 dark:border-amber-900/50"
                    : recommendation?.recommendation_status === 'INSUFFICIENT_DATA'
                    ? "bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-400 dark:border-slate-700"
                    : "bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-400 dark:border-emerald-900/50"
                )}>
                  {recommendation?.recommendation_status === 'IRRIGATION_RECOMMENDED' ? 'Cần bổ sung tưới' :
                   recommendation?.recommendation_status === 'POSSIBLE_WATER_STRESS' ? 'Nguy cơ thiếu ẩm' :
                   recommendation?.recommendation_status === 'INSUFFICIENT_DATA' ? 'Thiếu tọa độ GPS' :
                   'Độ ẩm tối ưu: Chưa cần tưới'}
                </div>
              </div>

              {/* Matrix of Key Analytical Parameters */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 my-4">
                <div className="p-3 rounded-lg bg-slate-50/80 dark:bg-slate-900/50 border border-slate-200/60 dark:border-white/5">
                  <span className="text-[10px] tabular-nums text-slate-500 block">ET₀ Chuẩn</span>
                  <span className="text-xl font-bold tabular-nums text-slate-900 dark:text-white tabular-nums block mt-0.5">
                    {recommendation?.et0_mm_day != null ? `${recommendation.et0_mm_day}` : '--'}
                    <span className="text-xs font-normal text-slate-500 ml-1">mm/d</span>
                  </span>
                  <span className="text-[10px] text-slate-400 block mt-0.5">Penman-Monteith</span>
                </div>

                <div className="p-3 rounded-lg bg-slate-50/80 dark:bg-slate-900/50 border border-slate-200/60 dark:border-white/5">
                  <span className="text-[10px] tabular-nums text-slate-500 block">ETc Dứa MD2</span>
                  <span className="text-xl font-bold tabular-nums text-emerald-700 dark:text-emerald-400 tabular-nums block mt-0.5">
                    {recommendation?.etc_mm_day != null ? `${recommendation.etc_mm_day}` : '--'}
                    <span className="text-xs font-normal text-slate-500 ml-1">mm/d</span>
                  </span>
                  <span className="text-[10px] text-slate-400 block mt-0.5">CAM Kc=0.30</span>
                </div>

                <div className="p-3 rounded-lg bg-slate-50/80 dark:bg-slate-900/50 border border-slate-200/60 dark:border-white/5">
                  <span className="text-[10px] tabular-nums text-slate-500 block">Thiếu hụt rễ (Dr)</span>
                  <span className="text-xl font-bold tabular-nums text-slate-900 dark:text-white tabular-nums block mt-0.5">
                    {recommendation?.soil_water_deficit_mm != null ? `${recommendation.soil_water_deficit_mm}` : '--'}
                    <span className="text-xs font-normal text-slate-500 ml-1">mm</span>
                  </span>
                  <span className="text-[10px] text-slate-400 block mt-0.5">Depletion Depth</span>
                </div>

                <div className="p-3 rounded-lg bg-slate-50/80 dark:bg-slate-900/50 border border-slate-200/60 dark:border-white/5">
                  <span className="text-[10px] tabular-nums text-slate-500 block">Lượng nước tưới</span>
                  <span className="text-xl font-bold tabular-nums text-emerald-700 dark:text-emerald-400 tabular-nums block mt-0.5">
                    {recommendation?.gross_irrigation_mm != null ? `${recommendation.gross_irrigation_mm}` : '0.0'}
                    <span className="text-xs font-normal text-slate-500 ml-1">mm</span>
                  </span>
                  <span className="text-[10px] text-slate-400 block mt-0.5">Hiệu suất 85%</span>
                </div>
              </div>

              {/* Rationale Narrative */}
              <div className="p-3.5 rounded-lg bg-slate-50 dark:bg-slate-900/70 border border-slate-200/70 dark:border-white/5 text-xs text-slate-700 dark:text-slate-300 leading-relaxed font-sans">
                {recommendation?.rationale_vi || "Hệ thống đang sẵn sàng tính toán khuyến nghị khi có đủ tọa độ địa lý và dữ liệu thời tiết."}
              </div>
            </div>

            {/* Footer with Calculation Meta & Simulator CTA */}
            <div className="pt-3.5 hairline-t flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-xs">
              <div className="flex items-center gap-2 text-[11px] text-slate-500 dark:text-slate-400 tabular-nums">
                <ShieldCheck size={14} className="text-emerald-600 dark:text-emerald-400 shrink-0" />
                <span>Độ tin cậy: <strong className="text-slate-800 dark:text-slate-200">{Math.round((recommendation?.input_quality || 1.0) * 100)}%</strong></span>
                <span className="text-slate-300 dark:text-slate-700">•</span>
                <span className="truncate max-w-[140px] sm:max-w-none">ID: {recommendation?.calculation_id?.slice(0, 18) || 'FAO56'}</span>
              </div>

              <button
                type="button"
                onClick={() => setIs3DModalOpen(true)}
                className="w-full sm:w-auto h-9 px-4 rounded-lg bg-slate-900 text-white hover:bg-slate-800 dark:bg-white dark:text-slate-900 dark:hover:bg-slate-100 text-xs font-semibold flex items-center justify-center gap-2 cursor-pointer transition-colors shadow-sm"
              >
                <Box size={14} />
                <span>Mô phỏng 3D Cân Bằng Nước</span>
                <ArrowUpRight size={13} className="text-slate-400 dark:text-slate-600" />
              </button>
            </div>
          </div>
        </div>

        {/* D. ANALYTICAL WEATHER PANEL (5 Cols) */}
        <div className="lg:col-span-5 doppel-shell">
          <div className="doppel-core p-5 sm:p-6 flex flex-col justify-between h-full space-y-5">
            <div>
              {/* Header with Weather Source and Edit Coordinates Button */}
              <div className="flex items-start justify-between pb-4 hairline-b">
                <div className="space-y-0.5">
                  <div className="flex items-center gap-2">
                    <Sun size={15} className="text-amber-500 shrink-0" />
                    <h3 className="text-base font-bold text-slate-900 dark:text-white tracking-tight">
                      Khí Tượng & Tọa Độ Vùng Trồng
                    </h3>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() => setIsEditingLocation(!isEditingLocation)}
                  className="text-xs font-semibold text-slate-700 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white px-2.5 py-1 rounded-md bg-slate-100 dark:bg-slate-800 border border-slate-200/70 dark:border-white/10 flex items-center gap-1.5 transition-colors cursor-pointer"
                >
                  <Edit3 size={12} />
                  <span>{isEditingLocation ? 'Đóng' : 'Đổi GPS'}</span>
                </button>
              </div>

              {/* Coordinates Edit Form (Collapsible) */}
              {isEditingLocation && (
                <form onSubmit={handleSaveLocation} className="p-3.5 my-3.5 rounded-lg bg-slate-50 dark:bg-slate-900 border border-slate-200 dark:border-white/10 space-y-3">
                  <span className="text-xs font-semibold text-slate-800 dark:text-slate-200 block">
                    Cập nhật tọa độ GPS nông trại:
                  </span>
                  <div className="grid grid-cols-2 gap-2.5">
                    <div>
                      <label className="text-[10px] tabular-nums text-slate-500 block mb-1">Vĩ độ (Lat)</label>
                      <input
                        type="number"
                        step="any"
                        required
                        placeholder="10.8231"
                        value={inputLat}
                        onChange={(e) => setInputLat(e.target.value)}
                        className="w-full h-8 px-2.5 rounded border border-slate-200 dark:border-white/10 bg-white dark:bg-slate-950 text-xs tabular-nums text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-1 focus:ring-emerald-600"
                      />
                    </div>
                    <div>
                      <label className="text-[10px] tabular-nums text-slate-500 block mb-1">Kinh độ (Lon)</label>
                      <input
                        type="number"
                        step="any"
                        required
                        placeholder="106.6297"
                        value={inputLon}
                        onChange={(e) => setInputLon(e.target.value)}
                        className="w-full h-8 px-2.5 rounded border border-slate-200 dark:border-white/10 bg-white dark:bg-slate-950 text-xs tabular-nums text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-1 focus:ring-emerald-600"
                      />
                    </div>
                  </div>
                  <div className="flex justify-end gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => setIsEditingLocation(false)}
                      className="px-2.5 py-1 text-xs text-slate-500 hover:text-slate-700 dark:text-slate-400 cursor-pointer"
                    >
                      Hủy
                    </button>
                    <button
                      type="submit"
                      disabled={isSavingLocation}
                      className="px-3 py-1 rounded bg-emerald-700 text-white text-xs font-semibold hover:bg-emerald-800 disabled:opacity-50 flex items-center gap-1 cursor-pointer"
                    >
                      {isSavingLocation ? <Loader2 size={11} className="animate-spin" /> : <Save size={11} />}
                      <span>Lưu CSDL</span>
                    </button>
                  </div>
                </form>
              )}

              {/* Weather Data Display */}
              {weatherData?.current ? (
                <div className="space-y-4 my-3">
                  <div className="flex items-baseline justify-between">
                    <div className="flex items-baseline gap-2">
                      <span className="text-4xl font-bold tabular-nums tracking-tight text-slate-900 dark:text-white tabular-nums">
                        {weatherData.current.temperature_c != null ? `${weatherData.current.temperature_c.toFixed(1)}` : '--'}
                      </span>
                      <span className="text-lg tabular-nums text-slate-500">°C</span>
                    </div>
                    <span className="text-xs font-medium text-slate-600 dark:text-slate-400 px-2.5 py-1 rounded bg-slate-100 dark:bg-slate-800/80">
                      {weatherData.current.condition || 'Trời quang'}
                    </span>
                  </div>

                  {/* 2x2 Clean Numerical Weather Grid */}
                  <div className="grid grid-cols-2 gap-2 text-xs">
                    <div className="p-2.5 rounded-lg bg-slate-50/70 dark:bg-slate-900/50 border border-slate-200/60 dark:border-white/5 flex items-center justify-between">
                      <span className="text-slate-500 text-[11px] flex items-center gap-1.5">
                        <Droplets size={12} className="text-sky-500 shrink-0" /> Độ ẩm
                      </span>
                      <span className="tabular-nums font-semibold text-slate-900 dark:text-white tabular-nums">
                        {weatherData.current.humidity_pct != null ? `${weatherData.current.humidity_pct}%` : '--'}
                      </span>
                    </div>

                    <div className="p-2.5 rounded-lg bg-slate-50/70 dark:bg-slate-900/50 border border-slate-200/60 dark:border-white/5 flex items-center justify-between">
                      <span className="text-slate-500 text-[11px] flex items-center gap-1.5">
                        <Wind size={12} className="text-teal-500 shrink-0" /> Gió u₂
                      </span>
                      <span className="tabular-nums font-semibold text-slate-900 dark:text-white tabular-nums">
                        {weatherData.current.wind_speed_2m_ms != null ? `${weatherData.current.wind_speed_2m_ms} m/s` : '2.0 m/s'}
                      </span>
                    </div>

                    <div className="p-2.5 rounded-lg bg-slate-50/70 dark:bg-slate-900/50 border border-slate-200/60 dark:border-white/5 flex items-center justify-between">
                      <span className="text-slate-500 text-[11px] flex items-center gap-1.5">
                        <Sun size={12} className="text-amber-500 shrink-0" /> Bức xạ (Rs)
                      </span>
                      <span className="tabular-nums font-semibold text-slate-900 dark:text-white tabular-nums">
                        {weatherData.current.solar_radiation_mj_m2 != null ? `${weatherData.current.solar_radiation_mj_m2} MJ` : 'Đo theo giờ'}
                      </span>
                    </div>

                    <div className="p-2.5 rounded-lg bg-slate-50/70 dark:bg-slate-900/50 border border-slate-200/60 dark:border-white/5 flex items-center justify-between">
                      <span className="text-slate-500 text-[11px] flex items-center gap-1.5">
                        <CloudRain size={12} className="text-blue-500 shrink-0" /> Lượng mưa
                      </span>
                      <span className="tabular-nums font-semibold text-slate-900 dark:text-white tabular-nums">
                        {weatherData.current.rain_mm || 0.0} mm
                      </span>
                    </div>
                  </div>
                </div>
              ) : (
                <div className="py-6 px-4 my-2 border border-dashed rounded-lg border-slate-200 dark:border-slate-800 text-center space-y-1.5">
                  <MapPin size={22} className="mx-auto text-slate-400" />
                  <p className="text-xs font-semibold text-slate-800 dark:text-slate-200">Chưa có dữ liệu thời tiết</p>
                  <p className="text-[11px] text-slate-500 max-w-xs mx-auto">
                    Vui lòng bấm "Đổi GPS" để lưu tọa độ trang trại và kích hoạt Open-Meteo.
                  </p>
                </div>
              )}
              {/* Mini Map & Coordinates Section */}
              {locationData?.is_configured && locationData?.latitude != null && locationData?.longitude != null ? (
                <div className="space-y-2 mt-4 pt-3.5 hairline-t">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-slate-700 dark:text-slate-300 flex items-center gap-1.5">
                      <Compass size={13} className="text-emerald-500" />
                      Bản Đồ Vùng Trồng
                    </span>
                    <a
                      href={`https://www.google.com/maps?q=${locationData.latitude},${locationData.longitude}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-[11px] text-emerald-600 dark:text-emerald-400 hover:underline flex items-center gap-1 font-medium"
                    >
                      <span>Mở bản đồ</span>
                      <ExternalLink size={10} />
                    </a>
                  </div>

                  {/* Geo-location Map & Radar Preview */}
                  <div className="relative w-full h-36 rounded-lg overflow-hidden border border-slate-200 dark:border-white/10 bg-slate-900 shadow-inner group">
                    {/* Topographic radar grid background */}
                    <div className="absolute inset-0 bg-[radial-gradient(currentColor_1px,transparent_1px)] text-emerald-500/20 [background-size:16px_16px]" />
                    
                    {/* Concentric rings */}
                    <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
                      <div className="w-24 h-24 rounded-full border border-emerald-500/20" />
                      <div className="absolute w-16 h-16 rounded-full border border-emerald-500/30" />
                      <div className="absolute w-8 h-8 rounded-full border border-emerald-500/40" />
                    </div>

                    {/* Center Farm Marker */}
                    <div className="absolute inset-0 flex flex-col items-center justify-center">
                      <div className="relative">
                        <span className="absolute -inset-1 rounded-full bg-emerald-500/30 motion-safe:animate-ping" />
                        <div className="w-6 h-6 rounded-full bg-emerald-500 text-slate-950 flex items-center justify-center shadow-md">
                          <MapPin size={14} className="text-slate-950" />
                        </div>
                      </div>
                      <span className="mt-1 px-2 py-0.5 rounded text-[10px] font-mono font-semibold bg-slate-950/80 text-emerald-400 border border-emerald-500/30 backdrop-blur-sm shadow-sm">
                        {locationData.latitude.toFixed(4)}, {locationData.longitude.toFixed(4)}
                      </span>
                    </div>

                    {/* Interactive Overlay Button to view full map */}
                    <a
                      href={`https://www.google.com/maps?q=${locationData.latitude},${locationData.longitude}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="absolute inset-0 flex items-end justify-center pb-2 bg-gradient-to-t from-slate-950/90 via-transparent to-transparent opacity-0 group-hover:opacity-100 transition-opacity duration-200"
                    >
                      <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-white bg-emerald-600 hover:bg-emerald-500 px-3 py-1 rounded-full shadow-md transition-colors">
                        <span>Xem trên Google Maps</span>
                        <ExternalLink size={11} />
                      </span>
                    </a>
                  </div>

                  {/* Detailed GPS Coordinates Card */}
                  <div className="grid grid-cols-2 gap-2 text-[11px] p-2 rounded-lg bg-slate-50 dark:bg-slate-900/60 border border-slate-200/60 dark:border-white/5">
                    <div className="space-y-0.5">
                      <span className="text-slate-500 text-[10px] block">Vĩ độ (Latitude)</span>
                      <span className="font-mono font-semibold text-slate-800 dark:text-slate-200">
                        {locationData.latitude.toFixed(5)}° {locationData.latitude >= 0 ? 'Bắc (N)' : 'Nam (S)'}
                      </span>
                    </div>
                    <div className="space-y-0.5">
                      <span className="text-slate-500 text-[10px] block">Kinh độ (Longitude)</span>
                      <span className="font-mono font-semibold text-slate-800 dark:text-slate-200">
                        {locationData.longitude.toFixed(5)}° {locationData.longitude >= 0 ? 'Đông (E)' : 'Tây (W)'}
                      </span>
                    </div>
                  </div>
                </div>
              ) : null}
            </div>

            {/* Footer with Coordinates */}
            <div className="pt-3.5 hairline-t flex items-center justify-between text-[11px] tabular-nums text-slate-500 dark:text-slate-400">
              <span className="flex items-center gap-1.5">
                <MapPin size={12} className={locationData?.is_configured ? "text-emerald-500" : "text-amber-500"} />
                {locationData?.is_configured ? "Tọa độ vùng trồng:" : "Trạng thái GPS:"}
              </span>
              <span className="text-slate-800 dark:text-slate-200 font-semibold font-mono">
                {locationData?.is_configured 
                  ? `${locationData.latitude?.toFixed(4)}, ${locationData.longitude?.toFixed(4)}` 
                  : 'Chưa cấu hình'}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* ── E. SECONDARY TELEMETRY: COMPACT SOIL ANALYTICS PANEL ─────────────── */}
      <section className="doppel-shell">
        <div className="doppel-core p-5">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-3.5 hairline-b mb-3.5">
            <div className="flex items-center gap-2">
              <Layers size={15} className="text-slate-500 shrink-0" />
              <h3 className="text-xs tabular-nums font-semibold text-slate-700 dark:text-slate-300">
                Phân Tích Hóa Lý Đất Canh Tác (Soil Chemistry & Nutrients)
              </h3>
            </div>
            <span className="text-[11px] text-slate-400 tabular-nums">
              Cảm biến 7-trong-1 RS485 • Độ sâu 20cm
            </span>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            {/* Nhiệt độ đất */}
            <div className="p-3 rounded-lg bg-slate-50/60 dark:bg-slate-900/40 border border-slate-200/50 dark:border-white/5 space-y-1">
              <span className="text-[11px] text-slate-500 font-medium block">Nhiệt độ đất</span>
              <div className="flex items-baseline gap-1">
                <span className="text-xl font-bold tabular-nums text-slate-900 dark:text-white tabular-nums">
                  {formatValue(current.soilTemp)}
                </span>
                <span className="text-xs text-slate-400 tabular-nums">°C</span>
              </div>
              <div className="pt-1">{renderToneBadge(getSoilTempStatus(current.soilTemp))}</div>
            </div>

            {/* pH Đất */}
            <div className="p-3 rounded-lg bg-slate-50/60 dark:bg-slate-900/40 border border-slate-200/50 dark:border-white/5 space-y-1">
              <span className="text-[11px] text-slate-500 font-medium block">Độ pH đất</span>
              <div className="flex items-baseline gap-1">
                <span className="text-xl font-bold tabular-nums text-slate-900 dark:text-white tabular-nums">
                  {formatValue(current.ph)}
                </span>
                <span className="text-xs text-slate-400 tabular-nums">pH</span>
              </div>
              <div className="pt-1">{renderToneBadge(getPhStatus(current.ph))}</div>
            </div>

            {/* Độ dẫn điện EC */}
            <div className="p-3 rounded-lg bg-slate-50/60 dark:bg-slate-900/40 border border-slate-200/50 dark:border-white/5 space-y-1">
              <span className="text-[11px] text-slate-500 font-medium block">Độ dẫn điện EC</span>
              <div className="flex items-baseline gap-1">
                <span className="text-xl font-bold tabular-nums text-slate-900 dark:text-white tabular-nums">
                  {formatValue(current.ec)}
                </span>
                <span className="text-xs text-slate-400 tabular-nums">µS/cm</span>
              </div>
              <div className="pt-1">{renderToneBadge(getEcStatus(current.ec))}</div>
            </div>

            {/* Đạm N */}
            <div className="p-3 rounded-lg bg-slate-50/60 dark:bg-slate-900/40 border border-slate-200/50 dark:border-white/5 space-y-1">
              <span className="text-[11px] text-slate-500 font-medium block">Đạm (N)</span>
              <div className="flex items-baseline gap-1">
                <span className="text-xl font-bold tabular-nums text-slate-900 dark:text-white tabular-nums">
                  {formatValue(current.n)}
                </span>
                <span className="text-xs text-slate-400 tabular-nums">mg/kg</span>
              </div>
              <div className="pt-1">{renderToneBadge(getNStatus(current.n))}</div>
            </div>

            {/* Lân P */}
            <div className="p-3 rounded-lg bg-slate-50/60 dark:bg-slate-900/40 border border-slate-200/50 dark:border-white/5 space-y-1">
              <span className="text-[11px] text-slate-500 font-medium block">Lân (P)</span>
              <div className="flex items-baseline gap-1">
                <span className="text-xl font-bold tabular-nums text-slate-900 dark:text-white tabular-nums">
                  {formatValue(current.p)}
                </span>
                <span className="text-xs text-slate-400 tabular-nums">mg/kg</span>
              </div>
              <div className="pt-1">{renderToneBadge(getPStatus(current.p))}</div>
            </div>

            {/* Kali K */}
            <div className="p-3 rounded-lg bg-slate-50/60 dark:bg-slate-900/40 border border-slate-200/50 dark:border-white/5 space-y-1">
              <span className="text-[11px] text-slate-500 font-medium block">Kali (K)</span>
              <div className="flex items-baseline gap-1">
                <span className="text-xl font-bold tabular-nums text-slate-900 dark:text-white tabular-nums">
                  {formatValue(current.k)}
                </span>
                <span className="text-xs text-slate-400 tabular-nums">mg/kg</span>
              </div>
              <div className="pt-1">{renderToneBadge(getKStatus(current.k))}</div>
            </div>
          </div>
        </div>
      </section>

      {/* ── F. HISTORICAL TRENDS & MULTI-METRIC CHART ──────────────────────── */}
      <section className="doppel-shell">
        <div className="doppel-core p-5 sm:p-6 space-y-4">
          <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-3 pb-3.5 hairline-b">
            <div>
              <h3 className="text-sm font-bold text-slate-900 dark:text-white tracking-tight">
                Diễn Biến Chuỗi Thời Gian Môi Trường
              </h3>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Lịch sử quan trắc từ ThingsBoard Cloud • Phân tích tương quan vi khí hậu & độ ẩm đất
              </p>
            </div>

            <div className="flex items-center gap-2 self-start sm:self-auto">
              {/* Metric Filter */}
              <div className="flex bg-slate-100 dark:bg-slate-800 p-0.5 rounded-md border border-slate-200/60 dark:border-white/5 text-[11px]">
                <button
                  type="button"
                  onClick={() => setSelectedChartMetric('temp_hum')}
                  className={cn(
                    "px-2.5 py-1 rounded font-medium transition-colors cursor-pointer",
                    selectedChartMetric === 'temp_hum' ? "bg-white dark:bg-slate-700 text-slate-900 dark:text-white shadow-xs" : "text-slate-500 hover:text-slate-700"
                  )}
                >
                  Nhiệt / Ẩm KK
                </button>
                <button
                  type="button"
                  onClick={() => setSelectedChartMetric('soil')}
                  className={cn(
                    "px-2.5 py-1 rounded font-medium transition-colors cursor-pointer",
                    selectedChartMetric === 'soil' ? "bg-white dark:bg-slate-700 text-slate-900 dark:text-white shadow-xs" : "text-slate-500 hover:text-slate-700"
                  )}
                >
                  Độ Ẩm Đất
                </button>
              </div>

              {/* Time Range Tabs */}
              <div className="flex bg-slate-100 dark:bg-slate-800 p-0.5 rounded-md border border-slate-200/60 dark:border-white/5 text-[11px] tabular-nums">
                {['24H', '3D', '7D'].map(tab => (
                  <button 
                    key={tab}
                    type="button"
                    onClick={() => setChartTimeRange(tab)}
                    className={cn(
                      "px-2.5 py-1 rounded font-semibold transition-colors cursor-pointer",
                      chartTimeRange === tab ? "bg-white dark:bg-slate-700 text-slate-900 dark:text-white shadow-xs" : "text-slate-500 hover:text-slate-700"
                    )}
                  >
                    {tab}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className="h-[280px] w-full pt-2">
            {chartData.length === 0 ? (
              <div className="h-full flex flex-col items-center justify-center text-slate-400 text-xs border border-dashed rounded-lg border-slate-200 dark:border-white/10 space-y-2">
                <Activity size={24} className="opacity-40 text-slate-400" />
                <span className="font-medium text-slate-600 dark:text-slate-400">Chưa có chuỗi dữ liệu trong khung thời gian {chartTimeRange}.</span>
                <span className="text-[11px] text-slate-400 max-w-sm text-center">
                  {hasStartedDevices 
                    ? 'Thiết bị đã bật, dữ liệu đang đồng bộ từ ThingsBoard Cloud...' 
                    : 'Vui lòng nhấn "Start" tại Quản lý thiết bị để bắt đầu đẩy telemetry.'}
                </span>
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <defs>
                    <linearGradient id="colorTemp" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#285A43" stopOpacity={0.25}/>
                      <stop offset="95%" stopColor="#285A43" stopOpacity={0.0}/>
                    </linearGradient>
                    <linearGradient id="colorHum" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#4A7C59" stopOpacity={0.2}/>
                      <stop offset="95%" stopColor="#4A7C59" stopOpacity={0.0}/>
                    </linearGradient>
                    <linearGradient id="colorSoil" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#1E5E48" stopOpacity={0.3}/>
                      <stop offset="95%" stopColor="#1E5E48" stopOpacity={0.0}/>
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="currentColor" className="text-slate-200/60 dark:text-white/5" vertical={false} />
                  <XAxis 
                    dataKey="time" 
                    stroke="currentColor" 
                    className="text-slate-400" 
                    tick={{ fontSize: 11, fontFamily: 'JetBrains Mono, monospace' }} 
                    tickMargin={8} 
                    axisLine={false} 
                    tickLine={false} 
                  />
                  <YAxis 
                    stroke="currentColor" 
                    className="text-slate-400" 
                    tick={{ fontSize: 11, fontFamily: 'JetBrains Mono, monospace' }} 
                    axisLine={false} 
                    tickLine={false} 
                  />
                  <Tooltip 
                    contentStyle={{ 
                      backgroundColor: 'var(--color-popover)', 
                      borderColor: 'var(--color-border)', 
                      borderRadius: '8px',
                      color: 'var(--color-popover-foreground)',
                      fontSize: '12px',
                      fontFamily: 'JetBrains Mono, monospace'
                    }} 
                    itemStyle={{ color: 'var(--color-popover-foreground)' }}
                  />
                  {selectedChartMetric !== 'soil' && (
                    <>
                      <Area type="monotone" dataKey="temp" name="Nhiệt độ (°C)" stroke="#285A43" strokeWidth={2} fillOpacity={1} fill="url(#colorTemp)" dot={false} />
                      <Area type="monotone" dataKey="hum" name="Độ ẩm KK (%)" stroke="#4A7C59" strokeWidth={1.75} fillOpacity={1} fill="url(#colorHum)" dot={false} />
                    </>
                  )}
                  {selectedChartMetric === 'soil' && (
                    <Area type="monotone" dataKey="soil" name="Độ ẩm đất (%)" stroke="#1E5E48" strokeWidth={2} fillOpacity={1} fill="url(#colorSoil)" dot={false} />
                  )}
                </AreaChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </section>
    </div>
  )}

  {/* ── DEVICE MANAGEMENT MODULE ────────────────────────────────────────── */}
  {activeMainTab === 'devices' && (
    <DeviceManagement embedded={true} farmId={farmId} onSwitchTab={handleMainTabChange} />
  )}

  {/* ── FARM ANALYTICS MODULE ───────────────────────────────────────────── */}
  {activeMainTab === 'analytics' && (
    <FarmAnalytics embedded={true} farmId={farmId} onSwitchTab={handleMainTabChange} />
  )}

  {/* ── 3D IRRIGATION DECISION SIMULATOR MODAL ───────────────────────── */}
  <Irrigation3DSimulator
    isOpen={is3DModalOpen}
    onClose={() => setIs3DModalOpen(false)}
    farmId={farmId}
    farmName={activeFarm?.name}
    initialRecommendation={recommendation}
  />

</div>
);
}