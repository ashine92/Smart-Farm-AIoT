import React, { useMemo, useState } from 'react';
import { Clock, Download, Search } from 'lucide-react';
import { LOG_FIELDS, fieldValue, outsideRange, pumpLabel } from '../lib/dashboardTelemetry';

export const readingClass = warning => warning ? 'text-red-600 dark:text-red-400' : 'text-black dark:text-slate-100';
const PAGE_SIZE = 15;
const cellClass = 'px-3 py-2 whitespace-nowrap';

export default function TelemetryLogTable({ items, sensorMeta, source, intervalSeconds = 300, loading, error }) {
  const [query, setQuery] = useState('');
  const [status, setStatus] = useState('all');
  const [page, setPage] = useState(1);
  const fields = useMemo(() => LOG_FIELDS.filter((field, index) => index <= 9 || items.some(row => fieldValue(row, field) !== null)), [items]);
  const rows = useMemo(() => [...items].sort((a, b) => b.timestamp - a.timestamp).map((row, index) => {
    const values = fields.map(field => fieldValue(row, field));
    const warnings = fields.map((field, i) => outsideRange(values[i], sensorMeta[field[0]]?.normal));
    const hasData = values.some(value => value !== null);
    return {
      key: `${row.tb_device_id || row.device_uuid || row.station_name || ''}:${row.timestamp}:${index}`,
      timestamp: row.iso_timestamp || row.timestamp,
      time: row.timestamp ? new Date(row.timestamp).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' }) : row.recorded_at || '--',
      station: row.station_name || row.devices_reported?.join(', ') || row.tb_device_id || '--',
      values, warnings, pump: pumpLabel(row.pump),
      status: warnings.some(Boolean) ? 'warning' : hasData ? 'normal' : 'missing',
      label: warnings.some(Boolean) ? 'Vượt ngưỡng cấu hình' : hasData ? 'Trong ngưỡng cấu hình' : 'Thiếu dữ liệu cảm biến',
    };
  }), [items, fields, sensorMeta]);
  const gaps = useMemo(() => {
    const lastByStation = new Map();
    let count = 0;
    for (const row of [...items].sort((a, b) => a.timestamp - b.timestamp)) {
      const station = row.tb_device_id || row.device_uuid || row.station_name;
      const previous = lastByStation.get(station);
      if (previous != null && row.timestamp - previous > intervalSeconds * 1000 + 30000) count++;
      lastByStation.set(station, row.timestamp);
    }
    return count;
  }, [items, intervalSeconds]);
  const filtered = rows.filter(row => (status === 'all' || row.status === status)
    && `${row.time} ${row.station} ${row.label}`.toLowerCase().includes(query.trim().toLowerCase()));
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const currentPage = Math.min(page, pages);
  const pageRows = filtered.slice((currentPage - 1) * PAGE_SIZE, currentPage * PAGE_SIZE);
  const exportCsv = () => {
    const escape = value => `"${String(value ?? '').replaceAll('"', '""')}"`;
    const headers = ['Thời gian (Asia/Ho_Chi_Minh)', 'Trạm', ...fields.map(field => `${field[1]}${field[2] ? ` (${field[2]})` : ''}`), 'Bơm', 'Đánh giá'];
    const csv = [headers, ...filtered.map(row => [row.time, row.station, ...row.values, row.pump, row.label])]
      .map(row => row.map(escape).join(',')).join('\r\n');
    const url = URL.createObjectURL(new Blob(['\uFEFF', csv], { type: 'text/csv;charset=utf-8;' }));
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = 'nhat-ky-vi-khi-hau.csv';
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  return (
    <section className="bg-card/70 rounded-2xl border border-border/60 p-5 space-y-4" aria-label="Nhật ký quan trắc IoT">
      <div className="flex flex-wrap justify-between items-start gap-3">
        <div>
          <h2 className="text-lg font-bold flex items-center gap-2"><Clock size={19} />Nhật ký Ghi Log Dữ liệu Vi khí hậu & Quan trắc IoT</h2>
          <p className="text-xs text-muted-foreground mt-1">Chu kỳ thu thập cấu hình: {intervalSeconds / 60} phút/lần/trạm. Hiển thị từng bản ghi thu được theo giờ Việt Nam; “--” là chưa có dữ liệu.</p>
          <p className="text-xs text-muted-foreground mt-1">Đang hiển thị {filtered.length} / {rows.length} bản ghi trong khoảng đã chọn • Nguồn: {source === 'postgresql_fallback' ? 'PostgreSQL (dự phòng)' : 'ThingsBoard'}. Màu đỏ: ngoài ngưỡng cấu hình; các ngưỡng cần được hiệu chuẩn theo đất và cảm biến thực tế.</p>
        </div>
        <button type="button" onClick={exportCsv} disabled={!filtered.length || loading || Boolean(error)} className="inline-flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-xs disabled:opacity-40 hover:bg-muted"><Download size={14} />Xuất CSV ({filtered.length})</button>
      </div>
      <div className="flex flex-wrap gap-2">
        <label className="flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-xs"><Search size={14} /><span className="sr-only">Tìm nhật ký</span><input value={query} onChange={event => { setQuery(event.target.value); setPage(1); }} placeholder="Tìm giờ, trạm, trạng thái..." className="bg-transparent outline-none focus:ring-1 focus:ring-primary" /></label>
        <select aria-label="Lọc trạng thái nhật ký" value={status} onChange={event => { setStatus(event.target.value); setPage(1); }} className="bg-card rounded-lg border border-border px-3 py-2 text-xs">
          <option value="all">Tất cả trạng thái</option><option value="normal">Trong ngưỡng</option><option value="warning">Vượt ngưỡng</option><option value="missing">Thiếu dữ liệu</option>
        </select>
      </div>
      {error && <p role="alert" className="text-sm text-red-600 dark:text-red-400">{error}</p>}
      {gaps > 0 && <p role="status" className="text-xs text-red-600 dark:text-red-400">Có {gaps} khoảng gián đoạn giữa các bản ghi cùng trạm dài hơn chu kỳ cấu hình (dung sai 30 giây). Cần kiểm tra kết nối hoặc lịch gửi dữ liệu của thiết bị.</p>}
      <div className="overflow-x-auto rounded-xl border border-border/60 bg-card" tabIndex={0} aria-label="Bảng dữ liệu có thể cuộn ngang">
        <table className="w-full text-left text-xs tabular-nums" aria-busy={loading}>
          <thead className="bg-muted/40"><tr>
            <th scope="col" className={cellClass}>Thời gian ghi log</th><th scope="col" className={cellClass}>Trạm</th>
            {fields.map(field => <th scope="col" key={field[0]} className={cellClass}>{field[1]}{field[2] && <span className="block text-[10px] font-normal">{field[2]}</span>}</th>)}
            <th scope="col" className={cellClass}>Bơm</th><th scope="col" className={cellClass}>Đánh giá</th>
          </tr></thead>
          <tbody className="divide-y divide-border/40">
            {pageRows.map(row => <tr key={row.key} className="hover:bg-muted/20">
              <td className={`${cellClass} ${readingClass(false)}`}><time dateTime={row.timestamp && !Number.isNaN(new Date(row.timestamp).getTime()) ? new Date(row.timestamp).toISOString() : undefined}>{row.time}</time></td>
              <td className={`${cellClass} ${readingClass(false)}`}>{row.station}</td>
              {fields.map((field, index) => <td key={field[0]} className={`${cellClass} font-mono ${readingClass(row.warnings[index])}`} title={row.warnings[index] ? `Ngoài ngưỡng ${sensorMeta[field[0]].normal.join(' – ')} ${field[2]}` : undefined}>
                {row.values[index] === null ? '--' : row.values[index].toFixed(field[4])}{row.warnings[index] && <span className="sr-only"> (vượt ngưỡng)</span>}
              </td>)}
              <td className={`${cellClass} ${readingClass(false)}`}>{row.pump}</td><td className={`${cellClass} ${readingClass(row.status === 'warning')}`}>{row.label}</td>
            </tr>)}
            {!pageRows.length && <tr><td colSpan={fields.length + 4} className="py-8 text-center text-muted-foreground">{loading ? 'Đang tải nhật ký...' : 'Chưa có bản ghi phù hợp trong khoảng đã chọn.'}</td></tr>}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span>{filtered.length ? `${(currentPage - 1) * PAGE_SIZE + 1} – ${Math.min(currentPage * PAGE_SIZE, filtered.length)} / ${filtered.length} bản ghi` : '0 bản ghi'}</span>
        <div className="flex items-center gap-3"><button type="button" disabled={currentPage <= 1} onClick={() => setPage(currentPage - 1)} className="border border-border rounded px-3 py-1 disabled:opacity-40">Trước</button><span>Trang {currentPage} / {pages}</span><button type="button" disabled={currentPage >= pages} onClick={() => setPage(currentPage + 1)} className="border border-border rounded px-3 py-1 disabled:opacity-40">Sau</button></div>
      </div>
    </section>
  );
}
