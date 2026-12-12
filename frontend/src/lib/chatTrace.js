/**
 * Pure, turn-isolated trace state reducer, phase classifier, and duration formatter
 * for Smart Farm AIoT Chat & MCP Observability UI.
 *
 * Guarantees:
 * 1. Stable execution identity (`tool_call_id` / `execution_id`) across `started -> completed/failed`.
 * 2. Idempotent event & snapshot reconciliation (no duplicate rows on updates or replays).
 * 3. Strict turn isolation by `request_id` / `turn_id` (never mixes traces across turns).
 * 4. Clear separation between:
 *    - Retrieval / Discovery (`retrieval_discovery`)
 *    - Model Decision (`model_decision`)
 *    - Validation / Policy (`validation_policy`)
 *    - Business MCP Tool Execution (`tool_execution`)
 * 5. Accurate duration handling: distinguishes `null` (running / unavailable), `0` (genuine 0ms),
 *    and `> 0` without fabricating fake timestamps or defaulting missing durations to `0ms`.
 */

const RUNNING_STATUSES = new Set([
  'running',
  'started',
  'in_progress',
  'executing',
]);

const ERROR_STATUSES = new Set([
  'cancelled',
  'error',
  'fail',
  'failed',
  'timeout',
  'rejected',
  'blocked',
]);

const TERMINAL_EXECUTION_STATUSES = new Set([
  'success',
  'returned',
  'completed',
  'executed',
  'terminated',
  'cancelled',
  'error',
  'fail',
  'failed',
  'timeout',
  'blocked',
  'pending_confirmation',
]);

export const PHASE_CATEGORY_META = {
  retrieval_discovery: {
    key: 'retrieval_discovery',
    label: 'Retrieval / Discovery',
    labelVi: 'Truy xuất & khám phá',
  },
  model_decision: {
    key: 'model_decision',
    label: 'Quyết định model',
    labelVi: 'Quyết định mô hình',
  },
  validation_policy: {
    key: 'validation_policy',
    label: 'Validation / Policy',
    labelVi: 'Kiểm tra & chính sách',
  },
  tool_execution: {
    key: 'tool_execution',
    label: 'Execution nghiệp vụ',
    labelVi: 'Thực thi nghiệp vụ MCP',
  },
  lifecycle: {
    key: 'lifecycle',
    label: 'Điều phối lượt',
    labelVi: 'Trạng thái lượt xử lý',
  },
};

export function isRunningStatus(status) {
  if (!status) return false;
  return RUNNING_STATUSES.has(String(status).trim().toLowerCase());
}

export function isErrorStatus(itemOrStatus) {
  if (typeof itemOrStatus === 'string') {
    return ERROR_STATUSES.has(itemOrStatus.trim().toLowerCase());
  }
  if (!itemOrStatus || typeof itemOrStatus !== 'object') return false;
  const st = String(itemOrStatus.status || '').trim().toLowerCase();
  return (
    Boolean(itemOrStatus.is_error) ||
    Boolean(itemOrStatus.error) ||
    Boolean(itemOrStatus.error_message) ||
    ['TARGET_BLOCKED', 'POLICY_BLOCKED', 'SYNTHESIS_FAILED', 'SYNTHESIS_TIMEOUT', 'SYNTHESIS_PARTIAL'].includes(itemOrStatus.stop_reason) ||
    ERROR_STATUSES.has(st)
  );
}

export function isRecoveredEvidenceAnswer(message) {
  if(message?.isProcessing)return false;
  const owner=message?.requestId || message?.metrics?.request_id;
  const terminal=[...(message?.trace || [])].reverse().find(event=>event?.phase==='response' &&
    (!owner || !(event.request_id || event.turn_id) || (event.request_id || event.turn_id)===owner));
  if(terminal?.stop_reason==='ANSWER_PARTIAL' && terminal.status==='partial' && terminal.answer_from_evidence===true)return true;
  if(terminal?.stop_reason==='ANSWER' && terminal.status==='success' && terminal.answer_from_evidence===true &&
     ['TIMEOUT','ORCHESTRATION_BUDGET'].includes(terminal.acquisition_stop))return true;
  return ['DUPLICATE_CALL','REPEATED_FAILED_CALL'].includes(terminal?.acquisition_stop) &&
    (terminal.stop_reason==='ANSWER' && terminal.status==='success' ||
     terminal.stop_reason==='ANSWER_PARTIAL' && terminal.status==='partial');
}

function toFiniteNumber(val) {
  if (typeof val === 'number' && Number.isFinite(val)) return val;
  if (typeof val === 'string' && val.trim() !== '') {
    const cleaned = val.trim().replace(/ms$/i, '').trim();
    if (cleaned !== '' && !Number.isNaN(Number(cleaned))) {
      const parsed = Number(cleaned);
      if (Number.isFinite(parsed)) return parsed;
    }
  }
  return null;
}

/**
 * Extract duration in milliseconds from a trace item without fabricating values.
 * Returns `null` when duration is not yet available or not measured for a metadata event.
 * Preserves genuine `0` as `0`.
 */
