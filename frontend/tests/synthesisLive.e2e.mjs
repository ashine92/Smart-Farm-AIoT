// Browser-triggered real Qwen/FastAPI request, no saved/replayed answer or model mock.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {mkdir,writeFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE||'playwright');
const azure=process.env.LIVE_PROVIDER==='azure';
const setup=spawnSync('docker',['exec',...(azure?['-e','VERIFY_AZURE_SCOPE=1']:[]),'smartfarm-backend','python','-m','scripts.synthesis_web_context'],{encoding:'utf8'});
if(setup.status!==0)throw Error('Could not prepare the reported user context');
// Never log or persist this response: it contains a short-lived access token.
const identity=JSON.parse(setup.stdout.trim().split('\n').at(-1));
const out=new URL(azure?'../../backend/reports/azure-shared-live/':'../../backend/reports/synthesis-flow-live/',import.meta.url);await mkdir(out,{recursive:true});
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH});
try {
 const page=await browser.newPage({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
 await page.addInitScript(user=>{localStorage.setItem('accessToken',user.accessToken);localStorage.setItem('userRole',user.role);if(user.farmId)localStorage.setItem('farmId',user.farmId);localStorage.setItem('chat_sidebar_open','false');},identity);
 const errors=[];page.on('pageerror',error=>errors.push(error.message));
 const forceEmpty=process.env.LIVE_EMPTY_INTERNAL==='1';
 await page.route('**/api/v1/chat/stream',async route=>{
  const body=route.request().postDataJSON();
  assert.equal(body.content,query,'Browser request must preserve the original Vietnamese text');
  body.selected_tools=azure?['farm.get','database.get_devices']:['knowledge.search','web.search']; // explicit selection, real RBAC
  if(forceEmpty)body.selected_doc_ids=[]; // explicit empty user document scope exercises missing KB sources
  else if(identity.documentIds?.length)body.selected_doc_ids=identity.documentIds;
  const wire=JSON.stringify(body).replace(/[^\x00-\x7F]/g,c=>'\\u'+c.charCodeAt(0).toString(16).padStart(4,'0'));
  await route.continue({url:'http://127.0.0.1:3003/api/v1/chat/stream',postData:Buffer.from(wire,'ascii')});
 });
 await page.goto('http://127.0.0.1:3002/app/chat',{waitUntil:'domcontentloaded'});
 const provider=await page.request.get('http://127.0.0.1:8000/api/v1/llm/status',{headers:{Authorization:'Bearer '+identity.accessToken}});
 const status=await provider.json();assert.equal(provider.status(),200);
 const originalProvider=(status.data||status).provider||status.active_provider;
 if(!azure)assert.equal(originalProvider,'ollama');
 const input=page.locator('textarea');await input.waitFor();
 const query=process.env.LIVE_QUERY||(azure?'Cho tôi diện tích trang trại đang chọn và danh sách các thiết bị của trang trại đó.':forceEmpty?'Dùng tài liệu nội bộ trước để tìm nhiệt độ thích hợp cho cây dứa. Nếu nguồn nội bộ không đủ thì tìm thêm nguồn công khai phù hợp, ghi rõ nguồn.':'Nắng nóng bao nhiêu độ thì cây dứa bị chững lại, cháy lá cháy quả?');
 const responsePromise=page.waitForResponse(r=>r.url().includes('/api/v1/chat/stream')&&r.request().method()==='POST',{timeout:45000});
 console.log('START live '+(azure?'Azure':'Qwen')+' through Chat UI; empty_internal='+forceEmpty);
 await input.fill(query);await input.press('Enter');
 const response=await responsePromise;
 const body=await response.text();
 const events=body.split(/\r?\n/).filter(line=>line.startsWith('data: ')).map(line=>{try{return JSON.parse(line.slice(6));}catch{return null;}}).filter(Boolean);
 const trace=events.filter(e=>e.trace_event).map(e=>e.trace_event);
 const terminal=trace.findLast(e=>e.phase==='response');
 const models=trace.filter(e=>e.phase==='model'&&e.completed);
 const suffix=process.env.LIVE_CASE||(azure?'azure-read':forceEmpty?'missing-sources':'reported-query');
 const safe={scope:'Live browser -> local gateway -> current FastAPI ASGI, real user/RBAC/DB/tools/model. No mocked responses, no production restart or global provider switch.',
  provider:azure?'azure':'ollama',original_global_provider:originalProvider,
  query,empty_internal:forceEmpty,web_search_authorized:identity.web_search_authorized,stop_reason:terminal?.stop_reason,
  model_calls:trace.filter(t=>t.phase==='model').length,completed_model_calls:models.length,tools:trace.filter(t=>t.phase==='execution').map(t=>({tool:t.tool,arguments:t.arguments,status:t.status})),trace,errors};
 // Keep the actual trace even if a browser assertion/screenshot later fails.
 await writeFile(new URL(suffix+'.json',out),JSON.stringify(safe,null,2));
 // Retrieval may split conjunctions between requested parts. The exact wire
 // request is asserted above; record the normalized retrieval separately.
 const greeting=/^xin chào[.!?\s]*$/i.test(query);
 if(!greeting){assert.ok(trace.find(e=>e.phase==='retrieval')?.query,'A retrieval trace is required');assert.ok(trace.some(t=>t.phase==='model'),'Actual model attempt trace required');}
 else assert.equal(safe.tools.length,0);
 assert.ok(terminal,'Terminal response required');
 if(azure)assert.ok(trace.filter(e=>['model','decision'].includes(e.phase)).every(e=>e.provider==='azure'));
 assert.ok(!trace.some(e=>e.phase==='decision'&&e.action==='answer'&&e.stop_decision==='complete_from_verified_tool_result'&&e.tool==='knowledge.search'));
 if(terminal.stop_reason==='ANSWER'&&safe.tools.some(t=>['knowledge.search','web.search'].includes(t.tool)))assert.ok(trace.some(e=>e.phase==='synthesis_coverage'&&e.status==='completed'));
 const message=page.locator('[data-chat-message-id]').last();await message.waitFor();
 const text=await message.innerText();
 assert.ok(!text.includes('- '+query));
 await message.screenshot({path:fileURLToPath(new URL(suffix+'-1440.png',out))});
 await page.setViewportSize({width:390,height:950});await message.screenshot({path:fileURLToPath(new URL(suffix+'-390.png',out))});
 safe.text=text;
 const finalStatus=await page.request.get('http://127.0.0.1:8000/api/v1/llm/status',{headers:{Authorization:'Bearer '+identity.accessToken}});
 const finalProvider=await finalStatus.json();
 assert.equal((finalProvider.data||finalProvider).provider||finalProvider.active_provider,originalProvider,'Running server provider must stay unchanged');
 await writeFile(new URL(suffix+'.json',out),JSON.stringify(safe,null,2));
 assert.deepEqual(errors,[]);
 console.log(JSON.stringify({stop_reason:safe.stop_reason,model_calls:safe.model_calls,tools:safe.tools.map(t=>t.tool)}));
} finally {await browser.close();}
