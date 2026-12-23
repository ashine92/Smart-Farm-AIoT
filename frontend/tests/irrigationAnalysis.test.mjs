import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile, mkdtemp, writeFile, rm } from 'node:fs/promises';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { rolldown } from 'rolldown';
import { irrigationBlocks, quantityView, processingState, distinctWarnings } from '../src/lib/irrigationAnalysis.js';
const fixture = JSON.parse(await readFile(new URL('../../backend/tests/fixtures/irrigation_analysis.json',import.meta.url)));
const entry=fileURLToPath(new URL('./__irrigation-render.jsx',import.meta.url)).replaceAll('\\','/');
const source=`import React from 'react';import{renderToStaticMarkup}from'react-dom/server';
import Card from ${JSON.stringify(fileURLToPath(new URL('../src/components/IrrigationAnalysisCard.jsx',import.meta.url)))};
import Progress from ${JSON.stringify(fileURLToPath(new URL('../src/components/ProcessingProgress.jsx',import.meta.url)))};
export const card=data=>renderToStaticMarkup(<Card data={data}/>);
export const progress=message=>renderToStaticMarkup(<Progress message={message}/>);`;
const bundle=await rolldown({input:entry,platform:'node',plugins:[{name:'irrigation-render-fixture',resolveId(id){if(id.replaceAll('\\','/')===entry)return entry;if(id.endsWith('.css'))return '\0empty';},load(id){if(id===entry)return source;if(id==='\0empty')return 'export default {};';}}]});
const {output}=await bundle.generate({format:'esm'});
const dir=await mkdtemp(join(tmpdir(),'farm-irrigation-ui-'));const compiled=join(dir,'render.mjs');
await writeFile(compiled,output[0].code);const {card,progress}=await import(pathToFileURL(compiled));
await rm(compiled);await rm(dir,{recursive:true});await bundle.close();

test('actual structured metrics, units, warnings; no prose parsing or control buttons',()=>{
 const html=card(fixture);
 assert.match(html,/Chưa cần tưới/);assert.match(html,/5,87/);assert.match(html,/11,93/);assert.match(html,/>1<\/span>/);
 assert.match(html,/Thiếu hụt nước vùng rễ/);assert.match(html,/ mm/);assert.match(html,/SIMULATED/);
 // 2026-12-21: the card lists only assumed data, not data-quality warnings.
 assert.match(html,/Dữ liệu giả định/);assert.match(html,/Thông số cây trồng/);assert.match(html,/Độ sâu vùng rễ/);
 assert.doesNotMatch(html,/Giới hạn và chất lượng dữ liệu|Lịch sử tưới chưa đầy đủ/);
 assert.match(html,/chưa gửi lệnh bật bơm/);assert.doesNotMatch(html,/<button|device.control|"recommendation":|"source_type":/);
 assert.equal(distinctWarnings(fixture).length,2);
});

test('zero, null and explicit applicability never coalesce',()=>{
 const data=structuredClone(fixture);data.recommendation.irrigation_quantity={volume_m3:0,duration_minutes:null,duration_calculation_note:'Thiếu lưu lượng.'};
 assert.equal(quantityView(data,'volume_m3','volume','m³').label,'0 m³');
 assert.equal(quantityView(data,'duration_minutes','duration','phút').label,'Chưa tính được');
 assert.match(card(data),/Thiếu lưu lượng/);
 data.quantity_availability={volume:'not_applicable'};data.recommendation.irrigation_quantity=null;
 assert.equal(quantityView(data,'volume_m3','volume','m³').label,'Không áp dụng');
 assert.equal(quantityView(fixture,'volume_m3','volume','m³').label,'Chưa tính được','Legacy null has no applicability contract');
});

