import fs from 'node:fs/promises';
import {Workbook,SpreadsheetFile} from '@oai/artifact-tool';
const root=new URL('.',import.meta.url);
const data=JSON.parse(await fs.readFile(new URL('results.json',root),'utf8'));
const wb=Workbook.create();
const serial=v=>typeof v==='object'?JSON.stringify(v):v??null;
const cases=data.cases;
const definitions={
 Summary:[['Group','Metric','Scored','Total','Mean','Statuses'],data.summary.map(x=>[x.group,x.metric,x.scored,x.total,x.mean,serial(x.statuses)])],
 GroupUsage:[['Group','Input tokens','Output tokens','Cached tokens','Reasoning tokens','Cost USD'],['environment','weather','irrigation','control','multi_turn','ALL'].map(g=>{
  const rows=cases.filter(x=>g==='ALL'||x.group===g);
  return [g,...['input_tokens','output_tokens','cached_tokens','reasoning_tokens'].map(k=>rows.reduce((s,x)=>s+(x.accounting?.usage_actual?.[k]??0),0)),rows.reduce((s,x)=>s+(x.accounting?.cost_from_actual_usage_usd??0),0)];
 })],
 Cases:[['Case','Group','Title','Status','Reason','TA','TCA','TCF1','AGA','Physical'],cases.map(x=>[x.case_id,x.group,x.title,x.status,x.reason,...['TA','TCA','TCF1','AGA'].map(m=>x.metrics[m].score),x.physical_outcome??null])],
 Metrics:[['Case','Group','Metric','Status','Score','Cache hit','Reason'],cases.flatMap(x=>Object.entries(x.metrics).map(([m,v])=>[x.case_id,x.group,m,v.status,v.score,v.cache_hit??null,v.reason??x.reason]))],
 Calls:[['Case','Kind','Call index','Name','Arguments','Evidence'],cases.flatMap(x=>[...(x.reference_tool_calls??[]).map((c,i)=>[x.case_id,'REFERENCE',i,c.name,serial(c.args),null]),...(x.raw_calls??[]).map((c,i)=>[x.case_id,'ACTUAL_EXECUTION',i,c.event.tool,serial(c.event.arguments),serial(x.evidence_completeness?.[i])])])],
 Usage:[['Case','Group','Input','Output','Cached','Reasoning','Cost USD','Reserved USD','Basis'],cases.map(x=>[x.case_id,x.group,...['input_tokens','output_tokens','cached_tokens','reasoning_tokens'].map(k=>x.accounting?.usage_actual?.[k]??null),x.accounting?.cost_from_actual_usage_usd??null,x.accounting?.unreconciled_reserved_usd??null,x.accounting?'Current score cache, no new provider request':'NOT_RUN'])],
 Tools:[['Name','Permission','Confirmation','Side effect','Availability','Handler','Findings','Behavior review'],data.tools.map(x=>[x.name,x.permission??null,x.confirmation??null,x.side_effect??null,x.availability,x.handler??null,serial(x.findings),x.scope_review??null])],
 Review:[['Case','Group','Query steps','Reference goal','Topics','Review needed'],cases.map(x=>[x.case_id,x.group,serial(x.query_steps??x.query),x.reference_goal??null,serial(x.reference_topics),x.review_notes??x.reason])],
 Replacements:[['Original','Replacement','Status','Title','Goal'],[['AG38','AG38R','DRAFT_SEPARATE_NOT_SCORED',data.replacement.title,data.replacement.reference_goal]]],
 Limits:[['Limitation'],data.limitations.map(x=>[x])],
 TestErrors:[['Test','Kind','Message'],(data.test_failures??[]).map(x=>[x.test,x.kind,x.message])]
};
for(const [name,[headers,rows]] of Object.entries(definitions)){
 const s=wb.worksheets.add(name);s.showGridLines=false;
 s.getRange('B2').values=[[name==='Summary'?'Final rescore of locked captures':name]];
 s.getRange('B3').values=[[name]];
 s.getRangeByIndexes(4,1,rows.length+1,headers.length).values=[headers,...rows.map(row=>row.map(v=>v??null))];
 const range=s.getRangeByIndexes(1,1,rows.length+4,headers.length);
 range.format.font={name:'Helvetica Neue',size:10};range.format.verticalAlignment='center';
 range.format.columnWidth=23;range.format.rowHeight=14;
 s.getRange('B2').format.font={name:'Helvetica Neue',size:14};
 s.getRangeByIndexes(1,1,1,headers.length).format.borders={bottom:{style:'thin',color:'#CFD8DE'}};
 s.getRangeByIndexes(4,1,1,headers.length).format.fill='#F2F2F2';
 s.getRangeByIndexes(4,1,1,headers.length).format.horizontalAlignment='center';
 s.getRangeByIndexes(4,1,1,headers.length).format.wrapText=true;
 s.getRangeByIndexes(4,1,1,headers.length).format.rowHeight=30;
 s.getRange('A:A').format.columnWidth=2.83203125;
 if(rows.length>15)s.freezePanes.freezeRows(5);
 if(name==='Summary'){s.getRange('F6:F29').setNumberFormat('0.0000');s.getRange('H6:H29').setNumberFormat('0.00000000');}
 for(let c=0;c<headers.length;c++)if(['Title','Status','Test','Message','Reason','Reference goal','Query steps','Findings','Arguments','Review needed','Limitation','Goal','Behavior review'].includes(headers[c])){
  const col=s.getRangeByIndexes(5,c+1,Math.max(rows.length,1),1);col.format.columnWidth=65;col.format.wrapText=true;
 }
 if(rows.length) s.getRangeByIndexes(5,1,rows.length,headers.length).format.autofitRows();
}
wb.recalculate();
console.log((await wb.inspect({kind:'region',sheetId:'Summary',range:'B5:H10',maxChars:1200})).ndjson);
for(const name of Object.keys(definitions)){
 const preview=await wb.render({sheetName:name,range:name==='Summary'?'B2:H11':'B2:F8',scale:1,format:'png'});
 await fs.writeFile(new URL(`${name}.png`,root),new Uint8Array(await preview.arrayBuffer()));
}
const out=await SpreadsheetFile.exportXlsx(wb);await out.save(new URL('agent65-final-results.xlsx',root).pathname.replace(/^\/(.:)/,'$1'));

