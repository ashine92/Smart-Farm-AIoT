import assert from 'node:assert/strict';
import {readFile,mkdir,writeFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE||'playwright');
const root=new URL('../../backend/reports/question-echo/',import.meta.url);
const fixture=JSON.parse(await readFile(new URL('replay.json',root)));
await mkdir(new URL('web/',root),{recursive:true});
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH});
const outcomes=[];
try {
 for(const width of [1440,390]) {
  const page=await browser.newPage({viewport:{width,height:950},reducedMotion:'reduce'});const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{const exp=Math.floor(Date.now()/1000)+10800;localStorage.setItem('accessToken',`test.${btoa(JSON.stringify({type:'access',exp,session_exp:exp}))}.test`);localStorage.setItem('userRole','ADMIN');localStorage.setItem('chat_sidebar_open','false');});
  await page.route('https://**/*',route=>route.abort());
  await page.route('**/api/v1/**',async route=>{
   const path=new URL(route.request().url()).pathname;let data={};
   if(path.endsWith('/chat/stream')) {
    const req=route.request().postDataJSON();
    const owner={request_id:req.request_id,session_id:req.session_id};
    const trace=[{...owner,phase:'synthesis_coverage',event_id:req.request_id+':coverage',status:'partial',...fixture.validation,missing_parts:fixture.missing_parts},
      {...owner,phase:'response',event_id:req.request_id+':response',status:'error',stop_reason:fixture.stop_reason}];
    const events=[{...owner,content:fixture.after},...trace.map(trace_event=>({...owner,trace_event})),
      {...owner,content:`[AGENT_CITATIONS][][/AGENT_CITATIONS][AGENT_TRACE]${JSON.stringify(trace)}[/AGENT_TRACE]`}];
    return route.fulfill({contentType:'text/event-stream',body:events.map(e=>`data: ${JSON.stringify(e)}\n\n`).join('')+'data: [DONE]\n\n'});
   }
   if(path.endsWith('/chat/sessions'))data=route.request().method()==='POST'?{data:{id:'echo-web'}}:{data:[]};
   else if(path.endsWith('/chat/actions'))data={interactions:[]};
   else if(path.endsWith('/chat/tools'))data={tools:[]};
   else if(path.endsWith('/llm/status'))data={provider:'ollama',model:'qwen2.5:1.5b',available_providers:[]};
   else if(path.endsWith('/knowledge/projects')||path.endsWith('/notifications'))data=[];
   await route.fulfill({json:data,headers:{'Access-Control-Allow-Origin':'*'}});
  });
  await page.goto((process.env.TEST_BASE_URL||'http://127.0.0.1:3002')+'/app/chat',{waitUntil:'domcontentloaded'});
  const input=page.locator('textarea');await input.fill(fixture.query);await input.press('Enter');
  await page.waitForFunction(()=>!document.querySelector('textarea')?.disabled);
  const message=page.locator('[data-chat-message-id]').last();const text=await message.innerText();
  assert.ok(!text.includes(fixture.query));assert.match(text,/Chưa xác minh được câu trả lời/);
  assert.ok(!text.includes('Bước gọi công cụ MCP gặp sự cố'));
  assert.ok(!text.includes('Bỏ qua bước gọi Tool'));
  assert.equal(await message.locator('sup').count(),0);assert.deepEqual(errors,[]);
  await message.screenshot({path:fileURLToPath(new URL(`web/after-${width}.png`,root))});
  outcomes.push({width,echo_absent:true,false_citation_absent:true,stop_reason:fixture.stop_reason});await page.close();
 }
 await writeFile(new URL('web/results.json',root),JSON.stringify({scope:'Actual Chat UI, transport replays newly validated stored failure; no production writes',outcomes},null,2));
 console.log(JSON.stringify(outcomes));
} finally {await browser.close();}
