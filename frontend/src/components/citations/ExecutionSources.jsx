import React, {useRef,useEffect,useState} from 'react';
import { Database, BookOpen, ChevronDown, AlertTriangle, ExternalLink } from 'lucide-react';
import { mergeReceiptSources, safeSourceUrl } from '../../lib/sourceProvenance';
import './ExecutionSources.css';
import { warningText } from '../../lib/irrigationAnalysis';

const states={measured:'Dữ liệu đo do service khai báo',configured:'Cấu hình',forecast:'Dự báo',forecast_model:'Mô hình dự báo',
 derived:'Kết quả tính',default:'Giả định mặc định',simulated:'SIMULATED',draft:'Bản nháp',queried:'Đã truy vấn',
 reported:'Service cung cấp',not_provided:'Chưa cung cấp',not_verified:'Chưa xác minh',unavailable:'Không khả dụng',
 pending_approval:'Chờ xác nhận',blocked:'Bị chặn',allowed:'Kiểm tra cho phép tại thời điểm này',snippet:'Snippet, chưa đọc toàn văn',
 command_result:'Biên nhận lệnh',returned:'Đã nhận phản hồi',error:'Nguồn/kết quả lỗi'};
Object.assign(states,{pending_confirmation:'Chờ xác nhận; chưa thực thi',success:'Đã trả kết quả',no_results:'Không có bằng chứng phù hợp',retrieval_error:'Nguồn truy hồi lỗi',NO_HISTORY:'Không có lịch sử trong khoảng truy vấn',CURRENT_ONLY_NO_HISTORY:'Chỉ có trạng thái hiện tại, chưa có lịch sử'});
const verification={recorded_execution:'Ghi nhận từ thực thi',producer_reported:'Metadata do service cung cấp',
 retrieved:'Đã truy xuất đoạn nguồn',catalog_metadata:'Đã đọc metadata, chưa xác nhận nội dung',declared:'Chỉ khai báo tham chiếu',not_verified:'Chưa xác minh'};
const fieldLabels={
 temperature:'Nhiệt độ',temperature_2m:'Nhiệt độ',temperature_c:'Nhiệt độ',
 humidity:'Độ ẩm không khí',relative_humidity_2m:'Độ ẩm không khí',
 soil_moisture:'Độ ẩm đất',soil_moisture_pct:'Độ ẩm đất',
 rain:'Lượng mưa',rain_mm:'Lượng mưa',precipitation:'Lượng mưa',forecast_rain_mm:'Lượng mưa dự báo',
 wind_speed_10m:'Tốc độ gió',pump:'Trạng thái máy bơm',data_freshness:'Độ tươi dữ liệu',
 predicted_class:'Kết quả nhận diện',confidence:'Độ tin cậy',filename:'Tên tệp',size_bytes:'Kích thước (byte)',
 requested:'Đã gửi yêu cầu',acknowledged:'Thiết bị đã phản hồi',observed:'Đã ghi nhận vận hành'
};
const hiddenFieldParams=new Set(['operation','actual_legs','fallback_used','fallback_reason','approval_filter','retrieval_method','sha256','interlocks_triggered']);
const approvalLabels={APPROVED:'Đã phê duyệt',PUBLISHED:'Đã xuất bản',DRAFT:'Bản nháp',PENDING:'Chờ duyệt',REJECTED:'Từ chối'};
const hiddenScopeKeys=new Set(['farm_id','farm_context_id','result_entity_id','input_turn_id','device_id','document_id','doc_id','batch_id','notification_id','target_user_id','limit','offset','page','page_size','applied_filters','request']);
const scopeLabels={station_id:'Trạm',channel_id:'Kênh điều khiển',action:'Thao tác',window:'Khung thời gian',start:'Từ',end:'Đến',start_date:'Từ ngày',end_date:'Đến ngày',date:'Ngày',days:'Số ngày',hours:'Số giờ',hours_ahead:'Dự báo (giờ)',latitude:'Vĩ độ',longitude:'Kinh độ',farm_name:'Trang trại',device_name:'Thiết bị',document_title:'Tài liệu'};
const show=value=>{
 if(value==null)return 'Chưa cung cấp';
 if(typeof value==='boolean')return value?'Có':'Không';
 if(Array.isArray(value))return value.map(show).join('; ');
 if(typeof value==='object')return Object.entries(value).map(([k,v])=>`${k}: ${show(v)}`).join('; ');
 return String(value);
};
const readableScope=scope=>{
 const entries=Object.entries(scope||{}).filter(([k,v])=>!hiddenScopeKeys.has(k)&&v!=null&&v!==''&&!(typeof v==='object'&&!Object.keys(v).length));
 if(!entries.length)return null;
 return entries.map(([k,v])=>`${scopeLabels[k]||k}: ${show(v)}`).join(' · ');
};
const date=value=>{
 if(!value)return null;
 // A provider's naive timestamp is not the browser's local time. Preserve it
 // until the receipt supplies an offset instead of silently shifting the time.
 if(typeof value==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(value))return value;
 if(typeof value==='string'&&/^\d{4}-\d{2}-\d{2}[T ]/.test(value)&&!/(Z|[+-]\d{2}:?\d{2})$/i.test(value))return value+' (theo múi giờ nguồn; chưa có UTC offset)';
 const d=new Date(value);return Number.isNaN(d.valueOf())?String(value):new Intl.DateTimeFormat('vi-VN',{dateStyle:'short',timeStyle:'short',timeZone:'Asia/Ho_Chi_Minh'}).format(d)+' (GMT+7)';
};

