import assert from 'node:assert/strict';
import {mkdir,writeFile} from 'node:fs/promises';
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE);
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH});
const root=new URL('../../backend/reports/operational-17-ui/',import.meta.url);await mkdir(root,{recursive:true});
const results=[];
try {
 for(const width of [1440,390]) {
  const context=await browser.newContext({viewport:{width,height:950},reducedMotion:'reduce'});const page=await context.newPage();let navigations=0,saves=0,failSave=false;
  let server={id:'fixture-device',name:'Trạm simulator',farm_id:'fixture-farm',device_type:'sensor_node',metadata:{thingsboard_id:'455f3ed8-dad7-48a8-b771-7488e722326e',thingsboard_access_token:'sandbox-only',custom:0}};
  page.on('framenavigated',frame=>{if(frame===page.mainFrame())navigations++;});
  const errors=[];page.on('pageerror',error=>{errors.push(error.message);console.error('PAGE_ERROR',error.message);});
  page.on('response',response=>{if(response.status()>=400)console.error('HTTP_ERROR',response.status(),new URL(response.url()).pathname);});
  page.on('requestfailed',request=>console.error('REQUEST_FAILED',new URL(request.url()).pathname));
  await page.route('https://**/*',route=>route.abort());
  await page.route('**/api/v1/**',route=>route.abort());
  await page.route('**/fixture/device',async route=>{
   if(route.request().method()==='PUT') {
    saves++;
    if(failSave)return route.fulfill({status:500,contentType:'application/json',body:'{"detail":"SIMULATED_SAVE_FAILURE"}'});
    const incoming=route.request().postDataJSON();server={...server,...incoming};
    if(server.metadata.pump_control?.profile)server.metadata.pump_control={...server.metadata.pump_control,rpc_method:'setValue',channel_id:'pump',supports_timed_control:false};
   }
   await route.fulfill({contentType:'application/json',body:JSON.stringify(server)});
  });
  await page.route('**/__operational-probe',route=>route.fulfill({contentType:'text/html',body:`<html><head><meta charset="utf-8"></head><body><div id="root"></div><script type="module">import RefreshRuntime from '/@react-refresh';RefreshRuntime.injectIntoGlobalHook(window);window.$RefreshReg$=()=>{};window.$RefreshSig$=()=>type=>type;window.__vite_plugin_react_preamble_installed__=true;</script><script type="module">
</script><script type="module" src="/tests/fixtures/OperationalProbe.jsx"></script></body></html>`}));
  await page.goto('http://127.0.0.1:3001/__operational-probe',{waitUntil:'domcontentloaded'});
  const profile=page.getByLabel('Điều khiển bơm',{exact:true});await profile.selectOption('stm32_pump_boolean_v1');
  await page.getByRole('button',{name:/Lưu|Cập nhật/}).last().click();await page.getByRole('button',{name:'Mở lại thiết bị'}).click();
  await assert.equal(await profile.inputValue(),'stm32_pump_boolean_v1');
  await page.reload();assert.equal(await profile.inputValue(),'stm32_pump_boolean_v1');
  await page.waitForFunction(()=>[...document.querySelectorAll('[role="dialog"]')].every(el=>Number(getComputedStyle(el).opacity)===1));
  await page.waitForTimeout(350);
  await page.screenshot({path:new URL('profile-reloaded-'+width+'.png',root).pathname.replace(/^\/([A-Z]:)/,'$1'),fullPage:true});
  const before=navigations;const second=await page.context().newPage();await second.goto('about:blank');await second.bringToFront();await new Promise(resolve=>setTimeout(resolve,1200));await page.bringToFront();
  assert.equal(navigations,before);assert.equal(await profile.inputValue(),'stm32_pump_boolean_v1');await second.close();
  failSave=true;await profile.selectOption('none');await page.getByRole('button',{name:/Lưu|Cập nhật/}).last().click();await page.getByText('SIMULATED_SAVE_FAILURE',{exact:true}).waitFor();
  assert.equal(server.metadata.pump_control.profile,'stm32_pump_boolean_v1');
  await page.screenshot({path:new URL('save-error-'+width+'.png',root).pathname.replace(/^\/([A-Z]:)/,'$1'),fullPage:true});
  failSave=false;await page.getByRole('button',{name:/Lưu|Cập nhật/}).last().click();await page.reload();await profile.waitFor();assert.equal(server.metadata.pump_control,null);assert.equal(server.metadata.custom,0);
  assert.deepEqual(errors,[]);results.push({width,saves,server_profile_removed:true,metadata_preserved:true,navigations_during_background:navigations-before-1,scope:'Actual DeviceFormModal; simulated server persists across page reload; separate API/DB test covers real persistence'});await page.close();
 }
 await writeFile(new URL('results.json',root),JSON.stringify(results,null,2));console.log(JSON.stringify(results));
} finally {await browser.close();}
