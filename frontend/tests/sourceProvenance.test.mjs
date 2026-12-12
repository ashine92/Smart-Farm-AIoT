import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath,pathToFileURL } from 'node:url';
import { mkdtemp,writeFile,rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { rolldown } from 'rolldown';
import { safeSourceUrl,provenanceForMessage,mergeReceiptSources,documentSourceUrl } from '../src/lib/sourceProvenance.js';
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
test('UI distinguishes data sources, declarations and unavailable measurement time while hiding internal method jargon; zero is kept',()=>{
 const value=structuredClone(receipt);value.data_mode='SIMULATED';value.references=[{source_id:'ref-FAO',title:'FAO-56 khai báo trong code',verification:'declared',supports:'Chưa đối chiếu đoạn tài liệu.'}];
 value.data_sources.push({source_id:'src-kr',source_type:'knowledge_retrieval',label:'Truy hồi tri thức và bộ lọc thực tế',fields:[{parameter:'actual_legs',value:['bge_dense_learned_sparse','bm25']},{parameter:'approval_filter',value:'database_pre_and_post'}]});
 value.transformations=[{method:'Truy hồi và hợp nhất evidence theo service metadata',outputs:['retrieved evidence'],details:{actual_legs:['bge_dense_learned_sparse','bm25'],fallback_used:false,approval_filter:'database_pre_and_post'},limitations:['Nhánh fallback được ghi riêng; không gọi mọi fallback là hybrid thành công.']}];
 const html=render({provenance:[value]});assert.match(html,/Nguồn dữ liệu &amp; Tài liệu tham chiếu/);assert.match(html,/Chỉ khai báo tham chiếu/);assert.match(html,/SIMULATED/);assert.match(html,/0 mm/);assert.match(html,/không dùng thời điểm truy xuất thay thế/);
 assert.doesNotMatch(html,/<pre|"source_id":|"data_sources":|Đã được chứng nhận|Nguồn tin cậy|Phương pháp và giả định|Truy hồi và hợp nhất evidence|actual_legs|bge_dense_learned_sparse|approval_filter|Nhánh fallback được ghi riêng/);
});
test('legacy, empty, failed and missing metadata render honestly without inventing sources',()=>{
 const old=provenanceForMessage({trace:[{phase:'execution',tool:'plugin.old',tool_call_id:'old',status:'error'}]});
 const html=render({provenance:old});assert.match(html,/Kết quả lịch sử chưa lưu thông tin nguồn/);assert.match(html,/chưa cung cấp tài liệu tham chiếu/);
 assert.doesNotMatch(html,/ThingsBoard|Open-Meteo|PostgreSQL/);
 assert.equal(render({citations:[],provenance:[]}), '');
});

test('provider time without an offset is preserved rather than interpreted in browser timezone',()=>{
 const value=structuredClone(receipt);value.data_sources[0].data_time='2026-12-09T09:00';
 assert.match(render({provenance:[value]}),/2026-12-09T09:00 \(theo múi giờ nguồn; chưa có UTC offset\)/);
 value.data_sources[0].data_time='2026-12-09T02:00:00Z';
 assert.match(render({provenance:[value]}),/GMT\+7/);
});

test('provenance reuses legacy source rows without promoting declarations or discarding technical data',()=>{
 const value=structuredClone(receipt);value.references=[{source_id:'declared-method',title:'Phương pháp được khai báo',verification:'declared'}];
 const html=render({provenance:[value]});
 assert.match(html,/ag-sources__header-btn/);assert.match(html,/ag-sources__count/);assert.match(html,/ag-source-card__trigger/);
 assert.match(html,/Chi tiết thực thi và phạm vi truy vấn/);assert.match(html,/exec-a/);assert.match(html,/Chỉ khai báo tham chiếu/);
 assert.doesNotMatch(html,/<details[^>]*\sopen(?:[\s=>])/);
});

test('streaming execution is not classified as legacy provenance and omits noisy missing-source banner',()=>{
 assert.deepEqual(provenanceForMessage({requestId:'a',trace:[{phase:'execution',tool:'knowledge.search',status:'started',request_id:'a',tool_call_id:'tc-a'}]}),[]);
 assert.deepEqual(provenanceForMessage({requestId:'a',isProcessing:true,trace:[{phase:'execution',tool:'knowledge.search',status:'success',request_id:'a',tool_call_id:'tc-a'}]}),[]);
 const rows=provenanceForMessage({requestId:'a',trace:[{phase:'execution',tool:'knowledge.search',status:'cancelled',request_id:'a',tool_call_id:'tc-a'}]});
 assert.equal(rows.length,1);assert.deepEqual(rows[0].missing,[]);
 assert.doesNotMatch(render({provenance:rows}),/Lần thực thi này chưa cung cấp thông tin nguồn/);
});
