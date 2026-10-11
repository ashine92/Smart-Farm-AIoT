import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { 
  Cpu, Search, Filter, Plus, Zap, Activity, Battery, Wifi,
  MoreVertical, Settings, Play, Square, Thermometer, Trash2
} from 'lucide-react';
import { cn } from '../lib/utils';
import useStore from '../store/useStore';
import api from '../lib/api';
import DeviceFormModal from '../components/ui/DeviceFormModal';
import ConfirmDialog from '../components/ui/ConfirmDialog';
import toast from 'react-hot-toast';

export default function DeviceManagement() {
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState('all');
  
  // Modals
  const [isFormOpen, setIsFormOpen] = useState(false);
  const [editingDevice, setEditingDevice] = useState(null);
  const [deleteId, setDeleteId] = useState(null);
  const [currentFarmId, setCurrentFarmId] = useState('');

  // Zustand Store
  const devices = useStore(state => state.devices);
  const isLoadingDevices = useStore(state => state.isLoadingDevices);
  const fetchDevices = useStore(state => state.fetchDevices);
  const addDevice = useStore(state => state.addDevice);
  const updateDevice = useStore(state => state.updateDevice);
  const deleteDevice = useStore(state => state.deleteDevice);
  const addActivity = useStore(state => state.addActivity);

  const resolveFarmId = async () => {
    const profile = await api.get('/auth/me');
    const farmId = profile?.data?.farm_id;
    if (farmId) {
      localStorage.setItem('farmId', farmId);
      setCurrentFarmId(farmId);
      return farmId;
    }
    setCurrentFarmId('');
    return null;
  };

  useEffect(() => {
    let isCancelled = false;
    const refreshThingsBoardStatus = async (loadedDevices) => {
      await Promise.all(loadedDevices.map(async (device) => {
        const deviceId = device.metadata?.thingsboard_id;
        const accessToken = device.metadata?.thingsboard_access_token;
        if (!deviceId || !accessToken || isCancelled) return;

        try {
          const lookup = await api.post('/devices/thingsboard/lookup', {
            device_id: deviceId,
            access_token: accessToken
          });
          const tbDevice = lookup?.data;
          if (tbDevice && (tbDevice.name !== device.name || (tbDevice.online ? 'online' : 'offline') !== device.status)) {
            await updateDevice(device.id, {
              name: tbDevice.name,
              status: tbDevice.online ? 'online' : 'offline'
            });
          }
        } catch (error) {
          console.warn(`Không thể cập nhật trạng thái ThingsBoard cho ${device.name}:`, error.message);
        }
      }));
    };

    let refreshTimer;
    resolveFarmId().then((farmId) => {
      if (!farmId) return [];
      return fetchDevices(farmId);
    }).then((loadedDevices) => {
      if (!isCancelled) {
        refreshThingsBoardStatus(loadedDevices);
        refreshTimer = setInterval(async () => {
          const currentDevices = useStore.getState().devices;
          await refreshThingsBoardStatus(currentDevices);
        }, 60000);
      }
    }).catch((error) => {
      if (!isCancelled) toast.error(error.message || 'Không thể xác định farm của tài khoản');
    });

    return () => {
      isCancelled = true;
      if (refreshTimer) clearInterval(refreshTimer);
    };
  }, [fetchDevices, updateDevice]);

  const getIcon = (type) => {
    switch(type) {
      case 'sensor': return <Thermometer size={24} />;
      case 'pump': return <Zap size={24} />;
      case 'relay': return <Cpu size={24} />;
      default: return <Cpu size={24} />;
    }
  };

  const getSignalColor = (signal) => {
    if (!signal) return 'text-muted-foreground';
    if (signal > 70) return 'text-success';
    if (signal > 30) return 'text-warning';
    return 'text-danger';
  };

  const toggleDevice = async (device) => {
    const newStatus = !device.is_active;
    try {
      await updateDevice(device.id, { is_active: newStatus });
      toast.success(`${device.name} has been ${newStatus ? 'started' : 'stopped'}`);
      addActivity({
        message: `User ${newStatus ? 'started' : 'stopped'} device: ${device.name}`,
        type: 'info'
      });
    } catch (error) {
      toast.error(error.message || "Failed to toggle device");
    }
  };

  const handleDelete = async () => {
    if (deleteId) {
      try {
        await deleteDevice(deleteId);
        toast.success("Device deleted successfully");
        addActivity({ message: `Device deleted`, type: 'warning' });
        setDeleteId(null);
      } catch (error) {
        toast.error(error.message || "Failed to delete device");
      }
    }
  };

  const handleSaveDevice = async (deviceData) => {
    try {
      const lookup = await api.post('/devices/thingsboard/lookup', {
        device_id: deviceData.thingsboard_id,
        access_token: deviceData.thingsboard_access_token
      });
      const tbDevice = lookup?.data;
      const payload = {
        name: tbDevice?.name || deviceData.name,
        device_type: deviceData.device_type,
        status: tbDevice?.online ? 'online' : 'offline',
        metadata: {
          ...deviceData.metadata,
          thingsboard_id: deviceData.thingsboard_id,
          thingsboard_access_token: deviceData.thingsboard_access_token
        }
      };
      if (editingDevice) {
        await updateDevice(editingDevice.id, payload);
        toast.success("Device updated successfully");
        addActivity({ message: `Device updated: ${payload.name}`, type: 'info' });
      } else {
        await addDevice(payload);
        toast.success("Device added successfully");
        addActivity({ message: `New device added: ${payload.name}`, type: 'success' });
      }
      setEditingDevice(null);
      setIsFormOpen(false);
    } catch (error) {
      toast.error(error.message || "Operation failed");
    }
  };

  const openAdd = () => {
    setEditingDevice(null);
    setIsFormOpen(true);
  };

  const openEdit = (device) => {
    setEditingDevice(device);
    setIsFormOpen(true);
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
          <p className="text-muted-foreground mt-1">
            Monitor and control your IoT infrastructure.
            {currentFarmId && <span className="ml-2 text-xs">Farm ID: {currentFarmId}</span>}
          </p>
        </div>
        <div className="flex gap-3">
          <button className="bg-white dark:bg-slate-900 border border-border/50 text-foreground px-4 py-2 rounded-xl shadow-sm hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors flex items-center gap-2">
            <Filter size={16} /> Filter
          </button>
          <button onClick={openAdd} className="bg-primary hover:bg-primary-hover text-white px-4 py-2 rounded-xl shadow-md shadow-primary/20 transition-all flex items-center gap-2 font-medium">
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
        <div className="flex gap-2 overflow-x-auto pb-1 md:pb-0">
          {['all', 'online', 'offline', 'active'].map(f => (
            <button 
              key={f}
              onClick={() => setFilter(f)}
              className={cn(
                "px-4 py-2 rounded-lg text-sm font-medium capitalize transition-all whitespace-nowrap",
                filter === f ? "bg-slate-100 dark:bg-slate-800 text-foreground" : "text-muted-foreground hover:text-foreground hover:bg-slate-50 dark:hover:bg-slate-800/50"
              )}
            >
              {f}
            </button>
          ))}
        </div>
      </div>

      {/* Device Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        <AnimatePresence>
          {filteredDevices.map((device, i) => (
            <motion.div 
              key={device.id}
              initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, scale: 0.95 }} transition={{ delay: i * 0.05 }}
              className="glass-card p-0 overflow-hidden group border-border/50 hover:border-primary/30 transition-colors flex flex-col"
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
                <div className="flex items-center gap-1">
                   <button onClick={() => setDeleteId(device.id)} className="p-1 text-muted-foreground hover:text-danger rounded transition-colors"><Trash2 size={16} /></button>
                </div>
              </div>

              <div className="p-5 flex-1">
                <div className="flex items-start gap-4 mb-6">
                  <div className={cn(
                    "p-3 rounded-xl",
                    device.status === 'online' ? "bg-primary/10 text-primary" : "bg-muted text-muted-foreground"
                  )}>
                    {getIcon(device.device_type)}
                  </div>
                  <div>
                    <h3 className="font-bold text-foreground">{device.name}</h3>
                    <p className="text-xs text-muted-foreground flex items-center gap-1 mt-1">
                      {device.zone || 'Zone A'} • {device.protocol || 'MQTT'}
                    </p>
                  </div>
                </div>
                
                {/* Metrics */}
                <div className="grid grid-cols-3 gap-2 mb-2 relative z-10">
                  <div className="bg-slate-50 dark:bg-slate-800/50 rounded-lg p-2.5 flex flex-col items-center justify-center gap-1 border border-border/50">
                    <Battery size={16} className={device.battery < 20 ? 'text-danger' : 'text-muted-foreground'} />
                    <span className="text-xs font-semibold">{device.battery || 98}%</span>
                  </div>
                  <div className="bg-slate-50 dark:bg-slate-800/50 rounded-lg p-2.5 flex flex-col items-center justify-center gap-1 border border-border/50">
                    <Wifi size={16} className={getSignalColor(device.signal || 85)} />
                    <span className="text-xs font-semibold">{device.signal || 85}%</span>
                  </div>
                  <div className="bg-slate-50 dark:bg-slate-800/50 rounded-lg p-2.5 flex flex-col items-center justify-center gap-1 border border-border/50">
                    <Activity size={16} className="text-muted-foreground" />
                    <span className="text-xs font-semibold">{device.latency || 24}ms</span>
                  </div>
                </div>
              </div>

              {/* Actions */}
              <div className="px-5 py-4 border-t border-border/50 flex gap-2 relative z-10 bg-slate-50 dark:bg-slate-800/20">
                {device.device_type !== 'sensor' ? (
                  <button 
                    onClick={() => toggleDevice(device)}
                    className={cn(
                      "flex-1 flex items-center justify-center gap-2 py-2 rounded-lg text-sm font-medium transition-all shadow-sm",
                      device.is_active 
                        ? "bg-danger/10 text-danger hover:bg-danger/20 border border-danger/20" 
                        : "bg-success/10 text-success hover:bg-success/20 border border-success/20"
                    )}
                    disabled={device.status === 'offline'}
                  >
                    {device.is_active ? <Square size={16} fill="currentColor" /> : <Play size={16} fill="currentColor" />}
                    {device.is_active ? 'Stop' : 'Start'}
                  </button>
                ) : (
                  <div className="flex-1"></div>
                )}
                <button onClick={() => openEdit(device)} className="flex-1 flex items-center justify-center gap-2 py-2 bg-white dark:bg-slate-900 border border-border/80 rounded-lg text-sm font-medium hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors shadow-sm">
                  <Settings size={16} /> Config
                </button>
              </div>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>

      <DeviceFormModal 
        isOpen={isFormOpen} 
        onClose={() => setIsFormOpen(false)} 
        onSave={handleSaveDevice}
        initialData={editingDevice}
      />

      <ConfirmDialog
        isOpen={!!deleteId}
        onCancel={() => setDeleteId(null)}
        onConfirm={handleDelete}
        title="Delete Device"
        message="Are you sure you want to delete this device? This action cannot be undone."
      />
    </div>
  );
}
