import assert from 'node:assert/strict';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE||'playwright');
const fixture=JSON.parse(await readFile(new URL('../../backend/reports/tool-provenance/ui-fixtures.json',import.meta.url)));
const evidence=new URL('../../backend/reports/tool-provenance/ui/',import.meta.url);await mkdir(evidence,{recursive:true});
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH});const outcomes=[];
try {
 for(const width of [1440,390]) {
  const context=await browser.newContext({viewport:{width,height:1000},reducedMotion:'reduce'});const page=await context.newPage();
  const errors=[],history=[],sourceQueries=[];let chats=0,sourceFetches=0;
  page.on('pageerror',error=>errors.push(error.message));
  await page.addInitScript(farmId=>{const exp=Math.floor(Date.now()/1000)+10800;localStorage.setItem('accessToken',`test.${btoa(JSON.stringify({type:'access',exp,session_exp:exp}))}.test`);localStorage.setItem('userRole','ADMIN');localStorage.setItem('farmId',farmId);localStorage.setItem('chat_sidebar_open','false');},fixture.cases[0].provenance.scope.farm_id);
  await page.route('https://**/*',route=>route.abort());
  await page.route('**/api/v1/**',async route=>{
   const path=new URL(route.request().url()).pathname;let data={};
   if(path.endsWith('/chat/stream')) {
    chats++;const req=route.request().postDataJSON();
    const cases=req.content==='SIMULATED multi'?[fixture.cases.find(c=>c.family==='database'),fixture.cases.find(c=>c.family==='weather')]:[fixture.cases.find(c=>c.family===req.content.replace('SIMULATED ',''))];
    const owner={request_id:req.request_id,session_id:req.session_id,assistant_message_id:`assistant-${req.request_id}`};
    const trace=cases.map((item,index)=>({...owner,phase:'execution',event_id:`${req.request_id}:exec:${index}`,tool:item.tool,tool_call_id:`tc-${req.request_id}-${index}`,status:item.family==='control'?'pending_confirmation':'returned',
      provenance:{...structuredClone(item.provenance),request_id:req.request_id,fixture_request_id:item.request_id}}));
    const text=cases.map(item=>item.content).join('\n\n');
    trace.push({...owner,phase:'response',event_id:`${req.request_id}:response`,status:cases[0].family==='control'?'paused':'success',stop_reason:cases[0].family==='control'?'WAITING_USER':'ANSWER'});
    history.push({role:'user',id:`u-${req.request_id}`,content:req.content},{role:'assistant',id:owner.assistant_message_id,content:text,trace_data:trace,metrics:{request_id:req.request_id}});
    // Repeated event + repeated snapshot exercise the actual streaming reducer.
    const events=[{...owner,content:text},...trace.map(trace_event=>({...owner,trace_event})),{...owner,trace_event:trace[0]},{...owner,content:`[AGENT_TRACE]${JSON.stringify(trace)}[/AGENT_TRACE]`}];
    await route.fulfill({contentType:'text/event-stream',body:events.map(e=>`data: ${JSON.stringify(e)}\n\n`).join('')+'data: [DONE]\n\n'});return;
   }
   if(path.endsWith('/chat/sessions'))data=route.request().method()==='POST'?{data:{id:'source-ui'}}:{data:[{id:'source-ui',title:'SIMULATED sources'}]};
   else if(path.endsWith('/chat/sessions/source-ui'))data={data:{id:'source-ui',messages:history}};
   else if(path.endsWith('/chat/actions'))data={interactions:[]};
   else if(path.endsWith('/chat/tools'))data={tools:[]};
   else if(path.endsWith('/llm/status'))data={provider:'ollama',model:'SIMULATED UI transport',available_providers:[]};
   else if(path.endsWith('/knowledge/projects')||path.endsWith('/notifications'))data=[];
   else if(path.includes('/knowledge/documents/')) {
    sourceFetches++;sourceQueries.push(Object.fromEntries(new URL(route.request().url()).searchParams));
    await route.fulfill({status:409,json:{detail:'SIMULATED source version changed'}});return;
   }
   else if(path.includes('/reports/download/'))sourceFetches++;
   await route.fulfill({json:data});
  });
  await page.goto(process.env.TEST_BASE_URL||'http://127.0.0.1:3001/app/chat',{waitUntil:'domcontentloaded',timeout:60000});
  const input=page.locator('textarea');await input.waitFor();
  const completed=[];
  for(const [index,item] of [...fixture.cases,{family:'multi'}].entries()) {
   await input.fill(`SIMULATED ${item.family}`);await input.press('Enter');await page.waitForFunction(()=>!document.querySelector('textarea')?.disabled);
   const message=page.locator('[data-chat-message-id]').last();const panel=message.getByRole('region',{name:'Nguồn dữ liệu & Tài liệu tham chiếu',exact:true});await panel.waitFor();
   // Large tables intentionally open the existing Artifact Panel. Close that
   // overlay through its real control before interacting with the chat beneath.
   const closeArtifact=page.locator('button[title="Đóng Artifact Panel"]');
   if(await closeArtifact.isVisible())await closeArtifact.click();
   assert.equal(await panel.count(),1);assert.equal(await message.locator('[data-source-execution]').count(),item.family==='multi'?2:1);
   const details=panel.locator(':scope > details');assert.equal(await details.getAttribute('open'),null);
   await panel.locator(':scope > details > summary').focus();await page.keyboard.press('Enter');
   assert.notEqual(await details.getAttribute('open'),null);
   await panel.getByRole('heading',{name:'Nguồn dữ liệu',exact:true}).waitFor();
   for(const summary of await panel.locator('.ag-source-card > summary').all()){
    await summary.focus();await page.keyboard.press('Enter');
   }
   assert.equal(await panel.locator('pre').count(),0);
   assert.equal(await panel.evaluate(el=>el.scrollWidth>el.clientWidth+1),false);
   if(item.family==='plugin')await panel.getByText('Tool chưa cung cấp nguồn dữ liệu bên trong; chỉ xác minh được ranh giới thực thi.',{exact:true}).waitFor();
   if(item.family==='database'||item.family==='multi') {
    await panel.evaluate(el=>{const scroll=el.closest('[data-chat-messages]');scroll.scrollTop+=el.getBoundingClientRect().top-scroll.getBoundingClientRect().top-10;});
    await page.waitForTimeout(150);await page.screenshot({path:fileURLToPath(new URL(`${item.family}-${width}.png`,evidence)),fullPage:true});
   }
   const snapshot=await panel.locator('[data-source-id]').evaluateAll(elements=>elements.map(el=>el.dataset.sourceId));
   completed.push({family:item.family,message_id:await message.getAttribute('data-chat-message-id'),source_ids:snapshot});
   console.log(`${width}: ${item.family} verified`);
  }
  assert.equal(sourceFetches,0,'Opening source details must not fetch previews or rerun tools');
  assert.equal(chats,fixture.cases.length+1);
  const documentMessage=completed.find(c=>c.family==='document');
  await page.locator(`[data-chat-message-id="${documentMessage.message_id}"]`).getByRole('button',{name:'Xem nguồn tài liệu',exact:true}).first().click();
  await page.getByRole('alert').filter({hasText:'Tài liệu đã đổi phiên bản'}).waitFor();
  assert.equal(sourceFetches,2,'Only explicit source click loads protected content and chunks');
  assert.ok(sourceQueries.every(q=>q.expected_version===fixture.cases.find(c=>c.family==='document').provenance.references[0].version));
  await page.locator('button[title="Đóng (Esc)"]').click();
  const first=page.locator(`[data-chat-message-id="${completed[0].message_id}"]`);
  assert.deepEqual(await first.locator('[data-source-id]').evaluateAll(elements=>elements.map(el=>el.dataset.sourceId)),completed[0].source_ids);
  await input.fill('Draft giữ nguyên khi mở nguồn');await first.getByRole('region',{name:'Nguồn dữ liệu & Tài liệu tham chiếu',exact:true}).locator(':scope > details > summary').click();assert.equal(await input.inputValue(),'Draft giữ nguyên khi mở nguồn');
  await page.getByRole('button',{name:'Tập trung hội thoại',exact:true}).click();
  await page.screenshot({path:fileURLToPath(new URL(`focus-${width}.png`,evidence)),fullPage:true});
  await page.reload({waitUntil:'domcontentloaded'});const historyButton=page.getByRole('button',{name:'Mở rộng thanh lịch sử',exact:true});if(await historyButton.isVisible())await historyButton.click();
  await page.getByText('SIMULATED sources',{exact:true}).first().click();
  await page.locator(`[data-chat-message-id="${completed[0].message_id}"]`).waitFor();
  assert.equal(await page.getByRole('region',{name:'Nguồn dữ liệu & Tài liệu tham chiếu',exact:true}).count(),fixture.cases.length+1);
  assert.equal(chats,fixture.cases.length+1);assert.deepEqual(errors,[]);
  outcomes.push({width,data_mode:'SIMULATED',chat_requests:chats,automatic_source_requests:0,explicit_protected_source_requests:sourceFetches,version_mismatch_blocked:true,errors,cases:completed});await context.close();
 }
} finally {await browser.close();await writeFile(new URL('verification.json',evidence),JSON.stringify(outcomes,null,2));}
console.log(JSON.stringify(outcomes.map(({cases,...rest})=>({...rest,families:cases.map(c=>c.family)}))));
