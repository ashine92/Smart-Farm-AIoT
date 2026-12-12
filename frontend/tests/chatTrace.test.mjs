import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  extractDurationMs,
  formatDurationMs,
  isErrorStatus,
  upsertTraceEvent,
  reconcileTraceSnapshot,
  partitionTraceForDisplay,
} from '../src/lib/chatTrace.js';

test('shared model trace labels Azure without changing legacy Qwen labels',()=>{
 const phases=partitionTraceForDisplay([{phase:'model',provider:'azure',completed:true,status:'completed'},
   {phase:'model',provider:'ollama',completed:true,status:'completed'}]).orchestrationPhases;
 assert.match(phases[0].title,/Azure GPT-5/);assert.doesNotMatch(phases[0].title,/Qwen/);
 assert.match(phases[1].title,/Qwen/);
});

test('source acquisition is not presented as a validated answer',()=>{
 const phases=partitionTraceForDisplay([
  {phase:'decision',event_id:'pending',action:'synthesize',stop_decision:'acquisition_ready_for_synthesis',coverage:{r1:['e1']}},
  {phase:'source_recovery',event_id:'recover',status:'started'},
  {phase:'synthesis_repair',event_id:'repair',status:'completed'},
  {phase:'response',event_id:'end',stop_reason:'SYNTHESIS_FAILED'},
 ]).orchestrationPhases;
 assert.match(phases[0].title,/đang tổng hợp và kiểm tra/);
 assert.doesNotMatch(phases[0].title,/Đánh giá hoàn tất/);
 assert.match(phases[1].title,/mô hình chọn công cụ/);
 assert.match(phases[2].title,/cùng nguồn/);
 assert.equal(phases.at(-1).status,'error');
 const legacy=partitionTraceForDisplay([{phase:'decision',action:'answer',tool:'knowledge.search',
  reason:'GOAL_SATISFIED_STRUCTURED_RENDERER',stop_decision:'complete_from_verified_tool_result'}]).orchestrationPhases;
 assert.match(legacy[0].title,/đang tổng hợp và kiểm tra/);
});

test('Rejected synthesis has no verified coverage and is not labeled completed',()=>{
  const trace=[{phase:'synthesis_coverage',event_id:'coverage',status:'partial',source_indices_by_part:{r1:[]},missing_parts:['r1']},
    {phase:'response',event_id:'response',status:'error',stop_reason:'SYNTHESIS_PARTIAL'}];
  const phases=partitionTraceForDisplay(trace).orchestrationPhases;
  assert.equal(phases[0].statusLabel,'Chưa đủ căn cứ');
  assert.match(phases[0].detail,/Đã xác minh: 0 phát biểu/);
  assert.equal(phases[1].statusLabel,'Chưa đủ căn cứ');
});

// Exact 11-phase trace structure reproduced from production Qwen turn for:
// "Liệt kê các trang trại tôi được phép truy cập, tối đa 10 trang trại."
const REPRODUCED_11_ITEM_TRACE = [
  {
    step: 1,
    phase: 'retrieval',
    request_id: 'fb829308-d3f3-4463-ae8b-69e5e84f3bb8',
    candidates: ['farm.list', 'notion_list_favorite_pages', 'notification.list'],
    retrieval_method: 'bm25',
    search_latency_ms: 165.66,
    catalog_latency_ms: 58.135,
  },
  {
    step: 1,
    phase: 'model',
    request_id: 'fb829308-d3f3-4463-ae8b-69e5e84f3bb8',
    transport: 'stream',
    ttft_ms: 48633.076,
    latency_ms: 59387.928,
    completed: true,
    provider_metrics: { prompt_eval_count: 821, eval_count: 24 },
  },
  {
    step: 1,
    phase: 'decision',
    request_id: 'fb829308-d3f3-4463-ae8b-69e5e84f3bb8',
    action: 'call_tool',
    tool: 'farm.list',
    latency_ms: 59405,
  },
  {
    step: 1,
    phase: 'context',
    request_id: 'fb829308-d3f3-4463-ae8b-69e5e84f3bb8',
    tool: 'farm.list',
    farm_source: 'no_farm_parameter',
  },
  {
    step: 1,
    phase: 'validation',
    request_id: 'fb829308-d3f3-4463-ae8b-69e5e84f3bb8',
    tool: 'farm.list',
    status: 'accepted',
    arguments: { limit: 10, offset: 0 },
  },
  {
    step: 1,
    phase: 'execution',
    request_id: 'fb829308-d3f3-4463-ae8b-69e5e84f3bb8',
    tool: 'farm.list',
    status: 'returned',
    latency_ms: 390,
  },
  {
    step: 1,
    phase: 'evidence',
    request_id: 'fb829308-d3f3-4463-ae8b-69e5e84f3bb8',
    tool: 'farm.list',
    evidence_id: 'e1',
    status: 'success',
    record_count: 4,
  },
  {
    step: 2,
    phase: 'retrieval',
    request_id: 'fb829308-d3f3-4463-ae8b-69e5e84f3bb8',
    candidates: ['notion_list_favorite_pages', 'notification.list'],
    retrieval_method: 'bm25',
    search_latency_ms: 55.65,
    catalog_latency_ms: 260.148,
  },
  {
    step: 2,
    phase: 'model',
    request_id: 'fb829308-d3f3-4463-ae8b-69e5e84f3bb8',
    transport: 'stream',
    ttft_ms: 39662.833,
    latency_ms: 47556.391,
    completed: true,
    provider_metrics: { prompt_eval_count: 1402, eval_count: 24 },
  },
  {
    step: 2,
    phase: 'decision',
    request_id: 'fb829308-d3f3-4463-ae8b-69e5e84f3bb8',
    action: 'answer',
    tool: '',
    coverage: { r1: ['e1'] },
    latency_ms: 47577,
  },
  {
    step: 2,
    phase: 'response',
    request_id: 'fb829308-d3f3-4463-ae8b-69e5e84f3bb8',
    stop_reason: 'ANSWER',
    remaining_seconds: 192.06,
  },
];

