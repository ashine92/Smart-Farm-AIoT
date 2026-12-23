// Read only structured tool data. Never derive agronomic values from LLM prose.
const object = value => value && typeof value === 'object' && !Array.isArray(value);
export const numeric = value => typeof value === 'number' && Number.isFinite(value);
export const readableText = value => typeof value === 'string' ? value
  : object(value) && typeof value.text_preview === 'string' ? `${value.text_preview} [Nội dung đã rút gọn trong lịch sử]` : null;
export const displayNumber = value => numeric(value)
  ? new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 15 }).format(value) : '—';

export function turnTrace(message) {
  const requestId = message.requestId || message.metrics?.request_id;
  return (Array.isArray(message.trace) ? message.trace : []).filter(event =>
    !requestId || !(event.request_id || event.turn_id) || (event.request_id || event.turn_id) === requestId);
}

export function irrigationBlocks(message) {
  const trace = turnTrace(message);
  const terminal = [...trace].reverse().find(event => event.phase === 'response');
  const presentation = terminal?.presentation;
  if (presentation?.schema_version === 1 && Array.isArray(presentation.blocks)) {
    const blocks = presentation.blocks.filter(block =>
      (block.type === 'markdown' && typeof block.content === 'string') ||
      (block.type === 'irrigation_analysis' && object(block.data) && block.data.schema_version === 1));
    // An unsupported block must not silently discard part of a multi-tool answer.
    if (blocks.length === presentation.blocks.length && blocks.some(block => block.type === 'irrigation_analysis')) return blocks;
  }
  // Older/cloud histories may contain a real structured execution result. Only
  // replace a standalone irrigation reply; preserve other results and failures.
  if (message.isProcessing || terminal?.status === 'error' || (terminal?.stop_reason && !['ANSWER','COMPLETED'].includes(terminal.stop_reason))) return null;
  const executions = trace.filter(event => event.phase === 'execution' || event.kind === 'tool_execution');
  const ids = new Set(executions.map(event => event.tool_call_id || event.execution_id || event.event_id));
  if (ids.size !== 1 || executions.some(event => event.tool !== 'irrigation.analyze_need')) return null;
  const execution = [...executions].reverse().find(event => object(event.output_data?.recommendation));
  if (!execution || ['failed','error','timeout','blocked'].includes(execution.status)) return null;
  return [{type:'irrigation_analysis',data:execution.output_data}];
}

export function quantityView(data, key, availabilityKey, unit) {
  const quantity = data.recommendation?.irrigation_quantity;
  if (numeric(quantity?.[key])) return {label:`${displayNumber(quantity[key])} ${unit}`,reason:null};
  if (data.quantity_availability?.[availabilityKey] === 'not_applicable') {
    return {label:'Không áp dụng',reason:readableText(data.quantity_availability.reason)};
  }
  return {label:'Chưa tính được',reason:availabilityKey === 'duration'
    ? readableText(quantity?.duration_calculation_note) || readableText(data.quantity_availability?.reason) || 'Công cụ chưa cung cấp thời gian tưới.'
    : 'Công cụ chưa cung cấp lượng nước tưới.'};
}

export function distinctWarnings(data) {
  const seen = new Set();
  return [...(Array.isArray(data.warnings)?data.warnings:[]),...(Array.isArray(data.recommendation?.warnings)?data.recommendation.warnings:[])]
    .filter(item => typeof item === 'string' && item.trim()).map(item=>item.trim())
    .filter(item=>{const key=item.replace(/\s+/g,' ');if(seen.has(key))return false;seen.add(key);return true;});
}