test('irrigation-needed values and lack of calibration are independent',()=>{
 const data=structuredClone(fixture);data.recommendation.decision_status='IRRIGATION_RECOMMENDED';
 data.recommendation.irrigation_quantity={volume_m3:12.375,duration_minutes:60.5};
 const html=card(data);assert.match(html,/Nên tưới/);assert.match(html,/12,375 m³/);assert.match(html,/60,5 phút/);assert.match(html,/Kết quả tham khảo/);
 data.calibration_status='CALIBRATED';data.assumptions=[];data.warnings=[];data.recommendation.warnings=[];
 assert.doesNotMatch(card(data),/Kết quả tham khảo/);
});

test('missing metrics, insufficient data, technical warnings and errors remain honest',()=>{
 const data={analysis_status:'error',error_message:'Thời tiết timeout.',recommendation:{}};
 assert.match(card(data),/Lỗi phân tích/);assert.match(card(data),/Chưa có kết luận hợp lệ/);assert.doesNotMatch(card(data),/irrigation-metrics|Không cần tưới|0 m³/);
 const limited={recommendation:{decision_status:'INSUFFICIENT_DATA'},warnings:['STALE_SENSOR_DATA']};
 const html=card(limited);assert.match(html,/Chưa đủ dữ liệu/);assert.doesNotMatch(html,/Dữ liệu giả định/);assert.match(html,/Mã cảnh báo kỹ thuật/);
 assert.match(card({...limited,analysis_status:'processing'}),/Đang phân tích/);
});

test('presentation survives repeated snapshots, preserves other blocks, isolated by owner',()=>{
 const response={phase:'response',request_id:'a',presentation:{schema_version:1,blocks:[{type:'irrigation_analysis',data:{...fixture,schema_version:1}},{type:'markdown',content:'Cảnh báo của tool B.'}]}};
 const message={requestId:'a',trace:[response,response]};
 assert.equal(irrigationBlocks(message).length,2);
 assert.equal(irrigationBlocks({...message,requestId:'b'}),null);
 assert.equal(irrigationBlocks({content:'Dr = 999 mm'}),null);
 assert.equal(irrigationBlocks({...message,trace:[{...response,presentation:{schema_version:2,blocks:[]}}]}),null);
});

test('old standalone structured history works; other tools/failure/prose remain readable',()=>{
 const execution={phase:'execution',tool:'irrigation.analyze_need',tool_call_id:'tc-a',status:'returned',output_data:fixture};
 assert.equal(irrigationBlocks({trace:[execution,execution]}).length,1);
 assert.equal(irrigationBlocks({isProcessing:true,trace:[execution]}),null);
 assert.equal(irrigationBlocks({trace:[execution,{phase:'response',status:'error',stop_reason:'TIMEOUT'}]}),null);
 assert.equal(irrigationBlocks({trace:[execution,{phase:'execution',tool:'other',tool_call_id:'tc-b'}]}),null);
 const compacted=structuredClone(fixture);
 compacted.recommendation.rationale_vi={text_preview:'Đoạn căn cứ của lịch sử',original_chars:1500};
 compacted.recommendation.irrigation_quantity={duration_calculation_note:{text_preview:'Thiếu lưu lượng',original_chars:900}};
 compacted.input_provenance={items:[null,...fixture.input_provenance],omitted_count:12};
 assert.match(card(compacted),/Nội dung đã rút gọn trong lịch sử/);
 assert.match(card(compacted),/Còn 12 dòng nguồn/);
});

test('progress is collapsed after actual completion; timeout/block/pending never success',()=>{
 const completed={trace:[{phase:'response',status:'success',stop_reason:'ANSWER'}]};
 assert.match(progress(completed),/Tiến trình xử lý/);assert.doesNotMatch(progress(completed),/ open=""/);
 const timeout={content:'Một phần dữ liệu đã có',trace:[{phase:'response',status:'error',stop_reason:'TIMEOUT'}]};
 assert.equal(processingState(timeout).label,'Hết thời gian xử lý');assert.match(progress(timeout),/ open=""/);assert.doesNotMatch(progress(timeout),/>Hoàn tất</);
 assert.equal(processingState({trace:[{phase:'response',status:'error',stop_reason:'TARGET_BLOCKED'}]}).label,'Bị chặn');
 assert.equal(processingState({trace:[{phase:'response',status:'paused',stop_reason:'WAITING_USER'}]}).kind,'pending');
 assert.equal(processingState({isProcessing:true,trace:[{phase:'retrieval'}]}).label,'Đang tìm công cụ');
});