test('Reproduced 11-phase trace partitions into 1 MCP business execution and distinct non-step_N phases', () => {
  const { mcpExecutions, orchestrationPhases, hasOrchestrationPhases } =
    partitionTraceForDisplay(REPRODUCED_11_ITEM_TRACE);

  assert.equal(mcpExecutions.length, 1);
  assert.equal(mcpExecutions[0].tool, 'farm.list');
  assert.deepEqual(mcpExecutions[0].arguments, { limit: 10, offset: 0 });
  assert.equal(mcpExecutions[0].duration_ms, 390);
  assert.equal(mcpExecutions[0].evidence_id, 'e1');
  assert.equal(mcpExecutions[0].record_count, 4);

  assert.equal(hasOrchestrationPhases, true);
  assert.equal(orchestrationPhases.length, 11);

  const categories = new Set(orchestrationPhases.map((p) => p.categoryKey));
  assert.ok(categories.has('retrieval_discovery'));
  assert.ok(categories.has('model_decision'));
  assert.ok(categories.has('validation_policy'));
  assert.ok(categories.has('tool_execution'));

  // Never emits fallback step_N labels when backend metadata exists
  for (const phase of orchestrationPhases) {
    assert.doesNotMatch(phase.title, /^step_\d+$/i);
  }

  // Non-timed metadata events (context, validation, evidence, response) must NOT default to fake 0ms
  const contextPhase = orchestrationPhases.find((p) => p.phase === 'context');
  assert.equal(contextPhase.durationMs, null);
  assert.equal(contextPhase.durationText, 'Chưa có dữ liệu');
});

