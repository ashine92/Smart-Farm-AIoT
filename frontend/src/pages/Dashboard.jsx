import React, { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';
import { Thermometer, Droplets, Sun, Activity, AlertTriangle, Server, CheckCircle2, Zap } from 'lucide-react';

const mockData = Array.from({ length: 20 }).map((_, i) => ({
  time: new Date(Date.now() - (20 - i) * 2000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
  temp: 20 + Math.random() * 5,
  hum: 50 + Math.random() * 15,
}));

const mockDevices = [
  { id: 1, name: 'Bơm nước khu A', type: 'pump', status: 'online', active: true },
  { id: 2, name: 'Quạt hút nhiệt', type: 'fan', status: 'online', active: false },
  { id: 3, name: 'Cảm biến đất B', type: 'sensor', status: 'offline', active: false },
];

const mockAlerts = [
  { id: 1, message: 'Độ ẩm đất khu B đang thấp (45%)', time: '10 phút trước', type: 'warning' },
  { id: 2, message: 'Mất kết nối cảm biến đất B', time: '1 giờ trước', type: 'error' },
];

export default function Dashboard() {
  const [data, setData] = useState(mockData);
  const [current, setCurrent] = useState({ temp: 24.5, hum: 62.1, soil: 45.0, light: 850 });

  // Simulate WebSocket Live Telemetry
  useEffect(() => {
    const ws = new WebSocket(`ws://${window.location.hostname}:8000/api/v1/telemetry/ws/farm/default`);
    
    ws.onmessage = (event) => {
      const live = JSON.parse(event.data);
      setCurrent({ temp: live.temperature, hum: live.humidity, soil: live.soil_moisture, light: live.light_level });
      
      setData(prev => {
        const newData = [...prev, {
          time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
          temp: live.temperature,
          hum: live.humidity
        }];
        if (newData.length > 20) newData.shift();
        return newData;
      });
    };

    return () => ws.close();
  }, []);

  const statCards = [
    { title: 'Nhiệt độ', value: `${current.temp.toFixed(1)}°C`, icon: Thermometer, color: '#00FFA3', glow: 'rgba(0,255,163,0.3)', trend: '+0.5°C', trendType: 'up' },
    { title: 'Độ ẩm', value: `${current.hum.toFixed(1)}%`, icon: Droplets, color: '#00B8FF', glow: 'rgba(0,184,255,0.3)', trend: '-2%', trendType: 'down' },
    { title: 'Độ ẩm đất', value: `${current.soil.toFixed(1)}%`, icon: Activity, color: '#FF3366', glow: 'rgba(255,51,102,0.3)', trend: '-5%', trendType: 'down' },
    { title: 'Ánh sáng', value: `${current.light.toFixed(0)} lx`, icon: Sun, color: '#F59E0B', glow: 'rgba(245,158,11,0.3)', trend: '+120 lx', trendType: 'up' }
  ];

  const containerVariants = {
    hidden: { opacity: 0 },
    visible: { opacity: 1, transition: { staggerChildren: 0.1 } }
  };

  const itemVariants = {
    hidden: { y: 20, opacity: 0 },
    visible: { y: 0, opacity: 1 }
  };

  return (
    <div className="p-8 h-full overflow-y-auto text-primary">
      {/* Hero Header */}
      <motion.div initial={{ opacity: 0, y: -20 }} animate={{ opacity: 1, y: 0 }} className="mb-8 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-grotesk font-bold text-transparent bg-clip-text bg-gradient-to-r from-hyper-green to-cyber-blue">
            TB Dashboard
          </h1>
          <p className="text-secondary mt-2 font-inter">Giám sát và phân tích thông số môi trường theo thời gian thực</p>
        </div>
        <div className="flex items-center gap-3 bg-green-500/10 border border-green-500/20 px-5 py-2.5 rounded-full text-green-500 font-semibold text-sm shadow-[0_0_15px_rgba(34,197,94,0.2)]">
          <CheckCircle2 size={18} />
          Hệ thống hoạt động ổn định
        </div>
      </motion.div>

      {/* Stats Grid */}
      <motion.div variants={containerVariants} initial="hidden" animate="visible" className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
        {statCards.map((stat, i) => (
          <motion.div key={i} variants={itemVariants} whileHover={{ y: -5, boxShadow: `0 10px 25px ${stat.glow}` }} className="glass-panel p-6 flex flex-col justify-between">
            <div className="absolute top-0 left-0 w-full h-1" style={{ background: stat.color, boxShadow: `0 0 10px ${stat.color}` }} />
            <div className="flex justify-between items-start mb-4">
              <div className="p-3 rounded-xl" style={{ background: `${stat.color}15`, color: stat.color }}>
                <stat.icon size={24} />
              </div>
              <div className={`px-2 py-1 rounded-md text-xs font-bold ${stat.trendType === 'up' ? 'text-green-500 bg-green-500/10' : 'text-red-500 bg-red-500/10'}`}>
                {stat.trend}
              </div>
            </div>
            <div>
              <h3 className="text-3xl font-grotesk font-bold tracking-tight" style={{ color: stat.color, textShadow: `0 0 15px ${stat.glow}` }}>{stat.value}</h3>
              <p className="text-secondary font-inter text-sm mt-1">{stat.title}</p>
            </div>
          </motion.div>
        ))}
      </motion.div>

      {/* Bento Grid Layout */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        
        {/* Main Chart (Spans 2 columns) */}
        <motion.div initial={{ opacity: 0, scale: 0.95 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: 0.4 }} className="glass-panel p-6 h-[420px] lg:col-span-2 flex flex-col">
          <div className="flex justify-between items-center mb-6">
            <h3 className="text-lg font-bold font-inter text-primary flex items-center gap-2">
              <Activity size={18} className="text-hyper-green" /> 
              Biến động Nhiệt độ & Độ ẩm
            </h3>
            {/* Fake Tab Controls */}
            <div className="flex gap-2 bg-[var(--bg-input)] p-1 rounded-lg border border-[var(--border-color)]">
              <button className="px-3 py-1 rounded-md text-xs font-semibold bg-[var(--color-primary)] text-white shadow-sm">Live</button>
              <button className="px-3 py-1 rounded-md text-xs font-semibold text-secondary hover:text-primary">1H</button>
              <button className="px-3 py-1 rounded-md text-xs font-semibold text-secondary hover:text-primary">24H</button>
            </div>
          </div>
          <div className="flex-1 min-h-0">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                <defs>
                  <linearGradient id="colorTemp" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#00FFA3" stopOpacity={0.5}/>
                    <stop offset="95%" stopColor="#00FFA3" stopOpacity={0}/>
                  </linearGradient>
                  <linearGradient id="colorHum" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#00B8FF" stopOpacity={0.5}/>
                    <stop offset="95%" stopColor="#00B8FF" stopOpacity={0}/>
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border-color)" vertical={false} />
                <XAxis dataKey="time" stroke="var(--text-muted)" tick={{ fill: 'var(--text-secondary)', fontSize: 11 }} tickMargin={10} />
                <YAxis stroke="var(--text-muted)" tick={{ fill: 'var(--text-secondary)', fontSize: 11 }} />
                <Tooltip 
                  contentStyle={{ backgroundColor: 'var(--bg-card)', border: '1px solid var(--border-color)', borderRadius: '12px', boxShadow: 'var(--shadow-lg)' }} 
                  itemStyle={{ color: 'var(--text-primary)' }}
                />
                <Area type="monotone" dataKey="temp" name="Nhiệt độ (°C)" stroke="#00FFA3" strokeWidth={3} fillOpacity={1} fill="url(#colorTemp)" />
                <Area type="monotone" dataKey="hum" name="Độ ẩm (%)" stroke="#00B8FF" strokeWidth={3} fillOpacity={1} fill="url(#colorHum)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </motion.div>

        {/* Side Panels (Spans 1 column) */}
        <div className="flex flex-col gap-6 h-[420px]">
          
          {/* Alerts Panel */}
          <motion.div initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.5 }} className="glass-panel p-5 flex-1 flex flex-col">
            <h3 className="text-base font-bold mb-4 text-primary flex items-center gap-2">
              <AlertTriangle size={16} className="text-alert-coral" />
              Cảnh báo & Sự cố
            </h3>
            <div className="flex flex-col gap-3 overflow-y-auto pr-2 custom-scrollbar">
              {mockAlerts.map(alert => (
                <div key={alert.id} className="p-3 rounded-lg border border-[var(--border-color)] bg-[var(--bg-input)] flex items-start gap-3 hover:bg-[var(--bg-card-hover)] transition-colors">
                  <div className={`mt-0.5 w-2 h-2 rounded-full flex-shrink-0 ${alert.type === 'error' ? 'bg-alert-coral shadow-[0_0_8px_rgba(255,51,102,0.6)]' : 'bg-amber-500 shadow-[0_0_8px_rgba(245,158,11,0.6)]'}`} />
                  <div>
                    <p className="text-sm text-primary font-medium leading-tight">{alert.message}</p>
                    <p className="text-xs text-muted mt-1">{alert.time}</p>
                  </div>
                </div>
              ))}
            </div>
          </motion.div>

          {/* Devices Panel */}
          <motion.div initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.6 }} className="glass-panel p-5 flex-1 flex flex-col">
            <h3 className="text-base font-bold mb-4 text-primary flex items-center gap-2">
              <Server size={16} className="text-cyber-blue" />
              Thiết bị điều khiển
            </h3>
            <div className="flex flex-col gap-3 overflow-y-auto pr-2 custom-scrollbar">
              {mockDevices.map(device => (
                <div key={device.id} className="p-3 rounded-lg border border-[var(--border-color)] bg-[var(--bg-input)] flex items-center justify-between hover:bg-[var(--bg-card-hover)] transition-colors">
                  <div className="flex items-center gap-3">
                    <div className={`p-2 rounded-md ${device.active ? 'bg-hyper-green/20 text-hyper-green' : 'bg-[var(--bg-secondary)] text-muted'}`}>
                      <Zap size={14} />
                    </div>
                    <div>
                      <p className="text-sm text-primary font-medium">{device.name}</p>
                      <p className="text-xs text-muted flex items-center gap-1">
                        <span className={`w-1.5 h-1.5 rounded-full ${device.status === 'online' ? 'bg-hyper-green' : 'bg-muted'}`} />
                        {device.status === 'online' ? 'Trực tuyến' : 'Ngoại tuyến'}
                      </p>
                    </div>
                  </div>
                  {/* Toggle Switch */}
                  <div className={`w-10 h-5 rounded-full p-0.5 cursor-pointer transition-colors ${device.active ? 'bg-hyper-green' : 'bg-gray-500/50'}`}>
                    <div className={`w-4 h-4 rounded-full bg-white transition-transform ${device.active ? 'translate-x-5' : 'translate-x-0'}`} />
                  </div>
                </div>
              ))}
            </div>
          </motion.div>
          
        </div>

      </div>
    </div>
  );
}
