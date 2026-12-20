export const LOG_FIELDS = [
  ['sht_temp', 'T-Không khí', '°C', ['sht_temp', 'temperature'], 1],
  ['sht_hum', 'Ẩm KK', '%RH', ['sht_hum', 'humidity'], 1],
  ['soil_temp', 'T-Đất', '°C', ['soil_temp', 'soil_temperature'], 1],
  ['moisture', 'Ẩm đất', '%', ['soil_moisture', 'moisture'], 1],
  ['ph', 'pH đất', '', ['ph', 'pH'], 2],
  ['conductivity', 'EC', 'µS/cm', ['ec', 'conductivity'], 0],
  ['salinity', 'Độ mặn', 'g/L', ['salinity'], 2],
  ['npk_n', 'N', 'mg/kg', ['npk_n', 'nitrogen'], 0],
  ['npk_p', 'P', 'mg/kg', ['npk_p', 'phosphorus'], 0],
  ['npk_k', 'K', 'mg/kg', ['npk_k', 'potassium'], 0],
  ['light', 'Ánh sáng', 'lux', ['light', 'lux'], 0],
  ['co2', 'CO₂', 'ppm', ['co2'], 0],
  ['battery', 'Pin', '', ['battery', 'bat', 'vbatt'], 2],
  ['rssi', 'Tín hiệu', 'dBm', ['rssi', 'signal'], 0],
];

export function numericReading(value) {
  if (value == null || value === '' || typeof value === 'boolean') return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

export function fieldValue(row, field) {
  for (const alias of field[3]) {
    const value = numericReading(row[alias]);
    if (value !== null) return value;
  }
  return null;
}

export function outsideRange(value, range) {
  const number = numericReading(value);
  return number !== null && Array.isArray(range) && (number < range[0] || number > range[1]);
}

export function pumpLabel(value) {
  if ([1, true, '1', 'ON', 'on', 'true'].includes(value)) return 'ON';
  if ([0, false, '0', 'OFF', 'off', 'false'].includes(value)) return 'OFF';
  return '--';
}

export function forecastAdvice(day, source) {
  const rain = numericReading(day.rain_mm);
  const balance = numericReading(day.daily_balance);
  if (!source || source === 'offline-climatology' || rain === null || balance === null) {
    return { label: 'Chưa đủ dữ liệu dự báo để khuyến nghị', deferred: false };
  }
  if (rain >= 10) return { label: 'Hoãn tưới (dự báo mưa ≥ 10 mm)', deferred: true };
  if (balance <= -2.5) return { label: 'Cân nhắc tưới; cần đối chiếu ẩm đất và lưu lượng bơm', deferred: false };
  return { label: 'Chưa đề xuất tưới theo P − ET₀; cần kiểm tra ẩm đất', deferred: false };
}

// Split saturated windows so multi-station / long-range logs are never silently truncated.
export async function loadHistoryWindow(fetchWindow, from, to, limit = 10000, signal) {
  if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
  const data = await fetchWindow(from, to, limit);
  if ((data.items || []).length < limit) return data;
  const middle = Math.floor((from + to) / 2);
  if (middle <= from || middle >= to) throw new Error('Quá nhiều bản ghi cùng thời điểm; hãy chọn từng trạm.');
  const older = await loadHistoryWindow(fetchWindow, from, middle, limit, signal);
  const newer = await loadHistoryWindow(fetchWindow, middle, to, limit, signal);
  const merge = key => [...new Map([...(older[key] || []), ...(newer[key] || [])].map(row => [
    `${row.tb_device_id || row.device_uuid || row.station_name || ''}:${row.timestamp}`, row,
  ])).values()];
  return { ...data, items: merge('items'), log_items: merge('log_items') };
}
