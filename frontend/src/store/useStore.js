import { create } from 'zustand';
import api from '../lib/api';

const useStore = create((set, get) => ({
  telemetry: {
    temperature: null,
    humidity: null,
    soilMoisture: null,
    light: null,
    ph: null,
    n: null,
    p: null,
    k: null,
    pump: null,
    co2: null,
    battery: null,
    rssi: null,
  },
  historicalData: [], // Array of telemetry objects with timestamp
  activities: [], // { id, timestamp, message, type }
  devices: [],
  isLoadingDevices: false,

  batches: [
    {
      id: '1',
      batch_code: 'L01',
      name: 'Dứa MD2 Vụ Mùa 2026',
      crop: 'Dứa MD2 (Pineapple)',
      farm: 'Main Farm',
      created_date: '2026-01-15T00:00:00Z',
      harvest_date: '2026-07-20T00:00:00Z',
      status: 'Growing',
      timeline_events: [
        { id: 1, step: 'Trồng chồi', description: 'Trồng 50.000 chồi dứa MD2 chuẩn GlobalGAP', event_date: '2026-01-15T08:00:00Z', is_completed: true, icon_type: 'Sprout' },
        { id: 2, step: 'Chăm sóc & Dinh dưỡng', description: 'Tưới nhỏ giọt bổ sung Kali, phòng ngừa thối nõn', event_date: '2026-03-15T08:00:00Z', is_completed: true, icon_type: 'Droplets' },
        { id: 3, step: 'Thu hoạch & Đóng gói', description: 'Thu hoạch đạt độ ngọt Brix > 14°, đóng thùng xuất khẩu', event_date: '2026-07-20T08:00:00Z', is_completed: false, icon_type: 'CheckCircle2' }
      ]
    }
  ],

  // Actions
  updateTelemetry: (newData) => set((state) => {
    const timestamp = new Date().toISOString();
    const telemetry = { ...state.telemetry, ...newData };
    const newEntry = { ...telemetry, timestamp };
    
    // Keep last 100 historical records
    const newHistory = [...state.historicalData, newEntry].slice(-100);
    
    return {
      telemetry,
      historicalData: newHistory
    };
  }),

  addActivity: (activity) => set((state) => {
    const newActivity = {
      id: Date.now().toString() + Math.random().toString(36).substr(2, 5),
      timestamp: new Date().toISOString(),
      ...activity
    };
    
    // Keep last 50 activities
    return {
      activities: [newActivity, ...state.activities].slice(0, 50)
    };
  }),

  // Devices Actions (API Integrated)
  fetchDevices: async (farmId) => {
    set({ isLoadingDevices: true });
    try {
      const response = await api.get(farmId ? `/devices/?farm_id=${farmId}` : '/devices/');
      const devices = response?.data || [];
      set({ devices });
      return devices;
    } catch (error) {
      console.error('Failed to fetch devices:', error);
      return [];
    } finally {
      set({ isLoadingDevices: false });
    }
  },

  addDevice: async (deviceData, farmId) => {
    try {
      const payload = { ...deviceData };
      if (farmId) payload.farm_id = farmId;
      const response = await api.post('/devices/', payload);
      set((state) => ({ devices: [...state.devices, response.data] }));
      return response.data;
    } catch (error) {
      console.error('Failed to add device:', error);
      throw error;
    }
  },
  
  updateDevice: async (id, updates) => {
    try {
      const response = await api.put(`/devices/${id}`, updates);
      set((state) => ({
        devices: state.devices.map(d => d.id === id ? { ...d, ...response.data } : d)
      }));
      return response.data;
    } catch (error) {
      console.error('Failed to update device:', error);
      throw error;
    }
  },
  
  deleteDevice: async (id) => {
    try {
      await api.delete(`/devices/${id}`);
      set((state) => ({
        devices: state.devices.filter(d => d.id !== id)
      }));
    } catch (error) {
      console.error('Failed to delete device:', error);
      throw error;
    }
  },

  // Batches Actions (API Integrated)
  fetchBatches: async (farmId) => {
    try {
      const data = await api.get(`/batches/?farm_id=${farmId}`);
      // FastAPI batch endpoints return the list directly, api.js returns response.data
      set({ batches: data || [] });
    } catch (error) {
      console.error('Failed to fetch batches:', error);
    }
  },

  addBatch: async (batchData, farmId) => {
    try {
      const payload = { ...batchData, farm_id: farmId };
      const data = await api.post('/batches/', payload);
      set((state) => ({ batches: [...state.batches, data] }));
      return data;
    } catch (error) {
      console.error('Failed to add batch:', error);
      throw error;
    }
  },
  
  updateBatch: async (id, updates) => {
    try {
      const data = await api.put(`/batches/${id}`, updates);
      set((state) => ({
        batches: state.batches.map(b => b.id === id ? { ...b, ...data } : b)
      }));
      return data;
    } catch (error) {
      console.error('Failed to update batch:', error);
      throw error;
    }
  },
  
  deleteBatch: async (id) => {
    try {
      await api.delete(`/batches/${id}`);
      set((state) => ({
        batches: state.batches.filter(b => b.id !== id)
      }));
    } catch (error) {
      console.error('Failed to delete batch:', error);
      throw error;
    }
  },

  // Farm Logs Actions
  farmLogs: [],
  fetchFarmLogs: async (farmId) => {
    try {
      const data = await api.get(`/logs/farm/${farmId}`);
      // FarmLog endpoints return ApiResponse format, so api interceptor returns { data: [...] }
      set({ farmLogs: data?.data || [] });
    } catch (error) {
      console.error('Failed to fetch farm logs:', error);
    }
  },

  addFarmLog: async (logData) => {
    try {
      const data = await api.post('/logs/', logData);
      // Returns ApiResponse, so we use data.data
      const newLog = data?.data;
      if (newLog) {
        set((state) => ({ farmLogs: [newLog, ...state.farmLogs] }));
      }
      return newLog;
    } catch (error) {
      console.error('Failed to add farm log:', error);
      throw error;
    }
  },
  
  // Projects states can be added here later in their respective phases
}));

export default useStore;
