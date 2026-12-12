import test from 'node:test';
import assert from 'node:assert/strict';
import { deviceMetadataForSave, deviceControlProfile } from '../src/lib/deviceControlConfig.js';

test('server profile hydrates after reopen and explicit removal keeps unrelated metadata', () => {
  const saved={custom:0,pump_control:{profile:'stm32_pump_boolean_v1',rpc_method:'setValue',channel_id:'pump',supports_timed_control:false}};
  assert.equal(deviceControlProfile(saved),'stm32_pump_boolean_v1');
  const off=deviceMetadataForSave(saved,{},'none');
  assert.equal(off.pump_control,null);assert.equal(off.custom,0);
  assert.equal(deviceControlProfile(off),'keep');
});

test('ordinary device edit preserves pump channels, control binding and unrelated metadata', () => {
  const original = {pump_control:{rpc_method:'set_coil',channel_id:'pump',coil_name:'relay_2'},pump_channels:[{id:'pump',keys:['pump']}],custom:'keep'};
  const saved = deviceMetadataForSave(original,{protocol:'MQTT'});
  assert.deepEqual(saved.pump_control,original.pump_control);
  assert.deepEqual(saved.pump_channels,original.pump_channels);
  assert.equal(saved.custom,'keep');
  assert.equal(original.protocol,undefined);
});

test('verified profile selection sends profile only and cannot declare arbitrary RPC or timed support', () => {
  const saved = deviceMetadataForSave({custom:'keep'}, {}, 'stm32_pump_boolean_v1');
  assert.deepEqual(saved.pump_control,{profile:'stm32_pump_boolean_v1'});
  assert.equal(saved.custom,'keep');
});