test('partial answer after a repeated source failure is finalized without a failed-turn banner',()=>{
 const message={content:'Phần đã xác minh và giới hạn dữ liệu',trace:[
  {phase:'validation',status:'blocked',error_code:'REPEATED_FAILED_CALL'},
  {phase:'response',status:'partial',stop_reason:'ANSWER_PARTIAL',acquisition_stop:'REPEATED_FAILED_CALL'}]};
 assert.equal(processingState(message).kind,'ended');
 assert.match(progress(message),/Đã trả lời kèm giới hạn/);
 assert.doesNotMatch(progress(message),/Chưa hoàn tất|Kết quả chưa hoàn tất| open=""/);
});

test('irrigation ledger labels measured, estimated and missing portions without control actions',()=>{
 const data=structuredClone(fixture);
 data.irrigation_history={zone_id:'zone-a',timezone:'Asia/Ho_Chi_Minh',complete:false,days:[{
  date:'2026-12-01',status:'PARTIAL',known_volume_L:30,known_runtime_minutes:10,
  known_irrigation_gross_mm:3,known_irrigation_net_mm:2.4,fao56_input_gross_mm:3,fao56_input_net_mm:2.4,
  intervals:[{start:'2026-12-01T00:00:00+07:00',end:'2026-12-01T00:10:00+07:00',status:'KNOWN',source_type:'ESTIMATED_FROM_CALIBRATED_FLOW',volume_L:30,area_m2:10,irrigation_gross_mm:3},
  {start:'2026-12-01T00:10:00+07:00',end:'2026-12-01T00:11:00+07:00',status:'UNKNOWN',source_type:'UNKNOWN',volume_L:null}],
 }]};
 const html=card(data);
 assert.match(html,/Ước tính từ lưu lượng hiệu chuẩn/);
 assert.match(html,/Thiếu dữ liệu một phần/);assert.match(html,/Giả định/);
 assert.match(html,/30 L/);assert.match(html,/2,4 mm net/);
 assert.match(html,/Khoảng thiếu dữ liệu chưa được xác nhận là không tưới/);
 assert.match(html,/Chưa xác định/);assert.doesNotMatch(html,/<button|device.control/);
 data.irrigation_history.days[0].status='VERIFIED_ZERO';data.irrigation_history.days[0].known_volume_L=0;
 data.irrigation_history.days[0].intervals[0].source_type='MEASURED_COUNTER_DELTA';
 assert.match(card(data),/Đã xác minh lượng tưới bằng 0/);assert.match(card(data),/Đo được/);
});

test('assumed-data list keeps assumptions only, in Vietnamese', async () => {
  const { assumedDataItems } = await import('../src/lib/irrigationAnalysis.js');
  const items = assumedDataItems({ calibration_status: 'ASSUMED', warnings: [
    "Crop parameters have calibration status 'ASSUMED'. MD2 field validation is not available; treat recommendations as guidelines.",
    'Phát hiện mâu thuẫn giữa cảm biến (0.0%) và mô hình (24.0%).',
    'Trạng thái SENSOR_CONFLICT được ghi nhận.',
    ], assumptions: ['Soil parameters (FC, WP, Ze, REW) are assumed generic loam; site soil test recommended.'] });
  assert.equal(items.length, 2);
  assert.match(items[0], /Thông số cây trồng/);
  assert.match(items[1], /Thông số đất/);
  assert.ok(!items.some(i => /mâu thuẫn|SENSOR_CONFLICT|calibration/i.test(i)));
});
