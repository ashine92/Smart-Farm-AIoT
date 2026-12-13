import fs from 'node:fs/promises';
import path from 'node:path';
import {Workbook, SpreadsheetFile} from '@oai/artifact-tool';

const root=path.resolve(path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/,'$1')),'..');
const data=JSON.parse(await fs.readFile(path.join(root,'results.json'),'utf8'));
if(data.summary.finished!==34 || data.cases.map(r=>r.case_id).join(',')!==Array.from({length:34},(_,i)=>`KB${String(i+2).padStart(2,'0')}`).join(',')) throw Error('Expected exactly 34 finished cases KB02-KB35');
const metrics=['CP','CR','F','RR'];
const includeKB01=process.argv.includes('--include-kb01');
const pilotDir=path.resolve(root,'..','ragas-kb01-qwen25-7b-20261213-0123');
if(includeKB01){
  const cap=JSON.parse(await fs.readFile(path.join(pilotDir,'capture.json'),'utf8'));
  const score=JSON.parse(await fs.readFile(path.join(pilotDir,'scores.json'),'utf8'));
  if(cap.case_id!=='KB01' || cap.status!=='CAPTURED' || metrics.some(m=>score.metrics[m].status!=='SCORED'))throw Error('KB01 pilot is incomplete');
  data.cases.unshift({case_id:'KB01',status:'SCORED',query:cap.query,retrieved_contexts:cap.retrieved_contexts,
    documents:cap.documents,response:cap.response,model_requested:cap.model_requested,model_returned:cap.model_returned,
    model_digest:cap.model_digest,model_digest_after:cap.model_digest_after,qwen_usage:cap.usage,
    metrics:score.metrics,judge_receipts:score.judge_receipts,accounting:score.accounting,
    errors:[...cap.errors,...score.errors],artifact_dir:pilotDir});
  data.run={...data.run,case_ids:data.cases.map(c=>c.case_id),combined_from:[pilotDir,root],aggregation_only:true,new_inference_calls:0};
  data.summary={requested:35,finished:35,fully_scored:35,
    cost_from_actual_usage_usd:data.cases.reduce((t,r)=>t+r.accounting.cost_from_actual_usage_usd,0),
    unreconciled_reserved_usd:data.cases.reduce((t,r)=>t+r.accounting.unreconciled_reserved_usd,0)};
  for(const m of metrics){const values=data.cases.filter(r=>r.metrics[m].status==='SCORED').map(r=>r.metrics[m].score);data.summary[m]={scored_count:values.length,mean:values.reduce((a,b)=>a+b,0)/values.length};}
}
const stem=includeKB01?'KB01-KB35-results':'KB02-KB35-results';
const lastRow=6+data.cases.length,meanRow=lastRow+3,noteEnd=meanRow+6;
const dataset=JSON.parse(await fs.readFile(path.resolve(root,'..','..','data','kb35.json'),'utf8'));
data.report={metric_labels:{CP:'Context Precision',CR:'Context Recall',F:'Faithfulness',RR:'Response Relevancy'},
  cost_basis:'Computed from actual provider usage and the verified pricing snapshot, not a provider invoice. Cached input charged at full input rate. Reasoning tokens already included in output tokens.',
  local_cost_usd:null,local_cost_reason:'Qwen and BGE-M3 run locally. No electricity/hardware cost meter or price configured.',
  reference_status:'source_grounded_draft_not_expert_reviewed',generated_at:new Date().toISOString()};
