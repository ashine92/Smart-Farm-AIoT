import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { 
  Cpu, Search, Filter, Plus, Zap, Activity, Battery, Wifi,
  MoreVertical, Settings, Play, Square, Thermometer, Trash2, MapPin
} from 'lucide-react';
import { cn } from '../lib/utils';
import useStore from '../store/useStore';
import api from '../lib/api';
import DeviceFormModal from '../components/ui/DeviceFormModal';
import ConfirmDialog from '../components/ui/ConfirmDialog';
import toast from 'react-hot-toast';

export default function DeviceManagement({ embedded = false, farmId = null, onSwitchTab = null }) {
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState('all');
  
  // Modals
  const [isFormOpen, setIsFormOpen] = useState(false);
  const [editingDevice, setEditingDevice] = useState(null);
  const [deleteId, setDeleteId] = useState(null);
  const [currentFarmId, setCurrentFarmId] = useState(() => farmId || localStorage.getItem('farmId') || '');

  // Zustand Store
  const devices = useStore(state => state.devices);
  const isLoadingDevices = useStore(state => state.isLoadingDevices);
  const fetchDevices = useStore(state => state.fetchDevices);
  const addDevice = useStore(state => state.addDevice);
  const updateDevice = useStore(state => state.updateDevice);
  const deleteDevice = useStore(state => state.deleteDevice);
  const addActivity = useStore(state => state.addActivity);

  const [accessibleFarms, setAccessibleFarms] = useState([]);

  // Sync with incoming farmId prop
  useEffect(() => {
    if (farmId && farmId !== currentFarmId) {
      setCurrentFarmId(farmId);
      fetchDevices(farmId);
    }
  }, [farmId, fetchDevices]);

  useEffect(() => {
    let isCancelled = false;
    let refreshTimer;

    const initFarmsAndDevices = async () => {
      try {
        const [profileRes, farmsRes] = await Promise.all([
          api.get('/auth/me').catch(() => null),
          api.get('/farms?limit=100').catch(() => ({ data: [] }))
        ]);

        const farmList = farmsRes?.data || [];
        if (!isCancelled) setAccessibleFarms(farmList);

        const profileFarmId = profileRes?.data?.farm_id;
        const storedFarmId = localStorage.getItem('farmId');
        
        let targetFarmId = farmId || profileFarmId || storedFarmId;
        // Verify targetFarmId exists in accessible list
        if (targetFarmId && farmList.length > 0 && !farmList.some(f => f.id === targetFarmId)) {
          targetFarmId = '';
        }

        if (!isCancelled) {
          if (targetFarmId) {
            setCurrentFarmId(targetFarmId);
            localStorage.setItem('farmId', targetFarmId);
          }
          const loadedDevices = await fetchDevices(targetFarmId || undefined);
          if (!isCancelled && loadedDevices) {
            refreshThingsBoardStatus(loadedDevices);
          }
        }
      } catch (err) {
        console.error('Lỗi khởi tạo danh sách trang trại/thiết bị:', err);
      }
    };

    const refreshThingsBoardStatus = async (loadedDevices) => {
      await Promise.all(loadedDevices.map(async (device) => {
        const isActive = Boolean(device.is_active ?? device.metadata?.is_active);
        // If device is not started, strictly keep it offline and DO NOT query ThingsBoard
        if (!isActive) {
          if (device.status !== 'offline') {
            await updateDevice(device.id, { status: 'offline' });
          }
          return;
        }

        const deviceId = device.metadata?.thingsboard_id || device.thingsboard_id;
        const accessToken = device.metadata?.thingsboard_access_token || device.thingsboard_access_token;
        if (!deviceId || isCancelled) return;

        try {
          const lookup = await api.post('/devices/thingsboard/lookup', {
            device_id: deviceId,
            access_token: accessToken || undefined
          });
          const tbDevice = lookup?.data?.data || lookup?.data;
          const nextStatus = (tbDevice?.online && (tbDevice?.is_sending_data ?? true)) ? 'online' : 'offline';
          if (tbDevice && nextStatus !== device.status) {
            await updateDevice(device.id, {
              status: nextStatus
            });
          }
        } catch (error) {
          console.warn(`Không thể cập nhật trạng thái ThingsBoard cho ${device.name}:`, error.message);
        }
      }));
    };

    initFarmsAndDevices();
    refreshTimer = setInterval(async () => {
      const currentDevices = useStore.getState().devices;
      if (currentDevices && currentDevices.length > 0) {
        await refreshThingsBoardStatus(currentDevices);
      }
    }, 60000);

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
    const isActive = Boolean(device.is_active ?? device.metadata?.is_active);
    const newActive = !isActive;
    const deviceId = device.metadata?.thingsboard_id || device.thingsboard_id;
    const accessToken = device.metadata?.thingsboard_access_token || device.thingsboard_access_token;

    if (!newActive) {
      // STOPPING DEVICE:
      // Immediately set is_active: false and status: 'offline' without querying ThingsBoard
      useStore.setState((state) => ({
        devices: state.devices.map(d =>
          d.id === device.id ? { ...d, is_active: false, status: 'offline' } : d
        )
      }));
      try {
        await updateDevice(device.id, { is_active: false, status: 'offline' });
        toast.success(`${device.name} đã dừng hoạt động (Offline)`);
        addActivity({
          message: `User stopped device: ${device.name}`,
          type: 'info'
        });
      } catch (error) {
        useStore.setState((state) => ({
          devices: state.devices.map(d =>
            d.id === device.id ? { ...d, is_active: isActive, status: device.status } : d
          )
        }));
        toast.error(error.message || "Không thể dừng thiết bị");
      }
      return;
    }

    // STARTING DEVICE:
    // User pressed Start -> connect to ThingsBoard to check if device is actively sending data
    const toastId = toast.loading(`Đang kết nối tới ThingsBoard cho ${device.name}...`);
    try {
      let isTransmitting = false;
      let nextStatus = 'offline';

      if (deviceId && accessToken) {
        try {
          const lookup = await api.post('/devices/thingsboard/lookup', {
            device_id: deviceId,
            access_token: accessToken
          });
          const tbDevice = lookup?.data;
          isTransmitting = Boolean(tbDevice?.online && tbDevice?.is_sending_data);
          nextStatus = isTransmitting ? 'online' : 'offline';
        } catch (lookupErr) {
          console.warn('ThingsBoard lookup failed on start:', lookupErr.message);
        }
      }

      await updateDevice(device.id, { is_active: true, status: nextStatus });
      useStore.setState((state) => ({
        devices: state.devices.map(d =>
          d.id === device.id ? { ...d, is_active: true, status: nextStatus } : d
        )
      }));

      toast.dismiss(toastId);
      if (isTransmitting) {
        toast.success(`${device.name} đã kết nối ThingsBoard và đang gửi dữ liệu (Online)`);
      } else {
        toast(`${device.name} đã bật nhưng chưa nhận được dữ liệu từ ThingsBoard (Offline)`, { icon: '⚠️' });
      }

      addActivity({
        message: `User started device: ${device.name} (${nextStatus})`,
        type: isTransmitting ? 'success' : 'warning'
      });
    } catch (error) {
      toast.dismiss(toastId);
      toast.error(error.message || "Không thể khởi động thiết bị");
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

  const handleSaveDevice = async (deviceData, tbStatus) => {
    try {
      const targetFarmId = deviceData.farm_id || currentFarmId;
      // Preserve existing is_active when editing; default false for new devices
      const existingIsActive = editingDevice
        ? Boolean(editingDevice.is_active ?? editingDevice.metadata?.is_active)
        : false;
      const isOnline = existingIsActive && Boolean(tbStatus?.online && (tbStatus?.is_sending_data ?? true));
      const payload = {
        name: deviceData.name,
        device_type: deviceData.device_type,
        farm_id: targetFarmId,
        status: isOnline ? 'online' : 'offline',
        is_active: existingIsActive,
        metadata: {
          ...deviceData.metadata,
          farm_id: targetFarmId,
          thingsboard_id: deviceData.thingsboard_id,
          thingsboard_access_token: deviceData.thingsboard_access_token,
        }
      };
      if (editingDevice) {
        await updateDevice(editingDevice.id, payload);
        toast.success("Cập nhật thiết bị thành công");
        addActivity({ message: `Cập nhật thiết bị: ${payload.name}`, type: 'info' });
      } else {
        await addDevice(payload, targetFarmId);
        toast.success("Thêm thiết bị mới thành công");
        addActivity({ message: `Thêm thiết bị mới: ${payload.name}`, type: 'success' });
      }
      setEditingDevice(null);
      setIsFormOpen(false);
      if (targetFarmId) {
        fetchDevices(targetFarmId);
      }
    } catch (error) {
      toast.error(error.message || "Thao tác thất bại");
      throw error;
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
    if (filter === 'active') return Boolean(d.is_active ?? d.metadata?.is_active);
    return true;
  }).filter(d => d.name.toLowerCase().includes(search.toLowerCase()));

  const stats = [
    { label: 'Total Devices', value: devices.length, color: 'text-blue-500' },
    { label: 'Online', value: devices.filter(d => d.status === 'online').length, color: 'text-emerald-500' },
    { label: 'Active', value: devices.filter(d => Boolean(d.is_active ?? d.metadata?.is_active)).length, color: 'text-primary' },
    { label: 'Offline', value: devices.filter(d => d.status !== 'online').length, color: 'text-danger' }
  ];

  return (
    <div className="space-y-6 pb-8">
      {/* Header */}
      {!embedded ? (
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">Quản lý Thiết bị</h1>
            <p className="text-muted-foreground mt-1">
              Giám sát kết nối ThingsBoard và điều khiển máy bơm, rơ-le IoT.
              {currentFarmId && <span className="ml-2 text-xs">Farm ID: {currentFarmId}</span>}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            {accessibleFarms.length > 0 && (
              <select
                value={currentFarmId}
                onChange={(e) => {
                  const fId = e.target.value;
                  setCurrentFarmId(fId);
                  if (fId) {
                    localStorage.setItem('farmId', fId);
                  } else {
                    localStorage.removeItem('farmId');
                  }
                  fetchDevices(fId || undefined);
                }}
                className="bg-white dark:bg-slate-900 border border-border/80 text-foreground px-3 py-2 rounded-xl text-sm font-medium shadow-sm focus:outline-none focus:ring-1 focus:ring-primary"
              >
                <option value="">Tất cả trang trại</option>
                {accessibleFarms.map(f => (
                  <option key={f.id} value={f.id}>
                    {f.name} {f.location ? `(${f.location})` : ''}
                  </option>
                ))}
              </select>
            )}
            <button onClick={openAdd} className="bg-primary hover:bg-primary-hover text-white px-4 py-2 rounded-xl shadow-md shadow-primary/20 transition-colors flex items-center gap-2 font-medium">
              <Plus size={16} /> Thêm thiết bị
            </button>
          </div>
        </div>
      ) : (
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-2 border-b border-border/40">
          <div>
            <h2 className="text-base font-bold text-foreground flex items-center gap-2">
              <Cpu size={18} className="text-primary" />
              <span>Hạ Tầng Thiết Bị & Trạm Đo IoT</span>
            </h2>
            <p className="text-xs text-muted-foreground mt-0.5">
              Đồng bộ dữ liệu ThingsBoard Cloud, trạng thái cảm biến và điều khiển máy bơm 2 bước
            </p>
          </div>
          <div className="flex items-center gap-2.5">
            <button onClick={openAdd} className="bg-primary hover:bg-primary-hover text-white px-3.5 py-1.5 rounded-lg shadow-sm text-xs transition-colors flex items-center gap-1.5 font-medium cursor-pointer">
              <Plus size={14} /> Thêm thiết bị mới
            </button>
          </div>
        </div>
      )}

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
                "px-4 py-2 rounded-lg text-sm font-medium capitalize transition-colors whitespace-nowrap",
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
          {filteredDevices.map((device, i) => {
            const isActive = Boolean(device.is_active ?? device.metadata?.is_active);
            return (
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
                  <span className="text-xs font-medium capitalize text-muted-foreground">
                    {device.status}
                  </span>
                </div>
                <div className="flex items-center gap-1">
                   <button onClick={() => setDeleteId(device.id)} className="p-1 text-muted-foreground hover:text-danger rounded transition-colors"><Trash2 size={16} /></button>
                </div>
              </div>

              <div className="p-5 flex-1">
                <div className="flex items-start gap-4">
                  <div className={cn(
                    "p-3 rounded-2xl",
                    device.status === 'online' ? "bg-primary/10 text-primary" : "bg-muted text-muted-foreground"
                  )}>
                    {getIcon(device.device_type)}
                  </div>
                  <div className="min-w-0 flex-1">
                    <h3 className="font-bold text-foreground text-base truncate">{device.name}</h3>
                    <p className="text-xs text-muted-foreground flex items-center gap-1.5 mt-1 font-medium">
                      <MapPin size={13} className="text-primary shrink-0" />
                      <span className="truncate">
                        {accessibleFarms.find(f => f.id === (device.farm_id || device.metadata?.farm_id))?.name 
                          || device.farm_name 
                          || 'Chưa gán Farm'}
                      </span>
                    </p>
                  </div>
                </div>

                <div className="mt-4 text-xs text-muted-foreground bg-slate-50 dark:bg-slate-800/40 p-2.5 rounded-lg border border-border/40 font-mono space-y-1">
                  <div className="flex justify-between items-center">
                    <span>ThingsBoard ID:</span>
                    <span className="font-semibold text-foreground truncate max-w-[140px]" title={device.metadata?.thingsboard_id || device.thingsboard_id}>
                      {(device.metadata?.thingsboard_id || device.thingsboard_id) ? `${(device.metadata?.thingsboard_id || device.thingsboard_id).slice(0, 10)}...` : 'Chưa gán'}
                    </span>
                  </div>
                </div>
              </div>

              {/* Actions */}
              <div className="px-5 py-4 border-t border-border/50 flex gap-3 relative z-10 bg-slate-50 dark:bg-slate-800/20">
                <button 
                  onClick={() => toggleDevice(device)}
                  disabled={!device.metadata?.thingsboard_id && !device.thingsboard_id}
                  title={(!device.metadata?.thingsboard_id && !device.thingsboard_id) ? "Cần cấu hình ThingsBoard Device ID trước" : (isActive ? "Nhấn để dừng lấy dữ liệu / thực thi" : "Nhấn để bắt đầu lấy dữ liệu / thực thi")}
                  className={cn(
                    "flex-1 flex items-center justify-center gap-2 py-2.5 rounded-xl text-sm font-semibold transition-colors shadow-sm",
                    isActive 
                      ? "bg-rose-500/10 text-rose-600 hover:bg-rose-500/20 border border-rose-500/30 dark:text-rose-400" 
                      : "bg-emerald-500/10 text-emerald-600 hover:bg-emerald-500/20 border border-emerald-500/30 dark:text-emerald-400",
                    (!device.metadata?.thingsboard_id && !device.thingsboard_id) && "opacity-40 cursor-not-allowed"
                  )}
                >
                  {isActive ? <Square size={15} fill="currentColor" /> : <Play size={15} fill="currentColor" />}
                  {isActive ? 'Stop' : 'Start'}
                </button>
                <button 
                  onClick={() => openEdit(device)} 
                  className="flex-1 flex items-center justify-center gap-2 py-2.5 bg-white dark:bg-slate-900 border border-border/80 rounded-xl text-sm font-medium hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors shadow-sm"
                >
                  <Settings size={15} /> Config
                </button>
              </div>
            </motion.div>
            );
          })}
        </AnimatePresence>
      </div>

      <DeviceFormModal 
        isOpen={isFormOpen} 
        onClose={() => setIsFormOpen(false)} 
        onSave={handleSaveDevice}
        initialData={editingDevice}
        farms={accessibleFarms}
        currentFarmId={currentFarmId}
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
