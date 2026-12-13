import { turnTrace } from './irrigationAnalysis.js';

export function safeSourceUrl(value) {
  if(typeof value!=='string')return null;
  if(/^\/api\/v1\/knowledge\/documents\/[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}\/(pdf|content)$/i.test(value))return value;
  if(/^\/api\/v1\/reports\/download\/[a-f0-9]{64}\.md$/.test(value))return value;
  try {const url=new URL(value);if(!['http:','https:'].includes(url.protocol)||url.username||url.password)return null;
    const secret=/token|secret|password|credential|authorization|api.?key|^key$|^sig$|signature|^sas$|^auth$|^code$|^x-amz-|^x-goog-/i;
    if(/[\s<>"\\]/.test(value)||secret.test(url.hash))return null;
    if([...url.searchParams.keys()].some(k=>secret.test(k)))return null;
    return value;
  } catch{return null;}
}

export function documentSourceUrl(documentId,kind,reference={}) {
  const base=`/api/v1/knowledge/documents/${documentId}/${kind}`;
  if(!['content','pdf','chunks'].includes(kind)||!safeSourceUrl(base.replace(/\/chunks$/,'/content')))return null;
  const params=new URLSearchParams();
  if(typeof reference.content_hash==='string'&&reference.content_hash)params.set('expected_hash',reference.content_hash);
  if(typeof reference.version==='string'&&reference.version)params.set('expected_version',reference.version);
  return base+(params.size?`?${params}`:'');
}

export function provenanceForMessage(message) {
  const receipts=new Map(),covered=new Set();
  const expectedRequest=message.requestId||message.metrics?.request_id||message.metrics?.execution_context?.identity?.request_id;
  const events=turnTrace(message);
  for(const event of events) {
    const value=event.provenance;
    if(value?.schema_version===1 && value.execution_id && value.tool===event.tool &&
      (!(expectedRequest||event.request_id)||!value.request_id||value.request_id===(expectedRequest||event.request_id))) {
      receipts.set(value.execution_id,value);
      covered.add(event.tool_call_id||event.execution_id||value.tool_call_id||value.execution_id);
    }
  }
  for(const [index,event] of events.entries()) {
    if(message.isProcessing)continue;
    if((event.phase==='execution'||(!event.phase&&event.tool&&('output_data'in event||'response'in event))) && event.tool) {
      const id=event.tool_call_id||event.execution_id||event.event_id||`legacy-${event.tool}-${index}`;
      if(covered.has(id))continue;
      if(['started','running','executing','in_progress'].includes(event.status))continue;
      if(!receipts.has(id))receipts.set(id,{schema_version:0,execution_id:id,tool:event.tool,status:event.status,
        data_sources:[],references:[],transformations:[],warnings:[],missing:expectedRequest||event.request_id
          ? []
          : ['Kết quả lịch sử chưa lưu thông tin nguồn.'],reference_status:'not_provided'});
    }
  }
  return [...receipts.values()];
}

export function mergeReceiptSources(receipts) {
  const sources=new Map(),references=new Map();
  for(const receipt of receipts) {
    for(const [items,target] of [[receipt.data_sources,sources],[receipt.references,references]]) {
      for(const item of Array.isArray(items)?items:[]) {
        if(!item?.source_id||item.source_type==='knowledge_retrieval')continue;
        const key=`${item.source_id}|${item.version||''}|${item.content_hash||''}|${item.data_time||''}`;
        const previous=target.get(key);
        target.set(key,{...item,consumers:[...new Set([...(previous?.consumers||[]),receipt.tool])],
          retrieved_at_values:[...new Set([...(previous?.retrieved_at_values||[]),item.retrieved_at].filter(Boolean))],
          executions:[...new Set([...(previous?.executions||[]),receipt.execution_id])]});
      }
    }
  }
  return {sources:[...sources.values()],references:[...references.values()]};
}
