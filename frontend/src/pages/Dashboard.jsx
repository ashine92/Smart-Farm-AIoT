import React, { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, BarChart, Bar, Cell } from 'recharts';
import { 
  Thermometer, Droplets, Sun, Activity, AlertTriangle, Cpu, Zap, 
  Wind, CloudRain, ShieldCheck, Play, Camera, Server, ChevronRight,
  MoreVertical, CheckCircle2, Clock, Loader2
} from 'lucide-react';
import { cn } from '../lib/utils';
import api from '../lib/api';
import { useTelemetryWebSocket } from '../hooks/useTelemetry';

export default function Dashboard() {
  const farmId = localStorage.getItem('farmId');
  const username = localStorage.getItem('username') || 'Nguyen Anh';
  
  const [data, setData] = useState([]);
  const [devices, setDevices] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [automations, setAutomations] = useState([]);
  
  // Real-time telemetry via custom hook
  const { liveData, isConnected, isPolling } = useTelemetryWebSocket(farmId);
  const [current, setCurrent] = useState({ temp: 0, hum: 0, soil: 0, light: 0 });
  const [loading, setLoading] = useState(true);

  const [activeTab, setActiveTab] = useState('Live');

  // Greeting logic
  const hour = new Date().getHours();
  const greeting = hour < 12 ? 'Good Morning' : hour < 18 ? 'Good Afternoon' : 'Good Evening';

  useEffect(() => {
    async function fetchDashboardData() {
      if (!farmId) {
        setLoading(false);
        return;
      }
      try {
        setLoading(true);
        // Fetch devices
        const deviceRes = await api.get(`/devices/?farm_id=${farmId}&limit=4`);
        setDevices(deviceRes.data || []);

        // Fetch telemetry history for chart
        const telemetryRes = await api.get(`/telemetry/farm/${farmId}/latest?limit=24`);
        if (telemetryRes.data && telemetryRes.data.length > 0) {
          const chartData = telemetryRes.data.map(item => {
            const date = new Date(item.timestamp);
            return {
              time: `${date.getHours()}:${date.getMinutes().toString().padStart(2, '0')}`,
              temp: item.temperature,
              hum: item.humidity
            };
          }).reverse();
          setData(chartData);

          // Set initial current from the latest historical data
          const latest = telemetryRes.data[0];
          setCurrent({
            temp: latest.temperature,
            hum: latest.humidity,
            soil: latest.soil_moisture || 45.0,
            light: latest.light_level || 850
          });
        }
        
        // Mock alerts/automations as backend might not have data for these yet
        setAlerts([
          { id: 1, message: 'Soil moisture critical in Zone B', time: '10m ago', type: 'danger', resolved: false },
          { id: 2, message: 'Pump A power anomaly detected', time: '1h ago', type: 'warning', resolved: false },
        ]);
        setAutomations([
          { id: 1, name: 'Morning Irrigation', status: 'active', trigger: '06:00 AM', lastRun: 'Today 06:00' },
        ]);

      } catch (err) {
        console.error("Failed to load dashboard data", err);
      } finally {
        setLoading(false);
      }
    }
    fetchDashboardData();
  }, [farmId]);

  // Update current state when live WebSocket data arrives
  useEffect(() => {
    if (liveData) {
      setCurrent({
        temp: liveData.temperature || current.temp,
        hum: liveData.humidity || current.hum,
        soil: liveData.soil_moisture || liveData.soil || current.soil,
        light: liveData.light_level || liveData.light || current.light
      });
      
      // Optionally update chart dynamically (append to data array)
      const date = new Date();
      const timeStr = `${date.getHours()}:${date.getMinutes().toString().padStart(2, '0')}`;
      setData(prev => {
        const newData = [...prev, { time: timeStr, temp: liveData.temperature, hum: liveData.humidity }];
        if (newData.length > 24) newData.shift();
        return newData;
      });
    }
  }, [liveData]);

  const statCards = [
    { title: 'Temperature', value: `${current.temp.toFixed(1)}°C`, icon: Thermometer, color: 'text-rose-500', bg: 'bg-rose-500/10', trend: '+0.5°C', trendType: 'up', data: [12, 14, 15, 18, 16, 20, 24] },
    { title: 'Humidity', value: `${current.hum.toFixed(1)}%`, icon: Droplets, color: 'text-blue-500', bg: 'bg-blue-500/10', trend: '-2%', trendType: 'down', data: [65, 62, 60, 68, 65, 63, 62] },
    { title: 'Soil Moisture', value: `${current.soil.toFixed(1)}%`, icon: Activity, color: 'text-primary', bg: 'bg-primary/10', trend: '-5%', trendType: 'down', data: [55, 52, 50, 48, 47, 46, 45] },
    { title: 'Light Level', value: `${current.light.toFixed(0)} lx`, icon: Sun, color: 'text-amber-500', bg: 'bg-amber-500/10', trend: '+120 lx', trendType: 'up', data: [400, 500, 600, 800, 750, 800, 850] }
  ];

  return (
    <div className="space-y-6 pb-8">
      
      {/* Header Section */}
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">{greeting}, {username}</h1>
          <p className="text-muted-foreground mt-1">Here is what's happening in your farm today.</p>
        </div>
        <div className="flex items-center gap-3 bg-white dark:bg-slate-900 border border-border/50 px-4 py-2 rounded-xl shadow-sm">
          {isConnected ? (
            <>
              <div className="relative flex h-3 w-3">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-success opacity-75"></span>
                <span className="relative inline-flex rounded-full h-3 w-3 bg-success"></span>
              </div>
              <span className="text-sm font-medium">WebSocket: <span className="text-success">Live</span></span>
            </>
          ) : isPolling ? (
            <>
              <Loader2 size={14} className="animate-spin text-warning" />
              <span className="text-sm font-medium text-warning">Polling Fallback</span>
            </>
          ) : (
            <>
              <div className="relative flex h-3 w-3">
                <span className="relative inline-flex rounded-full h-3 w-3 bg-danger"></span>
              </div>
              <span className="text-sm font-medium text-danger">Disconnected</span>
            </>
          )}
        </div>
      </div>

      {loading && data.length === 0 ? (
        <div className="flex justify-center items-center py-20"><Loader2 className="animate-spin text-primary" size={32} /></div>
      ) : (
      <>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {statCards.map((stat, i) => (
          <motion.div 
            key={i} 
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: i * 0.1 }}
            className="glass-card p-5 flex flex-col group cursor-pointer"
          >
            <div className="flex justify-between items-start mb-4">
              <div className={cn("p-2.5 rounded-xl", stat.bg, stat.color)}>
                <stat.icon size={20} />
              </div>
              <div className={cn(
                "px-2 py-1 rounded-md text-xs font-bold",
                stat.trendType === 'up' ? "text-success bg-success/10" : "text-danger bg-danger/10"
              )}>
                {stat.trendType === 'up' ? '↗' : '↘'} {stat.trend}
              </div>
            </div>
            
            <div>
              <h3 className="text-2xl font-bold tracking-tight">{stat.value}</h3>
              <p className="text-muted-foreground text-sm font-medium">{stat.title}</p>
            </div>

            {/* Mini Chart */}
            <div className="h-10 mt-4 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={stat.data.map(val => ({ value: val }))}>
                  <Bar dataKey="value" radius={[2, 2, 0, 0]}>
                    {stat.data.map((_, index) => (
                      <Cell key={`cell-${index}`} fill={index === stat.data.length - 1 ? 'currentColor' : 'currentColor'} className={cn(stat.color, index === stat.data.length - 1 ? "opacity-100" : "opacity-30")} />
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
          
          {/* AI Insight Card */}
          <motion.div 
            initial={{ opacity: 0, scale: 0.98 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ delay: 0.3 }}
            className="relative overflow-hidden glass-card p-6 border-primary/20 bg-gradient-to-r from-primary/5 to-transparent"
          >
            <div className="absolute top-0 right-0 p-4 opacity-10 text-primary">
              <Zap size={120} />
            </div>
            <div className="relative z-10 flex flex-col sm:flex-row gap-4 items-start sm:items-center justify-between">
              <div className="flex gap-4">
                <div className="w-12 h-12 rounded-full bg-primary/20 flex items-center justify-center text-primary flex-shrink-0 shadow-inner">
                  <span className="text-xl">💡</span>
                </div>
                <div>
                  <h3 className="text-lg font-bold text-foreground flex items-center gap-2">
                    AI Recommendation
                    <span className="px-2 py-0.5 rounded-full bg-primary/20 text-primary text-[10px] font-bold uppercase tracking-wider">High Priority</span>
                  </h3>
                  <p className="text-muted-foreground text-sm mt-1">
                    Soil moisture is decreasing rapidly. Recommend watering <strong className="text-foreground">Zone A</strong> within 30 minutes to prevent plant stress.
                  </p>
                </div>
              </div>
              <button className="flex-shrink-0 bg-primary hover:bg-primary-hover text-white px-5 py-2.5 rounded-xl text-sm font-semibold shadow-lg shadow-primary/30 transition-all flex items-center justify-center gap-2 w-full sm:w-auto mt-3 sm:mt-0">
                <Play size={16} /> Run Automation
              </button>
            </div>
          </motion.div>

          {/* Sensor Chart */}
          <motion.div 
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.4 }}
            className="glass-card p-6"
          >
            <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center mb-6 gap-4">
              <h3 className="text-lg font-bold">Environmental Overview</h3>
              <div className="flex bg-slate-100 dark:bg-slate-800/50 p-1 rounded-lg border border-border/50 overflow-x-auto whitespace-nowrap scrollbar-hide max-w-full">
                {['Live', '1H', '24H', '7D', '30D'].map(tab => (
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
            <div className="h-[320px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={data} margin={{ top: 10, right: 0, left: -20, bottom: 0 }}>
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
                  <Area type="monotone" dataKey="temp" name="Temp (°C)" stroke="#10B981" strokeWidth={3} fillOpacity={1} fill="url(#colorTemp)" />
                  <Area type="monotone" dataKey="hum" name="Humidity (%)" stroke="#3B82F6" strokeWidth={3} fillOpacity={1} fill="url(#colorHum)" />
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
              <h3 className="text-lg font-bold">Device Status</h3>
              <button className="text-sm font-medium text-primary hover:underline flex items-center">
                View all <ChevronRight size={16} />
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {devices.length === 0 ? (
                <div className="col-span-2 text-center text-sm text-muted-foreground py-8 border border-dashed rounded-xl border-border/50">No devices found.</div>
              ) : (
                devices.map(device => (
                  <div key={device.id} className="p-4 rounded-xl border border-border/50 bg-slate-50/50 dark:bg-slate-800/30 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors group">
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
                          <p className="font-semibold text-sm truncate max-w-[120px]" title={device.name}>{device.name}</p>
                          <p className="text-xs text-muted-foreground flex items-center gap-1 mt-0.5">
                            <span className={cn("w-1.5 h-1.5 rounded-full", device.status === 'online' ? "bg-success" : "bg-muted-foreground")} />
                            {device.status === 'online' ? 'Online' : 'Offline'}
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
                      <div className="flex items-center gap-1"><Server size={12} /> SN: {device.thingsboard_id ? device.thingsboard_id.slice(0, 8) : 'N/A'}</div>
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
            {/* Dynamic Weather Background */}
            <div className="absolute top-0 right-0 w-32 h-32 bg-amber-500/20 rounded-full blur-[50px] -translate-y-1/2 translate-x-1/2" />
            
            <div className="flex justify-between items-start mb-6 relative z-10">
              <div>
                <h3 className="text-lg font-bold">Weather</h3>
                <p className="text-sm text-muted-foreground">Da Lat, Vietnam</p>
              </div>
              <Sun size={28} className="text-amber-500" />
            </div>
            <div className="relative z-10">
              <div className="flex items-end gap-2 mb-6">
                <span className="text-5xl font-black tracking-tighter">26°</span>
                <span className="text-lg font-bold text-muted-foreground pb-1">Sunny</span>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div className="bg-white/50 dark:bg-slate-800/50 p-3 rounded-xl border border-border/50">
                  <div className="flex items-center gap-2 text-muted-foreground mb-1"><CloudRain size={14} /> <span className="text-xs font-semibold">Rain</span></div>
                  <div className="font-bold">0%</div>
                </div>
                <div className="bg-white/50 dark:bg-slate-800/50 p-3 rounded-xl border border-border/50">
                  <div className="flex items-center gap-2 text-muted-foreground mb-1"><Wind size={14} /> <span className="text-xs font-semibold">Wind</span></div>
                  <div className="font-bold">12 km/h</div>
                </div>
                <div className="bg-white/50 dark:bg-slate-800/50 p-3 rounded-xl border border-border/50">
                  <div className="flex items-center gap-2 text-muted-foreground mb-1"><Sun size={14} /> <span className="text-xs font-semibold">UV Index</span></div>
                  <div className="font-bold">Very High</div>
                </div>
                <div className="bg-white/50 dark:bg-slate-800/50 p-3 rounded-xl border border-border/50">
                  <div className="flex items-center gap-2 text-muted-foreground mb-1"><Droplets size={14} /> <span className="text-xs font-semibold">Humidity</span></div>
                  <div className="font-bold">65%</div>
                </div>
              </div>
            </div>
          </motion.div>

          {/* Camera Feed */}
          <motion.div 
            initial={{ opacity: 0, x: 20 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.4 }}
            className="glass-card p-0 overflow-hidden group cursor-pointer"
          >
            <div className="p-4 border-b border-border/50 flex justify-between items-center bg-white dark:bg-slate-900 z-10 relative">
              <h3 className="font-bold flex items-center gap-2"><Camera size={16} className="text-primary" /> Camera Feed</h3>
              <span className="flex items-center gap-1 text-xs font-bold text-danger bg-danger/10 px-2 py-1 rounded-md">
                <span className="w-1.5 h-1.5 rounded-full bg-danger animate-pulse" /> LIVE
              </span>
            </div>
            <div className="relative aspect-video bg-slate-200 dark:bg-slate-800 overflow-hidden">
              <img src="https://images.unsplash.com/photo-1592982537447-6f296d9e18b8?q=80&w=2070&auto=format&fit=crop" alt="Farm Camera Feed" className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-700" />
              {/* Fake Bounding Box for AI */}
              <div className="absolute top-[20%] left-[30%] w-[20%] h-[40%] border-2 border-primary bg-primary/20 rounded-sm">
                <div className="absolute -top-6 left-[-2px] bg-primary text-white text-[10px] font-bold px-1.5 py-0.5 whitespace-nowrap rounded-sm">
                  Plant Health: 98%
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
              <h3 className="text-lg font-bold">Alerts & Logs</h3>
              <button className="p-1 text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 rounded-md">
                <MoreVertical size={16} />
              </button>
            </div>
            <div className="space-y-4">
              {alerts.length === 0 ? (
                 <div className="text-center text-sm text-muted-foreground py-4">No new alerts.</div>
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

          {/* Automations */}
          <motion.div 
            initial={{ opacity: 0, x: 20 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.6 }}
            className="glass-card p-6"
          >
            <h3 className="text-lg font-bold mb-4">Active Automations</h3>
            <div className="space-y-3">
              {automations.map(auto => (
                <div key={auto.id} className="p-3 bg-slate-50 dark:bg-slate-800/50 rounded-xl border border-border/50 flex justify-between items-center">
                  <div>
                    <h4 className="text-sm font-semibold text-foreground">{auto.name}</h4>
                    <p className="text-xs text-muted-foreground mt-1">Triggers: {auto.trigger}</p>
                  </div>
                  <div className="w-10 h-6 rounded-full bg-primary p-1 cursor-pointer shadow-inner">
                    <div className="w-4 h-4 rounded-full bg-white shadow-sm translate-x-4" />
                  </div>
                </div>
              ))}
            </div>
          </motion.div>

        </div>
      </div>
      </>
      )}
    </div>
  );
}