export function extractDurationMs(item) {
  if (!item || typeof item !== 'object') return null;

  const directMs = toFiniteNumber(item.duration_ms);
  if (directMs !== null) return Math.max(0, directMs);

  const latencyMs = toFiniteNumber(item.latency_ms);
  if (latencyMs !== null) return Math.max(0, latencyMs);

  const elapsedMs = toFiniteNumber(item.elapsed_ms);
  if (elapsedMs !== null) return Math.max(0, elapsedMs);

  if (item.phase === 'retrieval') {
    const searchMs = toFiniteNumber(item.search_latency_ms);
    const catalogMs = toFiniteNumber(item.catalog_latency_ms);
    if (searchMs !== null || catalogMs !== null) {
      return Math.max(0, Math.round(((searchMs || 0) + (catalogMs || 0)) * 1000) / 1000);
    }
  }

  const durSec = toFiniteNumber(item.duration_seconds ?? item.duration_s);
  if (durSec !== null) return Math.max(0, durSec * 1000);

  if (item.duration !== undefined && item.duration !== null && item.duration !== '') {
    if (typeof item.duration === 'string' && /ms$/i.test(item.duration.trim())) {
      const parsedMs = toFiniteNumber(item.duration);
      return parsedMs !== null ? Math.max(0, parsedMs) : null;
    }
    const rawDur = toFiniteNumber(item.duration);
    if (rawDur !== null) {
      const mult = item.duration_unit === 'ms' ? 1 : 1000;
      return Math.max(0, rawDur * mult);
    }
  }

  return null;
}

/**
 * Format duration in milliseconds accurately:
 * - `null` / `undefined`: `'Đang xử lý'` if running, `'Chưa có dữ liệu'` otherwise.
 * - `0`: `'0ms'` (genuine zero).
 * - `0 < ms < 1`: `'0.xxms'` (never rounded down to fake 0ms).
 * - `1 <= ms < 1000`: `'xxxms'`.
 * - `ms >= 1000`: `'x.xxs'`.
 */
export function formatDurationMs(ms, status = 'success') {
  if (ms === null || ms === undefined || typeof ms !== 'number' || !Number.isFinite(ms)) {
    return isRunningStatus(status) ? 'Đang xử lý' : 'Chưa có dữ liệu';
  }
  const clamped = Math.max(0, ms);
  if (clamped === 0) return '0ms';
  if (clamped < 1) return `${Number(clamped.toFixed(2))}ms`;
  if (clamped >= 1000) return `${(clamped / 1000).toFixed(2)}s`;
  return `${Math.round(clamped)}ms`;
}

export function classifyPhaseCategory(item) {
  if (!item || typeof item !== 'object') return 'lifecycle';
  const phase = String(item.phase || '').trim().toLowerCase();
  if (phase === 'retrieval' || phase === 'discovery') return 'retrieval_discovery';
  if (phase === 'decision' && item.reason==='HYBRID_RRF_TOP1') return 'lifecycle';
  if (phase === 'model' || phase === 'decision' || phase === 'model_request') return 'model_decision';
  if (phase === 'context' || phase === 'validation' || phase === 'policy' || phase === 'target_resolution') {
    return 'validation_policy';
  }
  if (
    phase === 'execution' ||
    phase === 'registry' ||
    phase === 'handler' ||
    phase === 'database' ||
    phase === 'telemetry'
  ) {
    return 'tool_execution';
  }
  if (item.phase_category && PHASE_CATEGORY_META[item.phase_category]) {
    return item.phase_category;
  }
  if (!phase) {
    return 'tool_execution';
  }
  return 'lifecycle';
}

export function isBusinessToolExecutionItem(item) {
  if (!item || typeof item !== 'object') return false;
  const phase = String(item.phase || '').trim().toLowerCase();
  if (!phase) {
    return Boolean(item.tool || item.tool_name || item.name || item.tool_call_id || item.execution_id);
  }
  return phase === 'execution';
}

/**
 * Resolve a stable execution identifier for a business MCP execution item
 * (or related `validation` / `evidence` item sharing the same execution).
 */
export function resolveExecutionIdentity(item, fallbackIndex = null) {
  if (!item || typeof item !== 'object') {
    return fallbackIndex !== null ? `exec_idx_${fallbackIndex}` : null;
  }
  const explicitId = item.tool_call_id || item.execution_id || (!item.phase ? item.id : null);
  if (explicitId) return String(explicitId);

  const toolName = String(item.tool || item.tool_name || item.name || '').trim();
  const reqId = String(item.request_id || item.turn_id || 'turn').trim();
  if (item.phase && toolName && item.step !== undefined && item.step !== null) {
    return `${reqId}:step:${item.step}:tool:${toolName}`;
  }
  if (toolName && fallbackIndex !== null) {
    return `${reqId}:tool:${toolName}:idx:${fallbackIndex}`;
  }
  return fallbackIndex !== null ? `${reqId}:exec:${fallbackIndex}` : null;
}