test('Started -> completed events and repeated snapshots merge idempotently into 1 row per tool_call_id', () => {
  const reqId = 'req-live-01';
  let trace = [];

  // 1. Started event (no duration yet)
  trace = upsertTraceEvent(
    trace,
    {
      request_id: reqId,
      tool_call_id: 'tc_req-live_1',
      tool: 'farm.list',
      arguments: { limit: 10, offset: 0 },
      status: 'running',
      duration_ms: null,
    },
    reqId
  );
  let partitioned = partitionTraceForDisplay(trace);
  assert.equal(partitioned.mcpExecutions.length, 1);
  assert.equal(partitioned.mcpExecutions[0].status, 'running');
  assert.equal(
    formatDurationMs(partitioned.mcpExecutions[0].duration_ms, partitioned.mcpExecutions[0].status),
    'Đang xử lý'
  );

  // 2. Completed event for the same tool_call_id updates in-place
  const completedEvent = {
    request_id: reqId,
    tool_call_id: 'tc_req-live_1',
    tool: 'farm.list',
    arguments: { limit: 10, offset: 0 },
    status: 'success',
    duration_ms: 283.4,
    output_data: [{ id: '11497658-c7a1-43a8-a1f2-a973af705370', name: 'Vườn A' }],
    evidence_id: 'e1',
  };
  trace = upsertTraceEvent(trace, completedEvent, reqId);
  // Replay duplicate completed event + out-of-order stale running event
  trace = upsertTraceEvent(trace, completedEvent, reqId);
  trace = upsertTraceEvent(
    trace,
    { request_id: reqId, tool_call_id: 'tc_req-live_1', tool: 'farm.list', status: 'running' },
    reqId
  );

  // Reconcile final AGENT_TRACE snapshot twice
  const snapshot = [
    { event_id: `${reqId}:ev:1`, request_id: reqId, step: 1, phase: 'retrieval', candidates: ['farm.list'], duration_ms: 42 },
    { event_id: `${reqId}:ev:2`, request_id: reqId, step: 1, phase: 'validation', tool: 'farm.list', tool_call_id: 'tc_req-live_1', status: 'accepted', arguments: { limit: 10, offset: 0 } },
    { event_id: `${reqId}:ev:3`, request_id: reqId, step: 1, phase: 'execution', tool: 'farm.list', tool_call_id: 'tc_req-live_1', status: 'returned', duration_ms: 283.4 },
    { event_id: `${reqId}:ev:4`, request_id: reqId, step: 1, phase: 'evidence', tool: 'farm.list', tool_call_id: 'tc_req-live_1', evidence_id: 'e1', status: 'success', record_count: 1 },
  ];
  trace = reconcileTraceSnapshot(trace, snapshot, reqId);
  trace = reconcileTraceSnapshot(trace, snapshot, reqId);

  partitioned = partitionTraceForDisplay(trace);
  assert.equal(partitioned.mcpExecutions.length, 1);
  assert.equal(partitioned.mcpExecutions[0].tool_call_id, 'tc_req-live_1');
  assert.equal(partitioned.mcpExecutions[0].duration_ms, 283.4);
  assert.notEqual(partitioned.mcpExecutions[0].status, 'running');
  assert.equal(partitioned.orchestrationPhases.length, 4);
});

test('Two distinct tool_call_ids remain two separate execution rows even for the same tool', () => {
  const reqId = 'req-paged-01';
  let trace = [];
  trace = upsertTraceEvent(
    trace,
    {
      request_id: reqId,
      tool_call_id: 'tc_page_1',
      tool: 'farm.list',
      arguments: { limit: 2, offset: 0 },
      status: 'success',
      duration_ms: 110,
    },
    reqId
  );
  trace = upsertTraceEvent(
    trace,
    {
      request_id: reqId,
      tool_call_id: 'tc_page_2',
      tool: 'farm.list',
      arguments: { limit: 2, offset: 2 },
      status: 'success',
      duration_ms: 95,
    },
    reqId
  );

  const { mcpExecutions } = partitionTraceForDisplay(trace);
  assert.equal(mcpExecutions.length, 2);
  assert.equal(mcpExecutions[0].tool_call_id, 'tc_page_1');
  assert.equal(mcpExecutions[1].tool_call_id, 'tc_page_2');
});

test('Two chat turns never mix trace events or snapshots across request_ids', () => {
  const turn1Req = 'req-turn-1';
  const turn2Req = 'req-turn-2';

  const turn1Trace = upsertTraceEvent(
    [],
    { request_id: turn1Req, tool_call_id: 'tc_t1_1', tool: 'farm.list', status: 'success', duration_ms: 150 },
    turn1Req
  );

  // Turn 2 starts empty; a late event and snapshot item from Turn 1 must be rejected
  let turn2Trace = [];
  turn2Trace = upsertTraceEvent(
    turn2Trace,
    { request_id: turn1Req, tool_call_id: 'tc_t1_1', tool: 'farm.list', status: 'success', duration_ms: 150 },
    turn2Req
  );
  turn2Trace = reconcileTraceSnapshot(
    turn2Trace,
    [
      { request_id: turn1Req, phase: 'execution', tool_call_id: 'tc_t1_1', tool: 'farm.list', duration_ms: 150 },
      { request_id: turn2Req, phase: 'execution', tool_call_id: 'tc_t2_1', tool: 'weather.get_current', duration_ms: 320 },
    ],
    turn2Req
  );

  const p1 = partitionTraceForDisplay(turn1Trace);
  const p2 = partitionTraceForDisplay(turn2Trace);
  assert.equal(p1.mcpExecutions.length, 1);
  assert.equal(p1.mcpExecutions[0].tool, 'farm.list');
  assert.equal(p2.mcpExecutions.length, 1);
  assert.equal(p2.mcpExecutions[0].tool, 'weather.get_current');
});

