import { reconcileTraceSnapshot } from './chatTrace.js';

export function mergeInteraction(items, next) {
  if (!next?.action_id || !['approval', 'selection', 'input'].includes(next.kind)) return items;
  const index = items.findIndex(item => item.action_id === next.action_id);
  if (index < 0) return [...items, next];
  const existing = items[index];
  if (existing.session_id && next.session_id && existing.session_id !== next.session_id) return items;
  const priorTurn = existing.request_id || existing.turn_id;
  const nextTurn = next.request_id || next.turn_id;
  if (priorTurn && nextTurn && priorTurn !== nextTurn) return items;
  const terminal = new Set(['EXECUTED', 'SUCCEEDED', 'DECLINED', 'REJECTED', 'EXPIRED', 'CANCELLED', 'FAILED']);
  if ((terminal.has(existing.status) && next.status && next.status !== existing.status) ||
      (existing.status !== 'PENDING' && next.status === 'PENDING')) return items;
  const merged = { ...existing, ...next };
  // Displayed targets/parameters stay frozen for a given approval identifier.
  for (const key of ['session_id', 'request_id', 'turn_id', 'farm_id', 'device_id', 'farm_name', 'device_name',
    'arguments', 'current_coordinates', 'proposed_coordinates', 'duration_minutes', 'pump_action', 'channel_id', 'tool_name', 'timed_control_configured', 'reason', 'choices']) {
    if (existing[key] !== undefined) merged[key] = existing[key];
  }
  const result = [...items];
  result[index] = merged;
  return result;
}

export function bindInteraction(item, owner = {}) {
  if (!item?.action_id) return item;
  const identity = Object.fromEntries(['session_id', 'request_id', 'turn_id', 'assistant_message_id']
    .filter(key => owner[key] !== undefined).map(key => [key, owner[key]]));
  return { ...identity, ...item, request_id: item.request_id || item.turn_id || owner.request_id };
}

export function ownsInteraction(message, item, sessionId) {
  if (!item?.session_id || item.session_id !== sessionId) return false;
  if (message.sessionId && message.sessionId !== sessionId) return false;
  const request = message.requestId || message.metrics?.request_id || message.metrics?.execution_context?.identity?.request_id;
  const actionRequest = item.request_id || item.turn_id;
  if (request && actionRequest) return request === actionRequest;
  return Boolean(item.assistant_message_id && item.assistant_message_id === message.id);
}

export function messageInteractions(message, live, sessionId) {
  const values = (message.metrics?.interactions || []).reduce(mergeInteraction, []);
  return live.reduce(mergeInteraction, values).filter(item => ownsInteraction(message, item, sessionId));
}

export function updateInteractionMessage(messages, item, payload, sessionId) {
  return messages.map(message => {
    if (!ownsInteraction(message, item, sessionId)) return message;
    const results = [...(message.interactionResults || message.metrics?.continuations || [])];
    const priorResult = results.find(value => value.action_id === item.action_id);
    const acceptsTrace = !priorResult?.finalized && Array.isArray(payload.trace);
    const nextStopReason = payload.metrics?.stop_reason || null;
    const isTerminalTurn =
      payload.metrics?.interaction_pending === false &&
      Boolean(nextStopReason && nextStopReason !== 'WAITING_USER');
    if (typeof payload.message === 'string' && payload.message) {
      const existingIdx = results.findIndex(value => value.action_id === item.action_id);
      const priorEntry = existingIdx >= 0 ? results[existingIdx] : null;
      // Once an action continuation finalized cleanly, late/stale payloads cannot flip its terminal content.
      if (!priorEntry?.finalized) {
        const result = {
          action_id: item.action_id,
          message: payload.message,
          citations: payload.citations || [],
          stop_reason: nextStopReason,
          finalized: isTerminalTurn,
          ...(acceptsTrace ? { trace: payload.trace } : {}),
        };
        if (existingIdx < 0) results.push(result);
        else results[existingIdx] = { ...priorEntry, ...result };
      }
    }
    const citations = [...(message.citations || [])];
    for (const citation of payload.citations || []) {
      if (!citations.some(existing => JSON.stringify(existing) === JSON.stringify(citation))) citations.push(citation);
    }
    return {
      ...message,
      interactionResults: results,
      ...(acceptsTrace ? { trace: reconcileTraceSnapshot(message.trace || [], payload.trace,
        message.requestId || message.metrics?.request_id || item.request_id) } : {}),
      citations,
      ...(isTerminalTurn ? { isFinalized: true, terminalStopReason: nextStopReason } : {}),
      ...(payload.metrics ? { metrics: { ...message.metrics, ...payload.metrics } } : {}),
    };
  });
}

export function responseInteractionStatus(response, data) {
  const status = String(data.action?.status || data.status || '').toUpperCase();
  if (data.action && ['EXECUTED', 'SUCCEEDED', 'DECLINED', 'REJECTED', 'EXPIRED', 'CANCELLED', 'FAILED',
    'APPROVED', 'EXECUTING', 'CONSUMED'].includes(status)) return status;
  if (response.ok) return ['EXECUTED', 'SUCCEEDED', 'DECLINED', 'REJECTED', 'EXPIRED', 'CANCELLED',
    'FAILED', 'APPROVED', 'EXECUTING', 'CONSUMED', 'PENDING'].includes(status) ? status : 'UNKNOWN';
  if ([404, 410].includes(response.status)) return 'EXPIRED';
  return [403, 400, 422].includes(response.status) ? 'FAILED' : 'UNKNOWN';
}

export function ensureMessageIds(messages) {
  return messages.map(message => message.id || message.clientTurnId ? message : { ...message, id: crypto.randomUUID() });
}

export function publicDebug(debug) {
  // Allow-list only: approval tokens, credentials, images and raw arguments never enter console.
  return Object.fromEntries(['tool', 'error_code', 'request_id'].filter(key => typeof debug?.[key] === 'string').map(key => [key, debug[key]]));
}

export function interactionRequest(item, action, choice, sessionId, selectedFarmId) {
  if (!['confirm', 'reject'].includes(action)) throw new Error('Thao tác xác nhận không hợp lệ.');
  const selecting = ['selection','input'].includes(item.kind) && action !== 'reject';
  const pump = choice && typeof choice === 'object' ? choice : null;
  const cleanFarmId = selectedFarmId && selectedFarmId !== 'ALL' && !(selecting && item.field === 'farm_id')
    ? selectedFarmId
    : null;
  return { url: `/api/v1/chat/actions/${selecting ? 'select' : action}`, body: {
    action_id: item.action_id, session_id: item.session_id || sessionId,
    ...(cleanFarmId ? { selected_farm_id: cleanFarmId } : {}),
    ...(selecting ? { choice_id: pump ? pump.choice_id : choice } : {}),
  } };
}