function resolvePhaseEventKey(item, idx = 0) {
  if (!item || typeof item !== 'object') return `invalid_${idx}`;
  if (isBusinessToolExecutionItem(item)) {
    const execId = resolveExecutionIdentity(item, idx);
    return `exec::${execId}`;
  }
  const phase = String(item.phase || '').trim().toLowerCase();
  const reqId = String(item.request_id || item.turn_id || 'turn');
  if ((phase === 'model_request' || phase === 'model') && item.model_call_id) {
    return `model_call::${item.model_call_id}`;
  }
  if (phase === 'registry' && (item.execution_id || item.tool_call_id)) {
    return `registry_span::${item.execution_id || `${reqId}:${item.tool_call_id}:${item.tool || ''}`}`;
  }
  if (phase === 'handler' && (item.span_id || item.tool_call_id || item.tool)) {
    return `handler_span::${item.span_id || `${reqId}:${item.tool_call_id || ''}:${item.tool || ''}:${item.step ?? ''}`}`;
  }
  if (item.event_id) return `ev::${item.event_id}`;
  const step = item.step ?? idx;
  const tool = String(item.tool || item.tool_name || '');
  const status = String(item.status || item.action || item.stop_reason || '');
  const evId = String(item.evidence_id || '');
  return `phase::${reqId}::${phase || 'unknown'}::${step}::${tool}::${status}::${evId}`;
}

function mergeSpanPhaseFields(existing, incoming) {
  const prevPhase = String(existing.phase || '').trim().toLowerCase();
  const nextPhase = String(incoming.phase || '').trim().toLowerCase();
  const prevStatus = String(existing.status || '').trim().toLowerCase();
  const nextStatus = String(incoming.status || '').trim().toLowerCase();

  let resolvedStatus = incoming.status ?? existing.status;
  if (nextPhase === 'model' && incoming.completed === false) {
    resolvedStatus = 'timeout';
  } else if (nextPhase === 'model' && incoming.completed === true && (!incoming.status || isRunningStatus(incoming.status))) {
    resolvedStatus = 'completed';
  } else if (!isRunningStatus(prevStatus) && prevStatus && isRunningStatus(nextStatus)) {
    resolvedStatus = existing.status;
  }

  const resolvedPhase =
    (prevPhase === 'model_request' && nextPhase === 'model') ||
    (prevPhase === 'model' && nextPhase === 'model_request')
      ? 'model'
      : (incoming.phase || existing.phase);

  const incomingDur = extractDurationMs(incoming);
  const existingDur = extractDurationMs(existing);

  return {
    ...existing,
    ...incoming,
    phase: resolvedPhase,
    status: resolvedStatus,
    ...(incomingDur !== null
      ? { duration_ms: incomingDur }
      : existingDur !== null
      ? { duration_ms: existingDur }
      : {}),
  };
}

function matchesTurnRequest(item, expectedRequestId) {
  if (!expectedRequestId) return true;
  const itemReq = item?.request_id || item?.turn_id;
  if (!itemReq) return true;
  return String(itemReq) === String(expectedRequestId);
}

function mergeExecutionFields(existing, incoming) {
  const prevStatus = String(existing.status || '').trim().toLowerCase();
  const nextStatus = String(incoming.status || '').trim().toLowerCase();

  // Never downgrade an already-terminal execution back to 'running' on out-of-order replay
  const keepPrevStatus =
    TERMINAL_EXECUTION_STATUSES.has(prevStatus) && isRunningStatus(nextStatus);

  const merged = {
    ...existing,
    ...incoming,
    status: keepPrevStatus ? existing.status : (incoming.status ?? existing.status),
  };

  const incomingDur = extractDurationMs(incoming);
  const existingDur = extractDurationMs(existing);
  if (incomingDur !== null) {
    merged.duration_ms = incomingDur;
  } else if (existingDur !== null) {
    merged.duration_ms = existingDur;
  } else {
    merged.duration_ms = null;
  }

  if (
    (merged.arguments === undefined ||
      merged.arguments === null ||
      (typeof merged.arguments === 'object' && Object.keys(merged.arguments).length === 0)) &&
    existing.arguments &&
    Object.keys(existing.arguments).length > 0
  ) {
    merged.arguments = existing.arguments;
  }
  if (merged.args === undefined && existing.args !== undefined) {
    merged.args = existing.args;
  }
  if ((merged.output_data === undefined || merged.output_data === null) && existing.output_data != null) {
    merged.output_data = existing.output_data;
  }
  if ((merged.response === undefined || merged.response === null) && existing.response != null) {
    merged.response = existing.response;
  }
  if ((merged.error_message === undefined || merged.error_message === null) && existing.error_message != null) {
    merged.error_message = existing.error_message;
  }
  if ((merged.provenance === undefined || merged.provenance === null) && existing.provenance != null) {
    merged.provenance = existing.provenance;
  }
  if (merged.started_offset_ms === undefined && existing.started_offset_ms !== undefined) {
    merged.started_offset_ms = existing.started_offset_ms;
  }
  return merged;
}

/**
 * Idempotently upsert a single live SSE trace/tool event into a turn's trace array.
 * Rejects events from foreign `request_id`s so turns never mix traces.
 */
