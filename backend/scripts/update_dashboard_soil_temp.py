"""
Script to add soil temperature (nhiệt độ đất) to FarmMonitoringDashboard.jsx.
"""

def update():
    file_path = "frontend/src/components/FarmMonitoringDashboard.jsx"
    with open(file_path, "r", encoding="utf-8") as f:
        c = f.read()

    # 1. Add soil_temp to SENSOR_META
    soil_temp_meta = '''  soil_temp: {
    label: 'Nhiệt độ đất (Vùng rễ)',
    unit: '°C',
    icon: Thermometer,
    color: 'text-orange-500',
    bg: 'bg-orange-500/10 border-orange-500/20',
    optimal: [22, 28],
    normal: [18, 32],
    eval: (v) => {
      if (v === null || v === undefined) return { label: 'Chưa có dữ liệu', color: 'bg-muted text-muted-foreground' };
      if (v >= 22 && v <= 28) return { label: 'Tối ưu vùng rễ (MD2)', color: 'bg-emerald-500/10 text-emerald-500 border-emerald-500/20' };
      if (v >= 18 && v <= 32) return { label: 'Bình thường', color: 'bg-blue-500/10 text-blue-500 border-blue-500/20' };
      if (v > 32) return { label: 'Cảnh báo đất nóng', color: 'bg-rose-500/10 text-rose-500 border-rose-500/20' };
      return { label: 'Cảnh báo đất lạnh', color: 'bg-indigo-500/10 text-indigo-500 border-indigo-500/20' };
    }
  },
'''

    if "soil_temp: {" not in c:
        target_meta = "  moisture: {"
        c = c.replace(target_meta, soil_temp_meta + target_meta)

    # 2. Add soil_temp to setLatestSensors
    target_latest = "          moisture: latest.soil_moisture ?? null,"
    replacement_latest = target_latest + "\n          soil_temp: latest.soil_temperature ?? latest.soil_temp ?? null,"
    if "soil_temp: latest.soil_temperature" not in c:
        c = c.replace(target_latest, replacement_latest)

    # 3. Add soil_temp to chartData
    target_chart = "        moisture: it.soil_moisture !== null && it.soil_moisture !== undefined ? Number(it.soil_moisture.toFixed(1)) : null,"
    replacement_chart = target_chart + "\n        soil_temp: it.soil_temperature !== null && it.soil_temperature !== undefined ? Number(it.soil_temperature.toFixed(1)) : (it.soil_temp !== null && it.soil_temp !== undefined ? Number(it.soil_temp.toFixed(1)) : null),"
    if "soil_temp: it.soil_temperature" not in c:
        c = c.replace(target_chart, replacement_chart)

    # 4. Update KPI Grid columns
    c = c.replace(
        '<div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">',
        '<div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-7 gap-3.5">'
    )

    # 5. Add soil_temp to Chart 2 (Độ ẩm đất & Nhiệt độ đất)
    old_chart_header = '''              <span className="text-xs font-bold text-foreground">2. Độ ẩm đất & pH Đất</span>
              <div className="flex items-center gap-3 text-[10px] font-semibold">
                <span className="text-emerald-500">● Độ ẩm đất (%)</span>
                <span className="text-purple-500">● pH đất</span>
              </div>'''

    new_chart_header = '''              <span className="text-xs font-bold text-foreground">2. Độ ẩm, Nhiệt độ đất & pH</span>
              <div className="flex items-center gap-2.5 text-[10px] font-semibold">
                <span className="text-emerald-500">● Độ ẩm (%)</span>
                <span className="text-orange-500">● T-đất (°C)</span>
                <span className="text-purple-500">● pH</span>
              </div>'''

    c = c.replace(old_chart_header, new_chart_header)

    # Add soil_temp tooltip and line to Chart 2
    old_tooltip = '''                  <Tooltip
                    formatter={(v, name) => [v, name === 'moisture' ? 'Độ ẩm đất (%)' : 'pH đất']}
                    labelFormatter={(idx, p) => p?.[0] ? formatTimestamp(p[0].payload.timestamp) : ''}
                  />
                  <Area yAxisId="left" type="monotone" dataKey="moisture" stroke="#10b981" strokeWidth={2} fillOpacity={0.1} fill="#10b981" connectNulls={false} />
                  <Line yAxisId="right" type="monotone" dataKey="ph" stroke="#a855f7" strokeWidth={2} dot={false} connectNulls={false} />'''

    new_tooltip = '''                  <Tooltip
                    formatter={(v, name) => [
                      v,
                      name === 'moisture' ? 'Độ ẩm đất (%)' : (name === 'soil_temp' ? 'Nhiệt độ đất (°C)' : 'pH đất')
                    ]}
                    labelFormatter={(idx, p) => p?.[0] ? formatTimestamp(p[0].payload.timestamp) : ''}
                  />
                  <Area yAxisId="left" type="monotone" dataKey="moisture" stroke="#10b981" strokeWidth={2} fillOpacity={0.1} fill="#10b981" connectNulls={false} />
                  <Line yAxisId="right" type="monotone" dataKey="soil_temp" stroke="#f97316" strokeWidth={2} dot={false} connectNulls={false} />
                  <Line yAxisId="right" type="monotone" dataKey="ph" stroke="#a855f7" strokeWidth={1.5} strokeDasharray="3 3" dot={false} connectNulls={false} />'''

    c = c.replace(old_tooltip, new_tooltip)

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(c)
    print("Updated FarmMonitoringDashboard.jsx with soil_temp successfully!")

if __name__ == "__main__":
    update()

