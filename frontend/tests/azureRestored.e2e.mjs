// Real stored chat/real auth/UI only. No model calls or response replay/mocks.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {writeFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE||'playwright');
const setup=spawnSync('docker',['exec','-e','VERIFY_AZURE_SCOPE=1','smartfarm-backend','python','-m','scripts.synthesis_web_context'],{encoding:'utf8'});
if(setup.status!==0)throw Error('Could not prepare authorized history context');
const identity=JSON.parse(setup.stdout.trim().split('\n').at(-1)); // private access token, never log/persist
assert.ok(identity.restoreSessionId&&identity.restoreSessionTitle);
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH});
try {
 const page=await browser.newPage({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
 await page.addInitScript(user=>{localStorage.setItem('accessToken',user.accessToken);localStorage.setItem('userRole',user.role);localStorage.setItem('farmId',user.farmId);localStorage.setItem('chat_sidebar_open','true');},identity);
 const requests=[];const errors=[];page.on('pageerror',e=>errors.push(e.message));
 page.on('request',r=>{if(r.url().includes('/chat/stream'))requests.push(r.method());});
 await page.goto('http://127.0.0.1:3002/app/chat',{waitUntil:'domcontentloaded'});
 await page.getByText(identity.restoreSessionTitle,{exact:true}).first().click();
 const message=page.locator('[data-chat-message-id]').last();
 await message.getByText('Sự cố mô hình',{exact:true}).waitFor();
 const text=await message.innerText();
 assert.ok(text.includes('chưa xác thực'));assert.ok(!text.includes('Bỏ qua bước gọi Tool'));
 assert.deepEqual(requests,[]);assert.deepEqual(errors,[]);
 await page.getByRole('button',{name:'Thu gọn thanh lịch sử',exact:true}).click();
 await page.locator('aside[aria-label="Lịch sử hội thoại"]').waitFor({state:'hidden'});
 const out=new URL('../../backend/reports/azure-shared-live/',import.meta.url);
 await message.screenshot({path:fileURLToPath(new URL('azure-read-restored-1440.png',out))});
 await page.setViewportSize({width:390,height:950});await message.screenshot({path:fileURLToPath(new URL('azure-read-restored-390.png',out))});
 await writeFile(new URL('azure-read-restored-ui.json',out),JSON.stringify({scope:'Authenticated real stored Azure failure rendered by current UI; zero model requests or mocks',text,errors,stream_requests:requests},null,2));
 console.log('Verified Azure authentication failure UI; no tool bypass or new model request');
} finally {await browser.close();}
