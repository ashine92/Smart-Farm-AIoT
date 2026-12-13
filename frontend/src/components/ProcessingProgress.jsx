import React from 'react';
import { ChevronDown, Loader2, CheckCircle2, AlertTriangle, Clock, Info } from 'lucide-react';
import { processingState, turnTrace } from '../lib/irrigationAnalysis';

export default function ProcessingProgress({message}) {
  const state=processingState(message);
  if(!message.reasoningSteps?.length && !turnTrace(message).length)return null;
  const Icon=state.kind==='running'?Loader2:state.kind==='completed'?CheckCircle2:state.kind==='error'?AlertTriangle:state.kind==='pending'?Clock:Info;
  // New key only at lifecycle boundary: completed collapses automatically; an
  // ordinary streaming event never resets a user's expanded/collapsed choice.
  return <details key={state.kind==='running'?'running':state.kind} className={`chat-processing-progress is-${state.kind}`} open={['running','error','pending'].includes(state.kind)}>
    <summary><ChevronDown size={14} aria-hidden="true"/><span>Tiến trình xử lý</span><span className="processing-current"><Icon size={14} className={state.kind==='running'?'motion-safe:animate-spin':''} aria-hidden="true"/>{state.label}</span></summary>
    <div><p>{state.label}. Nhật ký kỹ thuật và thời gian từng pha nằm trong “Ngữ cảnh và Nhật ký thực thi” bên dưới.</p>
      {state.kind==='error' && <p>Kết quả chưa hoàn tất; không xem các pha đã chạy xong là xác nhận thao tác thành công.</p>}
    </div>
  </details>;
}
