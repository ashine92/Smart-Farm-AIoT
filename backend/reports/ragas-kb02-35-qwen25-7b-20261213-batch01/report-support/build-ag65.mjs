import fs from 'node:fs/promises';
import path from 'node:path';
import {Workbook,SpreadsheetFile} from '@oai/artifact-tool';
const base=path.resolve('backend/storage/agent65/ag01-65-final-20261213');
const data=JSON.parse(await fs.readFile(path.join(base,'AG01-AG65-results.json'),'utf8'));
if(data.cases.length!==65)throw Error('Expected 65 cases');
const wb=Workbook.create(),specs=[];
function col(n){let s='';for(;n;n=Math.floor((n-1)/26))s=String.fromCharCode(65+(n-1)%26)+s;return s;}
function sheet(name,title,headers,rows,widths){
 const s=wb.worksheets.add(name),last=col(headers.length+1),end=rows.length+6;
 s.showGridLines=false;
 const body=s.getRange(`A1:${last}${Math.max(end,24)}`);
 body.format.font={name:'Helvetica Neue',size:10,color:'#222222'};
 body.format.verticalAlignment='center';
 s.getRange(`A1:A${Math.max(end,24)}`).format.columnWidth=2.83203125;
 s.getRange('B2').values=[[title]];s.getRange('B2').format.font={name:'Helvetica Neue',size:14,color:'#233B50'};
 s.getRange(`B2:${last}2`).format.rowHeight=22;
 s.getRange(`B2:${last}2`).format.borders={bottom:{style:'thin',color:'#AFC4D1'}};
 s.getRange('B3').values=[[name]];
 s.getRange(`B6:${last}6`).values=[headers];
 s.getRange(`B6:${last}6`).format={fill:'#F2F2F2',font:{name:'Helvetica Neue',size:10,bold:true},horizontalAlignment:'center',verticalAlignment:'center',wrapText:true,rowHeight:28};
 if(rows.length)s.getRange(`B7:${last}${end}`).values=rows.map(r=>r.map(v=>v??null));
 if(rows.length)s.getRange(`B7:${last}${end}`).format.rowHeight=14;
 widths.forEach((w,i)=>s.getRange(`${col(i+2)}5:${col(i+2)}${Math.max(end,24)}`).format.columnWidth=w);
 s.freezePanes.freezeRows(6);s.freezePanes.freezeColumns(2);
 specs.push({name,last,end});return s;
}
const metrics=['TA','TCA','TCF1','AGA'];
const scoreRows=data.cases.map(r=>[r.case_id,r.status,...metrics.flatMap(m=>[r.metrics[m].status==='SCORED'?r.metrics[m].score:null,r.metrics[m].status]),
 r.accounting?.cost_from_actual_usage_usd??null,r.accounting?.unreconciled_reserved_usd??null,
 metrics.filter(m=>r.metrics[m].status!=='SCORED').map(m=>`${m}: ${r.metrics[m].reason??r.metrics[m].status}`).join('\n'),r.artifact_dir??null]);
