import useStore from '../store/useStore';

class SimulatorService {
  constructor() {
    this.timer = null;
    this.intervalMs = 3000;
    this.isRunning = false;
    this.mode = 'random'; // random, increasing, decreasing, critical
  }

  setMode(mode) {
    this.mode = mode;
  }

  start() {
    if (this.isRunning) return;
    this.isRunning = true;
    
    // Log start
    useStore.getState().addActivity({
      message: 'Simulator Service Started',
      type: 'info'
    });

    this.timer = setInterval(() => {
      this.generateTelemetry();
    }, this.intervalMs);
  }

  stop() {
    if (!this.isRunning) return;
    this.isRunning = false;
    clearInterval(this.timer);
    this.timer = null;
    
    useStore.getState().addActivity({
      message: 'Simulator Service Stopped',
      type: 'warning'
    });
  }

  generateTelemetry() {
    const current = useStore.getState().telemetry;
    const mode = this.mode;
    
    // Helper to generate delta based on mode
    const getDelta = (min, max, incTrend, decTrend) => {
      if (mode === 'increasing') return (Math.random() * max) + incTrend;
      if (mode === 'decreasing') return (Math.random() * min) - decTrend;
      if (mode === 'critical') return (Math.random() * max * 3); // High variance
      // Random walk
      return (Math.random() * (max - min)) + min;
    };

    const newData = {
      temperature: Math.max(10, Math.min(45, current.temperature + getDelta(-0.5, 0.5, 0.2, 0.2))),
      humidity: Math.max(20, Math.min(100, current.humidity + getDelta(-2, 2, 1, 1))),
      soilMoisture: Math.max(0, Math.min(100, current.soilMoisture + getDelta(-1, 1, -0.5, 2))), // Soil tends to dry unless watered
      light: Math.max(0, current.light + getDelta(-500, 500, 100, 100)),
      ph: Math.max(0, Math.min(14, current.ph + getDelta(-0.1, 0.1, 0, 0))),
      n: Math.max(0, current.n + getDelta(-2, 2, 0, 1)),
      p: Math.max(0, current.p + getDelta(-1, 1, 0, 0.5)),
      k: Math.max(0, current.k + getDelta(-1.5, 1.5, 0, 0.8)),
      co2: Math.max(300, current.co2 + getDelta(-10, 10, 5, 5)),
      battery: Math.max(0, Math.min(100, current.battery - 0.01)), // Slowly drain
      rssi: Math.max(-100, Math.min(0, current.rssi + getDelta(-2, 2, 0, 0))),
    };

    // Round values
    Object.keys(newData).forEach(key => {
      if (['temperature', 'ph'].includes(key)) {
        newData[key] = parseFloat(newData[key].toFixed(1));
      } else {
        newData[key] = Math.round(newData[key]);
      }
    });

    useStore.getState().updateTelemetry(newData);

    // Occasional activity logs
    if (Math.random() > 0.8) {
      this.generateRandomActivity(newData);
    }
  }

  generateRandomActivity(data) {
    const activities = [
      { condition: data.temperature > 35, msg: `High temperature alert: ${data.temperature}°C`, type: 'error' },
      { condition: data.soilMoisture < 30, msg: `Low soil moisture: ${data.soilMoisture}%. Irrigation recommended.`, type: 'warning' },
      { condition: data.humidity > 85, msg: `High humidity: ${data.humidity}%. Check ventilation.`, type: 'warning' },
      { condition: Math.random() > 0.95, msg: 'Device "Pump 1" started automatically.', type: 'success' },
      { condition: Math.random() > 0.95, msg: 'AI Analysis finished: Crop health is optimal.', type: 'info' }
    ];

    const validActivities = activities.filter(a => a.condition);
    if (validActivities.length > 0) {
      const selected = validActivities[Math.floor(Math.random() * validActivities.length)];
      useStore.getState().addActivity({
        message: selected.msg,
        type: selected.type
      });
    } else if (Math.random() > 0.5) {
       useStore.getState().addActivity({
        message: `Telemetry updated: T=${data.temperature}°C, H=${data.humidity}%`,
        type: 'info'
      });
    }
  }
}

export default new SimulatorService();
