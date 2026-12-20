import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { mkdtemp, writeFile, unlink, rmdir } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { rolldown } from 'rolldown';

// Use the project's existing bundler and actual React renderer; no dependency
// or copy of the component's rendering implementation is added for tests.
const entry = fileURLToPath(new URL('./__interaction-render.jsx', import.meta.url)).replaceAll('\\','/');
const component = fileURLToPath(new URL('../src/components/ChatInteractionCard.jsx', import.meta.url));
const source = `import React from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import Card from ${JSON.stringify(component)};
export const render = (interaction, busy=false) => renderToStaticMarkup(React.createElement(Card,{interaction,busy,onSubmit:()=>{}}));`;
const bundle = await rolldown({ input: entry, platform:'node', plugins:[{
  name:'test-render-entry', resolveId(id) { if(id.replaceAll('\\','/') === entry) return entry; },
  load(id) { if(id.replaceAll('\\','/') === entry) return source; },
}] });
const { output } = await bundle.generate({format:'esm'});
const directory = await mkdtemp(join(tmpdir(),'farm-interaction-render-'));
const compiled = join(directory,'render.mjs');
await writeFile(compiled,output[0].code);
const { render } = await import(pathToFileURL(compiled).href);

test('Pump payload preserves backend preview duration without inventing auto-stop',()=>{
  // 2026-12-21: the reversal is described only when the backend reports a timed control (verified mapping).
  const html=render({kind:'approval',tool_name:'device.control',pump_action:'on',duration_minutes:5/60,backend_timed_control:true,reversal_action:'off',status:'PENDING',title:'Bật bơm',action_id:'p'});
  assert.match(html,/Xác nhận gửi lệnh Bật/);assert.match(html,/5 giây/);
  assert.doesNotMatch(html,/Hành động bơm|Thời lượng bơm \(giây\)|Tạo bản xác nhận mới/);
  assert.match(html,/Xác nhận/);
  assert.match(html,/Xác nhận cả hai lệnh/);
  assert.match(html,/Lệnh bật lại vẫn phải qua kiểm tra an toàn và quyền hiện tại/);
  assert.doesNotMatch(html,/role="timer"/);
  const advisory=render({kind:'approval',tool_name:'device.control',pump_action:'on',duration_minutes:15,status:'PENDING',title:'Bật bơm',action_id:'p-adv'});
  assert.match(advisory,/Thời lượng tham khảo — không phải bộ hẹn giờ, bơm không tự tắt: 15 phút/);
  assert.match(advisory,/hệ thống không hẹn giờ tự tắt/);
  assert.doesNotMatch(advisory,/Xác nhận cả hai lệnh|lệnh đảo/);
  const unspecified=render({kind:'approval',tool_name:'device.control',pump_action:'on',status:'PENDING',title:'Bật bơm',action_id:'p-empty'});
  assert.doesNotMatch(unspecified,/Thời lượng:|role="timer"/);
  const accepted=render({kind:'approval',tool_name:'device.control',pump_action:'on',status:'EXECUTED',title:'Bật bơm',duration_minutes:5/60,rpc_accepted_at:new Date().toISOString()});
  assert.match(accepted,/5 giây/);assert.match(accepted,/RPC đã tiếp nhận/);assert.doesNotMatch(accepted,/Đã thực thi/);
});
await unlink(compiled);
await rmdir(directory);
await bundle.close();

test('Selection renders choices and preserves read action label', () => {
  const html = render({kind:'selection',status:'PENDING',title:'Chọn bơm',confirm_label:'Xem lịch sử',choices:[{id:'pump-a',label:'Bơm A'}]});
  assert.match(html,/Chọn đối tượng/);
  assert.match(html,/pump-a/);
  assert.match(html,/Xem lịch sử/);
  assert.doesNotMatch(html,/Chỉ tiếp tục sau khi bạn xác nhận/);
});

test('Approval renders zero GPS, duration and processing state', () => {
  const html = render({kind:'approval',status:'PENDING',title:'Cập nhật GPS',current_coordinates:{latitude:0,longitude:0},
    proposed_coordinates:{latitude:0,longitude:106},duration_minutes:5},true);
  assert.match(html,/Vĩ độ 0, kinh độ 0/);
  assert.match(html,/5 phút/);
  assert.match(html,/Đang xử lý/);
  assert.match(html,/disabled/);
});

test('Expired and consumed cards cannot offer execution buttons', () => {
  for (const state of [{status:'EXECUTED'}, {status:'DECLINED'}, {status:'PENDING',expires_at:'2000-01-01T00:00:00Z'}]) {
    const html = render({kind:'approval',title:'Bật bơm',...state});
    assert.doesNotMatch(html,/<button/);
  }
});

test('approved/unknown/cancelled states never claim successful execution or offer another submit', () => {
  const approved = render({ action_id: 'a', kind: 'approval', title: 'GPS', status: 'APPROVED' });
  assert.match(approved, /Đã phê duyệt, chưa xác minh thực thi/);
  assert.doesNotMatch(approved, /<button|Đã thực thi thành công/);
  for (const status of ['UNKNOWN', 'CANCELLED', 'FAILED', 'EXECUTING']) {
    const html = render({ action_id: 'a', kind: 'approval', title: 'GPS', status });
    assert.doesNotMatch(html, /<button/);
    assert.match(html, new RegExp(`data-action-status="${status}"`));
  }
});
