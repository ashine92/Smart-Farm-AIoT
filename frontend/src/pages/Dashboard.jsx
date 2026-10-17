import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, BarChart, Bar, Cell } from 'recharts';
import { 
  Thermometer, Droplets, Sun, Activity, AlertTriangle, Cpu, Zap, 
  Wind, CloudRain, ShieldCheck, Play, Power,
  MoreVertical, CheckCircle2, Clock, Loader2, RefreshCw, Sparkles, HeartPulse,
  Leaf, ChevronRight, Server
} from 'lucide-react';
import { cn } from '../lib/utils';
import api from '../lib/api';
import { useTelemetryWebSocket } from '../hooks/useTelemetry';
import useStore from '../store/useStore';

export default function Dashboard() {
  const navigate = useNavigate();
  const defaultFarmId = localStorage.getItem('farmId') || '';
  const username = localStorage.getItem('username') || 'Farm Manager';
  const userRole = localStorage.getItem('userRole') || 'FARMER';
  
  const [farms, setFarms] = useState([]);
  const [activeFarm, setActiveFarm] = useState(null);
  const [farmUsers, setFarmUsers] = useState([]);

  const devices = useStore(state => state.devices);
  const fetchDevices = useStore(state => state.fetchDevices);

  // Fetch farms that the user has access to
  useEffect(() => {
    api.get('/farms?limit=50')
      .then(res => {
        const farmList = res.data || [];
        setFarms(farmList);
        if (farmList.length > 0) {
          // If stored farm isn't in their accessible list, default to first one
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
  
  const [realChartData, setRealChartData] = useState([]);
  const [historyLatest, setHistoryLatest] = useState(null);

  const { liveData, isConnected, isReconnecting, lastUpdated } = useTelemetryWebSocket(farmId);
  
  const current = {
    temp: liveData?.temperature ?? historyLatest?.temperature ?? historyLatest?.sht_temp ?? null,
    hum: liveData?.humidity ?? historyLatest?.humidity ?? historyLatest?.sht_hum ?? null,
    soil: liveData?.soilMoisture ?? historyLatest?.soil_moisture ?? historyLatest?.moisture ?? null,
    ph: liveData?.ph ?? historyLatest?.ph ?? historyLatest?.pH ?? null,
    ec: liveData?.ec ?? historyLatest?.ec ?? historyLatest?.conductivity ?? null,
    n: liveData?.n ?? historyLatest?.n ?? historyLatest?.npk_n ?? historyLatest?.nitrogen ?? null,
    p: liveData?.p ?? historyLatest?.p ?? historyLatest?.npk_p ?? historyLatest?.phosphorus ?? null,
    k: liveData?.k ?? historyLatest?.k ?? historyLatest?.npk_k ?? historyLatest?.potassium ?? null,
    pump: liveData?.pump ?? historyLatest?.pump ?? null,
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

  // Agronomic threshold evaluations tailored for Pineapple (Cây Dứa MD2/Queen)
  const getTempStatus = (t) => {
    if (t == null) return { label: 'Chưa có dữ liệu', color: 'text-muted-foreground bg-slate-100 dark:bg-slate-800' };
    if (t >= 22 && t <= 32) return { label: 'Tối ưu (22-32°C)', color: 'text-success bg-success/10 border-success/20' };
    if ((t >= 18 && t < 22) || (t > 32 && t <= 35)) return { label: 'Ấm / Chú ý', color: 'text-warning bg-warning/10 border-warning/20' };
    return { label: 'Nguy hại (<18 hoặc >35°C)', color: 'text-danger bg-danger/10 border-danger/20' };
  };

  const getHumStatus = (h) => {
    if (h == null) return { label: 'Chưa có dữ liệu', color: 'text-muted-foreground bg-slate-100 dark:bg-slate-800' };
    if (h >= 60 && h <= 80) return { label: 'Tối ưu (60-80%)', color: 'text-success bg-success/10 border-success/20' };
    if ((h >= 45 && h < 60) || (h > 80 && h <= 85)) return { label: 'Trung bình', color: 'text-warning bg-warning/10 border-warning/20' };
    return { label: 'Nguy cơ thối nõn (>85%)', color: 'text-danger bg-danger/10 border-danger/20' };
  };

  const getSoilStatus = (s) => {
    if (s == null) return { label: 'Chưa có dữ liệu', color: 'text-muted-foreground bg-slate-100 dark:bg-slate-800' };
    if (s >= 50 && s <= 65) return { label: 'Độ ẩm chuẩn (50-65%)', color: 'text-success bg-success/10 border-success/20' };
    if ((s >= 35 && s < 50) || (s > 65 && s <= 75)) return { label: 'Cần tưới / Ẩm cao', color: 'text-warning bg-warning/10 border-warning/20' };
    return { label: 'Khô hạn / Ngập úng', color: 'text-danger bg-danger/10 border-danger/20' };
  };

  const getPhStatus = (ph) => {
    if (ph == null) return { label: 'Chưa có dữ liệu', color: 'text-muted-foreground bg-slate-100 dark:bg-slate-800' };
    if (ph >= 4.5 && ph <= 5.5) return { label: 'Tối ưu (4.5-5.5)', color: 'text-success bg-success/10 border-success/20' };
    if ((ph >= 4.0 && ph < 4.5) || (ph > 5.5 && ph <= 6.0)) return { label: 'Cần theo dõi', color: 'text-warning bg-warning/10 border-warning/20' };
    return { label: 'Ngoài ngưỡng (4.0-6.0)', color: 'text-danger bg-danger/10 border-danger/20' };
  };

  const getNStatus = (n) => {
    if (n == null) return { label: 'Chưa có dữ liệu', color: 'text-muted-foreground bg-slate-100 dark:bg-slate-800' };
    if (n >= 200 && n <= 400) return { label: 'Tối ưu (200-400 mg/kg)', color: 'text-success bg-success/10 border-success/20' };
    if ((n >= 150 && n < 200) || (n > 400 && n <= 500)) return { label: 'Trung bình', color: 'text-warning bg-warning/10 border-warning/20' };
    return { label: 'Ngoài ngưỡng', color: 'text-danger bg-danger/10 border-danger/20' };
  };

  const getPStatus = (p) => {
    if (p == null) return { label: 'Chưa có dữ liệu', color: 'text-muted-foreground bg-slate-100 dark:bg-slate-800' };
    if (p >= 30 && p <= 80) return { label: 'Tối ưu (30-80 mg/kg)', color: 'text-success bg-success/10 border-success/20' };
    if ((p >= 15 && p < 30) || (p > 80 && p <= 100)) return { label: 'Trung bình', color: 'text-warning bg-warning/10 border-warning/20' };
    return { label: 'Ngoài ngưỡng', color: 'text-danger bg-danger/10 border-danger/20' };
  };

   const getKStatus = (k) => {
    if (k == null) return { label: 'Chưa có dữ liệu', color: 'text-muted-foreground bg-slate-100 dark:bg-slate-800' };
    if (k >= 150 && k <= 350) return { label: 'Tối ưu (150-350 mg/kg)', color: 'text-success bg-success/10 border-success/20' };
    if ((k >= 100 && k < 150) || (k > 350 && k <= 450)) return { label: 'Trung bình', color: 'text-warning bg-warning/10 border-warning/20' };
    return { label: 'Ngoài ngưỡng', color: 'text-danger bg-danger/10 border-danger/20' };
  };

  // Each chart point is the closest available telemetry reading to its target time.
  // Older readings are used automatically when a recent target has no exact sample.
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

  const tabConfig = {
    '24H': { rangeHours: 24, intervalMs: 90 * 60 * 1000, format: (d) => `${d.getHours().toString().padStart(2,'0')}:${d.getMinutes().toString().padStart(2,'0')}` },
    '3D':  { rangeHours: 72, intervalMs: 4 * 60 * 60 * 1000, format: (d) => `${d.getDate().toString().padStart(2,'0')}/${(d.getMonth()+1).toString().padStart(2,'0')} ${d.getHours().toString().padStart(2,'0')}:00` },
    '7D':  { rangeHours: 168, intervalMs: 12 * 60 * 60 * 1000, format: (d) => `${d.getDate().toString().padStart(2,'0')}/${(d.getMonth()+1).toString().padStart(2,'0')} ${d.getHours().toString().padStart(2,'0')}:00` },
  };

  const [activeTab, setActiveTab] = useState('24H');

  const chartData = selectNearestPoints(
    realChartData,
    tabConfig[activeTab].rangeHours,
    tabConfig[activeTab].intervalMs,
    tabConfig[activeTab].format,
  );

  const alerts = useStore(state => state.activities).map(act => ({
    id: act.id,
    message: act.message,
    time: new Date(act.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    type: act.type,
    resolved: false
  }));

  const hour = new Date().getHours();
  const greeting = hour < 12 ? 'Chào buổi sáng' : hour < 18 ? 'Chào buổi chiều' : 'Chào buổi tối';

  // Fetch dữ liệu lịch sử từ FastAPI BFF — range thay đổi theo tab
  useEffect(() => {
    const fetchHistoryData = async () => {
      const cfg = tabConfig[activeTab];
      const to = new Date();
      const from = new Date(to.getTime() - cfg.rangeHours * 60 * 60 * 1000);
      try {
        const response = await api.get('/hardware/history', {
          params: { from: from.toISOString(), to: to.toISOString(), limit: 10000 },
        });
        const items = response?.data?.items || response?.items || [];
        const fmt = cfg.format;
        const formattedData = items
          .map((item) => {
            const timestamp = item.timestamp || item.recorded_at;
            const date = new Date(timestamp);
            return {
              timestamp: date.toISOString(),
              time: fmt(date),
              temp: item.temperature ?? item.temperature_avg ?? null,
              hum: item.humidity ?? item.humidity_avg ?? null,
            };
          })
          .sort((a, b) => new Date(a.timestamp) - new Date(b.timestamp));
        setRealChartData(formattedData);
        setHistoryLatest(items[0] || null);
      } catch (error) {
        console.error('Lỗi lấy lịch sử telemetry từ FastAPI:', error);
      }
    };

    fetchHistoryData();
    const refreshTimer = setInterval(fetchHistoryData, 60000);
    return () => {
      if (refreshTimer) clearInterval(refreshTimer);
    };
  }, [activeTab, farmId]);

  // Keep the newest realtime reading available for every chart range.
  useEffect(() => {
    if (liveData?.temperature == null && liveData?.humidity == null) return;
    const date = new Date(liveData.recorded_at || liveData.timestamp || Date.now());
    setRealChartData((previous) => [
      ...previous,
      {
        timestamp: date.toISOString(),
        time: `${date.getHours().toString().padStart(2, '0')}:${date.getMinutes().toString().padStart(2, '0')}`,
        temp: liveData.temperature ?? null,
        hum: liveData.humidity ?? null,
      },
    ].slice(-500));
  }, [liveData]);

  const statCards = [
    { 
      title: 'Nhiệt độ', 
      value: formatValue(current.temp, '°C'), 
      icon: Thermometer, 
      color: 'text-rose-500', 
      bg: 'bg-rose-500/10', 
      status: getTempStatus(current.temp),
      data: current.temp == null ? [] : [current.temp]
    },
    { 
      title: 'Độ ẩm không khí', 
      value: formatValue(current.hum, '%'), 
      icon: Droplets, 
      color: 'text-blue-500', 
      bg: 'bg-blue-500/10', 
      status: getHumStatus(current.hum),
      data: current.hum == null ? [] : [current.hum]
    },
    { 
      title: 'Độ ẩm giá thể / đất', 
      value: formatValue(current.soil, '%'), 
      icon: Activity, 
      color: 'text-emerald-500', 
      bg: 'bg-emerald-500/10', 
      status: getSoilStatus(current.soil),
      data: current.soil == null ? [] : [current.soil]
    },
    { 
      title: 'pH đất', 
      value: formatValue(current.ph),
      icon: Activity, 
      color: 'text-amber-500', 
      bg: 'bg-amber-500/10', 
      status: getPhStatus(current.ph),
      data: current.ph == null ? [] : [current.ph]
    },
    { 
      title: 'Nitơ (N)', 
      value: formatValue(current.n, ' mg/kg'), 
      icon: Leaf, 
      color: 'text-green-600', 
      bg: 'bg-green-600/10', 
      status: getNStatus(current.n),
      data: current.n == null ? [] : [current.n]
    },
    { 
      title: 'Phốt-pho (P)', 
      value: formatValue(current.p, ' mg/kg'), 
      icon: Leaf, 
      color: 'text-orange-500', 
      bg: 'bg-orange-500/10', 
      status: getPStatus(current.p),
      data: current.p == null ? [] : [current.p]
    },
    { 
      title: 'Kali (K)', 
      value: formatValue(current.k, ' mg/kg'), 
      icon: Leaf, 
      color: 'text-purple-500', 
      bg: 'bg-purple-500/10', 
      status: getKStatus(current.k),
      data: current.k == null ? [] : [current.k]
    },
    {
      title: 'Máy bơm',
      value: pumpIsOn == null ? '--' : (pumpIsOn ? 'Bật' : 'Tắt'),
      icon: Power,
      color: pumpIsOn ? 'text-emerald-500' : 'text-slate-400',
      bg: pumpIsOn ? 'bg-emerald-500/10' : 'bg-slate-500/10',
      status: pumpIsOn == null
        ? { label: 'Chưa có dữ liệu', color: 'text-muted-foreground bg-slate-100 dark:bg-slate-800' }
        : pumpIsOn
          ? { label: 'Đang hoạt động', color: 'text-success bg-success/10 border-success/20' }
          : { label: 'Không hoạt động', color: 'text-muted-foreground bg-slate-100 dark:bg-slate-800' },
      data: pumpIsOn == null ? [] : [pumpIsOn ? 1 : 0],
      isPump: true,
    }
  ];

  return (
    <div className="space-y-6 pb-8">
      
      {/* Header Section */}
      <motion.div 
        initial={{ opacity: 0, y: -20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ type: "spring", stiffness: 300, damping: 25 }}
        className="flex flex-col md:flex-row md:items-end justify-between gap-4"
      >
        <div className="flex-1">
          <div className="flex flex-col sm:flex-row sm:items-center gap-3 mb-1">
            <h1 className="text-3xl font-bold tracking-tight">{greeting}, {username}</h1>
            
            {(userRole === 'FARM_MANAGER' || userRole === 'ADMIN') && farms.length > 0 ? (
              <select
                value={activeFarm?.id || ''}
                onChange={(e) => {
                  const f = farms.find(x => x.id === e.target.value);
                  if (f) {
                    setActiveFarm(f);
                    localStorage.setItem('farmId', f.id);
                    window.dispatchEvent(new Event('storage')); // trigger telemetry reconnect if needed
                  }
                }}
                className="h-9 px-3 rounded-xl border-2 border-primary/20 bg-primary/5 text-primary text-sm font-bold focus:outline-none focus:ring-2 focus:ring-primary/50 cursor-pointer shadow-sm transition-all"
              >
                {farms.map(f => (
                  <option key={f.id} value={f.id}>{f.name}</option>
                ))}
              </select>
            ) : userRole === 'FARMER' ? (
              <div className="h-9 px-4 rounded-xl border-2 border-primary/20 bg-primary/5 flex items-center shadow-sm">
                <span className="text-primary text-sm font-bold">
                  📍 {activeFarm ? activeFarm.name : "Chưa được phân công Nông trại"}
                </span>
              </div>
            ) : null}
          </div>
          
          <div className="flex flex-wrap items-center gap-3 text-sm mt-2">
            <p className="text-muted-foreground">Giám sát và điều khiển nông trại thông minh thời gian thực.</p>
            
            {(userRole === 'FARM_MANAGER' || userRole === 'ADMIN') && farms.length > 0 && (
              <div className="flex gap-2">
                <span className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-xs font-semibold">
                  <span className="text-primary">{farms.length}</span> Farm quản lý
                </span>
                <a href="/app/staff" className="px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 text-xs font-semibold flex items-center gap-1 hover:bg-emerald-500/20 transition-colors">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-500"></span>
                  {farmUsers.length} Farmer tại đây
                </a>
              </div>
            )}
          </div>
        </div>

        {/* Real-time Connection Status Chip - SỬ DỤNG TRẠNG THÁI THỰC */}
        <div className="flex items-center gap-3 bg-white dark:bg-slate-900 border border-border/50 px-4 py-2 rounded-xl shadow-sm">
          {isConnected ? (
            <>
              <div className="relative flex h-3 w-3">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-500 opacity-75"></span>
                <span className="relative inline-flex rounded-full h-3 w-3 bg-emerald-500"></span>
              </div>
              <span className="text-sm font-medium">
                WebSocket: <span className="text-emerald-500 font-bold">Trực tiếp (Live)</span>
              </span>
            </>
          ) : isReconnecting ? (
            <>
              <Loader2 size={14} className="animate-spin text-amber-500" />
              <span className="text-sm font-medium text-amber-500">Đang kết nối lại...</span>
            </>
          ) : (
            <>
              <div className="relative flex h-3 w-3">
                <span className="relative inline-flex rounded-full h-3 w-3 bg-slate-400"></span>
              </div>
              <span className="text-sm font-medium text-muted-foreground">Chưa kết nối dữ liệu</span>
            </>
          )}

          {lastUpdated && (
            <span className="text-xs text-muted-foreground border-l border-border/60 pl-3">
              Cập nhật: {lastUpdated.toLocaleTimeString()}
            </span>
          )}
        </div>
      </motion.div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">        {statCards.map((stat, i) => (
          <motion.div 
            key={i} 
            initial={{ opacity: 0, y: 30 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ type: "spring", stiffness: 300, damping: 24, delay: i * 0.1 }}
            whileHover={{ y: -4, transition: { duration: 0.2 } }}
            className="glass-card p-5 flex flex-col group cursor-pointer transition-all shadow-sm"
          >
            <div className="flex justify-between items-start mb-3">
              <div className={cn("p-2.5 rounded-xl", stat.bg, stat.color)}>
                <stat.icon size={20} />
              </div>
              <span className={cn("px-2.5 py-0.5 rounded-full text-xs font-semibold border", stat.status.color)}>
                {stat.status.label}
              </span>
            </div>
            
            <div>
              <h3 className="text-2xl font-bold tracking-tight">{stat.value}</h3>
              <p className="text-muted-foreground text-sm font-medium">{stat.title}</p>
            </div>

            {stat.isPump && (
              <button
                type="button"
                onClick={togglePump}
                disabled={pumpIsOn == null || pumpCommandPending}
                className={cn(
                  'mt-4 w-full rounded-lg px-3 py-2 text-sm font-semibold transition-colors',
                  pumpIsOn
                    ? 'bg-rose-500/10 text-rose-500 hover:bg-rose-500/20'
                    : 'bg-emerald-500/10 text-emerald-500 hover:bg-emerald-500/20',
                  (pumpIsOn == null || pumpCommandPending) && 'cursor-not-allowed opacity-50'
                )}
              >
                {pumpCommandPending ? 'Đang gửi lệnh...' : (pumpIsOn ? 'Tắt máy bơm' : 'Bật máy bơm')}
              </button>
            )}

            {/* Mini Sparkline Chart */}
            <div className={cn("h-10 w-full", stat.isPump ? "mt-3" : "mt-4")}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={stat.data.map(val => ({ value: val }))}>
                  <Bar dataKey="value" radius={[2, 2, 0, 0]}>
                    {stat.data.map((_, index) => (
                      <Cell 
                        key={`cell-${index}`} 
                        className={cn(stat.color, index === stat.data.length - 1 ? "opacity-100" : "opacity-30")} 
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </motion.div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column (Spans 2) */}
        <div className="lg:col-span-2 space-y-6">
          
          {/* AI Decision & Crop Health Insight Card */}
          <motion.div 
            initial={{ opacity: 0, scale: 0.98 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ delay: 0.3 }}
            className="relative overflow-hidden glass-card p-6 border-primary/20 bg-gradient-to-r from-primary/10 via-primary/5 to-transparent"
          >
            <div className="absolute top-0 right-0 p-4 opacity-10 text-primary">
              <Zap size={120} />
            </div>
            <div className="relative z-10 flex flex-col sm:flex-row gap-4 items-start sm:items-center justify-between">
              <div className="flex gap-4">
                <div className="w-12 h-12 rounded-2xl bg-primary/20 flex items-center justify-center text-primary flex-shrink-0 shadow-inner">
                  <Sparkles size={24} />
                </div>
                <div>
                  <h3 className="text-lg font-bold text-foreground flex items-center gap-2">
                    Khuyến nghị từ Farm AI
                    <span className="px-2.5 py-0.5 rounded-full bg-emerald-500/20 text-emerald-600 dark:text-emerald-400 text-[11px] font-bold uppercase tracking-wider">
                      Sinh trưởng tốt
                    </span>
                  </h3>
                  <p className="text-muted-foreground text-sm mt-1">
                    Chưa có đủ dữ liệu cảm biến để tạo khuyến nghị.
                  </p>
                </div>
              </div>
              <motion.button 
                whileHover={{ scale: 1.02 }} 
                whileTap={{ scale: 0.96 }}
                className="flex-shrink-0 bg-primary hover:bg-primary-hover text-primary-foreground px-5 py-2.5 rounded-xl text-sm font-semibold shadow-primary transition-all flex items-center justify-center gap-2 w-full sm:w-auto mt-3 sm:mt-0"
              >
                <Play size={16} /> Chạy kịch bản tưới
              </motion.button>
            </div>
          </motion.div>

          {/* Environmental Chart */}
          <motion.div 
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.4 }}
            className="glass-card p-6"
          >
            <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center mb-6 gap-4">
              <div>
                <h3 className="text-lg font-bold">Diễn biến Môi trường</h3>
                <p className="text-xs text-muted-foreground mt-0.5">Biểu đồ nhiệt độ và độ ẩm thời gian thực</p>
              </div>
              <div className="flex bg-slate-100 dark:bg-slate-800/50 p-1 rounded-lg border border-border/50 overflow-x-auto whitespace-nowrap scrollbar-hide max-w-full">
                {['24H', '3D', '7D'].map(tab => (
                  <button 
                    key={tab}
                    onClick={() => setActiveTab(tab)}
                    className={cn(
                      "px-3 py-1.5 rounded-md text-xs font-semibold transition-all",
                      activeTab === tab ? "bg-white dark:bg-slate-700 shadow-sm text-foreground" : "text-muted-foreground hover:text-foreground"
                    )}
                  >
                    {tab}
                  </button>
                ))}
              </div>
            </div>
            <div className="h-[300px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData} margin={{ top: 10, right: 0, left: -20, bottom: 0 }}>
                  <defs>
                    <linearGradient id="colorTemp" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#10B981" stopOpacity={0.3}/>
                      <stop offset="95%" stopColor="#10B981" stopOpacity={0}/>
                    </linearGradient>
                    <linearGradient id="colorHum" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#3B82F6" stopOpacity={0.3}/>
                      <stop offset="95%" stopColor="#3B82F6" stopOpacity={0}/>
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                  <XAxis dataKey="time" stroke="hsl(var(--muted-foreground))" tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 12 }} tickMargin={10} axisLine={false} tickLine={false} />
                  <YAxis stroke="hsl(var(--muted-foreground))" tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 12 }} axisLine={false} tickLine={false} />
                  <Tooltip 
                    contentStyle={{ backgroundColor: 'hsl(var(--card))', border: '1px solid hsl(var(--border))', borderRadius: '12px', boxShadow: 'var(--shadow-soft)' }} 
                    itemStyle={{ color: 'hsl(var(--foreground))', fontWeight: 600 }}
                    labelStyle={{ color: 'hsl(var(--muted-foreground))', marginBottom: '4px' }}
                  />
                  <Area type="natural" dataKey="temp" name="Nhiệt độ (°C)" stroke="#10B981" strokeWidth={3} fillOpacity={1} fill="url(#colorTemp)" dot={false} />
                  <Area type="natural" dataKey="hum" name="Độ ẩm (%)" stroke="#3B82F6" strokeWidth={3} fillOpacity={1} fill="url(#colorHum)" dot={false} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </motion.div>

          {/* Devices Grid */}
          <motion.div 
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.5 }}
            className="glass-card p-6"
          >
            <div className="flex justify-between items-center mb-6">
              <h3 className="text-lg font-bold">Thiết bị Trạm IoT</h3>
              <button 
                onClick={() => navigate('/app/devices')}
                className="text-sm font-medium text-primary hover:text-primary-hover transition-colors flex items-center gap-1 cursor-pointer"
              >
                Xem tất cả <ChevronRight size={16} />
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {devices.length === 0 ? (
                <div className="col-span-2 text-center text-sm text-muted-foreground py-8 border border-dashed rounded-xl border-border/50">Không có thiết bị nào.</div>
              ) : (
                devices.map(device => (
                  <div key={device.id} className="p-4 rounded-xl border border-border/50 bg-slate-50/50 dark:bg-white/5 hover:bg-slate-100 dark:hover:bg-white/10 transition-colors group cursor-pointer active:scale-[0.98]">
                    <div className="flex justify-between items-start mb-3">
                      <div className="flex items-center gap-3">
                        <div className={cn(
                          "p-2 rounded-lg",
                          device.status === 'online' ? "bg-primary/10 text-primary" : "bg-muted text-muted-foreground"
                        )}>
                          {device.device_type === 'pump' || device.device_type === 'relay' ? <Zap size={18} /> : 
                           device.device_type === 'sensor' ? <Thermometer size={18} /> : <Cpu size={18} />}
                        </div>
                        <div>
                          <p className="font-semibold text-sm truncate max-w-[140px]" title={device.name}>{device.name}</p>
                          <p className="text-xs text-muted-foreground flex items-center gap-1 mt-0.5">
                            <span className={cn("w-1.5 h-1.5 rounded-full", device.status === 'online' ? "bg-emerald-500" : "bg-muted-foreground")} />
                            {device.status === 'online' ? 'Trực tuyến' : 'Ngoại tuyến'}
                          </p>
                        </div>
                      </div>
                      {/* Toggle */}
                      <div className={cn(
                        "w-10 h-6 rounded-full p-1 cursor-pointer transition-colors relative shadow-inner",
                        device.is_active ? "bg-primary" : "bg-slate-300 dark:bg-slate-700"
                      )}>
                        <div className={cn(
                          "w-4 h-4 rounded-full bg-white shadow-sm transition-transform absolute top-1",
                          device.is_active ? "translate-x-4" : "translate-x-0"
                        )} />
                      </div>
                    </div>
                    <div className="flex gap-4 text-xs text-muted-foreground mt-4 pt-4 border-t border-border/50">
                      <div className="flex items-center gap-1"><Server size={12} /> Modbus ID: {device.modbus_slave_id || 'N/A'}</div>
                    </div>
                  </div>
                ))
              )}
            </div>
          </motion.div>
        </div>

        {/* Right Column (Spans 1) */}
        <div className="space-y-6">
          
          {/* Weather Widget */}
          <motion.div 
            initial={{ opacity: 0, x: 20 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.3 }}
            className="glass-card p-6 overflow-hidden relative"
          >
            <div className="absolute top-0 right-0 w-32 h-32 bg-amber-500/20 rounded-full blur-[50px] -translate-y-1/2 translate-x-1/2" />
            
            <div className="flex justify-between items-start mb-6 relative z-10">
              <div>
                <h3 className="text-lg font-bold">Thời tiết Hiện tại</h3>
                <p className="text-sm text-muted-foreground">Đà Lạt, Lâm Đồng</p>
              </div>
              <Sun size={28} className="text-amber-500" />
            </div>
            <div className="relative z-10">
              <div className="flex items-end gap-2 mb-6">
                <span className="text-5xl font-black tracking-tighter">--</span>
                <span className="text-lg font-bold text-muted-foreground pb-1">Chưa có dữ liệu</span>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div className="bg-white/50 dark:bg-slate-800/50 p-3 rounded-xl border border-border/50">
                  <div className="flex items-center gap-2 text-muted-foreground mb-1"><CloudRain size={14} /> <span className="text-xs font-semibold">Khả năng mưa</span></div>
                  <div className="font-bold">--</div>
                </div>
                <div className="bg-white/50 dark:bg-slate-800/50 p-3 rounded-xl border border-border/50">
                  <div className="flex items-center gap-2 text-muted-foreground mb-1"><Wind size={14} /> <span className="text-xs font-semibold">Tốc độ gió</span></div>
                  <div className="font-bold">--</div>
                </div>
                <div className="bg-white/50 dark:bg-slate-800/50 p-3 rounded-xl border border-border/50">
                  <div className="flex items-center gap-2 text-muted-foreground mb-1"><Sun size={14} /> <span className="text-xs font-semibold">Chỉ số UV</span></div>
                  <div className="font-bold">--</div>
                </div>
                <div className="bg-white/50 dark:bg-slate-800/50 p-3 rounded-xl border border-border/50">
                  <div className="flex items-center gap-2 text-muted-foreground mb-1"><Droplets size={14} /> <span className="text-xs font-semibold">Độ ẩm</span></div>
                  <div className="font-bold">{current.hum == null ? '--' : `${Number(current.hum).toFixed(0)}%`}</div>
                </div>
              </div>
            </div>
          </motion.div>

          {/* Alerts Timeline */}
          <motion.div 
            initial={{ opacity: 0, x: 20 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.5 }}
            className="glass-card p-6"
          >
            <div className="flex justify-between items-center mb-6">
              <h3 className="text-lg font-bold">Nhật ký & Cảnh báo</h3>
              <button className="p-1 text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 rounded-md">
                <MoreVertical size={16} />
              </button>
            </div>
            <div className="space-y-4">
              {alerts.length === 0 ? (
                 <div className="text-center text-sm text-muted-foreground py-4">Không có cảnh báo mới. Mọi chỉ số đều an toàn.</div>
              ) : (
                alerts.map(alert => (
                  <div key={alert.id} className="flex gap-4 relative">
                    <div className="flex flex-col items-center">
                      <div className={cn(
                        "w-8 h-8 rounded-full flex items-center justify-center z-10 ring-4 ring-white dark:ring-slate-900 shadow-sm",
                        alert.type === 'danger' && "bg-danger/20 text-danger",
                        alert.type === 'warning' && "bg-warning/20 text-warning",
                        alert.type === 'success' && "bg-success/20 text-success"
                      )}>
                        {alert.type === 'success' ? <CheckCircle2 size={14} /> : <AlertTriangle size={14} />}
                      </div>
                      <div className="w-px h-full bg-border absolute top-8 left-4 -z-0"></div>
                    </div>
                    <div className="pb-4">
                      <p className={cn("text-sm font-semibold", alert.resolved ? "text-muted-foreground line-through" : "text-foreground")}>
                        {alert.message}
                      </p>
                      <p className="text-xs text-muted-foreground mt-1 flex items-center gap-1">
                        <Clock size={10} /> {alert.time}
                      </p>
                    </div>
                  </div>
                ))
              )}
            </div>
          </motion.div>

        </div>
      </div>
    </div>
  );
}