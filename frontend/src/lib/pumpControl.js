const dataOf=response=>response?.data?.data ?? response?.data ?? response;

// One server pending action, one explicit human confirmation; no automatic retries.
export async function requestPumpControl(api,payload,confirm=message=>window.confirm(message),callbacks={}) {
  const frozen=structuredClone(payload);
  let result=dataOf(await api.post('/devices/pump',frozen));
  if(result?.status==='pending_confirmation') {
    const details=result.confirmation_details || {};
    const initial=details.initial_action || (frozen.enabled?'on':'off');
    callbacks.onConfirming?.(result);
    const accepted=await confirm(`Xác nhận ${initial==='on'?'BẬT':'TẮT'} bơm?\nTrang trại: ${details.farm_id || 'Chưa xác định'}\nThiết bị: ${details.device_name || details.device_id}\nKênh: ${details.channel_id}\nLệnh bật/tắt trực tiếp qua nút điều khiển.\n${(details.warnings || []).join('\n')}\nChỉ telemetry mới xác minh thiết bị đã thực sự ${initial==='on'?'BẬT':'TẮT'}.`);
    if(!accepted) {
      await api.post('/devices/pump/decline',{action_id:result.action_id,session_id:result.session_id});
      return {status:'declined',requested:false,acknowledged:false};
    }
    callbacks.onSending?.(result);
    result=dataOf(await api.post('/devices/pump',{...frozen,action_id:result.action_id,session_id:result.session_id}));
  }
  if(!result || result.status==='pending_confirmation' || result.acknowledged!==true)throw new Error(result?.message || 'Chưa xác minh máy chủ đã tiếp nhận lệnh.');
  return { ...result, requested_action: frozen.enabled ? 'on' : 'off' };
}
