import assert from 'node:assert/strict';
import { mkdir } from 'node:fs/promises';
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH});
const base=process.env.TEST_BASE_URL || 'http://127.0.0.1:3001';
const dir=new URL('../../backend/reports/pump-mapping-ui/',import.meta.url);
await mkdir(dir,{recursive:true});
const trace=[
 {phase:'validation',tool:'device.control',status:'capability_accepted'},
 {phase:'validation',tool:'device.control',status:'schema_accepted'},
 {phase:'validation',status:'blocked',error_code:'CONTROL_MAPPING_MISSING',reason:'CONTROL_MAPPING_MISSING',message:'Chưa cấu hình đích RPC. Quản trị viên mở Quản lý thiết bị.'},
 {phase:'response',stop_reason:'TARGET_BLOCKED'},
].map((e,i)=>({...e,request_id:'ui-mapping',event_id:`map:${i}`}));
try {
 for(const viewport of [{width:1440,height:1000},{width:390,height:844}]) {
  const page=await browser.newPage({viewport});const errors=[];let posts=0;
  page.on('pageerror',e=>{errors.push(e.message);console.error('UI ERROR',e.message);});
  page.on('requestfailed',r=>console.error('UI REQUEST FAILED',new URL(r.url()).pathname));
  await page.route('**/api/v1/**',async route=>{if(route.request().method()==='POST')posts++;await route.abort();});
  await page.route('**/__mapping-probe*',route=>route.fulfill({contentType:'text/html; charset=utf-8',body:`<html><head><meta charset="utf-8"></head><body><div id="root"></div><script type="module">import RefreshRuntime from '/@react-refresh';RefreshRuntime.injectIntoGlobalHook(window);window.$RefreshReg$=()=>{};window.$RefreshSig$=()=>type=>type;window.__vite_plugin_react_preamble_installed__=true;</script><script type="module">
import React from '/node_modules/.vite/deps/react.js';
import ReactDOM from '/node_modules/.vite/deps/react-dom_client.js';
import DeviceFormModal from '/src/components/ui/DeviceFormModal.jsx';
import {OrchestrationPhaseLedger} from '/src/components/ExecutionContextPanel.jsx';
import {partitionTraceForDisplay} from '/src/lib/chatTrace.js';
import '/src/index.css';
const mode=new URL(location.href).searchParams.get('mode');
const component=mode==='trace'?React.createElement(OrchestrationPhaseLedger,{phases:partitionTraceForDisplay(${JSON.stringify(trace)}).orchestrationPhases}):
React.createElement(DeviceFormModal,{isOpen:true,onClose:()=>{},onSave:value=>{window.saved=value;},farms:[{id:'farm-fixture',name:'Vườn simulator'}],initialData:{name:'Trạm simulator',farm_id:'farm-fixture',device_type:'sensor_node',metadata:{thingsboard_id:'455f3ed8-dad7-48a8-b771-7488e722326e',thingsboard_access_token:'simulator-only',custom:'preserve'}}});
ReactDOM.createRoot(document.getElementById('root')).render(component);
</script></body></html>`}));
  await page.goto(base+'/__mapping-probe?mode=form');
  await page.getByLabel('Điều khiển bơm',{exact:true}).selectOption('stm32_pump_boolean_v1');
  await page.getByText('Lưu cấu hình không gửi lệnh.',{exact:false}).waitFor();
  await page.screenshot({path:new URL(`profile-${viewport.width}.png`,dir).pathname.replace(/^\/([A-Z]:)/,'$1'),fullPage:true});
  await page.getByRole('button',{name:/Lưu|Cập nhật/}).last().click();
  await page.waitForFunction(()=>Boolean(window.saved));
  const saved=await page.evaluate(()=>window.saved);
  assert.deepEqual(saved.metadata.pump_control,{profile:'stm32_pump_boolean_v1'});
  assert.equal(saved.metadata.custom,'preserve');
  assert.equal(posts,0);
  await page.goto(base+'/__mapping-probe?mode=trace');
  await page.getByText('Bị chặn',{exact:true}).first().waitFor();
  assert.match(await page.locator('body').innerText(),/CONTROL_MAPPING_MISSING/);
  assert.doesNotMatch(await page.locator('body').innerText(),/tham số & quyền hợp lệ/);
  await page.screenshot({path:new URL(`blocked-${viewport.width}.png`,dir).pathname.replace(/^\/([A-Z]:)/,'$1'),fullPage:true});
  assert.deepEqual(errors,[]);
  await page.close();
  console.log('PASS mapping config and blocked trace '+viewport.width+'; 0 network writes');
 }
} finally {await browser.close();}