function SourceLink({source,onOpenDocument}) {
 const [downloading,setDownloading]=useState(false);
 const href=safeSourceUrl(source.url);if(!href)return <span className="source-muted">Chưa có liên kết mở nguồn được cung cấp.</span>;
 if(href.startsWith('/api/v1/knowledge/'))return onOpenDocument && source.document_id
  ? <button type="button" className="source-open ag-source-action-btn" onClick={()=>onOpenDocument({...source,source_type:'rag_document',view_url:href},'snippet')}>Xem nguồn tài liệu <ExternalLink size={12}/></button>
  : <span className="source-muted">Nguồn nội bộ cần phiên đăng nhập và quyền xem tài liệu.</span>;
 if(href.startsWith('/api/'))return <button type="button" className="source-open ag-source-action-btn" disabled={downloading} aria-busy={downloading} onClick={async()=>{
   // Explicit click, same-origin allowlist only. Never send auth to a tool URL.
   const token=localStorage.getItem('accessToken')||sessionStorage.getItem('accessToken');
   setDownloading(true);
   try{const response=await fetch(href,{headers:token?{Authorization:`Bearer ${token}`}:{}});if(!response.ok)throw new Error();
     const blob=URL.createObjectURL(await response.blob());const link=document.createElement('a');link.href=blob;link.download=href.split('/').at(-1);link.click();setTimeout(()=>URL.revokeObjectURL(blob),60000);
   }catch{window.alert('Không thể mở artifact. Hãy kiểm tra quyền truy cập và trạng thái tệp.');}finally{setDownloading(false);}
 }}>{downloading?'Đang tải artifact…':'Tải artifact (kiểm tra quyền)'} <ExternalLink size={12}/></button>;
 return <a className="source-open ag-source-action-btn" href={href} target="_blank" rel="noopener noreferrer">{source.source_type==='weather'?'Mở request API (dữ liệu có thể cập nhật)':'Mở nguồn gốc'} <ExternalLink size={12}/></a>;
}

function SourceEntry({title,subtitle,icon:Icon=Database,sourceId,indices=[],children}) {
 return <article data-source-id={sourceId} className="source-entry">
  <details className="ag-source-card">
   <summary className="ag-source-card__trigger">
    {indices.length>0&&<span className="ag-source-card__index">{indices.map(index=>`[${index}]`).join(', ')}</span>}
    <span className="ag-source-card__icon" aria-hidden="true"><Icon size={14}/></span>
    <span className="ag-source-card__summary"><span className="ag-source-card__title">{title}</span>{subtitle&&<span className="ag-source-card__subtitle">{subtitle}</span>}</span>
    <ChevronDown size={14} className="ag-source-card__chevron" aria-hidden="true"/>
   </summary>
   <div className="ag-source-card__details">{children}</div>
  </details>
 </article>;
}

