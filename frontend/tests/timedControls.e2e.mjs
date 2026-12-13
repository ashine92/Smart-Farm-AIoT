import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {createInterface} from 'node:readline';
import {mkdir,writeFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
const worker=spawn('docker',['exec','-i','smartfarm-backend','python','-m','scripts.pump_cycle_web_simulator'],{stdio:['pipe','pipe','ignore']});
const pending=new Map();let next=0;
createInterface({input:worker.stdout}).on('line',line=>{const msg=JSON.parse(line);const done=pending.get(msg.id);pending.delete(msg.id);done?.(msg);});
const rpc=async payload=>{
 const id=++next;const response=new Promise(resolve=>pending.set(id,resolve));worker.stdin.write(JSON.stringify({id,...payload})+'\n');
 const result=await response;assert.ok(!result.error,result.error);return result.result;
};
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE);
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH});
const out=new URL('../../backend/reports/timed-controls-web/',import.meta.url);await mkdir(out,{recursive:true});
const results=[];
try {
 const context=await browser.newContext();
 await context.route('https://**/*',route=>route.abort());
 await context.route('**/api/v1/**',route=>route.abort());
 await context.route('**/api/v1/devices/pump/cycles?**',async route=>{
  const data=await rpc({op:'status'});await route.fulfill({contentType:'application/json',body:JSON.stringify({data:data.cycles})});
 });
 await context.route('**/fixture/cycle',async route=>{
  const body=route.request().postDataJSON();const result=await rpc({op:'create',...body});
  await route.fulfill({contentType:'application/json',body:JSON.stringify(result)});
 });
 await context.route('**/__timed-controls',route=>route.fulfill({contentType:'text/html',body:`<html><meta charset="utf-8"><div id="root"></div><script type="module">import RefreshRuntime from '/@react-refresh';RefreshRuntime.injectIntoGlobalHook(window);window.$RefreshReg$=()=>{};window.$RefreshSig$=()=>type=>type;window.__vite_plugin_react_preamble_installed__=true;</script><script type="module" src="/tests/fixtures/TimedControlsProbe.jsx"></script></html>`}));
 let page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:3015/__timed-controls',{waitUntil:'domcontentloaded'});
 await page.getByPlaceholder(/Ví dụ: database/).fill('farm');
 await page.getByRole('button',{name:'Chọn các công cụ Internal'}).click();
 assert.equal(await page.getByLabel('Công cụ đã chọn').innerText(),'["farm.get","device.control"]');
 const duration=page.getByLabel('Thời lượng bơm (giây)');await duration.fill('1');
 await page.getByRole('button',{name:'Tạo bản xác nhận mới'}).click();
 assert.equal((await rpc({op:'status'})).events.length,0,'preview cannot send RPC');
 await page.getByRole('button',{name:'Xác nhận',exact:true}).click();
 await page.locator('[data-action-status="EXECUTED"]').waitFor();
 assert.equal((await rpc({op:'status'})).events[0].params,true);
 await page.close(); // the Python backend, rather than this page, owns the timer
 await new Promise(resolve=>setTimeout(resolve,1800));
 let state=await rpc({op:'status'});assert.deepEqual(state.events.map(e=>e.params),[true,false]);
 page=await context.newPage();await page.goto('http://127.0.0.1:3015/__timed-controls',{waitUntil:'domcontentloaded'});
 await page.locator('[data-cycle-status="COMPLETED"]').first().waitFor();
 await page.getByLabel('Hành động bơm').selectOption('off');await page.getByLabel('Thời lượng bơm (giây)').fill('1');
 await page.getByRole('button',{name:'Tạo bản xác nhận mới'}).click();
 await page.getByText(/Xác nhận cả hai lệnh: Tắt trước, sau 1 giây backend gửi Bật lại/).waitFor();
 await page.getByRole('button',{name:'Xác nhận',exact:true}).click();
 await page.locator('[data-action-status="EXECUTED"]').waitFor();
 await new Promise(resolve=>setTimeout(resolve,1800));state=await rpc({op:'status'});
 assert.deepEqual(state.events.map(e=>e.params),[true,false,false,true]);
 await page.reload();await page.locator('[data-cycle-status="COMPLETED"]').nth(1).waitFor();
 for(const width of [1440,390]){await page.setViewportSize({width,height:1000});await page.screenshot({path:fileURLToPath(new URL('cycles-'+width+'.png',out)),fullPage:true});}
 assert.deepEqual(errors,[]);results.push({internal_selection_excludes_external:true,preview_sends_no_rpc:true,closed_page_timer_survives:true,on_then_off:true,off_then_on:true,history_restores_after_reload:true,events:state.events,cycles:state.cycles});
 await writeFile(new URL('results.json',out),JSON.stringify({scope:'Actual React components + real Python pump timer/SQLite ledger; simulated RPC only; no live hardware',results},null,2));
 console.log(JSON.stringify(results));
} finally {await browser.close();worker.stdin.end();}