const preflight=JSON.parse(await fs.readFile(path.join(root,'KB02','preflight.json'),'utf8'));
data.report.dataset_sha256=preflight.dataset_sha256;
data.report.pricing=Object.fromEntries(['verification','model','version','deployment','type','region','verified_at','source','input_per_million','output_per_million','cached_discount_applied'].map(k=>[k,preflight.pricing?.[k]??null]));
data.report.pricing_sha256=preflight.pricing_sha256;
data.report.corpus=preflight.corpus;
data.report.local_embeddings={model:'BAAI/bge-m3',usage_tokens:null,cost_usd:null,reason:'Local embedding token usage and compute cost are not metered by the existing pipeline.'};
data.report.metric_implementations={CP:'LLMContextPrecisionWithReference',CR:'LLMContextRecall',F:'Faithfulness',RR:'ResponseRelevancy, strictness=3, local BGE-M3 embeddings'};
for(const row of data.cases){
  const dir=row.case_id==='KB01'?pilotDir:path.join(root,row.case_id);
  const read=async name=>JSON.parse(await fs.readFile(path.join(dir,name),'utf8'));
  const cap=await read('capture.json').catch(()=>({}));
  const score=await read('scores.json').catch(()=>({}));
  row.reference_answer=score.reference_answer??null;
  row.reference_status=score.reference_status??data.report.reference_status;
  row.verification=await read('verification.json').catch(()=>null);
  row.tool=cap.tool??null;
  row.tool_invocation=cap.tool_invocation??null;
  row.web_fallback=cap.web_fallback??false;
  const original=dataset.cases.find(c=>c.case_id===row.case_id);
  if(row.query!==original.query)throw Error(`Query differs from frozen dataset ${row.case_id}`);
  if(row.reference_answer!==null && row.reference_answer!==original.reference_answer)throw Error(`Reference differs from dataset ${row.case_id}`);
  if(cap.status==='CAPTURED'){
    const request=await read('generation-request.json');
    const user=JSON.parse(request.messages[1].content);
    if(Object.keys(user).sort().join(',')!=='query,sources' || user.query!==row.query || JSON.stringify(user.sources.map(s=>s.content))!==JSON.stringify(row.retrieved_contexts))throw Error(`Generation context differs ${row.case_id}`);
    if(request.model!==row.model_requested || row.model_returned!==row.model_requested || row.model_digest!==row.model_digest_after || row.model_digest!==preflight.model.digest)throw Error(`Model identity differs ${row.case_id}`);
  }
  for(const m of metrics){
    const metric=row.metrics[m];
    if(metric.status==='SCORED' && !(typeof metric.score==='number' && Number.isFinite(metric.score) && metric.score>=0 && metric.score<=1))throw Error(`Invalid real score ${row.case_id} ${m}`);
    if(metric.status!=='SCORED' && metric.score!==null)throw Error(`Failed metric must stay null ${row.case_id} ${m}`);
  }
  if(row.verification){
    if(Object.values(row.verification).some(v=>v===false) || row.verification.source_checks.some(s=>!s.eligible || !s.indexed_text_matches))throw Error(`Failed source verification ${row.case_id}`);
  }
}
data.report.verified_case_count=data.cases.filter(r=>r.verification).length;
data.report.judge_models_returned=[...new Set(data.cases.flatMap(r=>r.judge_receipts.map(c=>c.model)))];
for(const r of data.cases){
  if(!r.accounting)continue;
  const actual=r.accounting.requests.filter(c=>c.status==='actual');
  const tokenSum=key=>actual.reduce((t,c)=>t+(c[key]??0),0);
  for(const key of ['input_tokens','output_tokens','cached_tokens','reasoning_tokens'])if(tokenSum(key)!==r.accounting.usage_actual[key])throw Error(`Ledger usage mismatch ${r.case_id} ${key}`);
  if(Math.abs(actual.reduce((t,c)=>t+c.cost_nano,0)/1e9-r.accounting.cost_from_actual_usage_usd)>1e-12)throw Error(`Ledger cost mismatch ${r.case_id}`);
  if(r.judge_receipts.length===actual.length){
    if(r.judge_receipts.reduce((t,c)=>t+(c.usage?.prompt_tokens??0),0)!==tokenSum('input_tokens') || r.judge_receipts.reduce((t,c)=>t+(c.usage?.completion_tokens??0),0)!==tokenSum('output_tokens'))throw Error(`Provider receipts differ from ledger ${r.case_id}`);
  }
}
data.report.usage_actual=data.cases.reduce((t,r)=>{for(const k of Object.keys(t))t[k]+=(r.accounting?.usage_actual?.[k]??0);return t;},{input_tokens:0,output_tokens:0,cached_tokens:0,reasoning_tokens:0});
data.report.qwen_usage_actual=data.cases.reduce((t,r)=>{t.input_tokens+=r.qwen_usage?.prompt_eval_count??0;t.output_tokens+=r.qwen_usage?.eval_count??0;return t;},{input_tokens:0,output_tokens:0});
await fs.writeFile(path.join(root,stem+'.json'),JSON.stringify(data,null,2)+'\n');

