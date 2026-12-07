import React, { useEffect, useState } from 'react';

const labels = { EXECUTING: 'Đang xử lý…', EXECUTED: 'Đã xử lý', DECLINED: 'Đã từ chối', EXPIRED: 'Yêu cầu đã hết hiệu lực. Hãy tạo yêu cầu mới.', FAILED: 'Không thực hiện được yêu cầu.' };
const value = v => v === null || v === undefined ? 'Chưa có dữ liệu' : String(v);

export default function ChatInteractionCard({ interaction, busy, onSubmit }) {
  const [choice, setChoice] = useState('');
  const [, refreshExpiry] = useState(0);
  useEffect(() => {
    if (!interaction.expires_at) return;
    const remaining = Date.parse(interaction.expires_at) - Date.now();
    if (remaining <= 0 || !Number.isFinite(remaining)) return;
    const timer = setTimeout(() => refreshExpiry(value => value + 1), remaining + 1);
    return () => clearTimeout(timer);
  }, [interaction.expires_at]);
  const expired = interaction.expires_at && Date.parse(interaction.expires_at) <= Date.now();
  const status = expired && interaction.status === 'PENDING' ? 'EXPIRED' : interaction.status;
  const pending = status === 'PENDING';
  const coords = c => `Vĩ độ ${value(c?.latitude)}, kinh độ ${value(c?.longitude)}`;
  return <section aria-label={interaction.title} className="my-3 rounded-xl border border-primary/25 bg-card p-4 space-y-3 text-sm">
    <h3 className="font-semibold text-foreground">{interaction.title}</h3>
    {interaction.farm_name && <p>Trang trại: <strong>{interaction.farm_name}</strong></p>}
    {interaction.device_name && <p>Bơm: <strong>{interaction.device_name}</strong></p>}
    {interaction.current_coordinates && <p>Tọa độ hiện tại: {coords(interaction.current_coordinates)}</p>}
    {interaction.proposed_coordinates && <p>Tọa độ đề xuất: {coords(interaction.proposed_coordinates)}</p>}
    {interaction.duration_minutes != null && <p>Thời lượng: {interaction.duration_minutes} phút</p>}
    {interaction.reason && <p>Lý do: {interaction.reason}</p>}
    {interaction.kind === 'selection' && <label className="block">Chọn đối tượng
      <select aria-label="Chọn đối tượng" value={choice} disabled={!pending || busy} onChange={e => setChoice(e.target.value)} className="mt-2 w-full rounded-lg border border-border bg-background p-2">
        <option value="">Vui lòng chọn</option>
        {(interaction.choices || []).map(item => <option key={item.id} value={item.id}>{item.label}{item.farm_name && item.farm_name !== item.label ? ` — ${item.farm_name}` : ''}</option>)}
      </select>
    </label>}
    <p role="status">{busy ? 'Đang xử lý…' : interaction.message || labels[status] || (interaction.kind === 'approval' ? 'Chưa thực hiện. Chỉ tiếp tục sau khi bạn xác nhận.' : 'Giữ nguyên yêu cầu và tham số đã nhập.')}</p>
    {pending && <div className="flex flex-wrap gap-3">
      <button type="button" disabled={busy || interaction.kind === 'selection' && !choice} onClick={() => onSubmit(interaction, 'confirm', choice)} className="rounded-lg bg-primary px-4 py-2 text-white disabled:opacity-50">{interaction.confirm_label || 'Xác nhận'}</button>
      <button type="button" disabled={busy} onClick={() => onSubmit(interaction, 'reject')} className="rounded-lg border border-border px-4 py-2 disabled:opacity-50">{interaction.kind === 'selection' ? 'Hủy' : 'Từ chối'}</button>
    </div>}
  </section>;
}
