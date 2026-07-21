import React, { useState, useMemo } from 'react';
import { motion } from 'framer-motion';
import * as Recharts from 'recharts';
import { 
  TrendingUp, TrendingDown, Calendar, Download, Droplets, Zap, Activity, Sprout, ChevronDown, Lightbulb, Brain
} from 'lucide-react';
import { cn } from '../lib/utils';
import useStore from '../store/useStore';
import * as XLSX from 'xlsx';
import toast from 'react-hot-toast';

function computeLinearRegression(data, key) {
  const n = data.length;
  if (n < 2) return { slope: 0, intercept: 0 };
  let sumX = 0, sumY = 0, sumXY = 0, sumXX = 0;
  for (let i = 0; i < n; i++) {
    const x = i;
    const y = data[i][key];
    if (y !== undefined) {
      sumX += x;
      sumY += y;
      sumXY += x * y;
      sumXX += x * x;
    }
  }
  const slope = (n * sumXY - sumX * sumY) / (n * sumXX - sumX * sumX);
  const intercept = (sumY - slope * sumX) / n;
  return { slope, intercept };
}

export default function FarmAnalytics() {
  const [dateRange, setDateRange] = useState('Next 1 Hour');
  const historicalData = useStore(state => state.historicalData);
  
  // Forecast length based on selection (simulated, since our base interval is 3s, let's just generate N points)
  // For demo, we'll generate 20 points into the future
  const forecastLength = 20;

  const chartData = useMemo(() => {
    if (historicalData.length === 0) return [];

    const { slope, intercept } = computeLinearRegression(historicalData, 'temperature');
    
    // Map historical data
    const combined = historicalData.map((item, index) => {
      const date = new Date(item.timestamp);
      return {
        timestamp: item.timestamp,
        time: `${date.getHours()}:${date.getMinutes().toString().padStart(2, '0')}:${date.getSeconds().toString().padStart(2, '0')}`,
        actualTemp: item.temperature,
        projectedTemp: item.temperature, // smooth connection
        isPrediction: false
      };
    });

    // Generate future data
    const lastItem = historicalData[historicalData.length - 1];
    let lastTime = new Date(lastItem.timestamp);
    
    for (let i = 1; i <= forecastLength; i++) {
      const futureIndex = historicalData.length - 1 + i;
      const baseTemp = intercept + slope * futureIndex;
      const projectedTemp = baseTemp + (Math.random() - 0.5) * 1.5; // Add noise
      
      lastTime.setSeconds(lastTime.getSeconds() + 3); // Simulator interval is 3s
      
      combined.push({
        timestamp: lastTime.toISOString(),
        time: `${lastTime.getHours()}:${lastTime.getMinutes().toString().padStart(2, '0')}:${lastTime.getSeconds().toString().padStart(2, '0')}`,
        actualTemp: null,
        projectedTemp: parseFloat(projectedTemp.toFixed(1)),
        isPrediction: true
      });
    }

    return combined;
  }, [historicalData]);

  const insights = useMemo(() => {
    if (historicalData.length < 2) return "Insufficient data for AI prediction.";
    const { slope } = computeLinearRegression(historicalData, 'temperature');
    const tempChange = slope * forecastLength;
    
    if (tempChange > 0.5) {
      return `⚠️ Temperature is expected to increase by ${tempChange.toFixed(1)}°C shortly. Recommendation: Turn on ventilation fans and increase irrigation to prevent heat stress.`;
    } else if (tempChange < -0.5) {
      return `❄️ Temperature is expected to decrease by ${Math.abs(tempChange).toFixed(1)}°C. Recommendation: Check heating systems if drops below safe threshold.`;
    } else {
      return `✅ Temperature trend is stable. Crop environment is optimal. No action required.`;
    }
  }, [historicalData]);

  const handleExport = () => {
    if (historicalData.length === 0) {
      toast.error("No data available to export");
      return;
    }
    
    try {
      const wsHistory = XLSX.utils.json_to_sheet(historicalData);
      const wb = XLSX.utils.book_new();
      XLSX.utils.book_append_sheet(wb, wsHistory, "Historical Data");
      
      const forecastData = chartData.filter(d => d.isPrediction).map(d => ({
        Time: d.time,
        Timestamp: d.timestamp,
        ProjectedTemp: d.projectedTemp
      }));
      const wsForecast = XLSX.utils.json_to_sheet(forecastData);
      XLSX.utils.book_append_sheet(wb, wsForecast, "Forecast");
      
      XLSX.writeFile(wb, "Farm_Analytics_Report.xlsx");
      toast.success("Report exported successfully!");
      
      useStore.getState().addActivity({ message: "Exported Analytics Report to Excel", type: "info" });
    } catch (err) {
      toast.error("Failed to export report");
      console.error(err);
    }
  };

  const currentTemp = historicalData.length > 0 ? historicalData[historicalData.length - 1].temperature : 0;

  return (
    <div className="space-y-6 pb-8">
      
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Farm Analytics & AI Forecasting</h1>
          <p className="text-muted-foreground mt-1">Predictive ML models and data insights.</p>
        </div>
        <div className="flex gap-3">
          <div className="relative">
            <button className="bg-white dark:bg-slate-900 border border-border/50 text-foreground px-4 py-2 rounded-xl shadow-sm hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors flex items-center gap-2">
              <Calendar size={16} className="text-muted-foreground" />
              {dateRange}
              <ChevronDown size={14} className="text-muted-foreground ml-1" />
            </button>
          </div>
          <button onClick={handleExport} className="bg-primary hover:bg-primary-hover text-white px-4 py-2 rounded-xl shadow-md shadow-primary/20 transition-all flex items-center gap-2 font-medium">
            <Download size={16} /> Export Report
          </button>
        </div>
      </div>

      {/* Summary KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: 'Current Temp', value: `${currentTemp.toFixed(1)}°C`, icon: Activity, color: 'text-rose-500', bg: 'bg-rose-500/10', trend: '+0.2°C', isUp: true },
          { label: 'Water Saved (Est)', value: '1,245 L', icon: Droplets, color: 'text-blue-500', bg: 'bg-blue-500/10', trend: '+12%', isUp: true },
          { label: 'Energy Consumed', value: '340 kWh', icon: Zap, color: 'text-amber-500', bg: 'bg-amber-500/10', trend: '-5%', isUp: false },
          { label: 'Yield Prediction', value: '580 kg', icon: Sprout, color: 'text-primary', bg: 'bg-primary/10', trend: '+15%', isUp: true },
        ].map((stat, i) => (
          <motion.div 
            key={i} 
            initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.1 }}
            className="glass-card p-5"
          >
            <div className="flex justify-between items-start mb-4">
              <div className={cn("w-10 h-10 rounded-xl flex items-center justify-center", stat.bg, stat.color)}>
                <stat.icon size={20} />
              </div>
              <div className={cn("flex items-center gap-1 text-xs font-bold px-2 py-1 rounded-md", stat.isUp ? "text-success bg-success/10" : "text-danger bg-danger/10")}>
                {stat.isUp ? <TrendingUp size={12} /> : <TrendingDown size={12} />}
                {stat.trend}
              </div>
            </div>
            <div>
              <div className="text-2xl font-bold">{stat.value}</div>
              <div className="text-sm text-muted-foreground font-medium">{stat.label}</div>
            </div>
          </motion.div>
        ))}
      </div>

      {/* AI Insights Panel */}
      <motion.div 
        initial={{ opacity: 0, scale: 0.98 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: 0.2 }}
        className="glass-card p-6 bg-gradient-to-br from-primary/10 to-transparent border-primary/20"
      >
        <div className="flex items-center gap-3 mb-3">
          <div className="p-2 bg-primary text-white rounded-lg shadow-sm">
            <Brain size={20} />
          </div>
          <h3 className="text-lg font-bold text-primary">AI Recommendation</h3>
        </div>
        <p className="text-foreground/90 font-medium leading-relaxed">
          {insights}
        </p>
      </motion.div>

      {/* Main Charts Area */}
      <div className="grid grid-cols-1 gap-6">
        
        {/* ML Forecast Chart */}
        <motion.div 
          initial={{ opacity: 0, scale: 0.98 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: 0.3 }}
          className="glass-card p-6"
        >
          <div className="flex justify-between items-center mb-6">
            <div>
              <h3 className="text-lg font-bold">Temperature Forecast (Machine Learning)</h3>
              <p className="text-xs text-muted-foreground mt-1">Linear regression extrapolation based on recent telemetry trend.</p>
            </div>
          </div>
          <div className="h-[400px] w-full">
            <Recharts.ResponsiveContainer width="100%" height="100%">
              <Recharts.AreaChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                <defs>
                  <linearGradient id="colorActual" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#3B82F6" stopOpacity={0.3}/>
                    <stop offset="95%" stopColor="#3B82F6" stopOpacity={0}/>
                  </linearGradient>
                  <linearGradient id="colorProjected" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#F59E0B" stopOpacity={0.3}/>
                    <stop offset="95%" stopColor="#F59E0B" stopOpacity={0}/>
                  </linearGradient>
                </defs>
                <Recharts.CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                <Recharts.XAxis dataKey="time" stroke="hsl(var(--muted-foreground))" tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 12 }} axisLine={false} tickLine={false} minTickGap={30} />
                <Recharts.YAxis domain={['auto', 'auto']} stroke="hsl(var(--muted-foreground))" tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 12 }} axisLine={false} tickLine={false} />
                <Recharts.Tooltip 
                  contentStyle={{ backgroundColor: 'hsl(var(--card))', border: '1px solid hsl(var(--border))', borderRadius: '12px', boxShadow: 'var(--shadow-soft)' }}
                  itemStyle={{ fontWeight: 600 }}
                  labelStyle={{ color: 'hsl(var(--muted-foreground))', marginBottom: '8px' }}
                />
                <Recharts.Legend iconType="circle" wrapperStyle={{ fontSize: '12px', paddingTop: '20px' }} />
                
                <Recharts.Area 
                  type="monotone" 
                  dataKey="actualTemp" 
                  name="Historical Temp (°C)" 
                  stroke="#3B82F6" 
                  strokeWidth={3} 
                  fillOpacity={1} 
                  fill="url(#colorActual)" 
                  isAnimationActive={false}
                />
                <Recharts.Area 
                  type="monotone" 
                  dataKey="projectedTemp" 
                  name="AI Projected Temp (°C)" 
                  stroke="#F59E0B" 
                  strokeWidth={2} 
                  strokeDasharray="5 5" 
                  fillOpacity={1} 
                  fill="url(#colorProjected)" 
                  isAnimationActive={false}
                />
              </Recharts.AreaChart>
            </Recharts.ResponsiveContainer>
          </div>
        </motion.div>

      </div>
    </div>
  );
}
