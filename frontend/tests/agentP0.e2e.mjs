// Actual Chat UI receives saved real-Qwen simulator traces. No live hardware API.
import assert from 'node:assert/strict';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE||'playwright');
const root=new URL('../../backend/reports/agent-p0/',import.meta.url);
const source=JSON.parse(await readFile(new URL('real-qwen-final.json',root)));
const pump=JSON.parse(await readFile(new URL('pump-preview.json',root)));
const out=new URL('web/',root);await mkdir(out,{recursive:true});
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH});
const results=[];
try {
 for(const width of [1440,390]) {
  const page=await browser.newPage({viewport:{width,height:1000},reducedMotion:'reduce'});
  const errors=[],submissions=[],history=[];let active=[],currentRecord;
  page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{
   const exp=Math.floor(Date.now()/1000)+10800;
   localStorage.setItem('accessToken',`test.${btoa(JSON.stringify({type:'access',exp,session_exp:exp}))}.test`);
   localStorage.setItem('userRole','ADMIN');localStorage.setItem('farmId','p0-fixture-farm');localStorage.setItem('chat_sidebar_open','false');
  });
  await page.route('https://**/*',route=>route.abort());
  await page.route('**/api/v1/**',async route=>{
   const path=new URL(route.request().url()).pathname;let data={};
   if(path.endsWith('/chat/stream')) {
    const req=route.request().postDataJSON();
    currentRecord=source.scenarios.find(r=>r.query===req.content);
    const owner={request_id:req.request_id,session_id:req.session_id,assistant_message_id:`assistant-${req.request_id}`};
    const raw=currentRecord?.interaction || (req.content==='SIMULATOR pump preview' ? pump.initial : null);
    const interaction=raw?{...raw,...owner,expires_at:new Date(Date.now()+300000).toISOString()}:null;
    if(interaction)active.push(interaction);
    const trace=(currentRecord?.trace||[]).map(t=>({...t,...owner}));
    const events=[{...owner,content:currentRecord?.response||'Kiểm tra bản xem trước bơm simulator.'},
      ...trace.map(trace_event=>({...owner,trace_event})),
      ...(trace.length?[{...owner,trace_event:trace[0]},{...owner,content:`[AGENT_TRACE]${JSON.stringify(trace)}[/AGENT_TRACE]`}]:[]),
      ...(interaction?[{...owner,interaction}]:[])];
    history.push({id:owner.assistant_message_id,role:'assistant',content:events[0].content,metrics:{...owner,interactions:interaction?[interaction]:[]}});
    return route.fulfill({contentType:'text/event-stream',body:events.map(e=>`data: ${JSON.stringify(e)}\n\n`).join('')+'data: [DONE]\n\n'});
   }
   if(path.endsWith('/chat/actions'))data={interactions:active};
   else if(path.includes('/chat/actions/')) {
    const req=route.request().postDataJSON();submissions.push(req);
    const parent=active.find(x=>x.action_id===req.action_id);
    await new Promise(r=>setTimeout(r,150));
    if(req.pump_preview) {
     assert.equal(req.duration_seconds,5);
     const next={...pump.revised,session_id:parent.session_id,request_id:parent.request_id,turn_id:parent.request_id,assistant_message_id:parent.assistant_message_id,expires_at:new Date(Date.now()+300000).toISOString()};
     active.push(next);data={status:'CANCELLED',message:'Tham số đã đổi. Hãy xác nhận bản xem trước mới.',interaction:next};
    } else {
     data={...pump.confirmed,action:{...parent,status:'EXECUTED'},status:'EXECUTED',message:'SIMULATOR: RPC đã tiếp nhận; chưa xác minh ON/OFF.',control_result:{rpc_accepted_at:new Date().toISOString()}};
    }
   }
   else if(path.endsWith('/chat/sessions'))data=route.request().method()==='POST'?{data:{id:'p0-web'}}:{data:[{id:'p0-web',title:'P0 simulator'}]};
   else if(path.endsWith('/chat/sessions/p0-web'))data={data:{messages:history}};
   else if(path.endsWith('/chat/tools'))data={tools:[]};
   else if(path.endsWith('/llm/status'))data={provider:'ollama',model:source.model,available_providers:[]};
   else if(path.endsWith('/knowledge/projects')||path.endsWith('/notifications'))data=[];
   await route.fulfill({json:data,headers:{'Access-Control-Allow-Origin':'*'}});
  });
  await page.goto((process.env.TEST_BASE_URL||'http://127.0.0.1:3001')+'/app/chat',{waitUntil:'domcontentloaded'});
  const input=page.locator('textarea');await input.waitFor();
  async function send(text){await input.fill(text);await input.press('Enter');await page.waitForFunction(()=>!document.querySelector('textarea')?.disabled);}
  for(const record of source.scenarios) {
   await send(record.query);
   const close=page.locator('button[title="Đóng Artifact Panel"]');if(await close.isVisible())await close.click();
   const message=page.locator('[data-chat-message-id]').last();
   await assert.equal(await message.count(),1);
   const content=await message.innerText();assert.ok(content.trim().length>0);
   assert.ok(!content.includes('MUST_NOT_ENTER_MODEL'));
   await page.screenshot({path:fileURLToPath(new URL(`${record.case}-${width}.png`,out)),fullPage:true});
   results.push({width,case:record.case,source_passed:record.passed,source_stop_reason:record.stop_reason,rendered:true,evidence_ids:record.evidence.map(o=>o.id)});
  }
  await send('SIMULATOR pump preview');
  const card=page.locator(`[data-action-id="${pump.initial.action_id}"]`);await card.waitFor();
  await card.getByLabel('Thời lượng bơm (giây)').fill('5');
  await card.getByRole('button',{name:'Tạo bản xác nhận mới'}).dblclick();
  const revised=page.locator(`[data-action-id="${pump.revised.action_id}"]`);await revised.waitFor();
  assert.equal(submissions.length,1);assert.equal(submissions[0].pump_preview,true);
  assert.equal(await revised.getByLabel('Thời lượng bơm (giây)').inputValue(),'5');
  await revised.screenshot({path:fileURLToPath(new URL(`pump-preview-${width}.png`,out))});
  await revised.getByRole('button',{name:'Xác nhận bật bơm'}).dblclick();
  await revised.getByRole('timer').waitFor();assert.equal(submissions.length,2);
  assert.equal(submissions[1].pump_preview,undefined);
  await page.waitForTimeout(5500);assert.match(await revised.getByRole('timer').innerText(),/chưa xác minh bơm OFF/);
  await revised.screenshot({path:fileURLToPath(new URL(`pump-countdown-${width}.png`,out))});
  assert.deepEqual(errors,[]);await page.close();
 }
 await writeFile(new URL('results.json',out),JSON.stringify({scope:'Actual Chat UI; transport replays real local-Qwen traces and registry simulator approval receipts',results},null,2));
 console.log(JSON.stringify({rendered:results.length,viewports:[1440,390],pump_preview_double_click_safe:true,countdown_does_not_claim_off:true}));
} finally {await browser.close();}