export function upsertTraceEvent(currentTrace, event, expectedRequestId = null) {
  const base = Array.isArray(currentTrace) ? currentTrace : [];
  if (!event || typeof event !== 'object') return base;
  if (!matchesTurnRequest(event, expectedRequestId)) return base;

  const normalizedIncoming = isBusinessToolExecutionItem(event)
    ? {
        ...event,
        phase: event.phase || 'execution',
        phase_category: 'tool_execution',
        tool_call_id: resolveExecutionIdentity(event, base.length),
      }
    : { ...event };

  const targetKey = resolvePhaseEventKey(normalizedIncoming, base.length);
  const next = [...base];
  const existingIdx = next.findIndex((item, i) => resolvePhaseEventKey(item, i) === targetKey);

  if (existingIdx >= 0) {
    next[existingIdx] = isBusinessToolExecutionItem(normalizedIncoming)
      ? mergeExecutionFields(next[existingIdx], normalizedIncoming)
      : mergeSpanPhaseFields(next[existingIdx], normalizedIncoming);
    return next;
  }

  next.push(normalizedIncoming);
  return next;
}

/**
 * Idempotently reconcile a full trace snapshot (e.g. `[AGENT_TRACE]` or DB `trace_data`)
 * with any already-streamed events for the same turn, preserving the snapshot's chronological order.
 */
export function reconcileTraceSnapshot(currentTrace, snapshotList, expectedRequestId = null) {
  const existingFiltered = Array.isArray(currentTrace)
    ? currentTrace.filter((item) => matchesTurnRequest(item, expectedRequestId))
    : [];
  if (!Array.isArray(snapshotList) || snapshotList.length === 0) {
    return existingFiltered;
  }

  const existingByKey = new Map();
  existingFiltered.forEach((item, idx) => {
    existingByKey.set(resolvePhaseEventKey(item, idx), item);
  });

  let orderedState = [];
  const consumedKeys = new Set();

  for (const item of snapshotList) {
    if (!item || typeof item !== 'object') continue;
    if (!matchesTurnRequest(item, expectedRequestId)) continue;
    const normalizedItem = isBusinessToolExecutionItem(item)
      ? {
          ...item,
          phase: item.phase || 'execution',
          phase_category: 'tool_execution',
          tool_call_id: resolveExecutionIdentity(item, orderedState.length),
        }
      : { ...item };
    const key = resolvePhaseEventKey(normalizedItem, orderedState.length);
    const prior = existingByKey.get(key);
    if (prior && !consumedKeys.has(key)) {
      orderedState = upsertTraceEvent(orderedState, prior, expectedRequestId);
      consumedKeys.add(key);
    }
    orderedState = upsertTraceEvent(orderedState, normalizedItem, expectedRequestId);
    consumedKeys.add(key);
  }

  // Retain any live events not present in the partial snapshot
  existingFiltered.forEach((item, idx) => {
    const key = resolvePhaseEventKey(item, idx);
    if (!consumedKeys.has(key)) {
      orderedState = upsertTraceEvent(orderedState, item, expectedRequestId);
      consumedKeys.add(key);
    }
  });

  return orderedState;
}

/**
 * Build a human-meaningful Vietnamese label for any orchestration phase item.
 * Never falls back to `step_N` when backend phase/action/tool metadata exists.
 */
