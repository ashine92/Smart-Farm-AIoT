import FarmMonitoringDashboard from '../components/FarmMonitoringDashboard';
import React, { useState, useEffect, useMemo, useRef } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import Irrigation3DSimulator from '../components/Irrigation3DSimulator';
import FarmLocationModal from '../components/FarmLocationModal';
import DeviceManagement from './DeviceManagement';
import FarmAnalytics from './FarmAnalytics';
import { motion, AnimatePresence } from 'framer-motion';
import { AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';
import {
  Thermometer, Droplets, Sun, Activity, AlertTriangle, Cpu, Zap,
  Wind, CloudRain, Power, MoreVertical, CheckCircle2, Clock, Loader2,
  Sparkles, Leaf, ChevronRight, ChevronLeft, Search, Layers, MapPin,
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
  const [isLocationModalOpen, setIsLocationModalOpen] = useState(false);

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

          {(userRole === 'ADMIN' || userRole === 'FARM_MANAGER') && activeFarm && (
            <button
              type="button"
              onClick={() => setIsLocationModalOpen(true)}
              className="flex items-center gap-2 px-3 py-2 bg-primary/10 hover:bg-primary/20 text-primary border border-primary/20 rounded-xl text-xs font-semibold transition shadow-sm cursor-pointer"
            >
              <MapPin size={14} />
              <span>Chỉnh sửa vị trí</span>
            </button>
          )}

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
            <span className="tabular-nums">Giám sát vi khí hậu đa trạm & điều khiển vận hành máy bơm</span>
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
        <FarmMonitoringDashboard
          farmId={farmId}
          onOpen3D={() => setIs3DModalOpen(true)}
        />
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

      {/* ── FARM LOCATION & LEAFLET MAP MODAL ──────────────────────────────── */}
      <FarmLocationModal
        isOpen={isLocationModalOpen}
        onClose={() => setIsLocationModalOpen(false)}
        farm={activeFarm}
        onLocationUpdated={(updated) => {
          setActiveFarm(updated);
          setFarms(prev => prev.map(f => f.id === updated.id ? { ...f, ...updated } : f));
        }}
      />

    </div>
  );
}