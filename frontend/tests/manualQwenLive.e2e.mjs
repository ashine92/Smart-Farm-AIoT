// Real browser -> current ASGI workspace -> real local Qwen and source tools.
// A private temporary gateway avoids restarting or changing the running app.
import http from 'node:http';
import {spawn,spawnSync} from 'node:child_process';
import assert from 'node:assert/strict';
import {mkdir,writeFile} from 'node:fs/promises';
const setup=spawnSync('docker',['exec','smartfarm-backend','python','-m','scripts.synthesis_web_context'],{encoding:'utf8'});
assert.equal(setup.status,0,'Could not obtain authorized existing user context');
const identity=JSON.parse(setup.stdout.trim().split('\n').at(-1)); // never persist/log token
const server=http.createServer(async(req,res)=>{
 res.setHeader('Access-Control-Allow-Origin','*');res.setHeader('Access-Control-Allow-Headers','authorization,content-type');
 if(req.method==='OPTIONS'){res.writeHead(204);res.end();return;}
 if(req.method!=='POST'||req.url!=='/api/v1/chat/stream'){res.writeHead(404);res.end();return;}
 let raw='';for await(const part of req)raw+=part;
 const body=JSON.parse(raw);
 if(!body.selected_tools?.length||body.selected_tools.some(n=>!['knowledge.search','web.search'].includes(n))){res.writeHead(403);res.end();return;}
 const worker=spawn('docker',['exec','-i','smartfarm-backend','python','-m','scripts.synthesis_asgi_worker'],{stdio:['pipe','pipe','ignore']});
 res.writeHead(200,{'Content-Type':'text/event-stream; charset=utf-8','Cache-Control':'no-cache'});res.flushHeaders();
 worker.stdin.end(JSON.stringify({body,authorization:req.headers.authorization||''}));
 worker.stdout.on('data',chunk=>res.write(chunk));worker.on('close',()=>res.end());
 res.on('close',()=>{if(worker.exitCode===null)worker.kill('SIGTERM');});
});
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
const gateway=`http://127.0.0.1:${server.address().port}`;
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE);
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH});
try {
 const page=await browser.newPage({viewport:{width:1440,height:1000}});
 await page.addInitScript(user=>{localStorage.setItem('accessToken',user.accessToken);localStorage.setItem('userRole',user.role);if(user.farmId)localStorage.setItem('farmId',user.farmId);localStorage.setItem('chat_sidebar_open','false');},identity);
 await page.route('https://**/*',route=>route.abort());
 await page.route('**/api/v1/chat/stream',async route=>{
  const body=route.request().postDataJSON();assert.equal(body.content,'Vật lý là gì?');
  body.selected_tools=['knowledge.search','web.search']; // user selection still passes real RBAC; model chooses the tool
  body.selected_doc_ids=[];
  await route.continue({url:gateway+'/api/v1/chat/stream',postData:JSON.stringify(body)});
 });
 await page.goto('http://127.0.0.1:3015/app/chat',{waitUntil:'domcontentloaded'});
 const input=page.locator('textarea');await input.waitFor();
 const pending=page.waitForResponse(r=>r.url().includes('/api/v1/chat/stream')&&r.request().method()==='POST');
 await input.fill('Vật lý là gì?');await input.press('Enter');console.log('Started live local Qwen from Chat Web');
 const response=await pending;const wire=await response.text();
 const events=wire.split('\n').filter(l=>l.startsWith('data: ')).map(l=>{try{return JSON.parse(l.slice(6));}catch{return null;}}).filter(Boolean);
 const trace=events.filter(e=>e.trace_event).map(e=>e.trace_event);
 const terminal=trace.findLast(e=>e.phase==='response');
 const message=page.locator('[data-chat-message-id]').last();await message.waitFor();
 const text=await message.innerText();
 const result={query:'Vật lý là gì?',scope:'Real Chrome Chat UI + current ASGI + local Qwen; existing user/RBAC; source tools only; no replay or model mock',terminal,trace,text};
 const out=new URL('../../backend/reports/manual-control-web/',import.meta.url);await mkdir(out,{recursive:true});
 await writeFile(new URL('qwen-live.json',out),JSON.stringify(result,null,2));
 assert.ok(trace.some(t=>t.phase==='model'&&t.completed),'Need real model trace');
 assert.ok(terminal,'Need terminal trace');
 if(terminal.stop_reason==='ANSWER')assert.ok(trace.some(t=>t.phase==='synthesis_coverage'&&t.status==='completed'));
 console.log(JSON.stringify({terminal:terminal.stop_reason,tools:trace.filter(t=>t.phase==='execution').map(t=>t.tool)}));
} finally {await browser.close();await new Promise(resolve=>server.close(resolve));}
