import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath,pathToFileURL } from 'node:url';
import { mkdtemp,writeFile,rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { rolldown } from 'rolldown';
import { safeSourceUrl,provenanceForMessage,mergeReceiptSources,documentSourceUrl } from '../src/lib/sourceProvenance.js';
import {sourceRows, sourceDate} from '../src/lib/sourcePresentation.js';
const entry=fileURLToPath(new URL('./__source-render.jsx',import.meta.url)).replaceAll('\\','/');
const source=`import React from 'react';import {renderToStaticMarkup} from 'react-dom/server';import SourcesPanel from ${JSON.stringify(fileURLToPath(new URL('../src/components/citations/SourcesPanel.jsx',import.meta.url)))};export const render=(props)=>renderToStaticMarkup(<SourcesPanel {...props}/>);`;
const bundle=await rolldown({input:entry,platform:'node',plugins:[{name:'source-render',resolveId(id){if(id.replaceAll('\\','/')===entry)return entry;if(id.endsWith('.css'))return '\0css';},load(id){if(id===entry)return source;if(id==='\0css')return 'export default {};';}}]});
const {output}=await bundle.generate({format:'esm'});const dir=await mkdtemp(join(tmpdir(),'source-ui-'));const file=join(dir,'render.mjs');await writeFile(file,output[0].code);const {render}=await import(pathToFileURL(file));await rm(dir,{recursive:true});await bundle.close();
const receipt={schema_version:1,execution_id:'exec-a',request_id:'a',tool:'farm.get',status:'returned',retrieved_at:'2026-12-09T01:00:00Z',scope:{farm_id:'farm-a'},
 data_sources:[{source_id:'src-db',source_type:'database',label:'Bản ghi Farm',provider:'PostgreSQL',verification:'recorded_execution',state:'queried',scope:{farm_id:'farm-a'},fields:[{parameter:'rain','value':0,'unit':'mm'}]}],references:[],transformations:[],warnings:[],missing:[],reference_status:'not_applicable'};

test('sources are attached to the owner request and duplicate snapshots do not duplicate receipts',()=>{
 const event={phase:'execution',tool:'farm.get',request_id:'a',tool_call_id:'tc-a',provenance:receipt};
 assert.equal(provenanceForMessage({requestId:'a',trace:[event,event]}).length,1);
 assert.equal(provenanceForMessage({requestId:'a',trace:[{phase:'execution',tool:'farm.get',request_id:'a',tool_call_id:'tc-a',status:'started'},event]}).length,1);
 assert.equal(provenanceForMessage({requestId:'b',trace:[event]}).length,0);
 assert.equal(provenanceForMessage({metrics:{request_id:'b'},trace:[event]}).length,0);
});
test('same source merges consumers but observation time/version remains distinct',()=>{
 const b=structuredClone(receipt);b.tool='report.generate';b.execution_id='exec-b';
 const merged=mergeReceiptSources([receipt,b]);assert.equal(merged.sources.length,1);assert.deepEqual(merged.sources[0].consumers,['farm.get','report.generate']);
 b.data_sources[0].data_time='2026-12-10T00:00:00Z';assert.equal(mergeReceiptSources([receipt,b]).sources.length,2);
 const refs={...receipt,references:[{source_id:'ref-doc',version:'v1'},{source_id:'ref-doc',version:'v2'}]};assert.equal(mergeReceiptSources([refs]).references.length,2);
});
test('no automatic URL fetch, unsafe URLs and private arbitrary endpoints are rejected',()=>{
 for(const url of ['javascript:alert(1)','data:image/png;base64,secret','file:///private','https://name:secret@host.test/a','https://host.test/?access_token=secret','/api/v1/admin/users','//evil.test/x'])assert.equal(safeSourceUrl(url),null);
 assert.equal(safeSourceUrl('https://api.open-meteo.com/v1/forecast'),'https://api.open-meteo.com/v1/forecast');
 assert.equal(safeSourceUrl('/api/v1/knowledge/documents/aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa/content'),'/api/v1/knowledge/documents/aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa/content');
 assert.equal(documentSourceUrl('e1','content'),null);
 assert.match(documentSourceUrl('aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa','content',{version:'v1',content_hash:'hash'}),/expected_hash=hash&expected_version=v1/);
});
test('minimal sources are collapsed and hide execution metadata and measurements',()=>{
 const value=structuredClone(receipt);value.data_mode='SIMULATED';value.references=[{source_id:'ref-FAO',title:'FAO-56',verification:'declared',supports:'Chưa đối chiếu đoạn tài liệu.'}];
 value.data_sources.push({source_id:'src-kr',source_type:'knowledge_retrieval',label:'Truy hồi nội bộ',fields:[{parameter:'actual_legs',value:['bm25']}]});
 const html=render({provenance:[value]});
 assert.match(html,/Nguồn tham khảo/);assert.match(html,/Mô phỏng/);assert.match(html,/Thông tin nông trại/);assert.match(html,/chưa đối chiếu trực tiếp/);
 assert.doesNotMatch(html,/<details[^>]*\sopen(?:[\s=>])|SELECT|source_id|exec-a|farm-a|actual_legs|Chế độ dữ liệu|không dùng thời điểm|0 mm|Chi tiết thực thi/);
 assert.equal(sourceRows([], [value])[0].source.fields[0].value,0,'Original measured zero is retained in the source object');
});

test('legacy missing source state stays brief; absent source data stays absent',()=>{
 const old=provenanceForMessage({trace:[{phase:'execution',tool:'plugin.old',tool_call_id:'old',status:'error'}]});
 const html=render({provenance:old});assert.match(html,/Câu trả lời này chưa lưu thông tin nguồn/);
 assert.doesNotMatch(html,/ThingsBoard|Open-Meteo|PostgreSQL|0 nguồn/);
 assert.equal(render({citations:[],provenance:[]}), '');
});

test('time is only shown when provided and unknown provider timezone is not guessed',()=>{
 assert.equal(sourceDate(null),null);
 assert.equal(sourceDate('2026-12-09T09:00'),'2026-12-09T09:00');
 assert.match(sourceDate('2026-12-09T02:00:00Z'),/09:00/);
 assert.doesNotMatch(render({provenance:[receipt]}),/thời điểm đo|UTC|GMT|exec-a/);
});

test('source rows keep document identity, deduplicate matching citations and retain versioned references',()=>{
 const doc={source_type:'rag_document',document_id:'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',title:'Sổ tay dứa',version:'v1',content_hash:'hash',physical_page:12};
 const reference={...doc,source_id:'ref-doc'};
 const rows=sourceRows([doc],[{...receipt,data_sources:[],references:[reference]}]);
 assert.equal(rows.length,1);assert.equal(rows[0].citationIndex,1);assert.equal(rows[0].page,12);assert.equal(rows[0].source.content_hash,'hash');
 assert.deepEqual(sourceRows([doc,{...doc,citation_index:2}])[0].citationIndices,[1,2]);
 assert.equal(sourceRows([doc],[{...receipt,data_sources:[],references:[{...reference,version:'v2'}]}]).length,2);
 const html=render({citations:[doc],onOpenDocument:()=>{}});assert.match(html,/ag-cite-msg-1/);assert.match(html,/Xem tài liệu/);assert.doesNotMatch(html,/exec-a|Chi tiết thực thi/);
});

test('only three sources render before show-more; unsafe URLs never become links',()=>{
 const citations=Array.from({length:5},(_,index)=>({title:`Nguồn ${index+1}`,source_type:'web_search',url:`https://source.example.invalid/${index}`}));
 const html=render({citations});assert.match(html,/Xem thêm 2 nguồn/);assert.doesNotMatch(html,/Nguồn 4|Nguồn 5/);
 const unsafe=render({citations:[{title:'Unsafe',source_type:'web_search',url:'javascript:alert(1)'}]});assert.doesNotMatch(unsafe,/href=|javascript:/);
 assert.equal(sourceRows([], [{...receipt,data_sources:[{source_id:'registry',source_type:'database',label:'Bản ghi McpTool',fields:[{parameter:'operation',value:'SELECT'}]}]}])[0].title,'Dữ liệu hệ thống');
});

test('streaming execution is not classified as legacy provenance and omits noisy missing-source banner',()=>{
 assert.deepEqual(provenanceForMessage({requestId:'a',trace:[{phase:'execution',tool:'knowledge.search',status:'started',request_id:'a',tool_call_id:'tc-a'}]}),[]);
 assert.deepEqual(provenanceForMessage({requestId:'a',isProcessing:true,trace:[{phase:'execution',tool:'knowledge.search',status:'success',request_id:'a',tool_call_id:'tc-a'}]}),[]);
 const rows=provenanceForMessage({requestId:'a',trace:[{phase:'execution',tool:'knowledge.search',status:'cancelled',request_id:'a',tool_call_id:'tc-a'}]});
 assert.equal(rows.length,1);assert.deepEqual(rows[0].missing,[]);
 assert.doesNotMatch(render({provenance:rows}),/Lần thực thi này chưa cung cấp thông tin nguồn/);
});