test('Duration extraction and formatting distinguish missing, genuine 0ms, sub-ms, ms, and >=15s seconds', () => {
  // 1. Missing duration -> null -> running vs unavailable
  assert.equal(extractDurationMs({ tool: 'farm.list', status: 'running' }), null);
  assert.equal(formatDurationMs(null, 'running'), 'Đang xử lý');
  assert.equal(formatDurationMs(null, 'success'), 'Chưa có dữ liệu');
  assert.equal(formatDurationMs(undefined, 'success'), 'Chưa có dữ liệu');

  // 2. Genuine 0ms -> 0 -> '0ms'
  assert.equal(extractDurationMs({ tool: 'farm.list', duration_ms: 0 }), 0);
  assert.equal(extractDurationMs({ tool: 'farm.list', duration: 0 }), 0);
  assert.equal(formatDurationMs(0, 'success'), '0ms');

  // 3. Sub-millisecond and standard positive durations
  assert.equal(formatDurationMs(0.42, 'success'), '0.42ms');
  assert.equal(extractDurationMs({ tool: 'farm.list', latency_ms: 283 }), 283);
  assert.equal(formatDurationMs(283, 'success'), '283ms');
  assert.equal(formatDurationMs(1540, 'success'), '1.54s');

  // 4. Seconds conversion >= 15s (regression check against old `< 15` threshold bug)
  const slowSec = extractDurationMs({ tool: 'knowledge.search', duration: 18.5 });
  assert.equal(slowSec, 18500);
  assert.equal(formatDurationMs(slowSec, 'success'), '18.50s');
});

