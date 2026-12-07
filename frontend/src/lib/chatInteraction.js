export function mergeInteraction(items, next) {
  if (!next?.action_id || !['approval', 'selection'].includes(next.kind)) return items;
  const existing = items.find(item => item.action_id === next.action_id);
  if (existing && existing.status !== 'PENDING' && next.status === 'PENDING') return items;
  return [...items.filter(item => item.action_id !== next.action_id), next];
}

export function publicDebug(debug) {
  // Allow-list only: approval tokens, credentials, images and raw arguments never enter console.
  return Object.fromEntries(['tool', 'error_code', 'request_id'].filter(key => typeof debug?.[key] === 'string').map(key => [key, debug[key]]));
}

export function interactionRequest(item, action, choice, sessionId, selectedFarmId) {
  const selecting = item.kind === 'selection' && action !== 'reject';
  return { url: `/api/v1/chat/actions/${selecting ? 'select' : action}`, body: {
    action_id: item.action_id, session_id: item.session_id || sessionId,
    ...(selectedFarmId ? { selected_farm_id: selectedFarmId } : {}),
    ...(selecting ? { choice_id: choice } : {}),
  } };
}
