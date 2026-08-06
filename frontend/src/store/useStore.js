import { create } from 'zustand';

const useStore = create((set, get) => ({
  telemetry: {
    temperature: 25.0,
    humidity: 60,
    soilMoisture: 45,
    light: 12000,
    ph: 6.5,
    n: 120,
    p: 40,
    k: 80,
    co2: 400,
    battery: 98,
    rssi: -45,
  },
  historicalData: [], // Array of telemetry objects with timestamp
  activities: [], // { id, timestamp, message, type }
  
  devices: [
    { id: '1', name: 'Main Water Pump', device_type: 'pump', status: 'online', is_active: true, thingsboard_id: 'tb-pump-01' },
    { id: 2, name: 'Zone A Temp Sensor', device_type: 'sensor', status: 'online', is_active: true, thingsboard_id: 'tb-sens-02' },
    { id: 3, name: 'Ventilation Fan', device_type: 'relay', status: 'offline', is_active: false, thingsboard_id: 'tb-fan-03' },
  ],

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
    const newEntry = { ...newData, timestamp };
    
    // Keep last 100 historical records
    const newHistory = [...state.historicalData, newEntry].slice(-100);
    
    return {
      telemetry: newData,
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

  // Devices Actions
  addDevice: (device) => set((state) => ({
    devices: [...state.devices, { ...device, id: Date.now().toString(), status: 'online' }]
  })),
  
  updateDevice: (id, updates) => set((state) => ({
    devices: state.devices.map(d => d.id === id ? { ...d, ...updates } : d)
  })),
  
  deleteDevice: (id) => set((state) => ({
    devices: state.devices.filter(d => d.id !== id)
  })),

  // Batches Actions
  addBatch: (batch) => set((state) => ({
    batches: [...state.batches, { ...batch, id: Date.now().toString() }]
  })),
  
  updateBatch: (id, updates) => set((state) => ({
    batches: state.batches.map(b => b.id === id ? { ...b, ...updates } : b)
  })),
  
  deleteBatch: (id) => set((state) => ({
    batches: state.batches.filter(b => b.id !== id)
  })),
  
  // Projects states can be added here later in their respective phases
}));

export default useStore;
