const dataOf=response=>response?.data?.data ?? response?.data ?? response;

// One server pending action, one explicit human confirmation; no automatic retries.
export async function requestPumpControl(api,payload,confirm=message=>window.confirm(message)) {
  const frozen=structuredClone(payload);
  let result=dataOf(await api.post('/devices/pump',frozen));
  if(result?.status==='pending_confirmation') {
    const details=result.confirmation_details || {};
    const initial=details.initial_action || (frozen.enabled?'on':'off');
    const timed=details.duration_minutes != null ? `Sau ${Math.round(details.duration_minutes*60)} giây backend gửi ${initial==='on'?'TẮT':'BẬT'} lại; lệnh bật lại vẫn qua kiểm tra an toàn.` : 'Không đặt thời lượng; chỉ gửi một lệnh.';
    const accepted=await confirm(`Xác nhận ${initial==='on'?'BẬT':'TẮT'} bơm?\nTrang trại: ${details.farm_id || 'Chưa xác định'}\nThiết bị: ${details.device_name || details.device_id}\nKênh: ${details.channel_id}\n${timed}\n${(details.warnings || []).join('\n')}\nChỉ telemetry mới xác minh vận hành. Các khóa từ số đo đã xác minh vẫn được áp dụng.`);
    if(!accepted) {
      await api.post('/devices/pump/decline',{action_id:result.action_id,session_id:result.session_id});
      return {status:'declined',requested:false,acknowledged:false};
    }
    result=dataOf(await api.post('/devices/pump',{...frozen,action_id:result.action_id,session_id:result.session_id}));
  }
  if(!result || result.status==='pending_confirmation' || result.acknowledged!==true)throw new Error(result?.message || 'Chưa xác minh máy chủ đã tiếp nhận lệnh.');
  return result;
}