export function buildPhaseDisplayTitle(item, fallbackNumber = 1) {
  if (!item || typeof item !== 'object') return `Pha điều phối #${fallbackNumber}`;

  const phase = String(item.phase || '').trim().toLowerCase();
  const tool = String(item.tool || item.tool_name || item.name || '').trim();
  const stepSuffix = item.step ? ` (Vòng ${item.step})` : '';

  if (!phase) {
    return tool || item.label || `Thực thi công cụ #${fallbackNumber}`;
  }

  switch (phase) {
    case 'retrieval': {
      if (item.argument_repair_for) {
        return `Tải lại schema hiệu chỉnh tham số: ${item.argument_repair_for}${stepSuffix}`;
      }
      const method = item.retrieval_method ? ` (${String(item.retrieval_method).toUpperCase()})` : '';
      return `Truy xuất danh sách công cụ ứng viên${method}${stepSuffix}`;
    }
    case 'discovery':
      return `Khám phá công cụ bổ sung${item.query ? `: “${item.query}”` : ''}${stepSuffix}`;
    case 'model_request':
      if(item.purpose==='arguments')return `Điền tham số cho công cụ do backend chọn${stepSuffix}`;
      return `Gửi yêu cầu đến mô hình ${item.provider === 'azure' ? 'Azure GPT-5' : 'Qwen'}${stepSuffix}`;
    case 'model_preparation':
      return `Chuẩn bị yêu cầu ${item.provider === 'azure' ? 'Azure GPT-5' : 'Qwen'}${stepSuffix}`;
    case 'model_parse':
      return `Đọc quyết định ${item.provider === 'azure' ? 'Azure GPT-5' : 'Qwen'}${stepSuffix}`;
    case 'model': {
      const mode = item.transport === 'stream' ? 'Streaming' : 'Non-stream';
      return `Suy luận mô hình ${item.provider === 'azure' ? 'Azure GPT-5' : 'Qwen'} (${mode})${stepSuffix}`;
    }
    case 'decision': {
      const act = String(item.action || '').trim();
      const reason = String(item.reason || '').trim();
      if(reason==='HYBRID_RRF_TOP1')return `Backend chọn top-1 HYBRID_RRF: ${tool}${stepSuffix}`;
      if (act === 'synthesize' || item.stop_decision === 'acquisition_ready_for_synthesis' ||
          (act === 'answer' && ['knowledge.search','web.search'].includes(tool) &&
            item.stop_decision === 'complete_from_verified_tool_result')) {
        return 'Đã thu thập bằng chứng; đang tổng hợp và kiểm tra câu trả lời';
      }
      if (
        act === 'answer' &&
        (reason === 'GOAL_SATISFIED_STRUCTURED_RENDERER' ||
          reason === 'GOAL_SATISFIED_AFTER_RESUMED_EXECUTION' ||
          reason === 'SHORTLIST_TOP_TOOL_ALREADY_SATISFIED')
      ) {
        return item.phase_label || `Đánh giá hoàn tất: Đủ dữ liệu trả lời từ kết quả công cụ${stepSuffix}`;
      }
      if (act === 'call_tool' && tool) {
        return `Quyết định mô hình: Đề xuất gọi ${tool}${stepSuffix}`;
      }
      if (act === 'answer') {
        return `Quyết định mô hình: Hoàn tất & trả lời từ bằng chứng${stepSuffix}`;
      }
      if (act === 'clarify') {
        return `Quyết định mô hình: Yêu cầu làm rõ thông tin${stepSuffix}`;
      }
      if (act === 'discover') {
        return `Quyết định mô hình: Tìm kiếm thêm công cụ${stepSuffix}`;
      }
      if (act === 'cannot_complete') {
        return `Quyết định mô hình: Không đủ điều kiện hoàn thành${stepSuffix}`;
      }
      return `Quyết định điều phối mô hình${stepSuffix}`;
    }
    case 'context':
      return `Xác minh phạm vi ngữ cảnh${tool ? `: ${tool}` : ''}`;
    case 'target_resolution':
      return `Xác minh thiết bị & kênh dữ liệu${tool ? `: ${tool}` : ''}`;
    case 'validation': {
      if(item.check==='retrieval_top1')return `Backend khóa lựa chọn top-1: ${tool}`;
      const st = String(item.status || '').toLowerCase();
      if (st === 'capability_accepted') return `Capability phù hợp yêu cầu${tool ? `: ${tool}` : ''} (chưa xác minh đích/quyền/an toàn)`;
      if (st === 'schema_accepted') return `Tham số đúng schema${tool ? `: ${tool}` : ''} (chưa xác minh đích/mapping/interlock)`;
      if (st === 'blocked') return `Bị chặn${item.error_code ? ` (${item.error_code})` : ''}${tool ? `: ${tool}` : ''}`;
      if (st === 'reused_completed_evidence') {
        return `Chặn gọi lặp ${tool || 'công cụ'} — Tái sử dụng bằng chứng ${item.reused_evidence_id || ''}`.trim();
      }
      if (st === 'rejected') {
        return `Từ chối đề xuất${tool ? ` ${tool}` : ''}${item.reason ? ` (${item.reason})` : ''}`;
      }
      if (item.retry_attempt) {
        return `Cho phép thử lại lỗi tạm thời (#${item.retry_attempt})${tool ? `: ${tool}` : ''}`;
      }
      return `Kiểm tra tham số & phạm vi${tool ? `: ${tool}` : ''}`;
    }
    case 'policy': {
      if (String(item.status || '').toLowerCase() === 'blocked') return `Chính sách chặn${item.error_code ? `: ${item.error_code}` : ''}`;
      if (String(item.status || '').toLowerCase() === 'resumed') {
        return `Tiếp tục lượt xử lý sau phản hồi người dùng${tool ? ` (${tool})` : ''}`;
      }
      const kind = item.kind === 'selection' ? 'chọn đối tượng' : 'xác nhận thao tác';
      return `Chính sách an toàn: Tạm dừng chờ ${kind}${tool ? ` (${tool})` : ''}`;
    }
    case 'registry':
      return `Ranh giới MCP Registry${tool ? `: ${tool}` : ''}`;
    case 'handler':
      return `Thực thi Handler${tool ? `: ${tool}` : ''}`;
    case 'database':
      return `Truy vấn CSDL nội bộ${item.operation ? ` (${item.operation})` : ''}${tool ? ` — ${tool}` : ''}`;
    case 'telemetry':
      return item.phase_label
        ? `${item.phase_label}${tool ? ` (${tool})` : ''}`
        : `Truy vấn nguồn Telemetry${tool ? `: ${tool}` : ''}`;
    case 'execution':
      return tool ? `Thực thi MCP: ${tool}` : `Thực thi công cụ MCP #${fallbackNumber}`;
    case 'evidence':
      return `Ghi nhận bằng chứng ${item.evidence_id || ''}${tool ? ` từ ${tool}` : ''}`.trim();
    case 'timeout':
      return `Quá thời gian xử lý tại giai đoạn ${item.stage || 'turn'}`;
    case 'source_recovery':
      return 'Bổ sung nguồn cho phần còn thiếu — mô hình chọn công cụ';
    case 'synthesis_repair':
      return 'Sửa câu trả lời từ cùng nguồn — tối đa một lần';
    case 'error':
      return `Lỗi dịch vụ điều phối${item.error_type ? ` (${item.error_type})` : ''}`;
    case 'response':
      return `Kết thúc lượt điều phối (${item.stop_reason || 'COMPLETED'})`;
    default:
      return item.phase_label || item.label || tool || `Pha ${phase}`;
  }
}

