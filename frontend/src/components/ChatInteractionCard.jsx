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
  useEffect(() => {
    setChoice('');
  }, [interaction.action_id]);
  const pumpAction = interaction.pump_action || interaction.arguments?.action;
  const duration = interaction.duration_minutes ?? interaction.arguments?.duration_minutes;
  const pump = interaction.tool_name === 'device.control';
  // A reversal is scheduled only when the backend says so (verified supports_timed_control mapping).
  const timed = pump && duration != null && (interaction.backend_timed_control === true || !!interaction.reversal_action || !!interaction.cycle?.cycle_id);
  const invalidInput = interaction.kind === 'input' && (!choice || !Number.isFinite(Number(choice)) || Number(choice) <= 0);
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
    {interaction.reason && <p>Lý do: {interaction.reason}</p>}
    {duration != null && <p>{timed ? 'Thời lượng (hệ thống tự đảo lệnh khi hết)' : 'Thời lượng tham khảo — không phải bộ hẹn giờ, bơm không tự tắt'}: {duration < 1 ? `${Math.round(duration * 60)} giây` : `${duration} phút`}</p>}
    {(interaction.warnings || []).map((warning,index)=><p key={index} className="text-amber-700 dark:text-amber-300">{warning}</p>)}
    {pump && <>
      {pumpAction && <p>{`Xác nhận gửi lệnh ${pumpAction === 'on' ? 'Bật' : 'Tắt'} máy bơm. Khi cần đổi trạng thái, vui lòng gửi lệnh hoặc thao tác lại.`}</p>}
      {timed && <p>Xác nhận cả hai lệnh: lệnh hiện tại và lệnh đảo khi hết thời lượng. Lệnh bật lại vẫn phải qua kiểm tra an toàn và quyền hiện tại.</p>}
      {pump && !timed && pumpAction === 'on' && <p>Bơm sẽ chạy cho đến khi có lệnh tắt; hệ thống không hẹn giờ tự tắt cho lệnh này.</p>}
      {interaction.cycle?.cycle_id&&<PumpCycleStatus key={interaction.cycle.cycle_id} farmId={interaction.farm_id} cycleId={interaction.cycle.cycle_id} initialCycle={{...interaction.cycle,channel_id:interaction.channel_id}}/>}
    </>}
    {interaction.kind === 'selection' && <label className="block">Chọn đối tượng
      <select aria-label="Chọn đối tượng" value={choice} disabled={!pending || busy} onChange={e => setChoice(e.target.value)} className="mt-2 w-full rounded-lg border border-border bg-background p-2">
        <option value="">Vui lòng chọn</option>
        {(interaction.choices || []).map(item => <option key={item.id} value={item.id}>{item.label}{item.farm_name && item.farm_name !== item.label ? ` — ${item.farm_name}` : ''}</option>)}
      </select>
    </label>}
    {interaction.kind === 'input' && <label className="block">{interaction.title} ({interaction.unit})
      <input type="number" min="0" step="any" aria-label={interaction.title} value={choice} disabled={!pending || busy} onChange={e => setChoice(e.target.value)} className="mt-2 w-full rounded-lg border border-border bg-background p-2" />
    </label>}
    <p role="status">{busy ? 'Đang xử lý…' : interaction.message || (pump && ['EXECUTED','SUCCEEDED'].includes(status) ? interaction.rpc_accepted_at ? 'RPC đã tiếp nhận; trạng thái ON/OFF thực tế đang chờ telemetry thiết bị xác nhận.' : 'Yêu cầu đã xử lý; chưa có xác nhận RPC/telemetry từ thiết bị.' : status === 'EXECUTED' && interaction.kind === 'selection' ? 'Đã chọn đối tượng' : labels[status]) || (interaction.kind === 'approval' ? 'Chưa thực hiện. Chỉ tiếp tục sau khi bạn xác nhận.' : 'Giữ nguyên yêu cầu và tham số đã nhập.')}</p>
    {pending && <div className="flex flex-wrap gap-3">
      <button type="button" disabled={busy || invalidInput || interaction.kind === 'selection' && !choice} onClick={() => onSubmit(interaction, 'confirm', choice)} className="rounded-lg bg-primary px-4 py-2 text-white disabled:opacity-50">{interaction.confirm_label || 'Xác nhận'}</button>
      <button type="button" disabled={busy} onClick={() => onSubmit(interaction, 'reject')} className="rounded-lg border border-border px-4 py-2 disabled:opacity-50">{interaction.kind === 'selection' ? 'Hủy' : 'Từ chối'}</button>
    </div>}
    {children}
  </section>;
}
