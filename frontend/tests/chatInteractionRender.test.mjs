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
