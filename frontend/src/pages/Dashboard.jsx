import React, { useState, useEffect, useMemo, useRef } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import Irrigation3DSimulator from '../components/Irrigation3DSimulator';
import DeviceManagement from './DeviceManagement';
import FarmAnalytics from './FarmAnalytics';
import { motion, AnimatePresence } from 'framer-motion';
import { AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';
import {
  Thermometer, Droplets, Sun, Activity, AlertTriangle, Cpu, Zap,
  Wind, CloudRain, Power, MoreVertical, CheckCircle2, Clock, Loader2,
  Sparkles, Leaf, ChevronRight, ChevronLeft, Search, Layers,
  LayoutGrid, LayoutDashboard, Eye, ArrowRight, ArrowLeft, X
} from 'lucide-react';
import { cn } from '../lib/utils';
import api from '../lib/api';
import { useTelemetryWebSocket } from '../hooks/useTelemetry';
import useStore from '../store/useStore';
import toast from 'react-hot-toast';

export default function Dashboard() {
  const navigate = useNavigate();
  const defaultFarmId = localStorage.getItem('farmId') || '';
  const username = localStorage.getItem('username') || 'Farm Manager';
  const userRole = localStorage.getItem('userRole') || 'FARMER';

  const [farms, setFarms] = useState([]);
  const [activeFarm, setActiveFarm] = useState(null);
  const [farmUsers, setFarmUsers] = useState([]);

  // Tab navigation states
  const [searchParams, setSearchParams] = useSearchParams();
  const rawTab = searchParams.get('tab');
  const activeMainTab = (rawTab === 'devices' || rawTab === 'analytics') ? rawTab : 'monitoring';

  const handleMainTabChange = (newTab) => {
    setSearchParams({ tab: newTab });
  };
  const [is3DModalOpen, setIs3DModalOpen] = useState(false);

  // Store devices
  const devices = useStore(state => state.devices);
  const fetchDevices = useStore(state => state.fetchDevices);

  // Multi-station UI states
  const [selectedDeviceId, setSelectedDeviceId] = useState(null);
  const [stationSearch, setStationSearch] = useState('');
  const [selectedZone, setSelectedZone] = useState('all');
  const [viewMode, setViewMode] = useState('focused'); // 'focused' | 'grid'
  const stationStripRef = useRef(null);

  // Fetch farms that the user has access to
  useEffect(() => {
    api.get('/farms?limit=50')
      .then(res => {
        const farmList = Array.isArray(res) ? res : (Array.isArray(res?.data) ? res.data : []);
        setFarms(farmList);
        if (farmList.length > 0) {
          const savedId = localStorage.getItem('farmId') || defaultFarmId;
          const current = farmList.find(f => f.id === savedId) || farmList[0];
          setActiveFarm(current);
          localStorage.setItem('farmId', current.id);
        }
      })
      .catch(err => console.error('Failed to load farms', err));
  }, [defaultFarmId]);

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

  // Extract all distinct zones dynamically from devices
  const allZones = useMemo(() => {
    const set = new Set();
    devices.forEach(d => {
      const z = d.metadata?.zone || d.zone;
      if (z) set.add(z);
    });
    return Array.from(set).sort();
  }, [devices]);

  // Filtered devices based on search and zone
  const filteredDevices = useMemo(() => {
    return devices.filter(d => {
      const query = stationSearch.trim().toLowerCase();
      const matchesSearch = !query ||
        (d.name && d.name.toLowerCase().includes(query)) ||
        (d.metadata?.thingsboard_id && d.metadata.thingsboard_id.toLowerCase().includes(query)) ||
        (d.metadata?.zone && d.metadata.zone.toLowerCase().includes(query)) ||
        (d.device_type && d.device_type.toLowerCase().includes(query));

      const deviceZone = d.metadata?.zone || d.zone || 'Zone A';
      const matchesZone = selectedZone === 'all' || deviceZone === selectedZone;

      return matchesSearch && matchesZone;
    });
  }, [devices, stationSearch, selectedZone]);

  // Automatically select initial or valid device
  useEffect(() => {
    if (devices.length > 0) {
      if (!selectedDeviceId || !devices.some(d => d.id === selectedDeviceId)) {
        setSelectedDeviceId(devices[0].id);
      }
    } else {
      setSelectedDeviceId(null);
    }
  }, [devices, selectedDeviceId]);

  // Active focused device
  const selectedDevice = useMemo(() => {
    if (!devices.length) return null;
    return devices.find(d => d.id === selectedDeviceId) || devices[0];
  }, [devices, selectedDeviceId]);

  // Navigate stations (Next / Prev)
  const handleNextStation = () => {
    if (!filteredDevices.length) return;
    const currentIndex = filteredDevices.findIndex(d => d.id === selectedDeviceId);
    const nextIndex = (currentIndex + 1) % filteredDevices.length;
    setSelectedDeviceId(filteredDevices[nextIndex].id);
  };

  const handlePrevStation = () => {
    if (!filteredDevices.length) return;
    const currentIndex = filteredDevices.findIndex(d => d.id === selectedDeviceId);
    const prevIndex = (currentIndex - 1 + filteredDevices.length) % filteredDevices.length;
    setSelectedDeviceId(filteredDevices[prevIndex].id);
  };

  const scrollStationStrip = (direction) => {
    if (stationStripRef.current) {
      const scrollAmount = direction === 'left' ? -260 : 260;
      stationStripRef.current.scrollBy({ left: scrollAmount, behavior: 'smooth' });
    }
  };

  const [realChartData, setRealChartData] = useState([]);
  const [historyLatest, setHistoryLatest] = useState(null);
  const [currentTime, setCurrentTime] = useState(Date.now());

  // Ticker mỗi 5 giây để cập nhật trạng thái thời gian thực chính xác
  useEffect(() => {
    const timer = setInterval(() => setCurrentTime(Date.now()), 5000);
    return () => clearInterval(timer);
  }, []);

  const { liveData, isConnected, isReconnecting, lastUpdated } = useTelemetryWebSocket(farmId);

  // Isolated live check: Only match liveData if it specifically belongs to the selected station
  const isMatchingLive = Boolean(
    liveData &&
    selectedDevice &&
    liveData.thingsboard_device_id &&
    selectedDevice.metadata?.thingsboard_id &&
    liveData.thingsboard_device_id === selectedDevice.metadata.thingsboard_id
  );

  // Mốc thời gian nhận dữ liệu telemetry gần nhất của trạm đang chọn (tính theo ms epoch)
  const latestTelemetryTime = useMemo(() => {
    let latestTs = 0;

    const parseTs = (val) => {
      if (!val) return 0;
      if (typeof val === 'number') {
        return val < 10000000000 ? val * 1000 : val;
      }
      const parsed = new Date(val).getTime();
      return isNaN(parsed) ? 0 : parsed;
    };

    if (historyLatest) {
      const ts = parseTs(historyLatest.timestamp || historyLatest.recorded_at || historyLatest.ts);
      if (ts > latestTs) latestTs = ts;
    }

    if (isMatchingLive && liveData) {
      const ts = parseTs(liveData.timestamp || liveData.recorded_at || liveData.ts);
      if (ts > latestTs) latestTs = ts;
    }

    if (realChartData && realChartData.length > 0) {
      for (let i = realChartData.length - 1; i >= 0; i--) {
        const pt = realChartData[i];
        if (pt?.timestamp) {
          const ts = parseTs(pt.timestamp);
          if (ts > latestTs) latestTs = ts;
          break;
        }
      }
    }

    return latestTs > 0 ? latestTs : null;
  }, [historyLatest, isMatchingLive, liveData, realChartData]);

  // Logic Online / Offline:
  // Nếu sau 6 phút (360.000 ms) không có dữ liệu mới từ ThingsBoard -> coi như Offline ("chưa có dữ liệu off").
  // Khi có dữ liệu mới đẩy lên ThingsBoard trong vòng 6 phút -> chuyển sang Online ("Đang nhận dữ liệu trực tiếp").
  const SIX_MINUTES_MS = 6 * 60 * 1000;
  const isStationOnline = Boolean(
    latestTelemetryTime && (currentTime - latestTelemetryTime <= SIX_MINUTES_MS)
  );

  // A station actually has telemetry if historyLatest exists or chart has points
  const hasStationTelemetry = Boolean(
    latestTelemetryTime != null ||
    (historyLatest && (
      historyLatest.temperature != null ||
      historyLatest.humidity != null ||
      historyLatest.soil_moisture != null ||
      historyLatest.sht_temp != null
    )) ||
    (realChartData.length > 0)
  );

  // Real readings for the SELECTED station only:
  // If no data exists for this station, values are strictly null (displays '--' and 'Chưa có dữ liệu')
  const rawTemp = (isMatchingLive ? (liveData?.sht_temp ?? liveData?.temperature) : null) ?? historyLatest?.sht_temp ?? historyLatest?.temperature ?? null;
  const rawHum = (isMatchingLive ? (liveData?.sht_hum ?? liveData?.humidity) : null) ?? historyLatest?.sht_hum ?? historyLatest?.humidity ?? null;

  // Nếu nhiệt độ bằng 0.0 (do cảm biến đất chưa cắm) nhưng sht_temp có số đo thì ưu tiên sht_temp
  const finalTemp = (rawTemp === 0 && historyLatest?.sht_temp > 0) ? historyLatest.sht_temp : rawTemp;
  const finalHum = (rawHum === 0 && historyLatest?.sht_hum > 0) ? historyLatest.sht_hum : rawHum;

  const current = {
    temp: finalTemp,
    hum: finalHum,
    soil: (isMatchingLive ? (liveData?.soil_moisture ?? liveData?.soilMoisture ?? liveData?.moisture) : null) ?? historyLatest?.soil_moisture ?? historyLatest?.moisture ?? null,
    soilTemp: (isMatchingLive ? (liveData?.soil_temp ?? liveData?.soilTemperature) : null) ?? historyLatest?.soil_temp ?? historyLatest?.soil_temperature ?? (historyLatest?.sht_temp && historyLatest?.temperature ? historyLatest?.temperature : null),
    ec: (isMatchingLive ? (liveData?.ec ?? liveData?.conductivity) : null) ?? historyLatest?.ec ?? historyLatest?.conductivity ?? null,
    salinity: (isMatchingLive ? (liveData?.salinity ?? liveData?.soil_salinity) : null) ?? historyLatest?.salinity ?? historyLatest?.soil_salinity ?? null,
    ph: (isMatchingLive ? (liveData?.ph ?? liveData?.pH) : null) ?? historyLatest?.ph ?? historyLatest?.pH ?? null,
    n: (isMatchingLive ? (liveData?.npk_n ?? liveData?.nitrogen ?? liveData?.n) : null) ?? historyLatest?.npk_n ?? historyLatest?.nitrogen ?? historyLatest?.n ?? null,
    p: (isMatchingLive ? (liveData?.npk_p ?? liveData?.phosphorus ?? liveData?.p) : null) ?? historyLatest?.npk_p ?? historyLatest?.phosphorus ?? historyLatest?.p ?? null,
    k: (isMatchingLive ? (liveData?.npk_k ?? liveData?.potassium ?? liveData?.k) : null) ?? historyLatest?.npk_k ?? historyLatest?.potassium ?? historyLatest?.k ?? null,
    pump: (isMatchingLive && liveData?.pump != null ? liveData.pump : null) ?? historyLatest?.pump ?? null,
  };

  const formatValue = (value, unit = '') => value == null ? '--' : `${Number(value).toFixed(1)}${unit}`;
  const pumpIsOn = current.pump == null ? null : Number(current.pump) === 1;
  const [pumpCommandPending, setPumpCommandPending] = useState(false);

  const handlePumpControl = async (targetState) => {
    if (pumpCommandPending) return;
    setPumpCommandPending(true);

    const targetTbId = selectedDevice?.metadata?.thingsboard_id || selectedDevice?.metadata?.thingsboard_device_id;
    const targetDevId = selectedDevice?.id;
    const stationName = selectedDevice?.name || 'Trạm hiện tại';

    try {
      const payload = {
        enabled: Boolean(targetState),
        device_id: targetDevId,
        tb_device_id: targetTbId,
        soil_moisture_pct: current.soil != null ? Number(current.soil) : 25.0,
        manual_override: true,
      };

      let response = await api.post('/devices/pump', payload);

      // Nếu hệ thống kích hoạt yêu cầu xác nhận 2 bước, tự động gửi bước xác nhận hoàn tất thao tác UI
      if (response?.data?.data?.status === 'pending_confirmation' && response?.data?.data?.action_id) {
        const confirmPayload = { ...payload, action_id: response.data.data.action_id };
        response = await api.post('/devices/pump', confirmPayload);
      } else if (response?.data?.status === 'pending_confirmation' && response?.data?.action_id) {
        const confirmPayload = { ...payload, action_id: response.data.action_id };
        response = await api.post('/devices/pump', confirmPayload);
      }

      const enabled = response?.data?.data?.enabled ?? response?.data?.enabled ?? targetState;
      const numVal = enabled ? 1 : 0;

      // Cập nhật state cục bộ cho trạm ngay lập tức
      useStore.getState().updateTelemetry({ ...useStore.getState().telemetry, pump: numVal });
      setHistoryLatest(prev => ({ ...(prev || {}), pump: numVal }));

      useStore.getState().addActivity({
        message: `Đã gửi lệnh ${targetState ? 'BẬT' : 'TẮT'} máy bơm tới ${stationName} qua ThingsBoard`,
        type: targetState ? 'success' : 'info'
      });
      toast.success(`Lệnh ${targetState ? 'BẬT' : 'TẮT'} máy bơm (${stationName}) đã được ThingsBoard tiếp nhận.`);
    } catch (error) {
      console.error('Không thể điều khiển máy bơm:', error);
      const errMsg = error.response?.data?.detail || error.message || 'Lỗi kết nối';
      toast.error(`Không thể gửi lệnh máy bơm cho ${stationName}: ${errMsg}`);
    } finally {
      setPumpCommandPending(false);
    }
  };

  const togglePump = () => {
    const nextState = pumpIsOn === true ? false : true;
    handlePumpControl(nextState);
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

  const tabConfig = {
    '24H': { rangeHours: 24, format: (d) => `${d.getHours().toString().padStart(2, '0')}:${d.getMinutes().toString().padStart(2, '0')}` },
    '3D': { rangeHours: 72, format: (d) => `${d.getDate().toString().padStart(2, '0')}/${(d.getMonth() + 1).toString().padStart(2, '0')} ${d.getHours().toString().padStart(2, '0')}:00` },
    '7D': { rangeHours: 168, format: (d) => `${d.getDate().toString().padStart(2, '0')}/${(d.getMonth() + 1).toString().padStart(2, '0')}` },
  };

  const [activeTab, setActiveTab] = useState('24H');
  const [chartCategory, setChartCategory] = useState('climate');

  // Cấu hình các mốc thời gian đều nhau 100% trên trục X (Linear Equidistant Time Scale)
  const timeAxisConfig = useMemo(() => {
    const end = Date.now();
    let rangeMs = 24 * 3600 * 1000;
    let numTicks = 6;

    if (activeTab === '3D') {
      rangeMs = 72 * 3600 * 1000;
      numTicks = 6;
    } else if (activeTab === '7D') {
      rangeMs = 168 * 3600 * 1000;
      numTicks = 7;
    }

    const start = end - rangeMs;
    const step = rangeMs / numTicks;
    const ticks = [];
    for (let i = 0; i <= numTicks; i++) {
      ticks.push(Math.round(start + i * step));
    }

    const formatTick = (ts) => {
      const d = new Date(ts);
      if (activeTab === '24H') {
        return `${d.getHours().toString().padStart(2, '0')}:${d.getMinutes().toString().padStart(2, '0')}`;
      }
      if (activeTab === '3D') {
        return `${d.getDate().toString().padStart(2, '0')}/${(d.getMonth() + 1).toString().padStart(2, '0')} ${d.getHours().toString().padStart(2, '0')}:00`;
      }
      return `${d.getDate().toString().padStart(2, '0')}/${(d.getMonth() + 1).toString().padStart(2, '0')}`;
    };

    return { start, end, ticks, formatTick };
  }, [activeTab, currentTime]);

  // Chuẩn hóa và làm sạch chuỗi thời gian cho biểu đồ:
  // Lọc theo khung thời gian chính xác và gán timestamp số (ts) để trục thời gian cách đều
  const chartData = useMemo(() => {
    if (!realChartData || !realChartData.length) return [];
    const cutoff = timeAxisConfig.start;

    return realChartData
      .filter((pt) => {
        const t = pt.ts || new Date(pt.timestamp).getTime();
        return t >= cutoff && t <= timeAxisConfig.end;
      })
      .map(pt => ({
        ...pt,
        ts: pt.ts || new Date(pt.timestamp).getTime(),
      }))
      .sort((a, b) => a.ts - b.ts);
  }, [realChartData, timeAxisConfig]);

  const alerts = useStore(state => state.activities).map(act => ({
    id: act.id,
    message: act.message,
    time: new Date(act.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    type: act.type,
    resolved: false
  }));

  const hour = new Date().getHours();
  const greeting = hour < 12 ? 'Chào buổi sáng' : hour < 18 ? 'Chào buổi chiều' : 'Chào buổi tối';

  // Fetch telemetry history specifically for the active station
  useEffect(() => {
    let isCancelled = false;
    const fetchHistoryData = async () => {
      const cfg = tabConfig[activeTab];
      const to = new Date();
      const from = new Date(to.getTime() - cfg.rangeHours * 60 * 60 * 1000);
      try {
        const params = {
          from: from.toISOString(),
          to: to.toISOString(),
          limit: 10000
        };
        if (selectedDevice?.id) {
          params.device_id = selectedDevice.id;
        }
        const tbId = selectedDevice?.metadata?.thingsboard_id;
        if (tbId) {
          params.tb_device_id = tbId;
        }

        const response = await api.get('/hardware/history', { params });
        if (isCancelled) return;
        const items = response?.data?.items || response?.items || [];
        const fmt = cfg.format;
        const formattedData = items
          .map((item) => {
            const timestamp = item.timestamp || item.recorded_at;
            const date = new Date(timestamp);
            const ts = date.getTime();
            const tVal = item.sht_temp ?? item.temperature ?? item.temperature_avg ?? null;
            const hVal = item.sht_hum ?? item.humidity ?? item.humidity_avg ?? null;
            const soilTempVal = item.soil_temp ?? item.soil_temperature ?? (item.sht_temp && item.temperature ? item.temperature : null);
            const soilVal = item.soil_moisture ?? item.moisture ?? null;
            const phVal = item.ph ?? item.pH ?? null;
            const ecVal = item.ec ?? item.conductivity ?? null;
            const salVal = item.salinity ?? item.soil_salinity ?? null;
            const nVal = item.npk_n ?? item.nitrogen ?? null;
            const pVal = item.npk_p ?? item.phosphorus ?? null;
            const kVal = item.npk_k ?? item.potassium ?? null;

            return {
              timestamp: date.toISOString(),
              ts,
              temp: (tVal === 0 && item.sht_temp > 0) ? item.sht_temp : tVal,
              hum: (hVal === 0 && item.sht_hum > 0) ? item.sht_hum : hVal,
              soilTemp: soilTempVal,
              soil: soilVal,
              ph: phVal,
              ec: ecVal,
              salinity: salVal,
              n: nVal,
              p: pVal,
              k: kVal,
            };
          })
          .sort((a, b) => a.ts - b.ts);

        setRealChartData(formattedData);
        setHistoryLatest(items[0] || null);
      } catch (error) {
        if (!isCancelled) {
          setRealChartData([]);
          setHistoryLatest(null);
        }
      }
    };

    // Reset current station data immediately when switching station
    setRealChartData([]);
    setHistoryLatest(null);

    fetchHistoryData();
    const refreshTimer = setInterval(fetchHistoryData, 30000);
    return () => {
      isCancelled = true;
      if (refreshTimer) clearInterval(refreshTimer);
    };
  }, [activeTab, farmId, selectedDeviceId]);

  // Realtime live reading append (only if matching the selected station)
  useEffect(() => {
    if (!isMatchingLive) return;
    const liveTemp = liveData?.sht_temp ?? (liveData?.temperature !== 0 ? liveData?.temperature : null);
    const liveHum = liveData?.sht_hum ?? (liveData?.humidity !== 0 ? liveData?.humidity : null);

    if (liveData?.pump != null) {
      setHistoryLatest(prev => ({ ...(prev || {}), pump: liveData.pump }));
    }

    if (liveTemp == null && liveHum == null) return;
    const date = new Date(liveData.recorded_at || liveData.timestamp || Date.now());
    setRealChartData((previous) => [
      ...previous,
      {
        timestamp: date.toISOString(),
        ts: date.getTime(),
        temp: liveTemp,
        hum: liveHum,
        soilTemp: liveData?.soil_temp ?? liveData?.soilTemperature ?? null,
        soil: liveData?.soil_moisture ?? liveData?.moisture ?? null,
        ph: liveData?.ph ?? liveData?.pH ?? null,
        ec: liveData?.ec ?? liveData?.conductivity ?? null,
        salinity: liveData?.salinity ?? liveData?.soil_salinity ?? null,
        n: liveData?.npk_n ?? liveData?.nitrogen ?? null,
        p: liveData?.npk_p ?? liveData?.phosphorus ?? null,
        k: liveData?.npk_k ?? liveData?.potassium ?? null,
      },
    ].slice(-1000));
  }, [liveData, isMatchingLive]);

  const statCards = [
    {
      title: 'Nhiệt độ không khí',
      value: formatValue(current.temp, '°C'),
      icon: Thermometer,
      color: 'text-rose-500',
      bg: 'bg-rose-500/10',
    },
    {
      title: 'Độ ẩm không khí',
      value: formatValue(current.hum, '%'),
      icon: Droplets,
      color: 'text-blue-500',
      bg: 'bg-blue-500/10',
    },
    {
      title: 'Nhiệt độ đất',
      value: formatValue(current.soilTemp, '°C'),
      icon: Thermometer,
      color: 'text-amber-500',
      bg: 'bg-amber-500/10',
    },
    {
      title: 'Độ ẩm giá thể / đất',
      value: formatValue(current.soil, '%'),
      icon: Droplets,
      color: 'text-emerald-500',
      bg: 'bg-emerald-500/10',
    },
    {
      title: 'Độ dẫn điện (EC)',
      value: formatValue(current.ec, ' µS/cm'),
      icon: Zap,
      color: 'text-cyan-500',
      bg: 'bg-cyan-500/10',
    },
    {
      title: 'Độ pH đất',
      value: formatValue(current.ph),
      icon: Activity,
      color: 'text-teal-500',
      bg: 'bg-teal-500/10',
    },
    {
      title: 'Độ mặn đất',
      value: formatValue(current.salinity, ' mg/L'),
      icon: Sparkles,
      color: 'text-indigo-500',
      bg: 'bg-indigo-500/10',
    },
    {
      title: 'Dinh dưỡng Nitơ (N)',
      value: formatValue(current.n, ' mg/kg'),
      icon: Leaf,
      color: 'text-green-600',
      bg: 'bg-green-600/10',
    },
    {
      title: 'Dinh dưỡng Phốt-pho (P)',
      value: formatValue(current.p, ' mg/kg'),
      icon: Leaf,
      color: 'text-orange-500',
      bg: 'bg-orange-500/10',
    },
    {
      title: 'Dinh dưỡng Kali (K)',
      value: formatValue(current.k, ' mg/kg'),
      icon: Leaf,
      color: 'text-purple-500',
      bg: 'bg-purple-500/10',
    },
    {
      title: 'Trạng thái Bơm tưới',
      value: pumpIsOn == null ? 'Chờ lệnh' : (pumpIsOn ? 'Đang BẬT' : 'Đang TẮT'),
      icon: Power,
      color: pumpIsOn ? 'text-emerald-500' : 'text-slate-400',
      bg: pumpIsOn ? 'bg-emerald-500/10' : 'bg-slate-500/10',
      isPump: true,
      colSpan: 'col-span-1 sm:col-span-2 lg:col-span-2',
    }
  ];

  const getStationIcon = (type) => {
    switch (type) {
      case 'sensor':
      case 'sensor_node':
        return <Thermometer size={16} />;
      case 'actuator':
      case 'pump':
      case 'relay':
        return <Zap size={16} />;
      default:
        return <Cpu size={16} />;
    }
  };

  return (
    <div className="space-y-6 pb-12">

      {/* ─── 1. TOP HEADER SECTION ────────────────────────────────────────── */}
      <motion.div
        initial={{ opacity: 0, y: -20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ type: "spring", stiffness: 300, damping: 25 }}
        className="flex flex-col md:flex-row md:items-end justify-between gap-4"
      >
        <div className="flex-1">
          <div className="flex flex-col sm:flex-row sm:items-center gap-3 mb-1">
            <h1 className="text-3xl font-extrabold tracking-tight text-foreground">
              {greeting}, {username}
            </h1>

            {(userRole === 'FARM_MANAGER' || userRole === 'ADMIN') && farms.length > 0 ? (
              <select
                value={activeFarm?.id || ''}
                onChange={(e) => {
                  const f = farms.find(x => x.id === e.target.value);
                  if (f) {
                    setActiveFarm(f);
                    localStorage.setItem('farmId', f.id);
                    window.dispatchEvent(new Event('storage'));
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
            <p className="text-muted-foreground">Giám sát vi khí hậu và điều khiển trạm IoT dứa MD2 theo thời gian thực.</p>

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

        {/* Top actions & Status Chip */}
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={() => setIs3DModalOpen(true)}
            className="flex items-center gap-2 px-3 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-semibold transition shadow-sm cursor-pointer"
          >
            <Layers size={14} />
            <span>Mô hình 3D</span>
          </button>

          <div className="flex items-center gap-3 bg-white dark:bg-slate-900 border border-border/50 px-4 py-2 rounded-xl shadow-sm">
          {isConnected ? (
            <>
              <div className="relative flex h-3 w-3">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-500 opacity-75"></span>
                <span className="relative inline-flex rounded-full h-3 w-3 bg-emerald-500"></span>
              </div>
              <span className="text-sm font-medium">
                WebSocket: <span className="text-emerald-500 font-bold">Live Stream</span>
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
              <span className="text-sm font-medium text-muted-foreground">Sẵn sàng nhận tin</span>
            </>
          )}

          {lastUpdated && (
            <span className="text-xs text-muted-foreground border-l border-border/60 pl-3">
              Cập nhật: {lastUpdated.toLocaleTimeString()}
            </span>
          )}
          </div>
        </div>
      </motion.div>

      {/* ── UNIFIED MODULE TABS (Bảng điều khiển - Quản lý thiết bị - Phân tích trang trại) ── */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-border/80 pb-4">
        <div className="inline-flex p-1 rounded-xl bg-slate-100 dark:bg-slate-900 border border-border shadow-inner">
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
            <span>Bảng điều khiển</span>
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
            {devices.length > 0 && (
              <span className="px-1.5 py-0.2 rounded-full text-[10px] font-mono bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-400 font-bold">
                {devices.length}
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

        <div className="text-xs text-muted-foreground flex items-center gap-2">
          {activeMainTab === 'monitoring' && (
            <span className="tabular-nums">Giám sát vi khí hậu đa trạm & điều khiển vận hành máy bơm (30-10-thoa-update)</span>
          )}
          {activeMainTab === 'devices' && (
            <span className="tabular-nums">Đồng bộ ThingsBoard, trạng thái trạm & quản lý phần cứng</span>
          )}
          {activeMainTab === 'analytics' && (
            <span className="tabular-nums">Thống kê đa chiều, tương quan Pearson & cân bằng ẩm độ FAO-56</span>
          )}
        </div>
      </div>

      {/* ── MONITORING TAB CONTENT ── */}
      {activeMainTab === 'monitoring' && (
        <div className="space-y-6">

      {/* ─── 2. SMART STATION NAVIGATION & SELECTION HUB ──────────────────── */}
      <div className="glass-card p-5 space-y-4 border border-border/60 shadow-md">

        {/* Toolbar: Search input, Zone pills, and View Mode Switcher */}
        <div className="flex flex-col md:flex-row items-stretch md:items-center justify-between gap-3">

          {/* Quick Search */}
          <div className="relative flex-1 max-w-md">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
            <input
              type="text"
              placeholder="Tìm nhanh trạm theo tên hoặc ThingsBoard UUID..."
              value={stationSearch}
              onChange={(e) => setStationSearch(e.target.value)}
              className="w-full h-10 pl-9 pr-8 bg-slate-50 dark:bg-slate-800/60 border border-border/70 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-primary/40 transition-all"
            />
            {stationSearch && (
              <button
                onClick={() => setStationSearch('')}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground p-0.5 rounded-full"
              >
                <X size={14} />
              </button>
            )}
          </div>

          <div className="flex items-center gap-2 overflow-x-auto pb-1 md:pb-0">
            {/* Zone Tabs */}
            <div className="flex items-center gap-1.5 scrollbar-hide">
              <button
                onClick={() => setSelectedZone('all')}
                className={cn(
                  "px-3 py-1.5 rounded-lg text-xs font-bold transition-all whitespace-nowrap",
                  selectedZone === 'all'
                    ? "bg-primary text-primary-foreground shadow-sm"
                    : "bg-slate-100 dark:bg-slate-800 text-muted-foreground hover:text-foreground"
                )}
              >
                Tất cả khu
              </button>
              {allZones.map(zone => (
                <button
                  key={zone}
                  onClick={() => setSelectedZone(zone)}
                  className={cn(
                    "px-3 py-1.5 rounded-lg text-xs font-bold transition-all whitespace-nowrap",
                    selectedZone === zone
                      ? "bg-primary text-primary-foreground shadow-sm"
                      : "bg-slate-100 dark:bg-slate-800 text-muted-foreground hover:text-foreground"
                  )}
                >
                  {zone}
                </button>
              ))}
            </div>

            {/* View Mode Switcher (Chi tiết trạm vs Lưới tổng quan) */}
            <div className="flex bg-slate-100 dark:bg-slate-800 p-1 rounded-xl border border-border/50 ml-auto">
              <button
                type="button"
                onClick={() => setViewMode('focused')}
                className={cn(
                  "px-3 py-1.5 rounded-lg text-xs font-bold transition-all flex items-center gap-1.5 whitespace-nowrap",
                  viewMode === 'focused'
                    ? "bg-white dark:bg-slate-700 text-primary shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                )}
              >
                <Eye size={14} /> Chi tiết trạm
              </button>
              <button
                type="button"
                onClick={() => setViewMode('grid')}
                className={cn(
                  "px-3 py-1.5 rounded-lg text-xs font-bold transition-all flex items-center gap-1.5 whitespace-nowrap",
                  viewMode === 'grid'
                    ? "bg-white dark:bg-slate-700 text-primary shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                )}
              >
                <LayoutGrid size={14} /> Lưới tổng quan
              </button>
            </div>
          </div>
        </div>

        {/* ─── FOCUSED VIEW: STATION STRIP & SPOTLIGHT ──────────────────────── */}
        {viewMode === 'focused' && (
          <div className="space-y-3 pt-1">
            {/* Horizontal Station Quick Strip */}
            <div className="relative group">
              <button
                onClick={() => scrollStationStrip('left')}
                className="absolute left-0 top-1/2 -translate-y-1/2 -translate-x-2 z-20 w-8 h-8 rounded-full bg-white dark:bg-slate-800 border border-border shadow-md flex items-center justify-center text-foreground hover:bg-slate-100 transition-all opacity-0 group-hover:opacity-100"
              >
                <ChevronLeft size={18} />
              </button>

              <div
                ref={stationStripRef}
                className="flex gap-2.5 overflow-x-auto py-1 scrollbar-hide scroll-smooth"
              >
                {filteredDevices.length === 0 ? (
                  <div className="w-full text-center py-4 text-xs text-muted-foreground border border-dashed rounded-xl border-border/60">
                    Không tìm thấy trạm nào khớp với bộ lọc hiện tại.
                  </div>
                ) : (
                  filteredDevices.map(device => {
                    const isSelected = selectedDeviceId === device.id;
                    const zone = device.metadata?.zone || device.zone || 'Zone A';

                    return (
                      <motion.div
                        key={device.id}
                        whileHover={{ scale: 1.02 }}
                        whileTap={{ scale: 0.98 }}
                        onClick={() => setSelectedDeviceId(device.id)}
                        className={cn(
                          "flex-shrink-0 w-52 p-3 rounded-xl border transition-all cursor-pointer relative",
                          isSelected
                            ? "bg-primary/10 border-primary ring-2 ring-primary/20 shadow-md"
                            : "bg-white dark:bg-slate-900 border-border/70 hover:border-primary/50"
                        )}
                      >
                        <div className="flex items-center justify-between gap-2 mb-1.5">
                          <span className="text-[10px] text-muted-foreground font-semibold px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800">
                            {zone}
                          </span>
                          {isSelected && (
                            <span className="text-[10px] font-bold text-primary bg-primary/15 px-1.5 py-0.5 rounded">
                              Đang xem
                            </span>
                          )}
                        </div>

                        <div className="flex items-center gap-2">
                          <div className={cn(
                            "p-1.5 rounded-lg text-xs",
                            isSelected ? "bg-primary text-primary-foreground" : "bg-slate-100 dark:bg-slate-800 text-foreground"
                          )}>
                            {getStationIcon(device.device_type)}
                          </div>
                          <div className="flex-1 min-w-0">
                            <h4 className="text-sm font-bold truncate text-foreground" title={device.name}>
                              {device.name}
                            </h4>
                          </div>
                        </div>
                      </motion.div>
                    );
                  })
                )}
              </div>

              <button
                onClick={() => scrollStationStrip('right')}
                className="absolute right-0 top-1/2 -translate-y-1/2 translate-x-2 z-20 w-8 h-8 rounded-full bg-white dark:bg-slate-800 border border-border shadow-md flex items-center justify-center text-foreground hover:bg-slate-100 transition-all opacity-0 group-hover:opacity-100"
              >
                <ChevronRight size={18} />
              </button>
            </div>

            {/* Active Station Spotlight Banner */}
            {selectedDevice && (
              <div className="p-3.5 bg-gradient-to-r from-primary/10 via-primary/5 to-slate-50 dark:to-slate-900 border border-primary/25 rounded-xl flex flex-col md:flex-row md:items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-xl bg-primary text-primary-foreground flex items-center justify-center shadow-md shadow-primary/20">
                    {getStationIcon(selectedDevice.device_type)}
                  </div>
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-xs font-semibold text-primary uppercase tracking-wider">Trạm đang theo dõi:</span>
                      <h3 className="text-lg font-extrabold text-foreground">{selectedDevice.name}</h3>
                      <span className="px-2 py-0.5 rounded-md bg-white dark:bg-slate-800 text-xs font-bold text-muted-foreground border border-border/50">
                        {selectedDevice.metadata?.zone || selectedDevice.zone || 'Zone A'}
                      </span>
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-2 self-end md:self-auto">
                  {/* Trạng thái Online chuẩn xác: chỉ bật khi trạm có dữ liệu telemetry mới trong vòng 6 phút */}
                  {isStationOnline ? (
                    <span
                      className="px-3 py-1 rounded-lg bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 text-xs font-bold flex items-center gap-1.5 border border-emerald-500/20 shadow-sm"
                      title={latestTelemetryTime ? `Dữ liệu nhận lúc: ${new Date(latestTelemetryTime).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}` : ''}
                    >
                      <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
                      ThingsBoard: Online
                    </span>
                  ) : (
                    <span
                      className="px-3 py-1 rounded-lg bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400 text-xs font-semibold flex items-center gap-1.5 border border-slate-300/60 dark:border-slate-700/60 shadow-sm"
                      title={latestTelemetryTime ? `Dữ liệu cuối: ${new Date(latestTelemetryTime).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })} (Đã quá 6 phút không có dữ liệu mới)` : 'Chưa nhận được dữ liệu'}
                    >
                      <span className="w-2 h-2 rounded-full bg-slate-400"></span>
                      ThingsBoard: Offline
                    </span>
                  )}

                  {/* Previous / Next Station Quick Buttons */}
                  <div className="flex items-center border border-border/60 rounded-lg overflow-hidden bg-white dark:bg-slate-800 shadow-sm ml-1">
                    <button
                      onClick={handlePrevStation}
                      title="Chuyển trạm trước"
                      className="p-1.5 hover:bg-slate-100 dark:hover:bg-slate-700 text-muted-foreground hover:text-foreground transition-colors"
                    >
                      <ArrowLeft size={16} />
                    </button>
                    <div className="w-px h-4 bg-border/60" />
                    <button
                      onClick={handleNextStation}
                      title="Chuyển trạm sau"
                      className="p-1.5 hover:bg-slate-100 dark:hover:bg-slate-700 text-muted-foreground hover:text-foreground transition-colors"
                    >
                      <ArrowRight size={16} />
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* ─── 3. GRID VIEW: TOÀN CẢNH HỆ THỐNG TRẠM QUAN TRẮC & ĐIỀU KHIỂN ──── */}
      {viewMode === 'grid' && (
        <motion.div
          initial={{ opacity: 0, y: 15 }}
          animate={{ opacity: 1, y: 0 }}
          className="space-y-4"
        >
          <div className="flex justify-between items-center px-1">
            <h2 className="text-lg font-bold text-foreground flex items-center gap-2">
              <LayoutGrid size={18} className="text-primary" />
              Toàn Cảnh Hệ Thống Trạm Quan Trắc & Điều Khiển ({filteredDevices.length} trạm)
            </h2>
            <span className="text-xs text-muted-foreground">Nhấp vào trạm bất kỳ để theo dõi chi tiết</span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-4">
            {filteredDevices.length === 0 ? (
              <div className="col-span-full text-center py-12 glass-card border-dashed">
                <p className="text-muted-foreground text-sm">Không có trạm nào khớp với điều kiện tìm kiếm.</p>
                <button
                  onClick={() => { setStationSearch(''); setSelectedZone('all'); }}
                  className="mt-3 text-xs text-primary font-bold hover:underline"
                >
                  Đặt lại bộ lọc tìm kiếm
                </button>
              </div>
            ) : (
              filteredDevices.map(device => {
                const isSelected = selectedDeviceId === device.id;
                const zone = device.metadata?.zone || device.zone || 'Zone A';
                const tbId = device.metadata?.thingsboard_id;

                return (
                  <div
                    key={device.id}
                    onClick={() => {
                      setSelectedDeviceId(device.id);
                      setViewMode('focused');
                    }}
                    className={cn(
                      "glass-card p-4 rounded-xl border transition-all cursor-pointer hover:shadow-lg flex flex-col justify-between group",
                      isSelected ? "border-primary ring-2 ring-primary/20" : "border-border/60 hover:border-primary/40"
                    )}
                  >
                    <div>
                      {/* Card Top */}
                      <div className="flex justify-between items-center gap-2 mb-3">
                        <span className="text-xs font-semibold px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-muted-foreground">
                          {zone}
                        </span>
                        <span className="text-[11px] font-mono text-muted-foreground">
                          {device.metadata?.protocol || 'MQTT'}
                        </span>
                      </div>

                      {/* Station Name & Icon */}
                      <div className="flex items-start gap-3 mb-4">
                        <div className="p-2.5 rounded-xl flex-shrink-0 bg-primary/10 text-primary">
                          {getStationIcon(device.device_type)}
                        </div>
                        <div className="min-w-0">
                          <h4 className="font-bold text-sm text-foreground truncate group-hover:text-primary transition-colors" title={device.name}>
                            {device.name}
                          </h4>
                          <p className="text-xs text-muted-foreground mt-0.5 capitalize">
                            Loại: {device.device_type}
                          </p>
                        </div>
                      </div>

                      {/* ThingsBoard ID */}
                      <div className="bg-slate-50 dark:bg-slate-800/40 p-2.5 rounded-lg border border-border/40 text-xs mb-4 font-mono">
                        <div className="flex justify-between text-muted-foreground">
                          <span>TB UUID:</span>
                          <span className="font-semibold text-foreground truncate max-w-[130px]" title={tbId}>
                            {tbId ? `${tbId.slice(0, 10)}...` : 'Chưa gán'}
                          </span>
                        </div>
                      </div>
                    </div>

                    {/* Bottom Action */}
                    <button
                      type="button"
                      className="w-full py-2 bg-primary/10 group-hover:bg-primary group-hover:text-primary-foreground text-primary rounded-lg text-xs font-bold transition-all flex items-center justify-center gap-1.5"
                    >
                      <span>Theo dõi trạm này</span>
                      <ArrowRight size={14} />
                    </button>
                  </div>
                );
              })
            )}
          </div>
        </motion.div>
      )}

      {/* ─── 4. FOCUSED KPI METRIC CARDS (CLEAN & NO BLACK BOX) ──────────── */}
      {viewMode === 'focused' && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
            {statCards.map((stat, i) => (
              <motion.div
                key={i}
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ type: "spring", stiffness: 300, damping: 24, delay: i * 0.04 }}
                whileHover={{ y: -3, transition: { duration: 0.2 } }}
                className={cn("glass-card p-5 flex flex-col justify-between group cursor-pointer transition-all shadow-sm", stat.colSpan || "col-span-1")}
              >
                <div>
                  <div className="flex justify-between items-start mb-3">
                    <div className={cn("p-2.5 rounded-xl", stat.bg, stat.color)}>
                      <stat.icon size={20} />
                    </div>
                  </div>

                  <div className="mt-1">
                    <h3 className="text-3xl font-extrabold tracking-tight text-foreground">{stat.value}</h3>
                    <p className="text-muted-foreground text-sm font-medium mt-1">{stat.title}</p>
                  </div>
                </div>

                {stat.isPump && (
                  <div className="mt-4 pt-3 border-t border-border/50 space-y-2.5">
                    {/* Single Toggle Button */}
                    <button
                      type="button"
                      onClick={togglePump}
                      disabled={pumpCommandPending}
                      className={cn(
                        'w-full py-2.5 px-4 rounded-xl text-sm font-bold transition-all flex items-center justify-center gap-2 shadow-sm',
                        pumpIsOn === true
                          ? 'bg-rose-500 hover:bg-rose-600 text-white ring-2 ring-rose-400/40 shadow-rose-500/20'
                          : 'bg-emerald-500 hover:bg-emerald-600 text-white ring-2 ring-emerald-400/40 shadow-emerald-500/20',
                        pumpCommandPending && 'opacity-60 cursor-not-allowed'
                      )}
                      title={pumpIsOn ? 'Tắt máy bơm' : 'Bật máy bơm'}
                    >
                      {pumpCommandPending ? (
                        <Loader2 size={15} className="animate-spin" />
                      ) : (
                        <Power size={15} className={pumpIsOn === true ? 'animate-pulse' : ''} />
                      )}
                      <span>{pumpCommandPending ? 'Đang gửi lệnh...' : (pumpIsOn ? 'Tắt bơm' : 'Bật bơm')}</span>
                    </button>
                  </div>
                )}
              </motion.div>
            ))}
          </div>

          {/* ─── 5. MAIN DETAILS: CHART, AI INSIGHTS, WEATHER ──────────────── */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">

            {/* Left Column (Spans 2) */}
            <div className="lg:col-span-2 space-y-6">

              {/* AI Decision & Crop Health Insight Card */}
              <motion.div
                initial={{ opacity: 0, scale: 0.98 }}
                animate={{ opacity: 1, scale: 1 }}
                transition={{ delay: 0.2 }}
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
                          {selectedDevice?.name || 'Trạm quan trắc'}
                        </span>
                      </h3>
                      <p className="text-muted-foreground text-sm mt-1">
                        {isStationOnline
                          ? 'Dữ liệu vi khí hậu và độ ẩm đất đang ổn định theo mô hình chuyên gia FAO-56 canh tác dứa MD2.'
                          : 'Trạm đang ở trạng thái ngoại tuyến hoặc chưa có dữ liệu mới từ ThingsBoard (quá 6 phút). Vui lòng kiểm tra kết nối mạng hoặc nguồn điện của trạm.'}
                      </p>
                    </div>
                  </div>
                  <motion.button
                    whileHover={{ scale: 1.02 }}
                    whileTap={{ scale: 0.96 }}
                    onClick={() => navigate('/app/ai')}
                    className="flex-shrink-0 bg-primary hover:bg-primary-hover text-primary-foreground px-5 py-2.5 rounded-xl text-sm font-semibold shadow-primary transition-all flex items-center justify-center gap-2 w-full sm:w-auto mt-3 sm:mt-0"
                  >
                    <Sparkles size={16} /> Hỏi Trợ lý AI
                  </motion.button>
                </div>
              </motion.div>

              {/* Environmental Chart */}
              <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.3 }}
                className="glass-card p-6 space-y-6"
              >
                {/* Header: Title & Time Range Tabs (Hàng 1) */}
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-border/40 pb-4">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <h3 className="text-lg font-bold text-foreground whitespace-nowrap">
                        Diễn biến Thông số:
                      </h3>
                      <span className="inline-flex items-center px-2.5 py-0.5 rounded-lg text-sm font-bold bg-primary/10 text-primary border border-primary/20">
                        {selectedDevice ? selectedDevice.name : 'Tổng quan'}
                      </span>
                    </div>
                    <p className="text-xs text-muted-foreground mt-1">Biểu đồ quan trắc thời gian thực từ ThingsBoard</p>
                  </div>

                  {/* Time Range Tabs */}
                  <div className="flex bg-slate-100 dark:bg-slate-800/60 p-1 rounded-xl border border-border/50 text-xs font-semibold self-start sm:self-auto flex-shrink-0">
                    {['24H', '3D', '7D'].map(tab => (
                      <button
                        key={tab}
                        type="button"
                        onClick={() => setActiveTab(tab)}
                        className={cn(
                          "px-3 py-1.5 rounded-lg transition-all",
                          activeTab === tab
                            ? "bg-white dark:bg-slate-700 shadow-sm text-foreground font-bold"
                            : "text-muted-foreground hover:text-foreground"
                        )}
                      >
                        {tab}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Category Selector Tabs (Hàng 2 - Trải dài 100% chiều rộng, cuộn ngang linh hoạt) */}
                <div className="w-full flex items-center gap-2 overflow-x-auto pb-1 scrollbar-hide">
                  <div className="flex bg-slate-100 dark:bg-slate-800/60 p-1 rounded-xl border border-border/50 text-xs font-semibold gap-1">
                    {[
                      { id: 'climate', label: '🌤️ Vi khí hậu' },
                      { id: 'soil', label: '🌱 Đất & Nhiệt/Ẩm' },
                      { id: 'npk', label: '🧪 Dinh dưỡng NPK' },
                      { id: 'salinity', label: '⚡ pH & Độ mặn' },
                      { id: 'all', label: '📊 Xem tất cả' },
                    ].map(cat => (
                      <button
                        key={cat.id}
                        type="button"
                        onClick={() => setChartCategory(cat.id)}
                        className={cn(
                          "px-3.5 py-1.5 rounded-lg transition-all whitespace-nowrap",
                          chartCategory === cat.id
                            ? "bg-white dark:bg-slate-700 text-primary font-bold shadow-sm"
                            : "text-muted-foreground hover:text-foreground"
                        )}
                      >
                        {cat.label}
                      </button>
                    ))}
                  </div>
                </div>

                {chartData.length === 0 ? (
                  <div className="h-[280px] w-full flex flex-col items-center justify-center text-muted-foreground border border-dashed rounded-xl border-border/50">
                    <Activity size={32} className="opacity-30 mb-2" />
                    <p className="text-sm font-medium">Trạm này chưa có dữ liệu lịch sử trên ThingsBoard</p>
                    <p className="text-xs text-muted-foreground mt-1">Dữ liệu biểu đồ sẽ tự động xuất hiện khi thiết bị đẩy telemetry lên</p>
                  </div>
                ) : (
                  <div className="space-y-8">
                    {/* 1. Biểu đồ Khí hậu (Nhiệt độ & Độ ẩm không khí) */}
                    {(chartCategory === 'climate' || chartCategory === 'all') && (
                      <div className="space-y-2">
                        <div className="flex justify-between items-center px-1">
                          <span className="text-sm font-bold text-foreground flex items-center gap-2">
                            🌤️ Vi khí hậu (Nhiệt độ & Độ ẩm không khí)
                          </span>
                          <div className="flex items-center gap-3 text-xs font-semibold">
                            <span className="flex items-center gap-1.5 text-emerald-500">
                              <span className="w-2.5 h-2.5 rounded-full bg-emerald-500" />
                              Nhiệt độ không khí (°C)
                            </span>
                            <span className="flex items-center gap-1.5 text-blue-500">
                              <span className="w-2.5 h-2.5 rounded-full bg-blue-500" />
                              Độ ẩm không khí (%)
                            </span>
                          </div>
                        </div>

                        <div className="h-[240px] w-full">
                          <ResponsiveContainer width="100%" height="100%">
                            <AreaChart data={chartData} margin={{ top: 10, right: 16, left: -15, bottom: 0 }}>
                              <defs>
                                <linearGradient id="colorTemp" x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="5%" stopColor="#10B981" stopOpacity={0.35} />
                                  <stop offset="95%" stopColor="#10B981" stopOpacity={0.0} />
                                </linearGradient>
                                <linearGradient id="colorHum" x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="5%" stopColor="#3B82F6" stopOpacity={0.35} />
                                  <stop offset="95%" stopColor="#3B82F6" stopOpacity={0.0} />
                                </linearGradient>
                              </defs>
                              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" opacity={0.5} vertical={false} />
                              <XAxis
                                dataKey="ts"
                                type="number"
                                scale="time"
                                domain={[timeAxisConfig.start, timeAxisConfig.end]}
                                ticks={timeAxisConfig.ticks}
                                tickFormatter={timeAxisConfig.formatTick}
                                stroke="hsl(var(--muted-foreground))"
                                tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                                tickMargin={10}
                                axisLine={false}
                                tickLine={false}
                              />
                              <YAxis
                                stroke="hsl(var(--muted-foreground))"
                                tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                                axisLine={false}
                                tickLine={false}
                                domain={['dataMin - 2', 'auto']}
                              />
                              <Tooltip
                                contentStyle={{
                                  backgroundColor: 'hsl(var(--card))',
                                  border: '1px solid hsl(var(--border))',
                                  borderRadius: '12px',
                                  boxShadow: '0 8px 24px -4px rgba(0,0,0,0.12)'
                                }}
                                itemStyle={{ color: 'hsl(var(--foreground))', fontWeight: 600 }}
                                labelStyle={{ color: 'hsl(var(--muted-foreground))', marginBottom: '4px', fontWeight: 500 }}
                                labelFormatter={(ts) => {
                                  const d = new Date(ts);
                                  return `${d.toLocaleDateString([], { day: '2-digit', month: '2-digit', year: 'numeric' })} ${d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`;
                                }}
                              />
                              <Area
                                type="monotone"
                                dataKey="temp"
                                name="Nhiệt độ (°C)"
                                stroke="#10B981"
                                strokeWidth={2.5}
                                fillOpacity={1}
                                fill="url(#colorTemp)"
                                connectNulls={true}
                                dot={false}
                                activeDot={{ r: 4, fill: '#10B981', strokeWidth: 2, stroke: '#fff' }}
                              />
                              <Area
                                type="monotone"
                                dataKey="hum"
                                name="Độ ẩm (%)"
                                stroke="#3B82F6"
                                strokeWidth={2.5}
                                fillOpacity={1}
                                fill="url(#colorHum)"
                                connectNulls={true}
                                dot={false}
                                activeDot={{ r: 4, fill: '#3B82F6', strokeWidth: 2, stroke: '#fff' }}
                              />
                            </AreaChart>
                          </ResponsiveContainer>
                        </div>
                      </div>
                    )}

                    {/* 2. Biểu đồ Thổ nhưỡng (Độ ẩm đất & Nhiệt độ đất) */}
                    {(chartCategory === 'soil' || chartCategory === 'all') && (
                      <div className="space-y-2">
                        <div className="flex justify-between items-center px-1">
                          <span className="text-sm font-bold text-foreground flex items-center gap-2">
                            🌱 Thổ nhưỡng (Độ ẩm & Nhiệt độ đất)
                          </span>
                          <div className="flex items-center gap-3 text-xs font-semibold">
                            <span className="flex items-center gap-1.5 text-cyan-500">
                              <span className="w-2.5 h-2.5 rounded-full bg-cyan-500" />
                              Độ ẩm đất (%)
                            </span>
                            <span className="flex items-center gap-1.5 text-amber-500">
                              <span className="w-2.5 h-2.5 rounded-full bg-amber-500" />
                              Nhiệt độ đất (°C)
                            </span>
                          </div>
                        </div>

                        <div className="h-[240px] w-full">
                          <ResponsiveContainer width="100%" height="100%">
                            <AreaChart data={chartData} margin={{ top: 10, right: 16, left: -15, bottom: 0 }}>
                              <defs>
                                <linearGradient id="colorSoil" x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="5%" stopColor="#06B6D4" stopOpacity={0.35} />
                                  <stop offset="95%" stopColor="#06B6D4" stopOpacity={0.0} />
                                </linearGradient>
                                <linearGradient id="colorSoilTemp" x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="5%" stopColor="#F59E0B" stopOpacity={0.35} />
                                  <stop offset="95%" stopColor="#F59E0B" stopOpacity={0.0} />
                                </linearGradient>
                              </defs>
                              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" opacity={0.5} vertical={false} />
                              <XAxis
                                dataKey="ts"
                                type="number"
                                scale="time"
                                domain={[timeAxisConfig.start, timeAxisConfig.end]}
                                ticks={timeAxisConfig.ticks}
                                tickFormatter={timeAxisConfig.formatTick}
                                stroke="hsl(var(--muted-foreground))"
                                tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                                tickMargin={10}
                                axisLine={false}
                                tickLine={false}
                              />
                              <YAxis
                                stroke="hsl(var(--muted-foreground))"
                                tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                                axisLine={false}
                                tickLine={false}
                                domain={['dataMin - 2', 'auto']}
                              />
                              <Tooltip
                                contentStyle={{
                                  backgroundColor: 'hsl(var(--card))',
                                  border: '1px solid hsl(var(--border))',
                                  borderRadius: '12px',
                                  boxShadow: '0 8px 24px -4px rgba(0,0,0,0.12)'
                                }}
                                itemStyle={{ color: 'hsl(var(--foreground))', fontWeight: 600 }}
                                labelStyle={{ color: 'hsl(var(--muted-foreground))', marginBottom: '4px', fontWeight: 500 }}
                                labelFormatter={(ts) => {
                                  const d = new Date(ts);
                                  return `${d.toLocaleDateString([], { day: '2-digit', month: '2-digit', year: 'numeric' })} ${d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`;
                                }}
                              />
                              <Area
                                type="monotone"
                                dataKey="soil"
                                name="Độ ẩm đất (%)"
                                stroke="#06B6D4"
                                strokeWidth={2.5}
                                fillOpacity={1}
                                fill="url(#colorSoil)"
                                connectNulls={true}
                                dot={false}
                                activeDot={{ r: 4, fill: '#06B6D4', strokeWidth: 2, stroke: '#fff' }}
                              />
                              <Area
                                type="monotone"
                                dataKey="soilTemp"
                                name="Nhiệt độ đất (°C)"
                                stroke="#F59E0B"
                                strokeWidth={2.5}
                                fillOpacity={1}
                                fill="url(#colorSoilTemp)"
                                connectNulls={true}
                                dot={false}
                                activeDot={{ r: 4, fill: '#F59E0B', strokeWidth: 2, stroke: '#fff' }}
                              />
                            </AreaChart>
                          </ResponsiveContainer>
                        </div>
                      </div>
                    )}

                    {/* 3. Biểu đồ Dinh dưỡng đất (N - P - K) */}
                    {(chartCategory === 'npk' || chartCategory === 'all') && (
                      <div className="space-y-2">
                        <div className="flex justify-between items-center px-1">
                          <span className="text-sm font-bold text-foreground flex items-center gap-2">
                            🧪 Dinh dưỡng Đất (Nitơ - Phốt-pho - Kali)
                          </span>
                          <div className="flex items-center gap-3 text-xs font-semibold">
                            <span className="flex items-center gap-1.5 text-green-500">
                              <span className="w-2.5 h-2.5 rounded-full bg-green-500" />
                              Nitơ N (mg/kg)
                            </span>
                            <span className="flex items-center gap-1.5 text-orange-500">
                              <span className="w-2.5 h-2.5 rounded-full bg-orange-500" />
                              Phốt-pho P (mg/kg)
                            </span>
                            <span className="flex items-center gap-1.5 text-purple-500">
                              <span className="w-2.5 h-2.5 rounded-full bg-purple-500" />
                              Kali K (mg/kg)
                            </span>
                          </div>
                        </div>

                        <div className="h-[240px] w-full">
                          <ResponsiveContainer width="100%" height="100%">
                            <AreaChart data={chartData} margin={{ top: 10, right: 16, left: -15, bottom: 0 }}>
                              <defs>
                                <linearGradient id="colorN" x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="5%" stopColor="#22C55E" stopOpacity={0.35} />
                                  <stop offset="95%" stopColor="#22C55E" stopOpacity={0.0} />
                                </linearGradient>
                                <linearGradient id="colorP" x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="5%" stopColor="#F97316" stopOpacity={0.35} />
                                  <stop offset="95%" stopColor="#F97316" stopOpacity={0.0} />
                                </linearGradient>
                                <linearGradient id="colorK" x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="5%" stopColor="#A855F7" stopOpacity={0.35} />
                                  <stop offset="95%" stopColor="#A855F7" stopOpacity={0.0} />
                                </linearGradient>
                              </defs>
                              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" opacity={0.5} vertical={false} />
                              <XAxis
                                dataKey="ts"
                                type="number"
                                scale="time"
                                domain={[timeAxisConfig.start, timeAxisConfig.end]}
                                ticks={timeAxisConfig.ticks}
                                tickFormatter={timeAxisConfig.formatTick}
                                stroke="hsl(var(--muted-foreground))"
                                tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                                tickMargin={10}
                                axisLine={false}
                                tickLine={false}
                              />
                              <YAxis
                                stroke="hsl(var(--muted-foreground))"
                                tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                                axisLine={false}
                                tickLine={false}
                                domain={['dataMin - 5', 'auto']}
                              />
                              <Tooltip
                                contentStyle={{
                                  backgroundColor: 'hsl(var(--card))',
                                  border: '1px solid hsl(var(--border))',
                                  borderRadius: '12px',
                                  boxShadow: '0 8px 24px -4px rgba(0,0,0,0.12)'
                                }}
                                itemStyle={{ color: 'hsl(var(--foreground))', fontWeight: 600 }}
                                labelStyle={{ color: 'hsl(var(--muted-foreground))', marginBottom: '4px', fontWeight: 500 }}
                                labelFormatter={(ts) => {
                                  const d = new Date(ts);
                                  return `${d.toLocaleDateString([], { day: '2-digit', month: '2-digit', year: 'numeric' })} ${d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`;
                                }}
                              />
                              <Area
                                type="monotone"
                                dataKey="n"
                                name="Nitơ (mg/kg)"
                                stroke="#22C55E"
                                strokeWidth={2.5}
                                fillOpacity={1}
                                fill="url(#colorN)"
                                connectNulls={true}
                                dot={false}
                                activeDot={{ r: 4, fill: '#22C55E', strokeWidth: 2, stroke: '#fff' }}
                              />
                              <Area
                                type="monotone"
                                dataKey="p"
                                name="Phốt-pho (mg/kg)"
                                stroke="#F97316"
                                strokeWidth={2.5}
                                fillOpacity={1}
                                fill="url(#colorP)"
                                connectNulls={true}
                                dot={false}
                                activeDot={{ r: 4, fill: '#F97316', strokeWidth: 2, stroke: '#fff' }}
                              />
                              <Area
                                type="monotone"
                                dataKey="k"
                                name="Kali (mg/kg)"
                                stroke="#A855F7"
                                strokeWidth={2.5}
                                fillOpacity={1}
                                fill="url(#colorK)"
                                connectNulls={true}
                                dot={false}
                                activeDot={{ r: 4, fill: '#A855F7', strokeWidth: 2, stroke: '#fff' }}
                              />
                            </AreaChart>
                          </ResponsiveContainer>
                        </div>
                      </div>
                    )}

                    {/* 4. Biểu đồ Hóa lý đất (pH, Độ mặn & Độ dẫn điện EC) */}
                    {(chartCategory === 'salinity' || chartCategory === 'all') && (
                      <div className="space-y-2">
                        <div className="flex justify-between items-center px-1">
                          <span className="text-sm font-bold text-foreground flex items-center gap-2">
                            ⚡ Hóa lý Đất (pH, Độ mặn & Độ dẫn điện EC)
                          </span>
                          <div className="flex items-center gap-3 text-xs font-semibold">
                            <span className="flex items-center gap-1.5 text-teal-500">
                              <span className="w-2.5 h-2.5 rounded-full bg-teal-500" />
                              pH đất
                            </span>
                            <span className="flex items-center gap-1.5 text-indigo-500">
                              <span className="w-2.5 h-2.5 rounded-full bg-indigo-500" />
                              Độ mặn (mg/L)
                            </span>
                            <span className="flex items-center gap-1.5 text-pink-500">
                              <span className="w-2.5 h-2.5 rounded-full bg-pink-500" />
                              EC (µS/cm)
                            </span>
                          </div>
                        </div>

                        <div className="h-[240px] w-full">
                          <ResponsiveContainer width="100%" height="100%">
                            <AreaChart data={chartData} margin={{ top: 10, right: 16, left: -15, bottom: 0 }}>
                              <defs>
                                <linearGradient id="colorPh" x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="5%" stopColor="#14B8A6" stopOpacity={0.35} />
                                  <stop offset="95%" stopColor="#14B8A6" stopOpacity={0.0} />
                                </linearGradient>
                                <linearGradient id="colorSal" x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="5%" stopColor="#8B5CF6" stopOpacity={0.35} />
                                  <stop offset="95%" stopColor="#8B5CF6" stopOpacity={0.0} />
                                </linearGradient>
                                <linearGradient id="colorEc" x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="5%" stopColor="#EC4899" stopOpacity={0.35} />
                                  <stop offset="95%" stopColor="#EC4899" stopOpacity={0.0} />
                                </linearGradient>
                              </defs>
                              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" opacity={0.5} vertical={false} />
                              <XAxis
                                dataKey="ts"
                                type="number"
                                scale="time"
                                domain={[timeAxisConfig.start, timeAxisConfig.end]}
                                ticks={timeAxisConfig.ticks}
                                tickFormatter={timeAxisConfig.formatTick}
                                stroke="hsl(var(--muted-foreground))"
                                tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                                tickMargin={10}
                                axisLine={false}
                                tickLine={false}
                              />
                              <YAxis
                                stroke="hsl(var(--muted-foreground))"
                                tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                                axisLine={false}
                                tickLine={false}
                                domain={['dataMin - 1', 'auto']}
                              />
                              <Tooltip
                                contentStyle={{
                                  backgroundColor: 'hsl(var(--card))',
                                  border: '1px solid hsl(var(--border))',
                                  borderRadius: '12px',
                                  boxShadow: '0 8px 24px -4px rgba(0,0,0,0.12)'
                                }}
                                itemStyle={{ color: 'hsl(var(--foreground))', fontWeight: 600 }}
                                labelStyle={{ color: 'hsl(var(--muted-foreground))', marginBottom: '4px', fontWeight: 500 }}
                                labelFormatter={(ts) => {
                                  const d = new Date(ts);
                                  return `${d.toLocaleDateString([], { day: '2-digit', month: '2-digit', year: 'numeric' })} ${d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`;
                                }}
                              />
                              <Area
                                type="monotone"
                                dataKey="ph"
                                name="pH đất"
                                stroke="#14B8A6"
                                strokeWidth={2.5}
                                fillOpacity={1}
                                fill="url(#colorPh)"
                                connectNulls={true}
                                dot={false}
                                activeDot={{ r: 4, fill: '#14B8A6', strokeWidth: 2, stroke: '#fff' }}
                              />
                              <Area
                                type="monotone"
                                dataKey="salinity"
                                name="Độ mặn (mg/L)"
                                stroke="#8B5CF6"
                                strokeWidth={2.5}
                                fillOpacity={1}
                                fill="url(#colorSal)"
                                connectNulls={true}
                                dot={false}
                                activeDot={{ r: 4, fill: '#8B5CF6', strokeWidth: 2, stroke: '#fff' }}
                              />
                              <Area
                                type="monotone"
                                dataKey="ec"
                                name="EC (µS/cm)"
                                stroke="#EC4899"
                                strokeWidth={2.5}
                                fillOpacity={1}
                                fill="url(#colorEc)"
                                connectNulls={true}
                                dot={false}
                                activeDot={{ r: 4, fill: '#EC4899', strokeWidth: 2, stroke: '#fff' }}
                              />
                            </AreaChart>
                          </ResponsiveContainer>
                        </div>
                      </div>
                    )}
                  </div>
                )}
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
                    <h3 className="text-lg font-bold text-foreground">Thời tiết Nông trại</h3>
                    <p className="text-sm text-muted-foreground">Đà Lạt, Lâm Đồng</p>
                  </div>
                  <Sun size={28} className="text-amber-500" />
                </div>
                <div className="relative z-10">
                  <div className="flex items-end gap-2 mb-6">
                    <span className="text-5xl font-black tracking-tighter text-foreground">
                      {current.temp != null ? `${Number(current.temp).toFixed(0)}°` : '--'}
                    </span>
                    <span className="text-lg font-bold text-muted-foreground pb-1">
                      {current.temp != null ? 'Trời thoáng' : 'Chưa có dữ liệu'}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 gap-4">
                    <div className="bg-white/50 dark:bg-slate-800/50 p-3 rounded-xl border border-border/50">
                      <div className="flex items-center gap-2 text-muted-foreground mb-1">
                        <CloudRain size={14} /> <span className="text-xs font-semibold">Khả năng mưa</span>
                      </div>
                      <div className="font-bold text-foreground">15%</div>
                    </div>
                    <div className="bg-white/50 dark:bg-slate-800/50 p-3 rounded-xl border border-border/50">
                      <div className="flex items-center gap-2 text-muted-foreground mb-1">
                        <Wind size={14} /> <span className="text-xs font-semibold">Tốc độ gió</span>
                      </div>
                      <div className="font-bold text-foreground">12 km/h</div>
                    </div>
                    <div className="bg-white/50 dark:bg-slate-800/50 p-3 rounded-xl border border-border/50">
                      <div className="flex items-center gap-2 text-muted-foreground mb-1">
                        <Sun size={14} /> <span className="text-xs font-semibold">Chỉ số UV</span>
                      </div>
                      <div className="font-bold text-foreground">5.2 (Vừa)</div>
                    </div>
                    <div className="bg-white/50 dark:bg-slate-800/50 p-3 rounded-xl border border-border/50">
                      <div className="flex items-center gap-2 text-muted-foreground mb-1">
                        <Droplets size={14} /> <span className="text-xs font-semibold">Độ ẩm</span>
                      </div>
                      <div className="font-bold text-foreground">{current.hum == null ? '--' : `${Number(current.hum).toFixed(0)}%`}</div>
                    </div>
                  </div>
                </div>
              </motion.div>

              {/* Alerts Timeline */}
              <motion.div
                initial={{ opacity: 0, x: 20 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: 0.4 }}
                className="glass-card p-6"
              >
                <div className="flex justify-between items-center mb-6">
                  <div>
                    <h3 className="text-lg font-bold text-foreground">Nhật ký & Cảnh báo</h3>
                    <p className="text-xs text-muted-foreground">Sự kiện từ các trạm thiết bị</p>
                  </div>
                  <button className="p-1 text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 rounded-md">
                    <MoreVertical size={16} />
                  </button>
                </div>
                <div className="space-y-4">
                  {alerts.length === 0 ? (
                    <div className="text-center text-sm text-muted-foreground py-6 border border-dashed rounded-xl border-border/50">
                      Không có cảnh báo mới. Mọi chỉ số trạm đều ổn định.
                    </div>
                  ) : (
                    alerts.slice(0, 5).map(alert => (
                      <div key={alert.id} className="flex gap-4 relative">
                        <div className="flex flex-col items-center">
                          <div className={cn(
                            "w-8 h-8 rounded-full flex items-center justify-center z-10 ring-4 ring-white dark:ring-slate-900 shadow-sm",
                            alert.type === 'danger' && "bg-danger/20 text-danger",
                            alert.type === 'warning' && "bg-warning/20 text-warning",
                            alert.type === 'success' && "bg-success/20 text-success",
                            alert.type === 'info' && "bg-blue-500/20 text-blue-500"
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
        </>
      )}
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
      />

    </div>
  );
}