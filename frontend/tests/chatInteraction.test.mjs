import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mergeInteraction, publicDebug, interactionRequest, bindInteraction, ownsInteraction,
  messageInteractions, updateInteractionMessage, responseInteractionStatus, ensureMessageIds } from '../src/lib/chatInteraction.js';

test('numeric irrigation input uses bound selection transport and retains its field',()=>{
  const item={kind:'input',tool_name:'irrigation.analyze_need',field:'flow_rate_m3_h',unit:'m³/giờ',action_id:'input-a',session_id:'s',status:'PENDING'};
  assert.equal(mergeInteraction([],item).length,1);
  assert.equal(mergeInteraction([],item)[0].field,'flow_rate_m3_h');
  const request=interactionRequest(item,'confirm','3.5','other-session','farm-a');
  assert.equal(request.url,'/api/v1/chat/actions/select');
  assert.deepEqual(request.body,{action_id:'input-a',session_id:'s',selected_farm_id:'farm-a',choice_id:'3.5'});
  assert.equal(request.body.field,undefined);
  assert.equal(interactionRequest(item,'reject',null,'s').url,'/api/v1/chat/actions/reject');
});

test('Pump requests match strict backend schemas and keep server-owned arguments frozen',()=>{
  const item={kind:'approval',tool_name:'device.control',action_id:'old',session_id:'s'};
  assert.throws(()=>interactionRequest(item,'preview',{pump_action:'on',duration_seconds:5},'s','farm'));
  const request=interactionRequest({...item,kind:'selection'},'confirm',{choice_id:'pump-a',pump_action:'off',duration_seconds:null},'s','farm');
  assert.equal(request.url,'/api/v1/chat/actions/select');
  assert.deepEqual(request.body,{action_id:'old',session_id:'s',selected_farm_id:'farm',choice_id:'pump-a'});
  const confirm=interactionRequest({...item,action_id:'new'},'confirm','', 's','farm');
  assert.equal(confirm.body.pump_action,undefined);
  assert.equal(confirm.body.action_id,'new');
});

test('resume keeps presentation trace on owner A, isolates B and ignores late final replay',()=>{
  const item={action_id:'select-a',session_id:'s',request_id:'a',kind:'selection'};
  const initial=[{id:'ma',requestId:'a',content:'Chọn farm',trace:[{phase:'response',event_id:'a-paused',request_id:'a',status:'paused'}]},
    {id:'mb',requestId:'b',content:'Đang xử lý B',isProcessing:true}];
  const trace=[...initial[0].trace,{phase:'response',event_id:'a-final',request_id:'a',status:'success',stop_reason:'ANSWER',presentation:{schema_version:1,blocks:[]}}];
  const payload={message:'Kết quả A',trace,metrics:{stop_reason:'ANSWER',interaction_pending:false}};
  const next=updateInteractionMessage(initial,item,payload,'s');
  assert.deepEqual(next[0].interactionResults[0].trace,trace);
  assert.equal(next[0].trace.at(-1).event_id,'a-final');assert.deepEqual(next[1],initial[1]);
  const late=updateInteractionMessage(next,item,{...payload,trace:[{...trace[0],status:'error',stop_reason:'TIMEOUT'}]},'s');
  assert.deepEqual(late[0].trace,next[0].trace);
});

test('Conflict responses retain authoritative expiry or ongoing execution', () => {
  for (const status of ['EXPIRED', 'EXECUTING', 'CONSUMED', 'APPROVED']) {
    assert.equal(responseInteractionStatus({ok:false,status:409}, {action:{status}}), status);
  }
});