export default function ExecutionSources({receipts=[],citations=[],onOpenDocument,messageId,activeCitationIndex}) {
 const detailsRef=useRef(null);
 useEffect(()=>{
  if(!activeCitationIndex)return;
  const index=Number(activeCitationIndex.index??activeCitationIndex);
  if(!index)return;
  if(detailsRef.current)detailsRef.current.open=true;
  const task=requestAnimationFrame(()=>{
   const anchor=document.getElementById(`ag-cite-${messageId}-${index}`);
   let disclosure=anchor?.closest('details');
   while(disclosure){disclosure.open=true;disclosure=disclosure.parentElement?.closest('details');}
   anchor?.scrollIntoView({block:'nearest'});
  });
  return()=>cancelAnimationFrame(task);
 },[activeCitationIndex,messageId]);
 const {sources,references}=mergeReceiptSources(receipts);
 // Existing verified citations keep their numbering/claim mapping. A declaration
 // is never promoted to a verified citation by this presentation component.
 const verified=citations.filter(c=>c&&typeof c==='object'&&c.evidence_id&&!String(c.evidence_id).startsWith('LEGACY_'));
 const dataAnchors=new Map(verified.filter(c=>c.source_type!=='rag_document').map(c=>[c.citation_index,
  sources.find(s=>c.provenance_source_ids?.includes(s.source_id))?.source_id||sources.find(s=>s.consumers.includes(c.tool_name))?.source_id]));
 const existing=new Set(references.map(r=>`${r.document_id}|${r.chunk_id||''}`));
 const citationRefs=verified.filter(c=>c.source_type==='rag_document'&&!existing.has(`${c.document_id}|${c.chunk_id||''}`));
 const warnings=[...new Set(receipts.flatMap(r=>[...(r.warnings||[]),...(r.missing||[])]))];
 const hasAssumptions=sources.some(s=>['default','simulated','draft'].includes(s.state))||references.some(r=>r.verification==='declared');
 return <section className="execution-sources ag-sources not-prose" aria-label="Nguồn dữ liệu & Tài liệu tham chiếu">
  {warnings.map((warning,i)=><p key={i} className="source-warning"><AlertTriangle size={14} aria-hidden="true"/>{warningText(warning)}</p>)}
  {hasAssumptions&&<p className="source-warning"><AlertTriangle size={14} aria-hidden="true"/>Có đầu vào giả định/bản nháp hoặc tham chiếu chỉ được khai báo; chưa phải xác minh thực địa.</p>}
  {receipts.some(r=>r.data_mode==='SIMULATED')&&<p className="source-warning">SIMULATED: Kết quả kiểm thử/mô phỏng, không phải kiểm chứng thiết bị thật.</p>}
  <details ref={detailsRef}>
   <summary className="ag-sources__header-btn"><BookOpen size={15} className="ag-sources__shield" aria-hidden="true"/><span className="ag-sources__heading">Nguồn dữ liệu & Tài liệu tham chiếu</span><span className="ag-sources__count">{sources.length} nguồn</span><span className="ag-sources__count">{references.length+citationRefs.length} tham chiếu</span><ChevronDown className="ag-sources__chevron" size={14} aria-hidden="true"/></summary>
   <div className="source-content">
    <h4><Database size={15} aria-hidden="true"/>Nguồn dữ liệu</h4>
    {!sources.length&&<p>Chưa có thông tin nguồn dữ liệu từ tool. Không suy ra nguồn từ tên tool hoặc câu trả lời của mô hình.</p>}
    {sources.map(source=>{
     const scopeSummary=readableScope(source.scope);
     const visibleFields=(source.fields||[]).filter(f=>!hiddenFieldParams.has(f?.parameter));
     return <SourceEntry key={source.source_id} sourceId={source.source_id} title={source.label} indices={verified.filter(c=>dataAnchors.get(c.citation_index)===source.source_id).map(c=>c.citation_index)} subtitle={[source.provider,states[source.state]||source.state,verification[source.verification]||'Chưa xác minh'].filter(Boolean).join(' / ')}>
     {verified.filter(c=>dataAnchors.get(c.citation_index)===source.source_id).map(c=><span key={c.citation_index} id={`ag-cite-${messageId}-${c.citation_index}`}>[{c.citation_index}] </span>)}
     <dl>{source.provider&&<><dt>Nguồn cung cấp</dt><dd>{source.provider}</dd></>}
      <dt>Thời điểm dữ liệu</dt><dd>{date(source.data_time)||'Chưa được cung cấp; không dùng thời điểm truy xuất thay thế.'}</dd>
      {source.retrieved_at&&<><dt>Truy xuất</dt><dd>{date(source.retrieved_at)}</dd></>}
      {source.retrieved_at_values?.length>1&&<><dt>Các lần truy xuất</dt><dd>{source.retrieved_at_values.map(date).join('; ')}</dd></>}
      {scopeSummary&&<><dt>Phạm vi</dt><dd>{scopeSummary}</dd></>}
      {visibleFields.map((field,i)=><React.Fragment key={i}><dt>{fieldLabels[field.parameter]||field.parameter||'Chi tiết'}</dt><dd>{'value'in field?show(field.value):''}{field.unit?` ${field.unit}`:''}{field.quality?`; ${show(field.quality)}`:''}{field.normalization?`; ${show(field.normalization)}`:''}{field.fallback_reason?`; ${show(field.fallback_reason)}`:''}</dd></React.Fragment>)}
     </dl>
     {(source.limitations||[]).map((note,i)=><p key={i} className="source-muted">{note}</p>)}<SourceLink source={source} onOpenDocument={onOpenDocument}/>
    </SourceEntry>;})}
    {verified.filter(c=>c.source_type!=='rag_document'&&!dataAnchors.get(c.citation_index)).map(c=><article id={`ag-cite-${messageId}-${c.citation_index}`} key={`saved-${c.evidence_id}`}>
      <h5>[{c.citation_index}] {c.title}</h5><p className="source-muted">Evidence đã lưu trong hội thoại; không tự gọi lại nguồn để xác minh.</p>
      {c.snippet&&<blockquote>{c.snippet}</blockquote>}{c.data_source&&<p>Nguồn: {c.data_source}</p>}
      {(c.recorded_at||c.observed_at)&&<p>Thời điểm dữ liệu: {date(c.recorded_at||c.observed_at)}</p>}
      {c.query_window&&<p>Phạm vi: {c.query_window}</p>}<SourceLink source={{...c,url:c.url||c.view_url}} onOpenDocument={onOpenDocument}/>
    </article>)}
    <details className="source-technical"><summary>Chi tiết thực thi và phạm vi truy vấn</summary>
    {receipts.map(receipt=><div className="source-receipt" key={receipt.execution_id} data-source-execution={receipt.execution_id}>
     <p><strong>Kết quả {receipt.tool}</strong>: {states[receipt.status]||'Trạng thái: '+receipt.status}</p>
     <p className="source-muted">Mã đối chiếu nhật ký: {receipt.execution_id}</p>
     <p>Thời điểm truy xuất: {date(receipt.retrieved_at)||'Chưa cung cấp'}.</p>
    </div>)}</details>
    <h4><BookOpen size={15} aria-hidden="true"/>Tài liệu tham chiếu</h4>
    {!references.length&&!citationRefs.length&&<p>{receipts.every(r=>r.reference_status==='not_applicable')?'Không áp dụng cho truy vấn dữ liệu này.':'Tool chưa cung cấp tài liệu tham chiếu hoặc chưa xác minh tài liệu phù hợp.'}</p>}
    {references.map(ref=><SourceEntry key={ref.source_id} title={ref.title||ref.document_id||'Tham chiếu chưa có tiêu đề'} indices={verified.filter(c=>c.source_type==='rag_document'&&c.document_id===ref.document_id&&c.chunk_id===ref.chunk_id).map(c=>c.citation_index)} subtitle={verification[ref.verification]||'Chưa xác minh'} icon={BookOpen}>{verified.filter(c=>c.source_type==='rag_document'&&c.document_id===ref.document_id&&c.chunk_id===ref.chunk_id).map(c=><span key={c.citation_index} id={`ag-cite-${messageId}-${c.citation_index}`}>[{c.citation_index}] </span>)}
     <p>{verification[ref.verification]||'Chưa xác minh'}{ref.organization?`; ${ref.organization}`:''}{ref.author?`; ${ref.author}`:''}{ref.version?`; Phiên bản ${ref.version}`:''}</p>
     {ref.publication_date&&<p>Ngày tài liệu: {ref.publication_date}</p>}{ref.approval_status&&<p>Trạng thái duyệt: {approvalLabels[ref.approval_status]||ref.approval_status}</p>}
     {(ref.physical_page||ref.section)&&<p>{ref.physical_page?`Trang PDF ${ref.physical_page}`:''} {show(ref.section||'')}</p>}
     {ref.snippet&&<blockquote>{ref.snippet}</blockquote>}{ref.supports&&<p>{ref.supports}</p>}<SourceLink source={ref} onOpenDocument={onOpenDocument}/>
    </SourceEntry>)}
    {citationRefs.map(ref=><article id={`ag-cite-${messageId}-${ref.citation_index}`} key={ref.evidence_id}><h5>[{ref.citation_index}] {ref.title}</h5><blockquote>{ref.snippet}</blockquote><p>Trích dẫn đã qua bộ kiểm tra evidence hiện có. Trang: {ref.physical_page||ref.printed_page||'chưa cung cấp'}.</p><SourceLink source={{...ref,url:ref.view_url||ref.pdf_url||ref.url}} onOpenDocument={onOpenDocument}/></article>)}
   </div>
  </details>
 </section>;
}