const summary=sheet('Tong hop','RAGAS AG01–AG65',['Metric','Có điểm','Tổng ca','Trung bình'],[],[38,18,18,20]);
summary.freezePanes.unfreeze();
summary.getRange('B6:E10').format.rowHeight=14;
summary.getRange('B13:E14').format.rowHeight=14;
const scores=sheet('Diem','Điểm và trạng thái từng metric',['Ca','Trạng thái','TA','TA status','TCA','TCA status','TCF1','TCF1 status','AGA','AGA status','Latest usage (USD)','Latest held (USD)','Lỗi / giới hạn','Artifact'],scoreRows,[10,25,13,17,13,17,13,17,13,17,22,22,85,95]);
for(const c of ['D','F','H','J']){scores.getRange(`${c}7:${c}71`).setNumberFormat('0.0000');scores.getRange(`${c}7:${c}71`).format.horizontalAlignment='right';}
scores.getRange('L7:M71').setNumberFormat('0.00000000');scores.getRange('L7:M71').format.horizontalAlignment='right';
scores.getRange('N7:O71').format.wrapText=true;
scores.getRange('B7:O71').format.autofitRows();
const phases=data.phase_costs.map(p=>[p.phase,p.actual_usd,p.unreconciled_usd]);
const costs=sheet('Chi phi','Chi phí theo giai đoạn, giữ riêng khoản chưa đối soát',['Giai đoạn','Theo usage (USD)','Chưa đối soát (USD)'],phases,[55,25,28]);
costs.freezePanes.unfreeze();
costs.getRange(`C7:D${6+phases.length}`).setNumberFormat('0.00000000');
costs.getRange(`C7:D${6+phases.length}`).format.horizontalAlignment='right';
const totalRow=8+phases.length;
costs.getRange(`B${totalRow}`).values=[['Tổng']];
costs.getRange(`C${totalRow}:D${totalRow}`).formulas=[[`=SUM(C7:C${6+phases.length})`,`=SUM(D7:D${6+phases.length})`]];
costs.getRange(`C${totalRow}:D${totalRow}`).setNumberFormat('0.00000000');
costs.getRange(`B${totalRow}:D${totalRow}`).format.font.bold=true;
costs.getRange(`B${totalRow+2}`).values=[['Cached input tính theo giá đầy đủ. Đây là mức trần theo usage, chưa phải hóa đơn.']];
costs.getRange(`B${totalRow+3}`).values=[['Request lỗi giữ reservation. Chi phí máy cục bộ chưa đo.']];
const details=[];
for(const r of data.cases){
 const fields=[[r.query?'Query đã bind':'Query template chưa chạy',r.query??r.query_template],['Response',r.response],['Actual tool calls',JSON.stringify(r.actual_tool_calls??null)],['Reference tool calls',JSON.stringify(r.reference_tool_calls??null)],['Reference goal',r.reference_goal],['Model digest',r.model_digest_after??r.model_digest],['Artifact',r.artifact_dir]];
 for(const [label,value]of fields){
  const text=String(value??'');let chunks=[],part='';
  for(const line of text.split('\n')){for(let i=0;i<Math.max(line.length,1);i+=1200){const piece=line.slice(i,i+1200);if(part.length+piece.length>1400||part.split('\n').length>20){chunks.push(part);part='';}part+=(part?'\n':'')+piece;}}
  chunks.push(part);chunks.forEach((p,i)=>details.push([r.case_id,label+(chunks.length>1?` (${i+1}/${chunks.length})`:''),p||null]));
 }
}
const content=sheet('Noi dung','Query, response và actual/reference tool calls',['Ca','Trường','Nội dung'],details,[10,35,135]);
content.getRange(`C7:D${details.length+6}`).format.wrapText=true;content.getRange(`B7:D${details.length+6}`).format.autofitRows();
const usageRows=data.all_accounting_requests.map(r=>[r.case_id,r.phase,r.category,...['input_tokens','output_tokens','cached_tokens','reasoning_tokens'].map(k=>r.status==='actual'?r[k]:null),r.status==='actual'?r.cost_nano/1e9:null,r.status!=='actual'?r.cost_nano/1e9:null,r.status,r.id,r.status!=='actual'?r.input_tokens:null,r.status!=='actual'?r.output_tokens:null]);
const usage=sheet('Usage','Ledger từng request, gồm cả các attempt retry',['Ca','Giai đoạn','Nhóm','Input actual','Output actual','Cached actual','Reasoning actual','Usage cost (USD)','Held (USD)','Trạng thái','Request ID','Input bound','Output bound'],usageRows,[10,35,13,18,18,18,18,22,22,28,44,20,20]);
usage.getRange(`E7:H${usageRows.length+6}`).setNumberFormat('#,##0');usage.getRange(`I7:J${usageRows.length+6}`).setNumberFormat('0.00000000');
usage.getRange(`E7:J${usageRows.length+6}`).format.horizontalAlignment='right';
const retryRows=data.cases.flatMap(r=>(r.retry_events??[]).map((e,i)=>[r.case_id,i+1,e.status,e.retry_number,e.wait_seconds,e.retry_after??null,r.scoring_tag??'baseline']));
const retries=sheet('Retry','Các lần chờ retry 429 đã ghi nhận',['Ca','Event','HTTP','Retry/request','Chờ (giây)','Retry-After','Score tag'],retryRows,[10,10,10,18,18,30,25]);
retries.getRange('B5').values=[['Tối đa 3 retry cho mỗi request; một metric có thể cần nhiều request RAGAS.']];
if(retryRows.length)retries.getRange(`F7:F${retryRows.length+6}`).setNumberFormat('0.0');
const names=['Topic Adherence','Tool Call Accuracy','Tool Call F1','Agent Goal Accuracy'];
for(let i=0;i<4;i++){
 const row=i+7,c=['D','F','H','J'][i];summary.getRange(`B${row}`).values=[[names[i]]];
 summary.getRange(`C${row}:E${row}`).formulas=[[`=COUNT(Diem!${c}7:${c}71)`,'=COUNTA(Diem!B7:B71)',`=IF(COUNT(Diem!${c}7:${c}71)=0,"n.a.",AVERAGE(Diem!${c}7:${c}71))`]];
}
summary.getRange('E7:E10').setNumberFormat('0.0000');summary.getRange('C7:E10').format.horizontalAlignment='right';
summary.getRange('B13').values=[['Lũy kế từ usage (USD)']];summary.getRange('E13').formulas=[[`='Chi phi'!C${totalRow}`]];
summary.getRange('B14').values=[['Lũy kế chưa đối soát (USD)']];summary.getRange('E14').formulas=[[`='Chi phi'!D${totalRow}`]];
summary.getRange('E13:E14').setNumberFormat('0.00000000');
summary.getRange('B17').values=[['Cap input 40.000; riêng TA/AGA AG51 và AG65: 100.000. Budget USD giữ nguyên.']];
summary.getRange('B18').values=[['Retry 429: tối đa 3; Retry-After + backoff/jitter. SDK retry: 0.']];
summary.getRange('B19').values=[['Trung bình chỉ tính SCORED, gồm số 0. Điểm thiếu có trạng thái riêng.']];
summary.getRange('B20').values=[['Các ca live RPC và thiếu fixture chưa thực thi; xem sheet Diem.']];
summary.getRange('B21').values=[['Qwen2.5:7b. Azure GPT-5-mini. RAGAS 0.4.3.']];
wb.recalculate();
console.log((await wb.inspect({kind:'table',range:"'Tong hop'!B6:E14",include:'values,formulas',tableMaxRows:9,maxChars:2200})).ndjson);
console.log((await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#NUM!|#CALC!',options:{useRegex:true,maxResults:20},maxChars:1000})).ndjson);
const xlsx=await SpreadsheetFile.exportXlsx(wb);await xlsx.save(path.join(base,'AG01-AG65-results.xlsx'));
for(const spec of specs){const range=spec.name==='Tong hop'?'B2:E21':spec.name==='Diem'?'B2:K15':spec.name==='Noi dung'?'B2:D10':spec.name==='Usage'?'B2:K12':spec.name==='Retry'?'B2:H14':`B2:D${totalRow+3}`;
 const img=await wb.render({sheetName:spec.name,range,scale:1,format:'png'});await fs.writeFile(path.join(base,spec.name+'.png'),new Uint8Array(await img.arrayBuffer()));}
await fs.writeFile(path.join(base,'workbook-specs.json'),JSON.stringify(specs,null,2));
