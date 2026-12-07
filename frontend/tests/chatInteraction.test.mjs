import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mergeInteraction, publicDebug, interactionRequest } from '../src/lib/chatInteraction.js';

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