test('Backend interaction updates are keyed by action; read selection uses select endpoint', () => {
  const item = { kind:'selection', action_id:'opaque', status:'PENDING' };
  assert.equal(mergeInteraction([item], {...item,status:'EXECUTED'}).length,1);
  assert.equal(mergeInteraction([{...item,status:'EXECUTED'}],item)[0].status,'EXECUTED');
  assert.equal(mergeInteraction([], {kind:'text',action_id:'x'}).length,0);
  const request=interactionRequest(item,'confirm','real-device-id','session','farm');
  assert.equal(request.url,'/api/v1/chat/actions/select');
  assert.deepEqual(request.body,{action_id:'opaque',choice_id:'real-device-id',session_id:'session',selected_farm_id:'farm'});
  assert.equal(interactionRequest({...item,kind:'approval'},'reject',null,'session').url,'/api/v1/chat/actions/reject');
});

test('Console diagnostics exclude tokens, images and raw arguments', () => {
  assert.deepEqual(publicDebug({error_code:'MISSING_CRITICAL_SENSOR_DATA',request_id:'request',token:'secret',action_id:'secret',arguments:{password:'secret'},image_data:'secret'}),{error_code:'MISSING_CRITICAL_SENSOR_DATA',request_id:'request'});
});

const owner = { session_id: 's1', request_id: 'turn-a', assistant_message_id: 'ma' };
const actionA = { ...owner, kind: 'approval', action_id: 'a', status: 'PENDING', proposed_coordinates: { latitude: 0, longitude: 106 } };
const messages = [{ id: 'user-a', role: 'user' }, { id: 'ma', requestId: 'turn-a', sessionId: 's1', role: 'assistant', content: 'A' },
  { id: 'user-b', role: 'user' }, { id: 'mb', requestId: 'turn-b', sessionId: 's1', role: 'assistant', content: 'B', trace: ['trace B'] }];

test('updates retain action order and frozen ownership/parameters', () => {
  const actionB = { ...actionA, request_id: 'turn-b', assistant_message_id: 'mb', action_id: 'b' };
  const updated = mergeInteraction([actionA, actionB], { ...actionA, status: 'EXECUTED', proposed_coordinates: { latitude: 99 } });
  assert.deepEqual(updated.map(item => item.action_id), ['a', 'b']);
  assert.deepEqual(updated[0].proposed_coordinates, actionA.proposed_coordinates);
  assert.equal(mergeInteraction(updated, { ...actionA, status: 'PENDING' }), updated);
  assert.equal(mergeInteraction(updated, { ...actionA, request_id: 'turn-b', status: 'FAILED' }), updated);
});

test('late approval A updates A only after B exists; repeated responses do not append messages/results', () => {
  let updated = updateInteractionMessage(messages, actionA, { message: 'Kết quả A' }, 's1');
  updated = updateInteractionMessage(updated, actionA, { message: 'Kết quả A' }, 's1');
  assert.deepEqual(updated.map(message => message.id), messages.map(message => message.id));
  assert.equal(updated[1].interactionResults.length, 1);
  assert.equal(updated[3], messages[3]);
  assert.equal(updated[1].content, 'A');
  assert.equal(updated[1].interactionResults[0].message, 'Kết quả A');
});

test('foreign sessions/actions cannot attach to latest message', () => {
  assert.equal(ownsInteraction(messages[3], actionA, 's1'), false);
  assert.equal(ownsInteraction(messages[1], actionA, 's2'), false);
  assert.deepEqual(updateInteractionMessage(messages, actionA, { message: 'late A' }, 's2'), messages);
  assert.equal(messageInteractions(messages[1], [actionA], 's1').length, 1);
  assert.equal(messageInteractions(messages[3], [actionA], 's1').length, 0);
  assert.equal(messageInteractions(messages[1], [{ ...actionA, request_id: undefined, assistant_message_id: undefined }], 's1').length, 0);
});

test('restored metadata and duplicate snapshots reconcile without losing final state', () => {
  const message = { ...messages[1], metrics: { interactions: [{ ...actionA, status: 'EXECUTED' }],
    continuations: [{ action_id: 'a', message: 'Kết quả A' }] } };
  assert.equal(messageInteractions(message, [actionA, actionA], 's1').length, 1);
  assert.equal(messageInteractions(message, [actionA], 's1')[0].status, 'EXECUTED');
  const restored = updateInteractionMessage([message], actionA, { message: 'Kết quả A' }, 's1');
  assert.equal(restored[0].interactionResults.length, 1);
});