test('model_request/model, registry, and handler spans merge cleanly and never stay stuck in Đang xử lý on completion or timeout', () => {
  const reqId = 'req-pump-01';
  const traceCompleted = [
    { event_id: `${reqId}:ev:1`, request_id: reqId, step: 1, phase: 'retrieval', candidates: ['pump.get_history'], duration_ms: 18.4 },
    { event_id: `${reqId}:ev:2`, request_id: reqId, step: 1, phase: 'model_request', model_call_id: `${reqId}:qwen:1`, status: 'started' },
    { event_id: `${reqId}:ev:3`, request_id: reqId, step: 1, phase: 'model', model_call_id: `${reqId}:qwen:1`, transport: 'stream', completed: true, duration_ms: 3420.5, ttft_ms: 812.1 },
    { event_id: `${reqId}:ev:4`, request_id: reqId, step: 1, phase: 'validation', tool: 'pump.get_history', tool_call_id: 'tc_pump_1', status: 'accepted_after_selection', arguments: { days: 30 } },
    { event_id: `${reqId}:ev:5`, request_id: reqId, step: 1, phase: 'registry', tool: 'pump.get_history', tool_call_id: 'tc_pump_1', execution_id: 'exec-01', status: 'started' },
    { event_id: `${reqId}:ev:6`, request_id: reqId, step: 1, phase: 'handler', tool: 'pump.get_history', tool_call_id: 'tc_pump_1', span_id: 'hdl_01', status: 'started' },
    { event_id: `${reqId}:ev:7`, request_id: reqId, step: 1, phase: 'telemetry', tool: 'pump.get_history', tool_call_id: 'tc_pump_1', status: 'OK', sample_count: 8, record_count: 2, query_count: 3, duration_ms: 4120.2 },
    { event_id: `${reqId}:ev:8`, request_id: reqId, step: 1, phase: 'handler', tool: 'pump.get_history', tool_call_id: 'tc_pump_1', span_id: 'hdl_01', status: 'completed', query_count: 2, duration_ms: 4165.0 },
    { event_id: `${reqId}:ev:9`, request_id: reqId, step: 1, phase: 'registry', tool: 'pump.get_history', tool_call_id: 'tc_pump_1', execution_id: 'exec-01', status: 'SUCCESS', duration_ms: 4178.4 },
    { event_id: `${reqId}:ev:10`, request_id: reqId, step: 1, phase: 'execution', tool: 'pump.get_history', tool_call_id: 'tc_pump_1', status: 'returned', duration_ms: 4180.1 },
    {
      event_id: `${reqId}:ev:11`,
      request_id: reqId,
      step: 1,
      phase: 'evidence',
      tool: 'pump.get_history',
      tool_call_id: 'tc_pump_1',
      evidence_id: 'e1',
      status: 'success',
      record_count: 2,
      pagination_exhausted: true,
      query_complete: true,
      data_coverage_complete: false,
      warnings: ['TELEMETRY_GAPS_NO_INFERRED_TRANSITIONS'],
    },
    {
      event_id: `${reqId}:ev:12`,
      request_id: reqId,
      step: 1,
      phase: 'decision',
      action: 'answer',
      tool: 'pump.get_history',
      reason: 'GOAL_SATISFIED_AFTER_RESUMED_EXECUTION',
      stop_decision: 'complete_from_verified_tool_result',
      coverage: { r1: ['e1'] },
      data_coverage_complete: false,
    },
    { event_id: `${reqId}:ev:13`, request_id: reqId, step: 1, phase: 'response', stop_reason: 'ANSWER', turn_duration_ms: 7620.0 },
  ];

  const reconciled = reconcileTraceSnapshot([], traceCompleted, reqId);
  const { mcpExecutions, orchestrationPhases } = partitionTraceForDisplay(reconciled);

  // Business MCP execution count is strictly 1 (sub-spans registry/handler/telemetry are NOT counted as extra MCP calls)
  assert.equal(mcpExecutions.length, 1);
  assert.equal(mcpExecutions[0].tool, 'pump.get_history');

  // Zero phases remain stuck in 'running' / 'Đang xử lý'
  for (const p of orchestrationPhases) {
    assert.notEqual(p.status, 'running');
    assert.notEqual(p.statusLabel, 'Đang xử lý');
    assert.notEqual(p.durationText, 'Đang xử lý');
  }

  // Evidence detail separates query pagination exhaustion from telemetry gap limitations (never says "Đủ dữ liệu")
  const evPhase = orchestrationPhases.find((p) => p.phase === 'evidence');
  assert.match(evPhase.detail, /Đã đọc hết các trang kết quả/);
  assert.match(evPhase.detail, /Nguồn dữ liệu có khoảng trống/);
  assert.doesNotMatch(evPhase.detail, /Đủ dữ liệu/);

  // Timeout scenario: dangling started model_request or handler span is closed out on TIMEOUT
  const reqTimeout = 'req-timeout-01';
  const traceTimedOut = [
    { event_id: `${reqTimeout}:ev:1`, request_id: reqTimeout, step: 2, phase: 'model_request', model_call_id: `${reqTimeout}:qwen:2`, status: 'started' },
    { event_id: `${reqTimeout}:ev:2`, request_id: reqTimeout, step: 2, phase: 'model', model_call_id: `${reqTimeout}:qwen:2`, transport: 'stream', completed: false, duration_ms: 150012.4 },
    { event_id: `${reqTimeout}:ev:3`, request_id: reqTimeout, step: 2, phase: 'handler', tool: 'weather.get_current', span_id: 'hdl_dangling', status: 'started' },
    { event_id: `${reqTimeout}:ev:4`, request_id: reqTimeout, step: 2, phase: 'timeout', stage: 'decision', duration_ms: 150020.0 },
    { event_id: `${reqTimeout}:ev:5`, request_id: reqTimeout, step: 2, phase: 'response', stop_reason: 'TIMEOUT', turn_duration_ms: 154200.0 },
  ];
  const timeoutPartitioned = partitionTraceForDisplay(reconcileTraceSnapshot([], traceTimedOut, reqTimeout));
  for (const p of timeoutPartitioned.orchestrationPhases) {
    assert.notEqual(p.status, 'running');
    assert.notEqual(p.statusLabel, 'Đang xử lý');
    assert.notEqual(p.durationText, 'Đang xử lý');
  }
  const modelTimeoutPhase = timeoutPartitioned.orchestrationPhases.find((p) => p.phase === 'model');
  assert.equal(modelTimeoutPhase.status, 'error');
  assert.equal(modelTimeoutPhase.statusLabel, 'Quá thời gian');
});

test('cancelled execution closes its row without reporting success',()=>{
 const display=partitionTraceForDisplay([{phase:'execution',tool:'knowledge.search',tool_call_id:'tc-timeout',status:'cancelled',duration_ms:30}]);
 assert.equal(display.mcpExecutions.length,1);
 assert.equal(isErrorStatus(display.mcpExecutions[0]),true);

});
