import assert from 'node:assert/strict';
import {mkdir,writeFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE);
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH});
const output=new URL('../../backend/reports/manual-control-web/',import.meta.url);await mkdir(output,{recursive:true});
try {
 const results=[];
 for(const width of [1440,390]) {
  const page=await browser.newPage({viewport:{width,height:950}});const errors=[];page.on('pageerror',e=>{errors.push(e.message);console.error(e.message);});
  await page.route('https://**/*',route=>route.abort());
  await page.route('**/api/**',route=>route.abort());
  await page.route('**/__manual-card',route=>route.fulfill({contentType:'text/html',body:`<html><meta charset="utf-8"><div id="root"></div><script type="module">import RefreshRuntime from '/@react-refresh';RefreshRuntime.injectIntoGlobalHook(window);window.$RefreshReg$=()=>{};window.$RefreshSig$=()=>type=>type;window.__vite_plugin_react_preamble_installed__=true;</script><script type="module" src="/tests/fixtures/ManualControlProbe.jsx"></script></html>`}));
  await page.goto('http://127.0.0.1:3015/__manual-card',{waitUntil:'domcontentloaded'});
  const duration=page.getByLabel('Thời lượng bơm (giây)');await duration.waitFor();assert.equal(await duration.inputValue(),'');
  await page.getByText(/Chưa có số đo độ ẩm đất tin cậy/).waitFor();
  assert.equal(await page.getByRole('timer').count(),0);
  const confirm=page.getByRole('button',{name:'Xác nhận',exact:true});assert.equal(await confirm.isEnabled(),true);
  await confirm.click();assert.equal(await confirm.isDisabled(),true);
  assert.deepEqual(await page.evaluate(()=>window.submissions),[{action:'confirm',payload:''}]);
  await page.reload();await duration.fill('10');
  await page.getByRole('button',{name:'Tạo bản xác nhận mới'}).click();
  assert.deepEqual(await page.evaluate(()=>window.submissions),[{action:'preview',payload:{choice_id:'',pump_action:'on',duration_seconds:10}}]);
  await page.screenshot({path:fileURLToPath(new URL('manual-preview-'+width+'.png',output)),fullPage:true});
  assert.deepEqual(errors,[]);results.push({width,untimed_confirmation:true,changed_parameters_require_preview:true,missing_sensor_warning:true,no_fake_countdown:true});await page.close();
 }
 await writeFile(new URL('results.json',output),JSON.stringify({scope:'Actual React card; simulated callbacks; real backend/transport tested separately',results},null,2));console.log(JSON.stringify(results));
} finally {await browser.close();}