function buildPhaseDetailSummary(item) {
  if (!item || typeof item !== 'object') return '';
  const phase = String(item.phase || '').toLowerCase();
  if (phase === 'synthesis' || phase === 'synthesis_repair') {
    const reasons={SYNTHESIS_UNSUPPORTED_NUMBER:'Số liệu trong câu trả lời chưa khớp nguồn',
      SYNTHESIS_UNSUPPORTED_UNIT:'Đơn vị trong câu trả lời chưa khớp nguồn',
      SYNTHESIS_UNSUPPORTED_CLAIM:'Phát biểu chưa được nguồn xác minh',
      SYNTHESIS_TIMEOUT:'Mô hình tổng hợp hết thời gian',NO_VERIFIED_EVIDENCE:'Chưa có nguồn đủ để trả lời'};
    return reasons[item.reason_code] || (item.source_tier==='supplemental_sources' ? 'Đối chiếu nguồn bổ sung và giữ phần đã xác minh' : 'Chỉ hoàn tất khi câu trả lời vượt kiểm tra nguồn');
  }
  if (phase === 'synthesis_coverage') {
    const count = Object.values(item.source_indices_by_part || {}).flat().length;
    return `Đã xác minh: ${count} phát biểu${item.missing_parts?.length ? ` · Còn thiếu: ${item.missing_parts.join(', ')}` : ''}`;
  }
  if (phase === 'retrieval' && Array.isArray(item.candidates)) {
    const base =
      item.candidates.length > 0
        ? `Ứng viên: ${item.candidates.join(', ')}`
        : 'Không còn công cụ ứng viên cần gọi thêm';
    if (item.retrieval_focus === 'missing_parts' && Array.isArray(item.unsatisfied_parts) && item.unsatisfied_parts.length > 0) {
      return `${base} · Phần còn thiếu: ${item.unsatisfied_parts.join(', ')}`;
    }
    return base;
  }
  if (phase === 'model') {
    const parts = [];
    if (item.completed === false) parts.push('Chưa hoàn tất suy luận');
    if (typeof item.ttft_ms === 'number') parts.push(`TTFT: ${formatDurationMs(item.ttft_ms)}`);
    const tok = item.provider_metrics?.prompt_eval_count;
    const outTok = item.provider_metrics?.eval_count;
    if (typeof tok === 'number') parts.push(`Prompt: ${tok} tok`);
    if (typeof outTok === 'number') parts.push(`Sinh: ${outTok} tok`);
    return parts.join(' · ');
  }
  if (phase === 'decision') {
    if (item.action === 'answer') {
      const parts = [];
      if (item.coverage && typeof item.coverage === 'object') {
        const refs = [...new Set(Object.values(item.coverage).flat())].filter(Boolean);
        parts.push(refs.length ? `Đối chiếu bằng chứng: ${refs.join(', ')}` : 'Trả lời trực tiếp');
      }
      if (item.stop_decision === 'complete_from_verified_tool_result') {
        parts.push('Đã kiểm tra kết quả công cụ');
      }
      if (item.data_coverage_complete === false) {
        parts.push('Giữ lưu ý giới hạn dữ liệu nguồn');
      }
      if (parts.length > 0) return parts.join(' · ');
    }
    if (item.purpose) return item.purpose;
    return item.action ? `Hành động: ${item.action}` : '';
  }
  if (phase === 'context' && item.farm_source) {
    return `Nguồn phạm vi: ${item.farm_source}`;
  }
  if (phase === 'policy' && String(item.status || '').toLowerCase() === 'resumed') {
    const parts = [];
    if (typeof item.remaining_seconds === 'number') parts.push(`Ngân sách còn lại: ${item.remaining_seconds}s`);
    if (item.user_wait_excluded_from_budget) parts.push('Không trừ thời gian chờ người dùng');
    return parts.join(' · ');
  }
  if (phase === 'validation') {
    if (item.error_code) return `Mã: ${item.error_code}${item.message ? ` · ${item.message}` : ''}`;
    if (item.retry_reason) return `Lý do retry: ${item.retry_reason}`;
    if (item.reused_evidence_id) return `Dùng lại kết quả: ${item.reused_evidence_id}`;
    if (item.reason) return `Mã kiểm tra: ${item.reason}`;
    if (item.arguments && Object.keys(item.arguments).length > 0) {
      return `Tham số chuẩn hóa: ${JSON.stringify(item.arguments)}`;
    }
    return '';
  }
  if (phase === 'evidence') {
    const parts = [];
    if (item.evidence_id) parts.push(`Mã: ${item.evidence_id}`);
    if (typeof item.record_count === 'number') parts.push(`${item.record_count} bản ghi`);
    if (item.pagination_exhausted === true) {
      parts.push('Đã đọc hết các trang kết quả');
    } else if (item.pagination_exhausted === false) {
      parts.push('Còn trang kết quả tiếp theo');
    }
    if (item.data_coverage_complete === false || (Array.isArray(item.warnings) && item.warnings.length > 0)) {
      parts.push('Nguồn dữ liệu có khoảng trống / giới hạn độ phủ');
    } else if (item.data_coverage_complete === true) {
      parts.push('Dữ liệu nguồn đầy đủ');
    }
    return parts.join(' · ');
  }
  if (phase === 'telemetry') {
    const parts = [];
    if (typeof item.sample_count === 'number') parts.push(`${item.sample_count} mẫu`);
    if (typeof item.record_count === 'number') parts.push(`${item.record_count} thay đổi trạng thái`);
    if (typeof item.query_count === 'number') parts.push(`${item.query_count} truy vấn HTTP`);
    return parts.join(' · ');
  }
  if (phase === 'handler' && typeof item.query_count === 'number') {
    return `${item.query_count} truy vấn SQL`;
  }
  if (phase === 'response' && item.stop_reason) {
    return `Trạng thái kết thúc: ${item.stop_reason}`;
  }
  return '';
}

