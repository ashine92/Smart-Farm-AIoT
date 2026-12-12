import assert from 'node:assert/strict';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE||'playwright');
const fixture=JSON.parse(await readFile(new URL('../../backend/reports/tool-provenance/ui-fixtures.json',import.meta.url)));
const cases=['database','document'].map(family=>fixture.cases.find(item=>item.family===family));
const reference=cases[1].provenance.references.find(item=>item.verification==='retrieved');
const report=new URL('../../backend/reports/chat-reading/',import.meta.url);await mkdir(report,{recursive:true});
const stage=process.env.READING_STAGE||'after';const results=[];
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH});
try{
 for(const width of [1440,390]){
  const context=await browser.newContext({viewport:{width,height:1000},reducedMotion:'reduce'});const page=await context.newPage();
  let streams=0,sourceFetches=0;const errors=[];page.on('pageerror',e=>errors.push(e.name));
  await page.addInitScript(()=>{const exp=Math.floor(Date.now()/1000)+10800;localStorage.setItem('accessToken',`test.${btoa(JSON.stringify({type:'access',exp,session_exp:exp}))}.test`);localStorage.setItem('userRole','ADMIN');localStorage.setItem('chat_sidebar_open','false');});
  await page.route('https://**/*',route=>route.abort());
  await page.route('**/api/v1/**',async route=>{
   const path=new URL(route.request().url()).pathname;let data={};
   if(path.endsWith('/chat/stream')){
    streams++;const req=route.request().postDataJSON();
    const owner={request_id:req.request_id,session_id:req.session_id,assistant_message_id:'reading-assistant'};
    const trace=cases.map((item,i)=>({...owner,phase:'execution',status:'returned',event_id:`${req.request_id}-event-${i}`,tool_call_id:`call-${i}`,tool:item.tool,provenance:{...item.provenance,request_id:req.request_id}}));
    trace.push({...owner,phase:'response',status:'success',stop_reason:'ANSWER',event_id:`${req.request_id}-final`});
    const citation={...reference,evidence_id:'SIMULATED-evidence',citation_index:1,source_type:'rag_document',group_key:'rag',tool_name:'document.get'};
    const content='# Kết quả tra cứu\n\nSIMULATED — Nội dung kiểm thử giao diện. Dữ liệu và nguồn thuộc cùng lượt hội thoại, không phải khuyến nghị sản xuất.\n\n## Dữ liệu đã đọc\n\nĐã nhận thông tin trang trại và đoạn tài liệu trong fixture kiểm thử [1].\n\n### Giới hạn dữ liệu\n\n- Chỉ phản ánh dữ liệu đã truy xuất.\n- Tham số và phạm vi được giữ trong phần nguồn.\n- Chưa gửi lệnh điều khiển thiết bị.';
    const events=[{...owner,content},...trace.map(trace_event=>({...owner,trace_event})),{...owner,citations:[citation]},{...owner,content:`[AGENT_TRACE]${JSON.stringify(trace)}[/AGENT_TRACE]`}];
    await route.fulfill({contentType:'text/event-stream',body:events.map(e=>`data: ${JSON.stringify(e)}\n\n`).join('')+'data: [DONE]\n\n'});return;
   }
   if(path.endsWith('/chat/sessions'))data=route.request().method()==='POST'?{data:{id:'reading-session'}}:{data:[]};
   else if(path.endsWith('/chat/actions'))data={interactions:[]};
   else if(path.endsWith('/chat/tools'))data={data:[]};
   else if(path.endsWith('/llm/status'))data={provider:'ollama',model:'SIMULATED UI',available_providers:[]};
   else if(path.endsWith('/knowledge/projects')||path.endsWith('/notifications'))data=[];
   else if(path.includes('/knowledge/documents/'))sourceFetches++;
   await route.fulfill({json:data});
  });
  await page.goto((process.env.TEST_BASE_URL||'http://localhost')+'/app/chat',{waitUntil:'domcontentloaded'});
  const input=page.locator('textarea');await input.fill('SIMULATED — kiểm tra kiểu chữ và nguồn');await input.press('Enter');
  await page.getByRole('heading',{name:'Kết quả tra cứu',exact:true}).waitFor();await page.waitForFunction(()=>!document.querySelector('textarea').disabled);
  const message=page.locator('[data-chat-message-id]').last();
  const typography=await message.locator('.chat-markdown').evaluate(el=>{
   const size=selector=>parseFloat(getComputedStyle(el.querySelector(selector)).fontSize);
   return {body:size('p'),h1:size('h1'),h2:size('h2'),h3:size('h3')};
  });
  if(stage==='after'){assert.equal(typography.body,14);assert.ok(typography.h1<=18);assert.ok(typography.h2<=16);assert.ok(typography.h3<=14);}
  await message.evaluate(el=>{const scroll=el.closest('[data-chat-messages]');scroll.scrollTop+=el.getBoundingClientRect().top-scroll.getBoundingClientRect().top-8;});
  await page.screenshot({path:fileURLToPath(new URL(`${stage}-answer-${width}.png`,report))});
  const panel=message.getByRole('region',{name:'Nguồn dữ liệu & Tài liệu tham chiếu',exact:true});
  await panel.locator(':scope > details > summary').focus();await page.keyboard.press('Enter');
  assert.equal(await panel.locator('pre').count(),0);
  if(stage==='after'){
   const row=panel.locator('.source-entry .ag-source-card').first();assert.equal(await row.getAttribute('open'),null);
   await row.locator('summary').focus();await page.keyboard.press('Enter');assert.notEqual(await row.getAttribute('open'),null);
   await row.locator('summary').click();
  }
  await panel.evaluate(el=>{const scroll=el.closest('[data-chat-messages]');scroll.scrollTop+=el.getBoundingClientRect().top-scroll.getBoundingClientRect().top-8;});
  await page.screenshot({path:fileURLToPath(new URL(`${stage}-sources-${width}.png`,report))});
  await message.locator('.ag-inline-cite').first().click();
  const anchor=message.locator('[id^="ag-cite-"][id$="-1"]').first();
  assert.equal(await anchor.evaluate(el=>el.closest('details').open),true);
  assert.equal(await panel.evaluate(el=>el.scrollWidth>el.clientWidth+1),false);
  assert.equal(sourceFetches,0);assert.equal(streams,1);assert.deepEqual(errors,[]);
  if(stage==='after'&&width===1440){
   const preview=await message.evaluate(el=>{
    el.querySelectorAll('.ag-source-card').forEach(item=>item.open=false);
    return {css:[...document.querySelectorAll('link[rel="stylesheet"]')].find(link=>link.href.includes('/assets/')).href,markup:el.querySelector('.chat-markdown').outerHTML+el.querySelector('.execution-sources').outerHTML};
   });
   const componentCss=await readFile(new URL('../src/pages/ChatResponse.css',import.meta.url),'utf8');
   await writeFile(new URL('preview.html',report),`<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="description" content="SIMULATED: Bản xem thành phần phản hồi và nguồn trong Chat Smart Farm."><title>SIMULATED: Chat component preview</title><link rel="stylesheet" href="${preview.css}"><style>${componentCss}</style></head><body><main class="chat-assistant-message" style="max-width:900px;margin:24px auto;padding:24px">${preview.markup.replace('SIMULATED — Nội dung','SIMULATED: Nội dung')}</main></body></html>`);
  }
  results.push({width,typography,streams,source_fetches:sourceFetches,errors});await context.close();
 }
}finally{await browser.close();await writeFile(new URL(`${stage}.json`,report),JSON.stringify(results,null,2));}
console.log(JSON.stringify(results));
