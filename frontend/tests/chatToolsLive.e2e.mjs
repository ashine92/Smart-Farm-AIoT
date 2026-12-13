// Opt-in local diagnostic. Real read-only HTTP/DB, no chat/tool execution.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {writeFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
if(process.env.VERIFY_LIVE_CHAT_TOOLS!=='1')throw new Error('Set VERIFY_LIVE_CHAT_TOOLS=1 for the local read-only check');
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE||'playwright');
// JWT remains in process/browser memory; never print or persist credentials.
const setup=`import asyncio,json,logging
from sqlalchemy import select
from app.core.database import get_session_context
from app.core.security import create_access_token
from app.models.user import User
from app.models.farm import Farm
from datetime import timedelta
logging.disable(logging.CRITICAL)
async def main():
 async with get_session_context() as db:
  user=(await db.execute(select(User).where(User.role=='ADMIN',User.is_active.is_(True)).limit(1))).scalars().one()
  farm=(await db.execute(select(Farm.id).limit(1))).scalar_one()
  print(json.dumps({'token':create_access_token({'sub':str(user.id),'role':'ADMIN'},expires_delta=timedelta(minutes=5)),'farm':str(farm)}))
asyncio.run(main())`;
let identity;
try{identity=JSON.parse(execFileSync('docker',['exec','smartfarm-backend','python','-c',setup],{encoding:'utf8',stdio:['pipe','pipe','pipe']}));}
catch{throw new Error('Cannot initialize authorized local read-only diagnostic');}
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH});
const result={mode:'LIVE read-only HTTP via nginx; real frontend, authentication and DB',frontend_base:process.env.TEST_BASE_URL||'http://127.0.0.1:3001/app/chat',tools:[],other_gets:[],blocked_writes:0,max_ui_tools_inflight:0,page_errors:[]};
let inFlight=0;
try {
 const context=await browser.newContext({viewport:{width:1440,height:1000}});const page=await context.newPage();
 await page.addInitScript(({token,farm})=>{localStorage.setItem('accessToken',token);localStorage.setItem('userRole','ADMIN');localStorage.setItem('farmId',farm);localStorage.setItem('chat_sidebar_open','false');},identity);
 page.on('pageerror',e=>result.page_errors.push(e.name));
 await page.route('https://**/*',route=>route.abort());
 await page.route('**/api/v1/**',async route=>{
  if(route.request().method()!=='GET'){result.blocked_writes++;await route.abort();return;}
  const url=new URL(route.request().url());const isTools=url.pathname==='/api/v1/chat/tools';const started=performance.now();
  if(isTools){inFlight++;result.max_ui_tools_inflight=Math.max(result.max_ui_tools_inflight,inFlight);}
  try{
   const response=await route.fetch({url:'http://127.0.0.1'+url.pathname+url.search,timeout:15000});
   const item={path:url.pathname,status:response.status(),total_ms:Math.round(performance.now()-started)};
   if(isTools){const data=await response.json();item.tool_count=data.data?.length||0;result.tools.push(item);}else result.other_gets.push(item);
   await route.fulfill({response});
  }catch(error){
   // Playwright transport errors include request headers in their default log.
   // Record only the exception class; never rethrow the credential-bearing log.
   (isTools?result.tools:result.other_gets).push({path:url.pathname,status:0,error:error.name,total_ms:Math.round(performance.now()-started)});
   await route.abort().catch(()=>{});
  }finally{if(isTools)inFlight--;}
 });
 await page.goto(process.env.TEST_BASE_URL||'http://127.0.0.1:3001/app/chat',{waitUntil:'domcontentloaded',timeout:60000});
 const input=page.locator('textarea');await input.waitFor();
 await page.waitForFunction(()=>document.body.innerText.includes('khả dụng'));
 await input.fill('DRAFT — kiểm tra tải danh mục; không gửi chat.');
 for(let i=0;i<12;i++){
  await page.evaluate(()=>{for(let j=0;j<10;j++){window.dispatchEvent(new Event('focus'));document.dispatchEvent(new Event('visibilitychange'));}});
  await page.waitForTimeout(500);
 }
 // Further concurrent GETs reproduce API contention, not only isolated calls.
 for(let round=0;round<5;round++){
  await Promise.all(Array.from({length:3},async()=>{
   const start=performance.now();let response;
   try{response=await context.request.get('http://127.0.0.1/api/v1/chat/tools',{headers:{Authorization:'Bearer '+identity.token},timeout:15000});}
   catch{result.tools.push({path:'/api/v1/chat/tools',origin:'concurrent_probe',status:0,error:'TransportError',total_ms:Math.round(performance.now()-start)});return;}
   const data=await response.json();result.tools.push({path:'/api/v1/chat/tools',origin:'concurrent_probe',status:response.status(),total_ms:Math.round(performance.now()-start),tool_count:data.data?.length||0});
  }));
 }
 await page.waitForTimeout(1000);
 assert.equal(await input.inputValue(),'DRAFT — kiểm tra tải danh mục; không gửi chat.');
 assert.ok(result.tools.length>=15);
 assert.ok(result.tools.every(r=>r.status===200&&r.tool_count>0));
 assert.equal(result.max_ui_tools_inflight,1);
 assert.equal(result.blocked_writes,0);
 assert.deepEqual(result.page_errors,[]);
 await page.screenshot({path:fileURLToPath(new URL('../../backend/reports/chat-tools-web.png',import.meta.url))});
 result.passed=true;
} finally {
 await browser.close();await writeFile(new URL('../../backend/reports/chat-tools-web.json',import.meta.url),JSON.stringify(result,null,2));
}
console.log(JSON.stringify({passed:result.passed,count:result.tools.length,statuses:[...new Set(result.tools.map(r=>r.status))],max_ui_tools_inflight:result.max_ui_tools_inflight,blocked_writes:result.blocked_writes,max_ms:Math.max(...result.tools.map(r=>r.total_ms))}));
