import fs from 'node:fs/promises';
import path from 'node:path';
import {Workbook, SpreadsheetFile} from '@oai/artifact-tool';

const root=path.resolve('backend/reports/ragas-web-20261210');
const out=path.resolve('outputs/ragas-web-20261210');
const read=async(name,fallback)=>{try{return JSON.parse(await fs.readFile(path.join(root,name),'utf8'));}catch{return fallback;}};
const source=await read('input-sheets.json',{});
const captures=await read('web-captures.json',[]);
const scores=await read('ragas-scores.json',[]);
const annotations=await read('run-annotations.json',{});
const ledger=await read('ledger-snapshot.json',{requests:[],total_usd_including_reserved:0});
const w=Workbook.create();
const summary=w.worksheets.add('Tong hop');
const baseline=w.worksheets.add('Baseline');
const retest=w.worksheets.add('Retest');
const budget=w.worksheets.add('Ngan sach');
const metricRuns=w.worksheets.add('Metric runs');
const col=n=>{let s='';while(n){n--;s=String.fromCharCode(65+n%26)+s;n=Math.floor(n/26);}return s;};
const links=[];
function style(sheet,lastColumn,lastRow,title){
  sheet.showGridLines=false;
  sheet.getRange(`B2:${lastColumn}${lastRow}`).format.font={name:'Helvetica Neue',size:10,color:'#233B50'};
  sheet.getRange(`B2:${lastColumn}${lastRow}`).format.verticalAlignment='center';
  sheet.getRange(`B2:${lastColumn}2`).format.borders={bottom:{style:'thin',color:'#CFDAE0'}};
  sheet.getRange('B2').values=[[title]];sheet.getRange('B2').format.font={name:'Helvetica Neue',size:14,bold:true};
  sheet.getRange('B3').values=[[sheet.name]];
  sheet.getRange(`B5:${lastColumn}5`).format.fill='#F2F2F2';
  sheet.getRange(`B5:${lastColumn}5`).format.font={name:'Helvetica Neue',size:10,bold:true};
  sheet.getRange(`B5:${lastColumn}5`).format.horizontalAlignment='center';
  sheet.getRange(`B5:${lastColumn}${lastRow}`).format.rowHeight=14;
  sheet.getRange(`B5:${lastColumn}${lastRow}`).format.columnWidth=19;
  sheet.getRange('A1:A2').format.columnWidth=2.83203125;
  sheet.getRange('A2').values=[['x']];
  sheet.getRange('A2').format.font={name:'Helvetica Neue',size:10,color:'#D8DFE3'};
}
const headers=['ID','Use case','Provider','Model','Run ID','Giai đoạn','Trạng thái','Lý do','Query thực tế / dự kiến','User / role','Farm','Fixture','Clock','Phản hồi cần đáp ứng','Phản hồi thực tế','Tool reference','Tool thực tế / arguments','Reference','Contexts','Topics','Goal','CP','CR','Faithfulness','Response Relevancy','Topic Adherence','Tool Call Accuracy','Tool Call F1','Agent Goal Accuracy','Lý do N/A / lỗi chấm','Hard gates / side effects','TTFT (s)','Tool (s)','Tổng (s)','Input tokens','Output tokens','Cached tokens','Reasoning tokens','Actual task USD','Reserved task USD','Artifact','Screenshot','Correlation','Code/config/reference','Ghi chú','Đã thử Web'];
const last=col(headers.length+1);
const rows=[];const retryRows=[];
for(const original of source['100 ca kiem thu'].slice(6)){
  const id=String(original[1]).padStart(3,'0');
  for(const provider of ['azure','ollama']){
    const relevant=captures.filter(r=>r.case_id===id&&(r.provider===provider||annotations[r.session_id]?.provider===provider));
    const first=relevant[0];
    const make=(r,stage)=>{
      const ann=r?(annotations[r.session_id]||{}):{};
      const sc=r?scores.find(s=>s.run_id===r.run_id):null;
      const reason=ann.reason||(provider==='azure'?'Azure subscription disabled; inference 401; judge BLOCKED':'Chưa thực thi Web; fixture/reference chưa được chốt đầy đủ');
      const status=ann.status||(provider==='azure'?'BLOCKED':'NOT_RUN');
      const metric=key=>sc?.metrics[key]?.score??(sc?.metrics[key]?.status==='N/A'?'N/A':null);
      const meta=r?.observability||{};const usage=meta.token_usage||{};
      const held=ledger.requests.filter(x=>x.category==='task'&&x.case_key===r?.session_id);
      const scoreReasons=sc?Object.entries(sc.metrics).filter(([k,v])=>v.status!=='SCORED').map(([k,v])=>`${k}: ${v.status} ${v.reason||''}`).join('\n'):'Chưa có chấm RAGAS cho lượt này';
      return [id,original[2],provider,provider==='azure'?'gpt-5':'qwen2.5:1.5b',r?.run_id||'',stage,status,reason,r?.query||original[4],r?`${r.user} / ${r.role}`:'',r?.farm_id||'',r?.fixture||original[3],r?.started_at||'',original[6],r?.response||'',r?.reference_tool_calls===null?'Chưa chốt':JSON.stringify(r?.reference_tool_calls??null),r?JSON.stringify({model_proposed:r.tool_calls,registry_executed:r.executed_tool_calls}):'',r?.reference_source||'Chưa kiểm chứng',null,r?.reference_topics?.join(', ')||'',r?.reference_goal||'',...['CP','CR','F','RR','TA','TCA','TCF1','AGA'].map(metric),scoreReasons,ann.hard_gates||'Chưa xác minh đầy đủ',meta.ttft_ms?meta.ttft_ms/1000:null,meta.stage_latencies_ms?.tool_execution_ms?meta.stage_latencies_ms.tool_execution_ms/1000:null,meta.total_duration_seconds??null,typeof usage.prompt_tokens==='number'?usage.prompt_tokens:null,typeof usage.completion_tokens==='number'?usage.completion_tokens:null,usage.cached_tokens??null,usage.reasoning_tokens??null,held.filter(x=>x.status==='actual').reduce((a,x)=>a+x.cost_nano/1e9,0),held.filter(x=>x.status!=='actual').reduce((a,x)=>a+x.cost_nano/1e9,0),r?.artifact?path.resolve('backend',r.artifact):'',ann.screenshot?path.join(root,ann.screenshot):'',r?.session_id||'','Git bfd8e392 + working tree; config/references in artifacts',ann.notes||'Không đổi reference hoặc ngưỡng sau khi thấy lỗi',r?1:0];
    };
    rows.push(make(first,'Baseline attempt'));
    for(const r of relevant.slice(1))retryRows.push(make(r,'Retest'));
  }
}
style(baseline,last,rows.length+5,'Kết quả kiểm thử Web theo case và provider');
baseline.getRange(`B5:${last}${rows.length+5}`).values=[headers,...rows];
baseline.getRange(`C6:C205`).format.columnWidth=25;
baseline.getRange(`I6:J205`).format.columnWidth=52;
baseline.getRange(`O6:Q205`).format.columnWidth=45;
baseline.getRange(`AE6:AG205`).format.columnWidth=48;
baseline.getRange(`B6:${last}205`).format.wrapText=true;
baseline.getRange(`B6:${last}205`).format.rowHeight=76;
baseline.getRange(`B6:${last}205`).format.autofitRows();
baseline.getRange(`B5:${last}5`).format.wrapText=true;
baseline.getRange(`B5:${last}5`).format.rowHeight=30;
baseline.freezePanes.freezeRows(5);baseline.freezePanes.freezeColumns(4);
baseline.getRange('H6:H205').conditionalFormats.add('containsText',{text:'FAIL',format:{fill:'#FCE8E6',font:{color:'#9C2424',bold:true}}});
baseline.getRange('H6:H205').conditionalFormats.add('containsText',{text:'BLOCKED',format:{fill:'#FFF2CC',font:{color:'#6F5010',bold:true}}});
style(retest,last,Math.max(6,retryRows.length+5),'Retest giữ riêng từng lượt, không ghi đè baseline');
retest.getRange(`B5:${last}${Math.max(5,retryRows.length+5)}`).values=[headers,...retryRows];
retest.freezePanes.freezeRows(5);retest.freezePanes.freezeColumns(4);
if(retryRows.length){retest.getRange(`B6:${last}${retryRows.length+5}`).format.wrapText=true;retest.getRange(`B6:${last}${retryRows.length+5}`).format.autofitRows();}
const metricData=[];
for(const score of scores){
  const capture=captures.find(r=>r.run_id===score.run_id);if(!capture)continue;
  const matched=captures.filter(r=>r.case_id===capture.case_id&&r.provider===capture.provider);
  const phase=matched.indexOf(capture)>0?'Retest':'Baseline';
  for(const [name,v] of Object.entries(score.metrics))metricData.push([score.run_id,score.case_id,capture.provider,phase,name,v.status,v.score,v.threshold??null,v.reason||'']);
}
style(metricRuns,'J',Math.max(6,metricData.length+5),'Điểm RAGAS thật theo từng lượt');
metricRuns.getRange('B5:J5').values=[['Run ID','ID','Provider','Giai đoạn','Metric','Trạng thái','Điểm','Ngưỡng','Lý do']];
if(metricData.length)metricRuns.getRange(`B6:J${metricData.length+5}`).values=metricData;
metricRuns.getRange('B6:B200').format.columnWidth=42;metricRuns.getRange('J6:J200').format.columnWidth=68;
if(metricData.length){metricRuns.getRange(`B6:J${metricData.length+5}`).format.wrapText=true;metricRuns.getRange(`B6:J${metricData.length+5}`).format.autofitRows();}
metricRuns.freezePanes.freezeRows(5);
style(summary,'J',61,'Checkpoint kiểm thử Azure và Qwen');
summary.getRange('B5:G5').values=[['Provider','Đã thử Web','PASS','FAIL','BLOCKED','Chưa chạy']];
summary.getRange('B6:B7').values=[['azure'],['ollama']];
for(let row=6;row<=7;row++){
  summary.getRange(`C${row}`).formulas=[[`=SUMIFS(Baseline!$${last}$6:$${last}$205,Baseline!$D$6:$D$205,B${row})`]];
  for(const [c,status] of [['D','PASS'],['E','FAIL'],['F','BLOCKED'],['G','NOT_RUN']])summary.getRange(`${c}${row}`).formulas=[[`=COUNTIFS(Baseline!$D$6:$D$205,B${row},Baseline!$H$6:$H$205,"${status}")`]];
}
summary.getRange('B9:G9').values=[['Giới hạn so sánh',null,null,null,null,null]];
summary.getRange('B10:G12').values=[['Chưa có tập ghép cặp đủ điều kiện để kết luận model nào tốt hơn.',null,null,null,null,null],['Azure GPT-5 và GPT-5-mini BLOCKED: ReadOnlyDisabledSubscription / HTTP 401.',null,null,null,null,null],['Điểm tool là kết quả thư viện RAGAS thật. Không có điểm LLM được chấm thủ công.',null,null,null,null,null]];
summary.getRange('B14:D19').values=[['Nhóm','Cap USD','Ghi chú'],['GPT-5 task',8,'Actual và reserve tách riêng'],['GPT-5-mini judge',6,'Chưa chạy do subscription disabled'],['GPT-5 audit',2,'Chưa chạy'],['Embedding API',1,'Dùng local; chi phí API 0'],['Dự phòng',3,'Chưa được mở']];
summary.getRange('B21:D23').values=[['Mục tiêu / hard cap',10,20],['Tổng gồm reserve',ledger.total_usd_including_reserved,null],['Billing Azure thực tế','Chưa đối soát','Không suy ra 0 USD từ lỗi 401']];
summary.getRange('B10:B12').format.columnWidth=59;
summary.getRange('B10:G12').format.wrapText=true;summary.getRange('B10:G12').format.rowHeight=30;
summary.getRange('B14:D23').format.columnWidth=27;
summary.getRange('D14:D23').format.columnWidth=48;
summary.getRange('C15:C22').setNumberFormat('$0.00000000');
summary.getRange('B10:B12').format.columnWidth=47;summary.getRange('B10:G12').format.autofitRows();
summary.getRange('B25:J25').values=[['Provider','Giai đoạn','Metric','N hợp lệ','N/A','BLOCKED','ERROR','Điểm TB','Diễn giải']];
summary.getRange('B25:J25').format.fill='#F2F2F2';summary.getRange('B25:J25').format.font={name:'Helvetica Neue',size:10,bold:true};
const metricLast=Math.max(6,metricData.length+5);let mr=26;
for(const provider of ['azure','ollama'])for(const phase of ['Baseline','Retest'])for(const name of ['CP','CR','F','RR','TA','TCA','TCF1','AGA']){
  summary.getRange(`B${mr}:D${mr}`).values=[[provider,phase,name]];
  for(const [c,status] of [['E','SCORED'],['F','N/A'],['G','BLOCKED'],['H','ERROR']])summary.getRange(`${c}${mr}`).formulas=[[`=COUNTIFS('Metric runs'!$D$6:$D$${metricLast},B${mr},'Metric runs'!$E$6:$E$${metricLast},C${mr},'Metric runs'!$F$6:$F$${metricLast},D${mr},'Metric runs'!$G$6:$G$${metricLast},"${status}")`]];
  summary.getRange(`I${mr}`).formulas=[[`=IFERROR(AVERAGEIFS('Metric runs'!$H$6:$H$${metricLast},'Metric runs'!$D$6:$D$${metricLast},B${mr},'Metric runs'!$E$6:$E$${metricLast},C${mr},'Metric runs'!$F$6:$F$${metricLast},D${mr},'Metric runs'!$G$6:$G$${metricLast},"SCORED"),"n.a.")`]];
  summary.getRange(`J${mr}`).values=[['Không dùng điểm cấu trúc tool để thay thế goal/hard gates.']];mr++;
}
summary.getRange('E26:I57').format.horizontalAlignment='right';summary.getRange('I26:I57').setNumberFormat('0.0000');
summary.getRange('J25:J57').format.columnWidth=54;summary.getRange('B25:J57').format.wrapText=true;summary.getRange('B25:J57').format.autofitRows();
style(budget,'J',Math.max(6,ledger.requests.length+5),'Ledger API và reservation chưa đối soát');
budget.getRange('B5:J5').values=[['Request ID','Nhóm','Trạng thái','Input','Output','Cached','Reasoning','USD gồm reserve','Model']];
if(ledger.requests.length)budget.getRange(`B6:J${ledger.requests.length+5}`).values=ledger.requests.map(r=>[r.id,r.category,r.status,r.input_tokens,r.output_tokens,r.cached_tokens,r.reasoning_tokens,r.cost_nano/1e9,r.model]);
budget.getRange('B6:B30').format.columnWidth=40;budget.getRange('D6:D30').format.columnWidth=30;budget.getRange('I6:I30').setNumberFormat('$0.00000000');
for(const [name,matrix] of Object.entries(source)){
  const s=w.worksheets.add(name);const width=Math.max(...matrix.map(r=>r.length));
  s.getRangeByIndexes(0,0,matrix.length,width).values=matrix.map(r=>Array.from({length:width},(_,i)=>r[i]??null));
  s.showGridLines=false;s.getUsedRange().format.font={name:'Helvetica Neue',size:10};
  s.getUsedRange().format.columnWidth=25;s.getUsedRange().format.wrapText=true;s.getUsedRange().format.rowHeight=35;
  s.getUsedRange().format.autofitRows();
  s.getRange('A1:A2').format.columnWidth=2.83203125;
}
w.recalculate();
console.log((await w.inspect({kind:'region',sheetId:'Tong hop',range:'B5:G7',maxChars:1500})).ndjson);
await fs.mkdir(out,{recursive:true});
await (await SpreadsheetFile.exportXlsx(w)).save(path.join(out,'SmartFarm_RAGAS_Web_Results.xlsx'));
for(const [sheet,data] of [['Baseline',rows],['Retest',retryRows]])for(let ri=0;ri<data.length;ri++)for(const h of ['Artifact','Screenshot']){
  const ci=headers.indexOf(h);const target=data[ri][ci];if(target)links.push({sheet,cell:`${col(ci+2)}${ri+6}`,target});
}
await fs.writeFile(path.join(out,'hyperlinks.json'),JSON.stringify(links,null,2));
for(const [name,range] of [['Tong hop','B2:G12'],['Baseline','B2:J8'],['Retest','B2:H6'],['Ngan sach','B2:J7'],['Metric runs','B2:J9']]){
  const png=await w.render({sheetName:name,range,scale:1,format:'png'});await fs.writeFile(path.join(out,`preview-${name.replaceAll(' ','-')}.png`),new Uint8Array(await png.arrayBuffer()));
}
for(const name of Object.keys(source)){
  const png=await w.render({sheetName:name,range:'B2:H8',scale:1,format:'png'});
  await fs.writeFile(path.join(out,`preview-source-${name.replaceAll(' ','-')}.png`),new Uint8Array(await png.arrayBuffer()));
}
console.log(JSON.stringify({baseline_rows:rows.length,retest_rows:retryRows.length,source_sheets:Object.keys(source).length}));