/**
 * Partition a turn's raw/reconciled trace array into:
 * 1. `mcpExecutions`: strictly business MCP tool executions (1 row per `tool_call_id`,
 *    enriched with corresponding `validation` arguments and `evidence` metadata).
 * 2. `orchestrationPhases`: clearly categorized agent phases (`Retrieval / Discovery`,
 *    `Quyết định model`, `Validation / Policy`, `Execution nghiệp vụ`) without conflating
 *    them as MCP tool executions.
 */
export function partitionTraceForDisplay(traceList) {
  if (!Array.isArray(traceList) || traceList.length === 0) {
    return {
      mcpExecutions: [],
      orchestrationPhases: [],
      hasOrchestrationPhases: false,
    };
  }

  const hasExplicitPhases = traceList.some(
    (item) => item && typeof item === 'object' && typeof item.phase === 'string' && item.phase.trim() !== ''
  );

  // Build auxiliary lookup maps from `validation` (accepted args) and `evidence` (record_count / id)
  // keyed by `resolveExecutionIdentity` so legacy and new multi-phase traces enrich their single execution row.
  const validationByExecId = new Map();
  const evidenceByExecId = new Map();

  if (hasExplicitPhases) {
    traceList.forEach((item, idx) => {
      if (!item || typeof item !== 'object') return;
      const phase = String(item.phase || '').toLowerCase();
      if (phase === 'validation' && String(item.status || '').toLowerCase().startsWith('accepted')) {
        const key = resolveExecutionIdentity(item, idx);
        if (key) validationByExecId.set(key, item);
      } else if (phase === 'evidence') {
        const key = resolveExecutionIdentity(item, idx);
        if (key) evidenceByExecId.set(key, item);
      }
    });
  }

  // 1. Deduplicate & enrich genuine business MCP executions by `tool_call_id` / execution identity
  const executionMap = new Map();
  const executionOrder = [];

  traceList.forEach((item, idx) => {
    if (!isBusinessToolExecutionItem(item)) return;
    const execKey = resolveExecutionIdentity(item, idx);
    if (!execKey) return;

    const valMeta = validationByExecId.get(execKey);
    const evMeta = evidenceByExecId.get(execKey);

    const enriched = {
      ...item,
      id: execKey,
      tool_call_id: execKey,
      tool: item.tool || item.tool_name || item.name || valMeta?.tool || evMeta?.tool || 'mcp.tool',
      arguments:
        item.arguments ||
        item.args ||
        item.input_data ||
        valMeta?.arguments ||
        {},
      evidence_id: item.evidence_id || evMeta?.evidence_id || undefined,
      record_count:
        item.record_count !== undefined && item.record_count !== null
          ? item.record_count
          : evMeta?.record_count,
      retry_attempt: item.retry_attempt || valMeta?.retry_attempt || undefined,
      retry_reason: item.retry_reason || valMeta?.retry_reason || undefined,
    };

    // If `evidence` marked a semantic tool failure when raw transport returned JSON error
    if (
      evMeta &&
      String(evMeta.status || '').toLowerCase() === 'error' &&
      String(enriched.status || '').toLowerCase() === 'returned'
    ) {
      enriched.status = 'error';
    }

    if (executionMap.has(execKey)) {
      executionMap.set(execKey, mergeExecutionFields(executionMap.get(execKey), enriched));
    } else {
      const dur = extractDurationMs(enriched);
      executionMap.set(execKey, { ...enriched, duration_ms: dur });
      executionOrder.push(execKey);
    }
  });

  const terminalResponse = [...traceList]
    .reverse()
    .find((it) => it && typeof it === 'object' && String(it.phase || '').toLowerCase() === 'response');
  const hasTimeoutPhase = traceList.some(
    (it) => it && typeof it === 'object' && String(it.phase || '').toLowerCase() === 'timeout'
  );
  const turnStopReason = terminalResponse
    ? String(terminalResponse.stop_reason || '').toUpperCase()
    : hasTimeoutPhase
    ? 'TIMEOUT'
    : '';
  const turnTerminated = Boolean(terminalResponse) || hasTimeoutPhase;

  const mcpExecutions = executionOrder.map((key) => {
    const item = executionMap.get(key);
    if (turnTerminated && (isRunningStatus(item.status) ||
        (turnStopReason === 'TIMEOUT' && item.status === 'cancelled'))) {
      return {
        ...item,
        status: turnStopReason === 'TIMEOUT' ? 'timeout' : 'terminated',
      };
    }
    return item;
  });

  if (!hasExplicitPhases) {
    return {
      mcpExecutions,
      orchestrationPhases: [],
      hasOrchestrationPhases: false,
    };
  }

  // 2. Build categorized orchestration phases (idempotently deduplicated by phase event key)
  const phaseMap = new Map();
  const phaseOrder = [];

  traceList.forEach((item, idx) => {
    if (!item || typeof item !== 'object') return;
    const pKey = resolvePhaseEventKey(item, idx);
    if (phaseMap.has(pKey)) {
      const prev = phaseMap.get(pKey);
      phaseMap.set(
        pKey,
        isBusinessToolExecutionItem(item) ? mergeExecutionFields(prev, item) : mergeSpanPhaseFields(prev, item)
      );
    } else {
      phaseMap.set(pKey, item);
      phaseOrder.push(pKey);
    }
  });

  const orchestrationPhases = phaseOrder.map((pKey, idx) => {
    const raw = phaseMap.get(pKey);
    const categoryKey = classifyPhaseCategory(raw);
    const categoryMeta = PHASE_CATEGORY_META[categoryKey] || PHASE_CATEGORY_META.lifecycle;
    const durMs = extractDurationMs(raw);
    const rawRunning = isRunningStatus(raw.status);
    const effectiveStatusStr =
      turnTerminated && rawRunning
        ? turnStopReason === 'TIMEOUT'
          ? 'timeout'
          : 'terminated'
        : raw.status;
    const running = !turnTerminated && rawRunning;
    const errored =
      isErrorStatus(raw) ||
      raw.completed === false ||
      String(effectiveStatusStr || '').toLowerCase() === 'partial' ||
      String(effectiveStatusStr || '').toLowerCase() === 'timeout';
    const status = running ? 'running' : errored ? 'error' : 'success';
    const statusLabel = raw.stop_reason === 'ANSWER_PARTIAL' && raw.status === 'partial' ? 'Đã trả lời kèm giới hạn' : String(raw.status || '').toLowerCase() === 'partial' || raw.stop_reason === 'SYNTHESIS_PARTIAL' ? 'Chưa đủ căn cứ' : String(raw.status || '').toLowerCase() === 'blocked' || ['TARGET_BLOCKED','POLICY_BLOCKED'].includes(raw.stop_reason) ? 'Bị chặn' : running
      ? 'Đang xử lý'
      : String(effectiveStatusStr || '').toLowerCase() === 'timeout' || raw.completed === false
      ? 'Quá thời gian'
      : String(effectiveStatusStr || '').toLowerCase() === 'cancelled'
      ? 'Đã hủy'
      : errored
      ? 'Từ chối / Lỗi'
      : String(effectiveStatusStr || '').toLowerCase() === 'terminated'
      ? 'Đã kết thúc'
      : String(raw.status || '').toLowerCase() === 'paused' ||
        String(raw.status || '').toLowerCase() === 'pending_confirmation'
      ? 'Chờ tương tác'
      : String(raw.status || '').toLowerCase() === 'reused_completed_evidence'
      ? 'Tái sử dụng bằng chứng'
      : ['capability_accepted','schema_accepted'].includes(raw.status)
      ? 'Đã kiểm tra'
      : 'Hoàn tất';

    return {
      id: pKey,
      index: idx + 1,
      step: raw.step ?? null,
      phase: raw.phase || 'execution',
      categoryKey,
      categoryLabel: categoryMeta.label,
      categoryLabelVi: categoryMeta.labelVi,
      title: buildPhaseDisplayTitle(raw, idx + 1),
      toolCallId: raw.tool_call_id || null,
      detail: buildPhaseDetailSummary(raw),
      durationMs: durMs,
      durationText: formatDurationMs(durMs, effectiveStatusStr),
      status,
      statusLabel,
      raw,
    };
  });

  return {
    mcpExecutions,
    orchestrationPhases,
    hasOrchestrationPhases: orchestrationPhases.length > 0,
  };
}