const wb=Workbook.create();
const safe=v=>typeof v==='string' && /^[=+@]/.test(v)?"'"+v:v;
const col=n=>{let s='';for(;n;n=Math.floor((n-1)/26))s=String.fromCharCode(65+(n-1)%26)+s;return s;};
const specs=[];
function sheet(name,title,headers,rows,widths){
  const s=wb.worksheets.add(name),last=col(headers.length+1),end=rows.length+6;
  s.showGridLines=false;
  s.getRange(`A1:${last}${end}`).format.font={name:'Helvetica Neue',size:10,color:'#222222'};
  s.getRange(`A1:${last}${end}`).format.verticalAlignment='center';
  s.getRange(`A1:A${end}`).format.columnWidth=2.83203125;
  s.getRange('B2').values=[[title]];
  s.getRange(`B2:${last}2`).format.borders={bottom:{style:'thin',color:'#AFC4D1'}};
  s.getRange('B2').format.font={name:'Helvetica Neue',size:14,color:'#233B50'};
  s.getRange(`B2:${last}2`).format.rowHeight=22;
  s.getRange('B3').values=[[name]];
  s.getRange(`B6:${last}6`).values=[headers];
  s.getRange(`B6:${last}6`).format={fill:'#F2F2F2',font:{name:'Helvetica Neue',size:10,bold:true},horizontalAlignment:'center',verticalAlignment:'center',wrapText:true,rowHeight:28};
  if(rows.length)s.getRange(`B7:${last}${end}`).values=rows.map(row=>row.map(v=>safe(v??null)));
  for(let i=0;i<widths.length;i++)s.getRange(`${col(i+2)}5:${col(i+2)}${end}`).format.columnWidth=widths[i];
  if(rows.length)s.getRange(`B7:${last}${end}`).format.rowHeight=14;
  s.freezePanes.freezeRows(6);s.freezePanes.freezeColumns(2);
  specs.push({name,last,end});return s;
}
const errors=r=>[...r.errors,...metrics.flatMap(m=>r.metrics[m].status==='SCORED'?[]:[{metric:m,...r.metrics[m]}])];
const results=data.cases.map(r=>[r.case_id,r.status,...metrics.map(m=>r.metrics[m].status==='SCORED'?r.metrics[m].score:null),r.retrieved_contexts.length,r.judge_receipts.length,r.accounting?.usage_actual?.input_tokens??null,r.accounting?.usage_actual?.output_tokens??null,r.accounting?.cost_from_actual_usage_usd??null,errors(r).length?JSON.stringify(errors(r)):null]);
const main=sheet('Ket qua',includeKB01?'Đánh giá RAGAS KB01–KB35':'Đánh giá RAGAS KB02–KB35',['Câu','Trạng thái','Context Precision','Context Recall','Faithfulness','Response Relevancy','Chunk','Judge calls','Input tokens','Output tokens','Chi phí judge (USD)','Lỗi'],results,[10,23,18,18,18,20,10,12,15,15,22,70]);
main.getRange('B5').values=[['Qwen2.5:7b. Judge GPT-5-mini. Điểm theo thang 0–1.']];
main.getRange(`D7:G${lastRow}`).setNumberFormat('0.0000');
main.getRange(`H7:K${lastRow}`).setNumberFormat('#,##0');
main.getRange(`L7:L${lastRow}`).setNumberFormat('0.00000000');
main.getRange(`D7:L${lastRow}`).format.horizontalAlignment='right';
main.getRange(`M7:M${lastRow}`).format.wrapText=true;
main.getRange(`C7:C${lastRow}`).conditionalFormats.add('cellIs',{operator:'notEqual',formula:'"SCORED"',format:{fill:'#FCE8E6',font:{color:'#9C2020',bold:true}}});
main.getRange(`B${meanRow}`).values=[['Trung bình trên điểm có kết quả']];
for(let i=0;i<4;i++)main.getRange(`${col(i+4)}${meanRow}`).formulas=[[`=IF(COUNT(${col(i+4)}7:${col(i+4)}${lastRow})=0,"n.a.",AVERAGE(${col(i+4)}7:${col(i+4)}${lastRow}))`]];
main.getRange(`D${meanRow}:G${meanRow}`).setNumberFormat('0.0000');
main.getRange(`L${meanRow}`).formulas=[[`=SUM(L7:L${lastRow})`]];main.getRange(`L${meanRow}`).setNumberFormat('0.00000000');
main.getRange(`B${meanRow}:M${meanRow}`).format.font.bold=true;
main.getRange(`B${meanRow}:M${meanRow}`).format.borders={top:{style:'thin',color:'#AFC4D1'}};
main.getRange(`B${meanRow+2}`).values=[['Chi phí tính từ token thực và bảng giá đã cấu hình. Không phải hóa đơn nhà cung cấp.']];
main.getRange(`B${meanRow+3}`).values=[['Chi phí máy chạy Qwen/BGE-M3: chưa có cấu hình đo điện và phần cứng.']];
main.getRange(`B${meanRow+4}`).values=[['Đáp án tham chiếu: bản nháp đối chiếu nguồn, chưa được chuyên gia thẩm định.']];
main.getRange(`B${meanRow+5}`).values=[['Điểm thiếu để trống và ghi lỗi. Giá trị 0 là điểm thật.']];
main.getRange(`B${meanRow+6}`).values=[['Không gọi web fallback. Không đưa đáp án tham chiếu vào prompt sinh câu trả lời.']];
main.getRange(`B${meanRow}:M${noteEnd}`).format.font.name='Helvetica Neue';
main.getRange(`B${meanRow}:M${noteEnd}`).format.font.size=10;
main.getRange(`B${meanRow}:M${noteEnd}`).format.verticalAlignment='center';
specs[0].end=noteEnd;

