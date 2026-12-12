import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { mkdtemp, writeFile, unlink, rmdir } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { rolldown } from 'rolldown';

const entry = fileURLToPath(new URL('./__trace-render.jsx', import.meta.url)).replaceAll('\\', '/');
const waterfallComp = fileURLToPath(new URL('../src/components/LatencyWaterfallChart.jsx', import.meta.url));
const drawerComp = fileURLToPath(new URL('../src/components/ExecutionContextPanel.jsx', import.meta.url));

const source = `import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import LatencyWaterfallChart from ${JSON.stringify(waterfallComp)};
import { MessageExecutionDrawer, OrchestrationPhaseLedger } from ${JSON.stringify(drawerComp)};
import { partitionTraceForDisplay } from ${JSON.stringify(fileURLToPath(new URL('../src/lib/chatTrace.js', import.meta.url)))};

export const renderWaterfall = (traceData, props = {}) =>
  renderToStaticMarkup(React.createElement(LatencyWaterfallChart, { traceData, ...props }));

export const renderDrawer = (trace, executionContext = null) =>
  renderToStaticMarkup(React.createElement(MessageExecutionDrawer, { trace, executionContext }));

export const renderPhases = (trace) => {
  const { orchestrationPhases } = partitionTraceForDisplay(trace);
  return renderToStaticMarkup(React.createElement(OrchestrationPhaseLedger, { phases: orchestrationPhases }));
};
`;

const bundle = await rolldown({
  input: entry,
  platform: 'node',
  plugins: [
    {
      name: 'test-trace-render-entry',
      resolveId(id) {
        if (id.replaceAll('\\', '/') === entry) return entry;
        if (id.endsWith('.css')) return '\0empty-css';
      },
      load(id) {
        if (id.replaceAll('\\', '/') === entry) return source;
        if (id === '\0empty-css') return 'export default {};';
      },
    },
  ],
});

const { output } = await bundle.generate({ format: 'esm' });
const directory = await mkdtemp(join(tmpdir(), 'farm-trace-render-'));
const compiled = join(directory, 'render.mjs');
await writeFile(compiled, output[0].code);
const { renderWaterfall, renderDrawer, renderPhases } = await import(pathToFileURL(compiled).href);
await unlink(compiled);
await rmdir(directory);
await bundle.close();

test('MessageExecutionDrawer renders 1 MCP execution (not 11 MCP steps) and separates orchestration phases', () => {
  const full11Trace = [
    { step: 1, phase: 'retrieval', request_id: 'r1', candidates: ['farm.list'], search_latency_ms: 120, catalog_latency_ms: 30 },
    { step: 1, phase: 'model', request_id: 'r1', transport: 'stream', latency_ms: 4200, ttft_ms: 800, completed: true },
    { step: 1, phase: 'decision', request_id: 'r1', action: 'call_tool', tool: 'farm.list', latency_ms: 4210 },
    { step: 1, phase: 'context', request_id: 'r1', tool: 'farm.list', farm_source: 'no_farm_parameter' },
    { step: 1, phase: 'validation', request_id: 'r1', tool: 'farm.list', tool_call_id: 'tc_r1_1', status: 'accepted', arguments: { limit: 10, offset: 0 } },
    { step: 1, phase: 'execution', request_id: 'r1', tool: 'farm.list', tool_call_id: 'tc_r1_1', status: 'returned', duration_ms: 283 },
    { step: 1, phase: 'evidence', request_id: 'r1', tool: 'farm.list', tool_call_id: 'tc_r1_1', evidence_id: 'e1', status: 'success', record_count: 4 },
    { step: 2, phase: 'retrieval', request_id: 'r1', candidates: ['notification.list'], search_latency_ms: 20, catalog_latency_ms: 10 },
    { step: 2, phase: 'model', request_id: 'r1', transport: 'stream', latency_ms: 2100, ttft_ms: 350, completed: true },
    { step: 2, phase: 'decision', request_id: 'r1', action: 'answer', tool: '', coverage: { r1: ['e1'] }, latency_ms: 2105 },
    { step: 2, phase: 'response', request_id: 'r1', stop_reason: 'ANSWER' },
  ];

  const drawerHtml = renderDrawer(full11Trace, { authorization: { role: 'ADMIN' } });
  assert.match(drawerHtml, /1 lần thực thi MCP/);
  assert.match(drawerHtml, /Thực thi công cụ MCP \(1\)/);
  assert.match(drawerHtml, /Nhật ký điều phối \(11\)/);
  assert.doesNotMatch(drawerHtml, /11 bước MCP/);
  assert.doesNotMatch(drawerHtml, /step_\d+/);
  assert.match(drawerHtml, /283ms/);

  const phasesHtml = renderPhases(full11Trace);
  assert.match(phasesHtml, /Retrieval \/ Discovery/);
  assert.match(phasesHtml, /Quyết định model/);
  assert.match(phasesHtml, /Validation \/ Policy/);
  assert.match(phasesHtml, /Execution nghiệp vụ/);
  assert.match(phasesHtml, /Chưa có dữ liệu/);
  assert.doesNotMatch(phasesHtml, /step_\d+/);
});

