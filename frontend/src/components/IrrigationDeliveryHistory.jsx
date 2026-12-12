import React from 'react';
import { displayNumber, numeric } from '../lib/irrigationAnalysis';

const sources = {
  MEASURED_COUNTER_DELTA: 'Đo được · Chênh lệch đồng hồ',
  MEASURED_FLOW_INTEGRAL: 'Đo được · Tích phân mẫu lưu lượng',
  ESTIMATED_FROM_CALIBRATED_FLOW: 'Ước tính từ lưu lượng hiệu chuẩn',
  ESTIMATED_RELAY_OFF: 'Ước tính · Relay tắt',
  ESTIMATED_COUNTER_ROLLOVER: 'Ước tính · Đồng hồ quay vòng',
  UNKNOWN: 'Thiếu dữ liệu', PLANNED: 'Kế hoạch', ASSUMED: 'Giả định',
};
const amount = (value, unit) => numeric(value) ? `${displayNumber(value)} ${unit}` : 'Chưa xác định';
export default function IrrigationDeliveryHistory({ history }) {
  if (!history || !Array.isArray(history.days)) return null;
  return <section className="irrigation-delivery" aria-label="Lịch sử lượng tưới">
    <h4>Lịch sử lượng tưới</h4>
    {!history.complete && <p className="irrigation-caution">Giả định · FAO-56 chỉ mô phỏng phần đã xác định. Khoảng thiếu dữ liệu chưa được xác nhận là không tưới.</p>}
    <p>Khu tưới: {history.zone_id || 'Chưa xác định'} · {history.timezone}. Lượng tưới được cắt tại thời điểm phân tích.</p>
    {history.days.map(day => <details key={day.date} className="irrigation-delivery-day">
      <summary><strong>{day.date}</strong> · {day.status === 'VERIFIED_ZERO' ? 'Đã xác minh lượng tưới bằng 0' : day.status === 'KNOWN' ? 'Đã xác định' : day.status === 'PARTIAL' ? 'Thiếu dữ liệu một phần' : 'Thiếu dữ liệu'}<span>{day.status === 'PARTIAL' ? 'Phần đã xác định: ' : ''}{amount(day.known_volume_L, 'L')}</span><span>{[...new Set((day.intervals || []).map(interval => sources[interval.source_type] || 'Thiếu dữ liệu'))].join(' · ')}</span></summary>
      <p>Thời gian relay ON đã xác định: {amount(day.known_runtime_minutes, 'phút')} (ước tính từ mẫu trạng thái; không chứng minh nước chảy).</p>
      <p>Lượng gross đã xác định: {amount(day.known_irrigation_gross_mm, 'mm')}; net: {amount(day.known_irrigation_net_mm, 'mm')}.</p>
      <p><strong>Đầu vào FAO-56:</strong> {amount(day.fao56_input_gross_mm, 'mm gross')} → {amount(day.fao56_input_net_mm, 'mm net')}{!history.complete ? ' · Kịch bản phần đã xác định' : ''}. Hiệu suất áp dụng đúng một lần trong mô hình.</p>
      <p>Công thức: thể tích (L) / diện tích khu tưới (m²) = mm gross; mm net = mm gross × hiệu suất.</p>
      {(day.intervals || []).map((interval, index) => <div key={`${interval.start}-${index}`} className="irrigation-delivery-interval">
        <strong>{sources[interval.source_type] || 'Thiếu dữ liệu'}</strong>
        <p><time>{interval.start}</time> → <time>{interval.end}</time></p>
        <p>{amount(interval.volume_L, 'L')} · {amount(interval.area_m2, 'm²')} · {amount(interval.irrigation_gross_mm, 'mm gross')}</p>
        {interval.device_id && <p>Thiết bị: {interval.device_id} · Kênh: {interval.channel_id} · Phiên bản mapping: {interval.mapping_version}</p>}
        {interval.mapping_source && <p>Nguồn mapping: {interval.mapping_source}; nguồn diện tích: {interval.area_source}</p>}
        {interval.calibration && <p>Hiệu chuẩn: {interval.calibration.value} {interval.calibration.unit} · {interval.calibration.method} · {interval.calibration.measured_at} · Phiên bản {interval.calibration.version} · Nguồn: {interval.calibration.source_reference}{numeric(interval.calibration.uncertainty_l_min) ? ` · Độ bất định: ${displayNumber(interval.calibration.uncertainty_l_min)} L/phút` : ''}</p>}
        {interval.efficiency && <p>Hiệu suất: {displayNumber(interval.efficiency.value * 100)}% · Nguồn: {interval.efficiency.source_reference}</p>}
        {(interval.evidence || []).map((evidence, i) => <p key={i}>Nguồn: {evidence.provider} · Khóa: {evidence.key || evidence.keys?.join(', ')} · Timestamp mẫu: {evidence.timestamps?.join(', ')}{evidence.source_reference ? ` · ${evidence.source_reference}` : ''}</p>)}
        {interval.status === 'UNKNOWN' && <p>Chưa đủ bằng chứng về mapping, phân bổ qua van, hiệu chuẩn hoặc tính liên tục của dữ liệu trong khoảng này.</p>}
      </div>)}
      {day.omitted_intervals > 0 && <p>Còn {day.omitted_intervals} khoảng trong kết quả backend đầy đủ.</p>}
    </details>)}
  </section>;
}
