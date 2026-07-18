import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { 
  Cpu, Search, Filter, Plus, Zap, Wind, Sun, Droplets, 
  MoreVertical, Activity, Server, Power, Settings2, Loader2, RefreshCw, Thermometer
} from 'lucide-react';
import { cn } from '../lib/utils';
import api from '../lib/api';

export default function DeviceManagement() {
  const farmId = localStorage.getItem('farmId');
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState('all');
  const [devices, setDevices] = useState([]);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(null);

  const fetchDevices = async () => {
    if (!farmId) {
      setLoading(false);
      return;
    }
    try {
      setLoading(true);
      const res = await api.get(`/devices/?farm_id=${farmId}`);
      setDevices(res.data || []);
    } catch (err) {
      console.error("Failed to fetch devices", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDevices();
  }, [farmId]);

  const toggleDevice = async (id, currentStatus) => {
    try {
      setActionLoading(id);
      const newStatus = !currentStatus;
      await api.put(`/devices/${id}`, { is_active: newStatus });
      setDevices(prev => prev.map(d => d.id === id ? { ...d, is_active: newStatus } : d));
    } catch (err) {
      console.error("Failed to toggle device", err);
    } finally {
      setActionLoading(null);
    }
  };

  const filteredDevices = devices.filter(d => {
    if (filter === 'online') return d.status === 'online';
    if (filter === 'offline') return d.status !== 'online';
    if (filter === 'active') return d.is_active;
    return true;
  }).filter(d => d.name.toLowerCase().includes(search.toLowerCase()));

  const stats = [
    { label: 'Total Devices', value: devices.length, color: 'text-blue-500' },
    { label: 'Online', value: devices.filter(d => d.status === 'online').length, color: 'text-emerald-500' },
    { label: 'Active', value: devices.filter(d => d.is_active).length, color: 'text-primary' },
    { label: 'Offline', value: devices.filter(d => d.status !== 'online').length, color: 'text-danger' }
  ];

  return (
    <div className="space-y-6 pb-8">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Device Management</h1>
          <p className="text-muted-foreground mt-1">Monitor and control your IoT infrastructure.</p>
        </div>
        <div className="flex gap-3">
          <button className="bg-white dark:bg-slate-900 border border-border/50 text-foreground px-4 py-2 rounded-xl shadow-sm hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors flex items-center gap-2">
            <Filter size={16} /> Filter
          </button>
          <button className="bg-primary hover:bg-primary-hover text-white px-4 py-2 rounded-xl shadow-md shadow-primary/20 transition-all flex items-center gap-2 font-medium">
            <Plus size={16} /> Add Device
          </button>
        </div>
      </div>

      {/* KPI Overview */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {stats.map((stat, i) => (
          <div key={i} className="glass-card p-5 flex items-center gap-4">
            <div className={cn("w-12 h-12 rounded-full flex items-center justify-center bg-slate-100 dark:bg-slate-800", stat.color)}>
              <Cpu size={24} />
            </div>
            <div>
              <div className="text-2xl font-bold">{stat.value}</div>
              <div className="text-xs text-muted-foreground font-medium">{stat.label}</div>
            </div>
          </div>
        ))}
      </div>

      {/* Search and Filters bar */}
      <div className="glass-card p-2 flex flex-col md:flex-row gap-2">
        <div className="relative flex-1">
          <Search size={18} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
          <input 
            type="text" 
            placeholder="Search devices by name..." 
            className="w-full h-10 pl-10 pr-4 bg-transparent border-none focus:outline-none focus:ring-0 text-sm"
            value={search}
            onChange={e => setSearch(e.target.value)}
          />
        </div>
        <div className="w-px bg-border/50 hidden md:block mx-2" />
        <div className="flex gap-2">
          {['all', 'online', 'offline', 'active'].map(f => (
            <button 
              key={f}
              onClick={() => setFilter(f)}
              className={cn(
                "px-4 py-2 rounded-lg text-sm font-medium capitalize transition-all",
                filter === f ? "bg-slate-100 dark:bg-slate-800 text-foreground" : "text-muted-foreground hover:text-foreground hover:bg-slate-50 dark:hover:bg-slate-800/50"
              )}
            >
              {f}
            </button>
          ))}
          <button onClick={fetchDevices} className="p-2 border border-border/50 rounded-xl bg-white dark:bg-slate-900 text-muted-foreground hover:text-foreground hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors">
            <RefreshCw size={20} className={cn(loading && "animate-spin")} />
          </button>
        </div>
      </div>

      {/* Device Grid */}
      {loading ? (
        <div className="flex justify-center items-center py-20"><Loader2 className="animate-spin text-primary" size={32} /></div>
      ) : (
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        <AnimatePresence>
          {filteredDevices.map((device, i) => (
            <motion.div 
              key={device.id}
              initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, scale: 0.95 }} transition={{ delay: i * 0.05 }}
              className="glass-card p-0 overflow-hidden group border-border/50 hover:border-primary/30 transition-colors"
            >
              <div className={cn(
                "px-5 py-3 border-b flex justify-between items-center bg-opacity-50",
                device.status === 'online' ? "bg-emerald-500/5 border-emerald-500/10" : "bg-slate-500/5 border-slate-500/10"
              )}>
                <div className="flex items-center gap-2">
                  <span className={cn("w-2 h-2 rounded-full", device.status === 'online' ? "bg-emerald-500" : "bg-slate-500")} />
                  <span className="text-xs font-bold uppercase tracking-wider text-muted-foreground">
                    {device.status}
                  </span>
                </div>
                <button className="text-muted-foreground hover:text-foreground"><MoreVertical size={16} /></button>
              </div>

              <div className="p-5">
                <div className="flex items-start gap-4 mb-6">
                  <div className={cn(
                    "p-3 rounded-xl",
                    device.status === 'online' ? "bg-primary/10 text-primary" : "bg-muted text-muted-foreground"
                  )}>
                    {getIcon(device.type)}
                  </div>
                  <div>
                    <h3 className="font-bold text-foreground">{device.name}</h3>
                    <p className="text-xs text-muted-foreground flex items-center gap-1 mt-1">
                      <span className={cn("w-2 h-2 rounded-full", device.status === 'online' ? "bg-success" : "bg-danger")} />
                      {device.status === 'online' ? 'Online' : 'Offline'} • {device.zone}
                    </p>
                  </div>
                </div>
                <button className="p-2 text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 rounded-lg transition-colors">
                  <MoreVertical size={18} />
                </button>
              </div>

              {/* Metrics */}
              <div className="grid grid-cols-3 gap-2 mb-6 relative z-10">
                <div className="bg-slate-50 dark:bg-slate-800/50 rounded-lg p-2.5 flex flex-col items-center justify-center gap-1 border border-border/50">
                  <Battery size={16} className={device.battery < 20 ? 'text-danger' : 'text-muted-foreground'} />
                  <span className="text-xs font-semibold">{device.battery}%</span>
                </div>
                <div className="bg-slate-50 dark:bg-slate-800/50 rounded-lg p-2.5 flex flex-col items-center justify-center gap-1 border border-border/50">
                  <Wifi size={16} className={getSignalColor(device.signal)} />
                  <span className="text-xs font-semibold">{device.signal}%</span>
                </div>
                <div className="bg-slate-50 dark:bg-slate-800/50 rounded-lg p-2.5 flex flex-col items-center justify-center gap-1 border border-border/50">
                  <Activity size={16} className="text-muted-foreground" />
                  <span className="text-xs font-semibold">{device.latency}ms</span>
                </div>
              </div>

              {/* Actions */}
              <div className="mt-auto pt-4 border-t border-border/50 flex gap-2 relative z-10">
                {device.type !== 'sensor' && (
                  <button 
                    className={cn(
                      "flex-1 flex items-center justify-center gap-2 py-2 rounded-lg text-sm font-medium transition-all shadow-sm",
                      device.active 
                        ? "bg-danger/10 text-danger hover:bg-danger/20 border border-danger/20" 
                        : "bg-success/10 text-success hover:bg-success/20 border border-success/20"
                    )}
                    disabled={device.status === 'offline'}
                  >
                    {device.active ? <Square size={16} fill="currentColor" /> : <Play size={16} fill="currentColor" />}
                    {device.active ? 'Stop' : 'Start'}
                  </button>
                )}
                <button className="flex-1 flex items-center justify-center gap-2 py-2 bg-white dark:bg-slate-900 border border-border/80 rounded-lg text-sm font-medium hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors shadow-sm">
                  <Settings size={16} /> Config
                </button>
              </div>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
      )}
    </div>
  );
}