// Only what the model assumed (2026-12-21): data-quality warnings such as SENSOR_CONFLICT are not listed here.
const ASSUMED_CODES = new Set(['IRRIGATION_HISTORY_ASSUMED_ZERO', 'KNOWN_PORTION_ONLY_SCENARIO']);
export function assumedDataItems(data) {
  const out = [];
  const add = text => { if (text && !out.includes(text)) out.push(text); };
  const warnings = distinctWarnings(data);
  const stated = [...warnings, ...(Array.isArray(data.assumptions) ? data.assumptions : []).filter(a => typeof a === 'string')];
  const calibration = data.calibration_status || data.recommendation?.calibration_status;
  if ((calibration && calibration !== 'CALIBRATED') || stated.some(w => /calibration status\s+'?ASSUMED/i.test(w)))
    add('Thông số cây trồng (Kc, độ sâu rễ, hệ số p): giá trị giả định, chưa hiệu chuẩn thực địa cho dứa MD2.');
  if (stated.some(w => /soil parameters.*assumed/i.test(w)))
    add('Thông số đất (FC, WP, Ze, REW): giả định đất thịt (loam) phổ thông, chưa có kết quả phân tích đất tại vườn.');
  for (const w of warnings) if (ASSUMED_CODES.has(w.split(':')[0].trim())) add(warningText(w));
  for (const a of Array.isArray(data.assumptions) ? data.assumptions : [])
    if (typeof a === 'string' && a.trim() && !/calibration status|soil parameters/i.test(a)) add(warningText(a.trim()));
  return out;
}

// These are data-warning codes, not a parser for model output or a tool router.
export function warningText(warning) {
  const [code,...description] = warning.split(':');
  if (/^[A-Z][A-Z0-9_]+$/.test(code.trim())) {
    const known = {
      IRRIGATION_HISTORY_ASSUMED_ZERO:'Chưa có lịch sử lượng tưới đã xác minh; mô hình đang giả định lượng tưới bằng 0.',
      IRRIGATION_HISTORY_INCOMPLETE:'Lịch sử lượng tưới chưa đầy đủ; kết quả mô hình thuộc kịch bản phần đã xác định.',
      KNOWN_PORTION_ONLY_SCENARIO:'Giả định: chỉ phần lượng tưới có đủ căn cứ được đưa vào mô hình; phần còn lại chưa biết.',
      RELAY_STATE_IS_NOT_PROOF_OF_WATER_FLOW:'Trạng thái relay không chứng minh có nước chảy; thể tích từ runtime là ước tính.',
      FLOW_INTEGRATION_USES_BOUNDED_HOLD:'Lưu lượng được tích phân theo chính sách giữ mẫu trong khoảng giới hạn đã cấu hình.',
      HISTORICAL_EFFICIENCY_MISSING:'Chưa có hiệu suất áp dụng cho thời điểm lịch sử; chưa xác định được lượng nước net.',
      FLOW_SENSOR_GAP_OR_INVALID:'Cảm biến lưu lượng thiếu dữ liệu hoặc có mẫu không hợp lệ.',
      COUNTER_RESET_OR_INVALID_DELTA:'Đồng hồ có dấu hiệu reset hoặc chênh lệch không hợp lệ.',
      COUNTER_BOUNDARY_REQUIRES_SAMPLE:'Thiếu mẫu đồng hồ tại ranh giới cần phân bổ; chưa chia thể tích tùy ý.',
      COUNTER_ROLLOVER_APPLIED:'Ước tính chênh lệch theo cấu hình quay vòng đồng hồ; cần đối chiếu khả năng reset.',
      FLOW_SENSOR_OUT_OF_RANGE:'Lưu lượng vượt miền đã cấu hình; không dùng giá trị bất thường.',
      FLOW_RELAY_DISAGREEMENT:'Có nước được ghi nhận khi relay tắt; cần đối chiếu đường cấp nước.',
      METER_CALIBRATED_FLOW_DISAGREEMENT:'Đồng hồ và ước tính từ lưu lượng hiệu chuẩn có sai lệch; chỉ dùng một nguồn chính.',
      IRRIGATION_MAPPING_MISSING:'Chưa cấu hình mapping khu tưới và diện tích.',
      IRRIGATION_ZONE_REQUIRED:'Có nhiều khu tưới; cần chọn đúng khu cần phân tích.',
      IRRIGATION_TELEMETRY_UNAVAILABLE:'Chưa đọc được lịch sử telemetry của khu tưới.',
      IRRIGATION_TELEMETRY_PERMISSION_MISSING:'Quyền hiện tại chưa cho phép đọc dữ liệu thiết bị và telemetry.',
      MODEL_UNCALIBRATED:'Tham số mô hình chưa được hiệu chuẩn đầy đủ.',
      STALE_SENSOR_DATA:'Dữ liệu cảm biến đã cũ; cần đối chiếu số đo mới.',
    };
    return known[code.trim()] || description.join(':').trim() || 'Nguồn dữ liệu có giới hạn kỹ thuật; cần kiểm tra chi tiết trước khi quyết định.';
  }
  return warning;
}

export function processingState(message) {
  const trace = turnTrace(message);
  const terminal = [...trace].reverse().find(event=>event.phase==='response');
  const reason = terminal?.stop_reason || message.terminalStopReason;
  if (reason==='WAITING_USER' || terminal?.status==='paused' || message.interactions?.some(action=>['PENDING','SUBMITTING'].includes(action.status))) return {kind:'pending',label:'Chờ tương tác'};
  if (terminal?.status==='cancelled' || reason==='USER_STOP') return {kind:'stopped',label:'Đã dừng'};
  if (reason==='ANSWER_PARTIAL' && terminal?.status==='partial') return {kind:'ended',label:'Đã trả lời kèm giới hạn'};
  if (terminal?.status==='error' || terminal?.status==='blocked' || (reason && !['ANSWER','COMPLETED'].includes(reason))) return {kind:'error',label:reason==='TARGET_BLOCKED'?'Bị chặn':reason==='TIMEOUT'?'Hết thời gian xử lý':'Chưa hoàn tất'};
  if (message.isProcessing) {
    const latest=[...trace].reverse().find(event=>event.phase!=='response');
    const phases={retrieval:'Đang tìm công cụ',model:'Đang xử lý với mô hình',model_request:'Đang chờ mô hình',validation:'Đang kiểm tra tham số và quyền',execution:'Đang chạy công cụ',evidence:'Đang tổng hợp dữ liệu'};
    return {kind:'running',label:phases[latest?.phase] || 'Đang xử lý'};
  }
  if (terminal?.status==='success' || reason==='ANSWER') return {kind:'completed',label:'Hoàn tất'};
  if (message.reasoningSteps?.some(step=>step.status==='error')) return {kind:'error',label:'Chưa hoàn tất'};
  return {kind:'ended',label:'Phản hồi đã kết thúc'};
}