test('LatencyWaterfallChart renders missing (running & completed), genuine 0ms, and >0ms durations accurately and keeps distinct tool_call_ids separate', () => {
  const html = renderWaterfall([
    // Duplicate started + completed for tc_1 -> must collapse into 1 row with 0ms (genuine zero)
    { tool_call_id: 'tc_1', tool: 'farm.list', status: 'running', duration_ms: null },
    { tool_call_id: 'tc_1', tool: 'farm.list', status: 'success', duration_ms: 0 },
    // Distinct tc_2 currently running without duration -> 'Đang xử lý'
    { tool_call_id: 'tc_2', tool: 'farm.get', status: 'running', duration_ms: null },
    // Distinct tc_3 completed without duration metadata -> 'Chưa có dữ liệu'
    { tool_call_id: 'tc_3', tool: 'weather.get_current', status: 'success' },
    // Distinct tc_4 completed with positive duration -> '345ms'
    { tool_call_id: 'tc_4', tool: 'database.get_devices', status: 'success', duration_ms: 345 },
  ]);

  // 4 distinct tool_call_ids -> 4 rows (01, 02, 03, 04), NOT 5
  assert.match(html, />01</);
  assert.match(html, />04</);
  assert.doesNotMatch(html, />05</);

  assert.match(html, />0ms</);
  assert.match(html, /Đang xử lý/);
  assert.match(html, /Chưa có dữ liệu/);
  assert.match(html, />345ms</);
});

test('exact nine-event incident renders one execution and never sums overlapping model/decision time', () => {
  const req = 'b688290a-f57d-408a-8a21-77d0a2f5fd60';
  const tc = 'tc_b688290a_1';
  const phases = [
    {phase: 'retrieval', duration_ms: 3092.313},
    {phase: 'model', duration_ms: 40967.69},
    {phase: 'decision', tool: 'farm.list', action: 'call_tool', duration_ms: 41075.285},
    {phase: 'context', tool: 'farm.list'},
    {phase: 'validation', tool: 'farm.list', tool_call_id: tc, status: 'accepted'},
    {phase: 'execution', tool: 'farm.list', tool_call_id: tc, status: 'returned', duration_ms: 231.546},
    {phase: 'evidence', tool: 'farm.list', tool_call_id: tc, evidence_id: 'e1'},
    {phase: 'decision', action: 'answer'},
    {phase: 'response', stop_reason: 'ANSWER', turn_duration_ms: 44434},
  ].map((p, i) => ({...p, request_id: req, event_id: `${req}:ev:${i+1}`, step: 1}));
  const html = renderDrawer(phases);
  assert.equal([...html.matchAll(/data-tool-call-id=/g)].length, 1);
  assert.match(html, /1 lần thực thi MCP/);
  assert.match(html, /Vòng điều phối:/);
  assert.doesNotMatch(html, /85[,.]37|step_\d+/);
  assert.match(html, /232ms/);
});

test('restored messages without trace render instead of crashing the conversation', () => {
  for (const trace of [null, undefined, {}]) {
    const html = renderDrawer(trace, { identity: { request_id: 'restored' } });
    assert.match(html, /Ngữ cảnh và Nhật ký thực thi/);
    assert.doesNotMatch(html, /data-tool-call-id=/);
  }
});

test('mapping block is rendered as blocked, not successful validation or tool execution', () => {
  const trace = [
    {phase:'validation',tool:'device.control',status:'capability_accepted',check:'capability'},
    {phase:'validation',tool:'device.control',status:'schema_accepted',check:'argument_schema'},
    {phase:'validation',status:'blocked',error_code:'CONTROL_MAPPING_MISSING',reason:'CONTROL_MAPPING_MISSING',message:'Thiếu mapping; mở Quản lý thiết bị.'},
    {phase:'response',stop_reason:'TARGET_BLOCKED'},
  ].map((e,i)=>({...e,request_id:'mapping-block',event_id:`mapping:${i}`,step:1}));
  const html = renderPhases(trace);
  assert.match(html,/Bị chặn/);
  assert.match(html,/CONTROL_MAPPING_MISSING/);
  assert.match(html,/Thiếu mapping/);
  assert.match(html,/Tham số đúng schema/);
  assert.match(html,/chưa xác minh đích/);
  assert.doesNotMatch(html,/tham số &amp; quyền hợp lệ|Mã kiểm tra: Thiếu mapping/);
  const drawer = renderDrawer(trace);
  assert.doesNotMatch(drawer,/data-tool-call-id=/);
});

test('cancelled tool renders a failure without a completed success badge',()=>{
 const html=renderWaterfall([{phase:'execution',tool:'knowledge.search',tool_call_id:'tc-cancel',status:'cancelled',duration_ms:30000}]);
 assert.match(html,/>Lỗi</);assert.doesNotMatch(html,/>Hoàn tất</);
});
