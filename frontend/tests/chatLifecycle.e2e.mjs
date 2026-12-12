import assert from 'node:assert/strict';
import {mkdir,writeFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {execFileSync} from 'node:child_process';
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE||'playwright');
const report=new URL('../../backend/reports/chat-lifecycle/',import.meta.url);await mkdir(report,{recursive:true});
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH});
const result={mode:'SIMULATED API/SSE; real production React app, IndexedDB and Chromium lifecycle',streams:0,created_sessions:0,history_reads:0,automatic_replays:0,errors:[]};
const deferred=()=>{let resolve;const promise=new Promise(r=>resolve=r);return {promise,resolve};};
const gateA=deferred(),gateB=deferred();const history=[];
try{
 const context=await browser.newContext({viewport:{width:1440,height:1000}});const page=await context.newPage();let navigations=0;
 page.on('pageerror',e=>result.errors.push(e.name));page.on('framenavigated',frame=>{if(frame===page.mainFrame())navigations++;});
 await page.addInitScript(()=>{
  if(!sessionStorage.getItem('lifecycle-fixture-login')){
   const exp=Math.floor(Date.now()/1000)+10800;
   localStorage.setItem('accessToken',`test.${btoa(JSON.stringify({sub:'lifecycle-user',type:'access',exp,session_exp:exp}))}.test`);
   localStorage.setItem('userRole','ADMIN');localStorage.setItem('farmId','SIMULATED-farm');localStorage.setItem('chat_sidebar_open','false');
   sessionStorage.setItem('lifecycle-fixture-login','done');
  }
  window.fixtureDocumentId=crypto.randomUUID();
 });
 await page.route('https://**/*',route=>route.abort());
 await page.route('**/api/v1/**',async route=>{
  const path=new URL(route.request().url()).pathname;let data={};
  if(path.endsWith('/chat/stream')){
   const req=route.request().postDataJSON();const index=++result.streams;
   history.push({id:`user-${index}`,role:'user',content:req.content});
   await (index===1?gateA.promise:gateB.promise);
   const text='SIMULATED — lượt A hoàn tất.';
   if(index===1)history.push({id:'assistant-a',role:'assistant',content:text,trace_data:[],metrics:{request_id:req.request_id}});
   await route.fulfill({contentType:'text/event-stream',body:`data: ${JSON.stringify({request_id:req.request_id,session_id:req.session_id,assistant_message_id:'assistant-a',content:text})}\n\ndata: [DONE]\n\n`}).catch(()=>{});return;
  }
  if(path.endsWith('/chat/sessions')){
   if(route.request().method()==='POST'){result.created_sessions++;data={data:{id:'lifecycle-session'}};}
   else data={data:[{id:'lifecycle-session',title:'SIMULATED lifecycle'}]};
  }else if(path.endsWith('/chat/sessions/lifecycle-session')){result.history_reads++;data={data:{id:'lifecycle-session',messages:history}};}
  else if(path.endsWith('/chat/actions'))data={interactions:[]};
  else if(path.endsWith('/chat/tools'))data={data:[]};
  else if(path.endsWith('/llm/status'))data={provider:'ollama',model:'SIMULATED lifecycle',available_providers:[]};
  else if(path.endsWith('/knowledge/projects')||path.endsWith('/notifications'))data=[];
  await route.fulfill({json:data}).catch(()=>{});
 });
 const baseURL=process.env.TEST_BASE_URL||'http://127.0.0.1:3001';let initialReady=false;
 for(let attempt=0;attempt<60;attempt++){
  try{const response=await context.request.get(baseURL,{timeout:3000});if(response.ok()){initialReady=true;break;}}catch{}
  await new Promise(resolve=>setTimeout(resolve,1000));
 }
 assert.equal(initialReady,true);
 await page.goto(baseURL+'/app/chat',{waitUntil:'domcontentloaded',timeout:60000});
 const input=page.locator('textarea');await input.fill('SIMULATED yêu cầu A');await input.press('Enter');
 await page.waitForFunction(()=>Object.keys(sessionStorage).some(key=>key.startsWith('smartfarm.chat.v1:')&&JSON.parse(sessionStorage.getItem(key)).inFlight));
 const originalDocument=await page.evaluate(()=>window.fixtureDocumentId);const before=navigations;
 assert.equal(await page.evaluate(()=>[...document.scripts].some(script=>script.src.includes('/@vite/client'))),false);
 const other=await context.newPage();await other.setContent('<title>Working in another tab</title>');await other.bringToFront();
 const cdp=await context.newCDPSession(page);await cdp.send('Page.setWebLifecycleState',{state:'frozen'});
 if(process.env.RESTART_FRONTEND==='1'){
  console.log('Restarting isolated frontend service while chat tab is frozen');
  execFileSync('docker',['compose','restart','frontend'],{stdio:['ignore','pipe','pipe']});
  const base=process.env.TEST_BASE_URL||'http://127.0.0.1:3001';let ready=false;
  for(let attempt=0;attempt<60;attempt++){
   try{const response=await context.request.get(base,{timeout:3000});if(response.ok()){ready=true;break;}}catch{}
   await new Promise(resolve=>setTimeout(resolve,1000));
  }
  assert.equal(ready,true);result.frontend_restart_did_not_reload_frozen_chat=true;
 }
 gateA.resolve();await new Promise(resolve=>setTimeout(resolve,1200));
 await cdp.send('Page.setWebLifecycleState',{state:'active'});await page.bringToFront();
 await page.getByText('SIMULATED — lượt A hoàn tất.',{exact:true}).waitFor();
 assert.equal(await page.evaluate(()=>window.fixtureDocumentId),originalDocument);assert.equal(navigations,before);
 assert.equal(result.streams,1);assert.equal(result.created_sessions,1);assert.equal(result.history_reads,0);
 result.tab_switch_no_navigation=true;result.stream_survived_freeze=true;
 await input.fill('Bản nháp phải giữ sau reload');
 await page.locator('#chat-image-file-input').setInputFiles({name:'SIMULATED-draft.png',mimeType:'image/png',buffer:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScLbtAAAAABJRU5ErkJggg==','base64')});
 await page.getByRole('img',{name:'Preview',exact:true}).waitFor();
 await page.waitForFunction(async()=>new Promise(resolve=>{const open=indexedDB.open('smartfarm-chat-drafts',1);open.onsuccess=()=>{const db=open.result;const req=db.transaction('attachments').objectStore('attachments').getAll();req.onsuccess=()=>{resolve(req.result.some(row=>row.file.name==='SIMULATED-draft.png'));db.close();};};}));
 await page.reload({waitUntil:'domcontentloaded'});
 await page.getByText('SIMULATED — lượt A hoàn tất.',{exact:true}).waitFor();
 await page.getByRole('img',{name:'Preview',exact:true}).waitFor();assert.equal(await input.inputValue(),'Bản nháp phải giữ sau reload');
 assert.equal(result.streams,1);assert.equal(result.created_sessions,1);result.reload_restored_history_draft_image=true;
 await page.screenshot({path:fileURLToPath(new URL('restored-desktop.png',report))});
 await page.setViewportSize({width:390,height:844});await page.getByRole('button',{name:'Tập trung hội thoại',exact:true}).click();
 await page.screenshot({path:fileURLToPath(new URL('restored-mobile-focus.png',report))});
 await page.getByRole('img',{name:'Preview',exact:true}).locator('..').locator('button').click();
 await input.fill('SIMULATED yêu cầu B');await input.press('Enter');
 await page.waitForFunction(()=>Object.keys(sessionStorage).some(key=>key.startsWith('smartfarm.chat.v1:')&&JSON.parse(sessionStorage.getItem(key)).inFlight));
 await page.reload({waitUntil:'domcontentloaded'});gateB.resolve();
 await page.getByText('Trang đã tải lại khi agent đang xử lý.',{exact:false}).waitFor();
 await page.getByText('SIMULATED yêu cầu B',{exact:true}).waitFor();
 assert.equal(result.streams,2);assert.equal(result.created_sessions,1);assert.equal(await input.isDisabled(),false);
 await page.reload({waitUntil:'domcontentloaded'});await page.getByText('Trang đã tải lại khi agent đang xử lý.',{exact:false}).waitFor();
 assert.equal(result.streams,2);result.interrupted_turn_not_replayed=true;
 result.lifecycle=await page.evaluate(()=>JSON.parse(sessionStorage.getItem('smartfarm.page-lifecycle')));
 await page.locator('#chat-image-file-input').setInputFiles({name:'SIMULATED-logout.png',mimeType:'image/png',buffer:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScLbtAAAAABJRU5ErkJggg==','base64')});
 await page.waitForFunction(async()=>new Promise(resolve=>{const open=indexedDB.open('smartfarm-chat-drafts',1);open.onsuccess=()=>{const db=open.result;const req=db.transaction('attachments').objectStore('attachments').getAll();req.onsuccess=()=>{resolve(req.result.some(row=>row.file.name==='SIMULATED-logout.png'));db.close();};};}));
 await page.setViewportSize({width:1440,height:1000});
 await page.getByText('Quản trị viên',{exact:true}).locator('../..').getByRole('button').click();await page.waitForURL('**/login');
 assert.equal(await page.evaluate(()=>Object.keys(sessionStorage).some(key=>key.startsWith('smartfarm.chat.v1:'))),false);
 await page.waitForFunction(async()=>new Promise(resolve=>{const open=indexedDB.open('smartfarm-chat-drafts',1);open.onsuccess=()=>{const db=open.result;const req=db.transaction('attachments').objectStore('attachments').count();req.onsuccess=()=>{resolve(req.result===0);db.close();};};}));
 result.logout_clears_private_drafts_and_images=true;
 assert.deepEqual(result.errors,[]);result.passed=true;
}finally{gateA.resolve();gateB.resolve();await browser.close();await writeFile(new URL('verification.json',report),JSON.stringify(result,null,2));}
console.log(JSON.stringify(result));
