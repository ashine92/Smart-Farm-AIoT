import React, { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { 
  Search, Plus, Filter, Cpu, Zap, Wind, Droplets, Sun, 
  MoreVertical, Activity, Battery, Wifi, Server, Play, Square, Settings
} from 'lucide-react';
import { cn } from '../lib/utils';

const mockDevices = [
  { id: 1, name: 'Irrigation Pump A', type: 'pump', zone: 'Zone 1', status: 'online', active: true, battery: 85, latency: 12, signal: 95 },
  { id: 2, name: 'Cooling Fan Main', type: 'fan', zone: 'Greenhouse', status: 'online', active: false, battery: 92, latency: 8, signal: 88 },
  { id: 3, name: 'Grow Light B', type: 'light', zone: 'Zone 2', status: 'offline', active: false, battery: 0, latency: 0, signal: 0 },
  { id: 4, name: 'Main Water Valve', type: 'valve', zone: 'Central', status: 'online', active: true, battery: 100, latency: 15, signal: 92 },
  { id: 5, name: 'Soil Sensor Node 1', type: 'sensor', zone: 'Zone 1', status: 'online', active: true, battery: 45, latency: 45, signal: 60 },
  { id: 6, name: 'Temp/Humid Node 2', type: 'sensor', zone: 'Greenhouse', status: 'online', active: true, battery: 15, latency: 120, signal: 35 },
];

export default function DeviceManagement() {
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState('all');

  const filteredDevices = mockDevices.filter(d => {
    if (filter !== 'all' && d.status !== filter) return false;
    if (search && !d.name.toLowerCase().includes(search.toLowerCase())) return false;
    return true;
  });

  const getIcon = (type) => {
    switch (type) {
      case 'pump': return <Zap size={20} />;
      case 'fan': return <Wind size={20} />;
      case 'light': return <Sun size={20} />;
      case 'valve': return <Droplets size={20} />;
      case 'sensor': return <Activity size={20} />;
      default: return <Cpu size={20} />;
    }
  };

  const getSignalColor = (signal) => {
    if (signal > 70) return 'text-success';
    if (signal > 30) return 'text-warning';
    return 'text-danger';
  };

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
        {[
          { label: 'Total Devices', value: '24', icon: Cpu, color: 'text-blue-500', bg: 'bg-blue-500/10' },
          { label: 'Online', value: '21', icon: Wifi, color: 'text-success', bg: 'bg-success/10' },
          { label: 'Offline', value: '3', icon: Server, color: 'text-danger', bg: 'bg-danger/10' },
          { label: 'Low Battery', value: '2', icon: Battery, color: 'text-warning', bg: 'bg-warning/10' },
        ].map((stat, i) => (
          <motion.div 
            key={i} 
            initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.1 }}
            className="glass-card p-5 flex items-center gap-4"
          >
            <div className={cn("w-12 h-12 rounded-full flex items-center justify-center", stat.bg, stat.color)}>
              <stat.icon size={24} />
            </div>
            <div>
              <div className="text-2xl font-bold">{stat.value}</div>
              <div className="text-xs text-muted-foreground font-medium">{stat.label}</div>
            </div>
          </motion.div>
        ))}
      </div>

      {/* Search and Filters bar */}
      <div className="glass-card p-2 flex flex-col md:flex-row gap-2">
        <div className="relative flex-1">
          <Search size={18} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
          <input 
            type="text" 
            placeholder="Search devices by name or zone..." 
            className="w-full h-10 pl-10 pr-4 bg-transparent border-none focus:outline-none focus:ring-0 text-sm"
            value={search}
            onChange={e => setSearch(e.target.value)}
          />
        </div>
        <div className="w-px bg-border/50 hidden md:block mx-2" />
        <div className="flex gap-2">
          {['all', 'online', 'offline'].map(f => (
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
        </div>
      </div>

      {/* Device Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-6">
        <AnimatePresence>
          {filteredDevices.map((device, i) => (
            <motion.div 
              key={device.id}
              initial={{ opacity: 0, scale: 0.95 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.95 }} transition={{ delay: i * 0.05 }}
              className="glass-card p-6 flex flex-col group relative overflow-hidden"
            >
              {/* Background Glow based on status */}
              <div className={cn(
                "absolute -top-10 -right-10 w-32 h-32 rounded-full blur-[60px] opacity-20 pointer-events-none transition-colors",
                device.status === 'online' ? "bg-success" : "bg-danger"
              )} />

              <div className="flex justify-between items-start mb-4 relative z-10">
                <div className="flex items-center gap-3">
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

    </div>
  );
}