test('approval receipt does not imply execution; errors retain authoritative status', () => {
  assert.equal(responseInteractionStatus({ ok: true }, { status: 'APPROVED' }), 'APPROVED');
  assert.equal(responseInteractionStatus({ ok: true }, { message: 'accepted' }), 'UNKNOWN');
  assert.equal(responseInteractionStatus({ ok: false, status: 409 }, { action: { status: 'EXECUTED' } }), 'EXECUTED');
  assert.equal(responseInteractionStatus({ ok: false, status: 503 }, {}), 'UNKNOWN');
  assert.equal(responseInteractionStatus({ ok: false, status: 410 }, {}), 'EXPIRED');
});

test('child selection/approval inherits identity, not parent coordinates or choices', () => {
  const child = bindInteraction({ kind: 'approval', action_id: 'next' }, { ...actionA, choices: ['old'] });
  assert.equal(child.request_id, 'turn-a');
  assert.equal(child.assistant_message_id, 'ma');
  assert.equal(child.proposed_coordinates, undefined);
  assert.equal(child.choices, undefined);
});

test('message keys are created once and survive updates', () => {
  const first = ensureMessageIds([{ role: 'assistant', content: 'A' }, { role: 'assistant', content: 'B' }]);
  assert.notEqual(first[0].id, first[1].id);
  assert.equal(ensureMessageIds([{ ...first[0], content: 'updated' }])[0].id, first[0].id);
});

test('terminal finalized continuation cannot be overwritten by a late contradictory timeout payload', () => {
  let updated = updateInteractionMessage(
    messages,
    actionA,
    {
      message: '### Lịch sử trạng thái bơm\n\nKết quả hoàn tất.',
      metrics: { interaction_pending: false, stop_reason: 'ANSWER' },
    },
    's1'
  );
  assert.equal(updated[1].isFinalized, true);
  assert.equal(updated[1].terminalStopReason, 'ANSWER');
  assert.equal(updated[1].interactionResults[0].finalized, true);

  // Late stale timeout payload for the same action must not overwrite the finalized ANSWER message
  updated = updateInteractionMessage(
    updated,
    actionA,
    {
      message: 'Đã hết thời gian xử lý. Phần chưa hoàn thành: ...',
      metrics: { interaction_pending: false, stop_reason: 'TIMEOUT' },
    },
    's1'
  );
  assert.equal(updated[1].interactionResults[0].message, '### Lịch sử trạng thái bơm\n\nKết quả hoàn tất.');
  assert.equal(updated[1].interactionResults[0].stop_reason, 'ANSWER');
});

test('selection request omits selected_farm_id when ALL or when selecting farm_id itself', () => {
  const stationSelect = { kind: 'selection', tool_name: 'pump.get_history', field: 'device_id', action_id: 'sel-dev', session_id: 'sess-1' };
  const reqAll = interactionRequest(stationSelect, 'confirm', 'dev-uuid-1', 'sess-1', 'ALL');
  assert.equal(reqAll.url, '/api/v1/chat/actions/select');
  assert.deepEqual(reqAll.body, { action_id: 'sel-dev', session_id: 'sess-1', choice_id: 'dev-uuid-1' });
  assert.equal('selected_farm_id' in reqAll.body, false);

  const farmSelect = { kind: 'selection', tool_name: 'pump.get_history', field: 'farm_id', action_id: 'sel-farm', session_id: 'sess-1' };
  const reqFarm = interactionRequest(farmSelect, 'confirm', 'farm-b', 'sess-1', 'farm-a');
  assert.deepEqual(reqFarm.body, { action_id: 'sel-farm', session_id: 'sess-1', choice_id: 'farm-b' });
  assert.equal('selected_farm_id' in reqFarm.body, false);
});