const texts=[];
for(const r of data.cases){
  const fields=[['Query',r.query],['Câu trả lời Qwen',r.response],['Model yêu cầu',r.model_requested],['Model trả về',r.model_returned],['Digest trước',r.model_digest],['Digest sau',r.model_digest_after],['Qwen input tokens',r.qwen_usage?.prompt_eval_count],['Qwen output tokens',r.qwen_usage?.eval_count],['Judge trả về',[...new Set(r.judge_receipts.map(c=>c.model))].join(', ')],['Đáp án tham chiếu chỉ dùng chấm',r.reference_answer],['Lỗi',errors(r).length?JSON.stringify(errors(r)):null]];
  for(const [label,val]of fields)texts.push([r.case_id,label,val]);
}
const text=sheet('Noi dung','Query, câu trả lời và model thực tế',['Câu','Trường','Nội dung'],texts,[10,38,135]);
text.getRange(`C7:D${texts.length+6}`).format.wrapText=true;
text.getRange(`B7:D${texts.length+6}`).format.autofitRows();

const contexts=[];
for(const r of data.cases)r.documents.forEach((d,i)=>contexts.push([r.case_id,i+1,d.id,d.chunk_id,d.source,d.metadata?.page??null,d.content]));
const ctx=sheet('Contexts','Chunk truy xuất từ tài liệu nội bộ',['Câu','Thứ tự','Document ID','Chunk ID','Tài liệu','Trang','Context nguyên văn'],contexts,[10,10,40,40,65,10,125]);
ctx.getRange(`D7:H${contexts.length+6}`).format.wrapText=true;
ctx.getRange(`B7:H${contexts.length+6}`).format.autofitRows();

const usage=[];
for(const r of data.cases)for(const req of r.accounting?.requests??[]){
  const models=[...new Set(r.judge_receipts.map(c=>c.model))];
  usage.push([r.case_id,req.model,models.length===1?models[0]:null,req.input_tokens,req.output_tokens,req.cached_tokens,req.reasoning_tokens,req.status==='actual'?req.cost_nano/1e9:null,req.status,req.id,req.pricing_hash]);
}
const us=sheet('Usage','Usage thực tế và chi phí từng request judge',['Câu','Model tính phí','Model trả về','Input tokens','Output tokens','Cached tokens','Reasoning tokens','Chi phí (USD)','Trạng thái','Ledger ID','Pricing hash'],usage,[10,20,33,15,15,15,18,20,17,41,70]);
us.getRange(`E7:I${usage.length+6}`).setNumberFormat('#,##0');
us.getRange(`I7:I${usage.length+6}`).setNumberFormat('0.00000000');
us.getRange(`E7:I${usage.length+6}`).format.horizontalAlignment='right';

wb.recalculate();
console.log((await wb.inspect({kind:'table',range:"'Ket qua'!B40:M43",include:'values,formulas',tableMaxRows:4,tableMaxCols:12,maxChars:3500})).ndjson);
console.log((await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#NUM!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:10},maxChars:1000})).ndjson);
const out=await SpreadsheetFile.exportXlsx(wb);
await out.save(path.join(root,'report-support','report.xlsx'));
for(const sp of specs){
  const img=await wb.render({sheetName:sp.name,range:sp.name==='Ket qua'?'B2:L15':sp.name==='Noi dung'?'B2:D10':sp.name==='Contexts'?'B2:H8':'B2:J12',scale:1,format:'png'});
  await fs.writeFile(path.join(root,'report-support',sp.name+'.png'),new Uint8Array(await img.arrayBuffer()));
}
await fs.writeFile(path.join(root,'report-support','specs.json'),JSON.stringify(specs,null,2));
console.log(JSON.stringify({summary:data.summary,usage:data.report.usage_actual,rows:specs}));
