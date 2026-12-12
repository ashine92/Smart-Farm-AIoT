import React, { useEffect, useState } from 'react';
import PumpCycleStatus from './PumpCycleStatus';

const labels = { SUBMITTING: 'Đang gửi xác nhận…', APPROVED: 'Đã phê duyệt, chưa xác minh thực thi.',
  CONSUMED: 'Đã tiếp nhận xác nhận, đang xử lý…', EXECUTING: 'Đang thực thi…', EXECUTED: 'Đã thực thi',
  SUCCEEDED: 'Đã thực thi thành công', DECLINED: 'Đã từ chối', REJECTED: 'Đã từ chối', CANCELLED: 'Đã hủy',
  EXPIRED: 'Yêu cầu đã hết hiệu lực. Hãy tạo yêu cầu mới.', FAILED: 'Không thực hiện được yêu cầu.',
  UNKNOWN: 'Chưa xác minh được kết quả. Hãy tải lại để kiểm tra trạng thái; không gửi lại lệnh.' };
const value = v => v === null || v === undefined ? 'Chưa có dữ liệu' : String(v);

export default function ChatInteractionCard({ interaction, busy, onSubmit, children }) {
  const [choice, setChoice] = useState('');
  const [pumpAction, setPumpAction] = useState(interaction.pump_action || 'on');
  const [seconds, setSeconds] = useState(interaction.duration_minutes != null ? Math.round(interaction.duration_minutes * 60) : '');
  const pump = interaction.tool_name === 'device.control';
  const changed = pump && (pumpAction !== interaction.pump_action || seconds !== (interaction.duration_minutes == null ? '' : Math.round(interaction.duration_minutes * 60)));
  const validDuration = seconds === '' || Number.isFinite(seconds) && seconds >= 1 && seconds <= 3600;
  const pumpPayload = {choice_id:choice,pump_action:pumpAction,duration_seconds:seconds === '' ? null : seconds};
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
  const pending = status === 'PENDING' || status === 'SUBMITTING';
  const coords = c => `Vĩ độ ${value(c?.latitude)}, kinh độ ${value(c?.longitude)}`;
  return <section aria-label={interaction.title} data-action-id={interaction.action_id} data-action-status={status} className="my-3 rounded-xl border border-primary/25 bg-card p-4 space-y-3 text-sm">
    <h3 className="font-semibold text-foreground">{interaction.title}</h3>
    {interaction.farm_name && <p>Trang trại: <strong>{interaction.farm_name}</strong></p>}
    {interaction.device_name && <p>Bơm: <strong>{interaction.device_name}</strong></p>}
    {interaction.channel_id && <p>Kênh: <strong>{interaction.channel_label || interaction.channel_id}</strong></p>}
    {interaction.current_coordinates && <p>Tọa độ hiện tại: {coords(interaction.current_coordinates)}</p>}
    {interaction.proposed_coordinates && <p>Tọa độ đề xuất: {coords(interaction.proposed_coordinates)}</p>}
    {interaction.duration_minutes != null && <p>Thời lượng: {pump ? `${Math.round(interaction.duration_minutes * 60)} giây` : `${interaction.duration_minutes} phút`}</p>}
    {interaction.reason && <p>Lý do: {interaction.reason}</p>}
    {(interaction.warnings || []).map((warning,index)=><p key={index} className="text-amber-700 dark:text-amber-300">{warning}</p>)}
    {pump && <>
      {pending && <div className="flex flex-wrap gap-3">
        <label>Hành động<select aria-label="Hành động bơm" disabled={busy} value={pumpAction} onChange={e=>setPumpAction(e.target.value)} className="ml-2 rounded border border-border bg-background p-2"><option value="on">Bật</option><option value="off">Tắt</option></select></label>
        <label>Thời lượng (giây, tùy chọn)<input aria-label="Thời lượng bơm (giây)" type="number" min="1" max="3600" disabled={busy} value={seconds} onChange={e=>setSeconds(e.target.value === '' ? '' : Number(e.target.value))} className="ml-2 w-24 rounded border border-border bg-background p-2" /></label>
      </div>}
      <p>{seconds !== '' ? `Xác nhận cả hai lệnh: ${pumpAction === 'on' ? 'Bật' : 'Tắt'} trước, sau ${seconds} giây backend gửi ${pumpAction === 'on' ? 'Tắt' : 'Bật'} lại. Lệnh bật lại vẫn phải qua kiểm tra an toàn và quyền hiện tại.` : 'Không đặt thời lượng: chỉ gửi một lệnh, cần chủ động thay đổi trạng thái khi cần.'}</p>
      {interaction.cycle?.cycle_id&&<PumpCycleStatus key={interaction.cycle.cycle_id} farmId={interaction.farm_id} cycleId={interaction.cycle.cycle_id} initialCycle={{...interaction.cycle,channel_id:interaction.channel_id}}/>}
    </>}
    {interaction.kind === 'selection' && <label className="block">Chọn đối tượng
      <select aria-label="Chọn đối tượng" value={choice} disabled={!pending || busy} onChange={e => setChoice(e.target.value)} className="mt-2 w-full rounded-lg border border-border bg-background p-2">
        <option value="">Vui lòng chọn</option>
        {(interaction.choices || []).map(item => <option key={item.id} value={item.id}>{item.label}{item.farm_name && item.farm_name !== item.label ? ` — ${item.farm_name}` : ''}</option>)}
      </select>
    </label>}
    <p role="status">{busy ? 'Đang xử lý…' : interaction.message || (pump && ['EXECUTED','SUCCEEDED'].includes(status) ? interaction.rpc_accepted_at ? 'RPC đã tiếp nhận; trạng thái ON/OFF cần đối chiếu telemetry.' : 'Yêu cầu đã xử lý; chưa có receipt RPC/telemetry trên thẻ.' : status === 'EXECUTED' && interaction.kind === 'selection' ? 'Đã chọn đối tượng' : labels[status]) || (interaction.kind === 'approval' ? 'Chưa thực hiện. Chỉ tiếp tục sau khi bạn xác nhận.' : 'Giữ nguyên yêu cầu và tham số đã nhập.')}</p>
    {pending && <div className="flex flex-wrap gap-3">
      <button type="button" disabled={busy || pump && !validDuration || interaction.kind === 'selection' && !choice} onClick={() => onSubmit(interaction, pump && changed && interaction.kind === 'approval' ? 'preview' : 'confirm', pump && (changed || interaction.kind === 'selection') ? pumpPayload : choice)} className="rounded-lg bg-primary px-4 py-2 text-white disabled:opacity-50">{pump && changed && interaction.kind === 'approval' ? 'Tạo bản xác nhận mới' : interaction.confirm_label || 'Xác nhận'}</button>
      <button type="button" disabled={busy} onClick={() => onSubmit(interaction, 'reject')} className="rounded-lg border border-border px-4 py-2 disabled:opacity-50">{interaction.kind === 'selection' ? 'Hủy' : 'Từ chối'}</button>
    </div>}
    {children}
  </section>;
}
