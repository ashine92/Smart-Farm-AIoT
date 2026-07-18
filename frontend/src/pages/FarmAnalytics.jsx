import React, { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { 
  BarChart as RechartsBarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip as RechartsTooltip, ResponsiveContainer, 
  LineChart, Line, Legend, AreaChart, Area, PieChart, Pie, Cell
} from 'recharts';
import { 
  TrendingUp, TrendingDown, Calendar, Download, Droplets, Zap, Activity, Sprout, ChevronDown, Loader2
} from 'lucide-react';
import { cn } from '../lib/utils';
import api from '../lib/api';

// Mock Data (Fallback)
const waterConsumptionData = [
  { name: 'Mon', zone1: 120, zone2: 80, zone3: 50 },
  { name: 'Tue', zone1: 132, zone2: 90, zone3: 45 },
  { name: 'Wed', zone1: 101, zone2: 85, zone3: 55 },
  { name: 'Thu', zone1: 134, zone2: 100, zone3: 40 },
  { name: 'Fri', zone1: 90, zone2: 75, zone3: 35 },
  { name: 'Sat', zone1: 110, zone2: 85, zone3: 45 },
  { name: 'Sun', zone1: 125, zone2: 95, zone3: 50 },
];

const cropYieldData = [
  { month: 'Jan', projected: 400, actual: 420 },
  { month: 'Feb', projected: 450, actual: 440 },
  { month: 'Mar', projected: 500, actual: 510 },
  { month: 'Apr', projected: 480, actual: 490 },
  { month: 'May', projected: 550, actual: 560 },
  { month: 'Jun', projected: 600, actual: 580 },
];

const energyUsageData = [
  { name: 'Pumps', value: 45, color: '#10B981' },
  { name: 'Lights', value: 30, color: '#F59E0B' },
  { name: 'Fans', value: 20, color: '#3B82F6' },
  { name: 'Other', value: 5, color: '#94A3B8' },
];

export default function FarmAnalytics() {
  const farmId = localStorage.getItem('farmId');
  const [dateRange, setDateRange] = useState('Last 7 Days');
  const [loading, setLoading] = useState(true);
  
  // State for analytics data
  const [waterData, setWaterData] = useState(waterConsumptionData);
  const [cropData, setCropData] = useState(cropYieldData);
  const [energyData, setEnergyData] = useState(energyUsageData);

  useEffect(() => {
    async function fetchAnalytics() {
      if (!farmId) {
        setLoading(false);
        return;
      }
      try {
        setLoading(true);
        // TODO: Backend should implement a dedicated analytics aggregation endpoint.
        // e.g. GET /api/v1/farm/{farmId}/analytics?range=7d
        // For now, we attempt to fetch, but fallback to mock data since it doesn't exist yet.
        const res = await api.get(`/farm/${farmId}/analytics`).catch(() => null);
        
        if (res && res.data) {
          setWaterData(res.data.water || waterConsumptionData);
          setCropData(res.data.crop || cropYieldData);
          setEnergyData(res.data.energy || energyUsageData);
        }
      } catch (err) {
        console.error("Failed to load analytics", err);
      } finally {
        setLoading(false);
      }
    }
    fetchAnalytics();
  }, [farmId, dateRange]);

  return (
    <div className="space-y-6 pb-8">
      
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Farm Analytics</h1>
          <p className="text-muted-foreground mt-1">Deep dive into your farm's performance metrics.</p>
        </div>
        <div className="flex gap-3">
          <div className="relative">
            <button className="bg-white dark:bg-slate-900 border border-border/50 text-foreground px-4 py-2 rounded-xl shadow-sm hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors flex items-center gap-2">
              <Calendar size={16} className="text-muted-foreground" />
              {dateRange}
              <ChevronDown size={14} className="text-muted-foreground ml-1" />
            </button>
          </div>
          <button className="bg-primary hover:bg-primary-hover text-white px-4 py-2 rounded-xl shadow-md shadow-primary/20 transition-all flex items-center gap-2 font-medium">
            <Download size={16} /> Export Report
          </button>
        </div>
      </div>

      {loading ? (
        <div className="flex justify-center items-center py-20"><Loader2 className="animate-spin text-primary" size={32} /></div>
      ) : (
      <>
      {/* Summary KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: 'Water Saved', value: '1,245 L', icon: Droplets, color: 'text-blue-500', bg: 'bg-blue-500/10', trend: '+12%', isUp: true },
          { label: 'Energy Consumed', value: '340 kWh', icon: Zap, color: 'text-amber-500', bg: 'bg-amber-500/10', trend: '-5%', isUp: false },
          { label: 'Avg Crop Health', value: '94%', icon: Activity, color: 'text-success', bg: 'bg-success/10', trend: '+2%', isUp: true },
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

      {/* Main Charts Area */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        
        {/* Water Consumption Chart */}
        <motion.div 
          initial={{ opacity: 0, scale: 0.98 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: 0.2 }}
          className="glass-card p-6 lg:col-span-2"
        >
          <div className="flex justify-between items-center mb-6">
            <h3 className="text-lg font-bold">Water Consumption by Zone</h3>
          </div>
          <div className="h-[300px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <RechartsBarChart data={waterData} margin={{ top: 10, right: 0, left: -20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                <XAxis dataKey="name" stroke="hsl(var(--muted-foreground))" tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 12 }} axisLine={false} tickLine={false} />
                <YAxis stroke="hsl(var(--muted-foreground))" tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 12 }} axisLine={false} tickLine={false} />
                <RechartsTooltip 
                  cursor={{ fill: 'var(--border)', opacity: 0.4 }}
                  contentStyle={{ backgroundColor: 'hsl(var(--card))', border: '1px solid hsl(var(--border))', borderRadius: '12px', boxShadow: 'var(--shadow-soft)' }}
                  itemStyle={{ fontWeight: 600 }}
                />
                <Legend iconType="circle" wrapperStyle={{ fontSize: '12px', paddingTop: '10px' }} />
                <Bar dataKey="zone1" name="Zone 1" stackId="a" fill="#3B82F6" radius={[0, 0, 4, 4]} />
                <Bar dataKey="zone2" name="Zone 2" stackId="a" fill="#60A5FA" />
                <Bar dataKey="zone3" name="Zone 3" stackId="a" fill="#93C5FD" radius={[4, 4, 0, 0]} />
              </RechartsBarChart>
            </ResponsiveContainer>
          </div>
        </motion.div>

        {/* Energy Usage Pie Chart */}
        <motion.div 
          initial={{ opacity: 0, scale: 0.98 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: 0.3 }}
          className="glass-card p-6 flex flex-col"
        >
          <h3 className="text-lg font-bold mb-2">Energy Usage</h3>
          <p className="text-xs text-muted-foreground mb-6">Breakdown of power consumption by system component.</p>
          
          <div className="flex-1 min-h-[220px] relative">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={energyData}
                  cx="50%"
                  cy="50%"
                  innerRadius={60}
                  outerRadius={90}
                  paddingAngle={5}
                  dataKey="value"
                  stroke="none"
                >
                  {energyData.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={entry.color} />
                  ))}
                </Pie>
                <RechartsTooltip 
                  contentStyle={{ backgroundColor: 'hsl(var(--card))', border: '1px solid hsl(var(--border))', borderRadius: '12px' }}
                  itemStyle={{ color: 'hsl(var(--foreground))', fontWeight: 600 }}
                />
              </PieChart>
            </ResponsiveContainer>
            {/* Center Text */}
            <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
              <span className="text-2xl font-black">340</span>
              <span className="text-[10px] text-muted-foreground font-bold uppercase tracking-wider">kWh</span>
            </div>
          </div>
          
          {/* Custom Legend */}
          <div className="grid grid-cols-2 gap-3 mt-4">
            {energyData.map((item, i) => (
              <div key={i} className="flex items-center gap-2">
                <div className="w-3 h-3 rounded-full" style={{ backgroundColor: item.color }} />
                <div className="flex-1 flex justify-between items-center text-sm">
                  <span className="text-muted-foreground">{item.name}</span>
                  <span className="font-semibold">{item.value}%</span>
                </div>
              </div>
            ))}
          </div>
        </motion.div>

        {/* Crop Yield Prediction Chart */}
        <motion.div 
          initial={{ opacity: 0, scale: 0.98 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: 0.4 }}
          className="glass-card p-6 lg:col-span-3"
        >
          <div className="flex justify-between items-center mb-6">
            <div>
              <h3 className="text-lg font-bold">Yield Prediction vs Actual</h3>
              <p className="text-xs text-muted-foreground mt-1">Comparison of AI predicted harvest weight vs actual measured harvest.</p>
            </div>
          </div>
          <div className="h-[300px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={cropData} margin={{ top: 10, right: 0, left: -20, bottom: 0 }}>
                <defs>
                  <linearGradient id="colorActual" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#10B981" stopOpacity={0.3}/>
                    <stop offset="95%" stopColor="#10B981" stopOpacity={0}/>
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                <XAxis dataKey="month" stroke="hsl(var(--muted-foreground))" tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 12 }} axisLine={false} tickLine={false} />
                <YAxis stroke="hsl(var(--muted-foreground))" tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 12 }} axisLine={false} tickLine={false} />
                <RechartsTooltip 
                  contentStyle={{ backgroundColor: 'hsl(var(--card))', border: '1px solid hsl(var(--border))', borderRadius: '12px', boxShadow: 'var(--shadow-soft)' }}
                  itemStyle={{ fontWeight: 600 }}
                />
                <Legend iconType="circle" wrapperStyle={{ fontSize: '12px', paddingTop: '20px' }} />
                <Area type="monotone" dataKey="actual" name="Actual Yield (kg)" stroke="#10B981" strokeWidth={3} fillOpacity={1} fill="url(#colorActual)" />
                <Line type="monotone" dataKey="projected" name="AI Projected (kg)" stroke="#94A3B8" strokeWidth={2} strokeDasharray="5 5" dot={false} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </motion.div>

      </div>
      </>
      )}
    </div>
  );
}
