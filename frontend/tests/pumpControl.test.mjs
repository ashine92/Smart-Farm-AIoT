import test from 'node:test';
import assert from 'node:assert/strict';
import {requestPumpControl} from '../src/lib/pumpControl.js';
test('Pending server response requires a second explicit human action; frozen target/session survives',async()=>{
  const calls=[];let approve;
  const api={post:async(url,payload)=>{calls.push({url,payload});return calls.length===1?{data:{status:'pending_confirmation',action_id:'opaque-fixture',session_id:'session-fixture',confirmation_details:{device_name:'SIMULATED A'}}}:{data:{status:'transport_accepted',acknowledged:true,observed:null}};}};
  const payload={enabled:true,device_id:'A'};
  const task=requestPumpControl(api,payload,()=>new Promise(resolve=>{approve=resolve;}));
  await new Promise(resolve=>setImmediate(resolve));assert.equal(calls.length,1);
  payload.device_id='B';approve(true);const result=await task;
  assert.equal(calls[1].payload.device_id,'A');assert.equal(calls[1].payload.session_id,'session-fixture');
  assert.equal(result.observed,null);assert.equal(result.acknowledged,true);
});
test('Reject only declines the original action; no confirmed control request',async()=>{
  const calls=[];const api={post:async(url,payload)=>{calls.push({url,payload});return {status:'pending_confirmation',action_id:'fixture',session_id:'s'};}};
  const result=await requestPumpControl(api,{enabled:true,device_id:'A'},()=>false);
  assert.equal(result.status,'declined');assert.deepEqual(calls.map(c=>c.url),['/devices/pump','/devices/pump/decline']);
});
test('Network/error responses are not retried or rendered as success',async()=>{
  let calls=0;const api={post:async()=>{calls++;throw new Error('SIMULATED outage');}};
  await assert.rejects(requestPumpControl(api,{enabled:true}),/outage/);assert.equal(calls,1);
  await assert.rejects(requestPumpControl({post:async()=>({status:'error',message:'BLOCKED'})},{enabled:true}),/BLOCKED/);
});
test('Dashboard 1-click direct mode completes server handshake in one click without popup',async()=>{
  const calls=[];
  const api={post:async(url,payload)=>{calls.push({url,payload});return calls.length===1?{data:{status:'pending_confirmation',action_id:'act-1',session_id:'dash-1'}}:{data:{status:'transport_accepted',acknowledged:true,observed:null}};}};
  const res=await requestPumpControl(api,{enabled:true,device_id:'dev-1',session_id:'dash-1'},()=>true);
  assert.equal(calls.length,2);
  assert.equal(calls[1].payload.action_id,'act-1');
  assert.equal(res.acknowledged,true);
  assert.equal(res.requested_action,'on');
});
