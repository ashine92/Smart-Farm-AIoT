import assert from 'node:assert/strict';
import { mkdir, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
const browser = await chromium.launch({ headless:true, ...(process.env.CHROME_PATH ? { executablePath:process.env.CHROME_PATH } : {}) });
const evidence = new URL('../../backend/reports/chat-focus-ui/', import.meta.url);
await mkdir(evidence, { recursive:true });
const results = [];
try {
  for (const viewport of [{width:1440,height:900}, {width:1280,height:640}, {width:390,height:844}]) {
    const page = await browser.newPage({ viewport, reducedMotion:viewport.width === 1280 ? 'reduce' : 'no-preference' });
    const errors = []; page.on('pageerror', error => errors.push(error.message));
    await page.addInitScript(() => {
      const exp = Math.floor(Date.now()/1000)+10800;
      localStorage.setItem('accessToken', `test.${btoa(JSON.stringify({type:'access',exp,session_exp:exp}))}.test`);
      localStorage.setItem('userRole','ADMIN'); localStorage.setItem('farmId','farm-focus'); localStorage.setItem('chat_sidebar_open','true');
      window.__voiceConnects=0; window.__voiceCloses=0;
      const OriginalWebSocket = window.WebSocket;
      window.WebSocket = class {
        static CONNECTING=0; static OPEN=1; static CLOSING=2; static CLOSED=3;
        constructor(url) {
          if (!String(url).includes('/voice/ws')) return new OriginalWebSocket(url);
          this.readyState=0; window.__voiceConnects++;
          setTimeout(() => { if(this.readyState===3)return; this.readyState=1; this.onopen?.({}); },20);
        }
        send() {} close() { if(this.readyState===3)return; this.readyState=3; window.__voiceCloses++; this.onclose?.({code:1000}); }
      };
      window.SpeechRecognition=undefined; window.webkitSpeechRecognition=undefined;
      if(navigator.mediaDevices) navigator.mediaDevices.getUserMedia=async()=>{throw new DOMException('Simulated microphone','NotAllowedError');};
      const originalFetch=window.fetch;
      window.fetch=async(url,options)=>{
        if(!String(url).includes('/chat/stream'))return originalFetch(url,options);
        window.__chatRequest=JSON.parse(options.body); window.__streamEnded=false;
        let n=0; const encoder=new TextEncoder();
        return new Response(new ReadableStream({start(controller){
          const timer=setInterval(()=>{
            const content=n===12?'Đã hoàn tất streaming.':`Đang chạy đoạn ${n}. `;
            controller.enqueue(encoder.encode(`data: ${JSON.stringify({content})}\n\n`));
            if(n++===12){clearInterval(timer);controller.enqueue(encoder.encode('data: [DONE]\n\n'));controller.close();window.__streamEnded=true;}
          },120);
        }}),{headers:{'Content-Type':'text/event-stream'}});
      };
    });
    const history=Array.from({length:25},(_,i)=>({id:`msg-${i}`,role:'assistant',content:`Tin nhắn ${i+1}\n\n`+'Nội dung kiểm tra vị trí đọc và bố cục. '.repeat(35)}));
    let actions=[{kind:'approval',action_id:'focus-approval',session_id:'focus-session',assistant_message_id:'msg-24',status:'PENDING',title:'Bật bơm kiểm thử',farm_name:'Vườn kiểm thử',device_name:'Bơm kiểm thử',duration_minutes:5,confirm_label:'Xác nhận bật bơm',expires_at:new Date(Date.now()+300000).toISOString()}];
    const rejects=[];
    await page.route('https://**/*', route=>route.abort());
    await page.route('**/api/v1/**', async route=>{
      const path=new URL(route.request().url()).pathname; let data={};
      if(path.endsWith('/chat/sessions'))data={data:[{id:'focus-session',title:'Hội thoại tập trung'}]};
      else if(path.endsWith('/chat/sessions/focus-session'))data={data:{messages:history}};
      else if(path.endsWith('/chat/actions'))data={interactions:actions};
      else if(path.endsWith('/chat/actions/reject')){rejects.push(route.request().postDataJSON());actions=actions.map(x=>({...x,status:'DECLINED'}));data={status:'declined',message:'Đã hủy yêu cầu an toàn.'};}
      else if(path.endsWith('/chat/tools'))data={data:[{name:'farm.list',description:'Danh sách trang trại',category:'farm',user_role:'ADMIN'}]};
      else if(path.endsWith('/knowledge/projects'))data=[{id:'project-focus',name:'Thử nghiệm',documents:[{id:'doc-focus',title:'Tài liệu kiểm thử tập trung'}]}];
      else if(path.endsWith('/llm/status'))data={provider:'ollama',model:'test',available_providers:[]};
      else if(path.endsWith('/chat/context-preview'))data={data:{farm_context:{active_farm_name:'Vườn kiểm thử'},authorization:{role:'ADMIN',role_label:'Quản trị'},tool_context:{user_usable_count:1}}};
      else if(path.endsWith('/notifications'))data=[];
      await route.fulfill({json:data});
    });
    page.setDefaultTimeout(60000);
    await page.goto(`${process.env.TEST_BASE_URL||'http://127.0.0.1:3001'}/app/chat`,{waitUntil:'domcontentloaded'});
    await page.locator('.chat-focus-toggle').waitFor();
    if(!await page.getByRole('complementary',{name:'Lịch sử hội thoại'}).isVisible())await page.getByRole('button',{name:'Mở rộng thanh lịch sử',exact:true}).click();
    await page.getByText('Hội thoại tập trung',{exact:true}).click();
    const input=page.locator('textarea'), list=page.locator('[data-chat-messages]'), toggle=page.locator('.chat-focus-toggle');
    await input.waitFor(); await page.waitForTimeout(250);
    const dimensions=()=>list.evaluate(el=>({height:el.clientHeight,top:el.scrollTop,gap:el.scrollHeight-el.clientHeight-el.scrollTop,inputBottom:document.querySelector('textarea').getBoundingClientRect().bottom,documentScroll:document.scrollingElement.scrollTop,outerOverflow:document.querySelector('main').scrollHeight-document.querySelector('main').clientHeight}));
    assert.equal(await toggle.getAttribute('aria-pressed'),'false');
    await input.fill('Bản nháp phải được giữ nguyên');
    await page.locator('#chat-image-file-input').setInputFiles({name:'draft.png',mimeType:'image/png',buffer:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j4XcAAAAASUVORK5CYII=','base64')});
    await page.getByAltText('Preview',{exact:true}).waitFor();
    const fileNode=await page.locator('#chat-image-file-input').elementHandle(), before=await dimensions();
    await page.screenshot({path:fileURLToPath(new URL(`before-${viewport.width}.png`,evidence)),fullPage:true});
    await list.evaluate(el=>el.scrollTo({top:el.scrollHeight*.3,behavior:'instant'})); await page.waitForTimeout(80);
    const reading=await dimensions(); await toggle.focus(); await page.keyboard.press('Enter'); await page.waitForTimeout(250);
    const focused=await dimensions();
    assert.equal(await toggle.getAttribute('aria-pressed'),'true');
    assert.equal(await page.locator('[data-focus-region="navigation"]').isVisible(),false);
    assert.equal(await page.locator('[data-focus-region="context"]').isVisible(),false);
    assert.ok(focused.height>before.height+50,JSON.stringify({before,focused}));
    assert.ok(Math.abs(focused.top-reading.top)<3,JSON.stringify({reading,focused}));
    assert.equal(await input.inputValue(),'Bản nháp phải được giữ nguyên');
    assert.equal(await fileNode.evaluate(el=>el.isConnected),true);
    assert.equal(await page.locator('#chat-image-file-input').evaluate(el=>el.files[0].name),'draft.png');
    assert.equal(await page.getByAltText('Preview',{exact:true}).count(),1);
    assert.ok(focused.inputBottom<=viewport.height && focused.documentScroll===0 && focused.outerOverflow<=1);
    await toggle.press('Space'); await page.waitForTimeout(220);
    assert.equal(await toggle.getAttribute('aria-pressed'),'false'); assert.ok(Math.abs((await dimensions()).top-reading.top)<3);
    await page.getByRole('button',{name:/Công cụ MCP:/}).click(); await page.locator('.ec-tool-row').first().click();
    await page.getByRole('searchbox',{name:'Tìm công cụ:'}).fill('farm');
    await toggle.click(); await page.waitForTimeout(180); await toggle.click(); await page.waitForTimeout(180);
    assert.equal(await page.getByRole('searchbox',{name:'Tìm công cụ:'}).inputValue(),'farm');
    assert.match(await page.getByRole('button',{name:/Công cụ MCP:/}).innerText(),/Đang ghim 1/);
    await page.locator('.ec-tools-panel').getByRole('button',{name:'Đóng',exact:true}).click();
    await page.getByRole('button',{name:/Tri thức:/}).click(); await page.getByText('Tài liệu kiểm thử tập trung',{exact:true}).click();
    await page.getByRole('button',{name:'Đóng',exact:true}).click();
    await list.evaluate(el=>el.scrollTo({top:el.scrollHeight,behavior:'instant'})); await page.waitForTimeout(80); await toggle.click(); await page.waitForTimeout(220);
    assert.ok((await dimensions()).gap<3);
    const approval=page.getByRole('region',{name:'Bật bơm kiểm thử'}); await approval.waitFor();
    await page.screenshot({path:fileURLToPath(new URL(`after-${viewport.width}.png`,evidence)),fullPage:true});
    await approval.getByRole('button',{name:'Từ chối',exact:true}).click(); await approval.getByText('Đã hủy yêu cầu an toàn.').waitFor(); assert.equal(rejects.length,1);
    await input.press('Enter'); await page.waitForFunction(()=>window.__chatRequest);
    const request=await page.evaluate(()=>window.__chatRequest);
    assert.deepEqual(request.selected_tools,['farm.list']); assert.deepEqual(request.selected_doc_ids,['Tài liệu kiểm thử tập trung']); assert.equal(request.farm_id,'farm-focus');
    assert.ok(request.image_data.startsWith('data:image/png')); assert.ok(!Object.keys(request).some(key=>key.includes('focus')));
    await toggle.click(); await page.waitForTimeout(200); await toggle.click();
    await page.waitForFunction(()=>window.__streamEnded); await page.getByText('Đã hoàn tất streaming.',{exact:false}).last().waitFor();
    await page.getByRole('button',{name:'Hiện thanh công cụ',exact:true}).click(); await page.waitForTimeout(180);
    await page.getByTitle('Mở Chế độ Hội thoại Giọng nói Trực tiếp (ChatGPT Voice / Gemini Live Style)').first().click();
    await page.waitForFunction(()=>window.__voiceConnects>0); await page.getByRole('button',{name:'Thu nhỏ Live Voice',exact:true}).click(); await page.waitForTimeout(100);
    const voiceBefore=await page.evaluate(()=>({connects:window.__voiceConnects,closes:window.__voiceCloses}));
    await toggle.click(); await page.getByRole('button',{name:'Dừng Live Voice',exact:true}).waitFor(); await page.waitForTimeout(200);
    assert.deepEqual(await page.evaluate(()=>({connects:window.__voiceConnects,closes:window.__voiceCloses})),voiceBefore);
    await page.getByRole('button',{name:'Dừng Live Voice',exact:true}).click(); await page.waitForFunction(before=>window.__voiceCloses>before,voiceBefore.closes);
    assert.equal(await page.evaluate(()=>localStorage.getItem('chat_conversation_focus')),'true');
    await page.reload({waitUntil:'domcontentloaded'}); await toggle.waitFor(); assert.equal(await toggle.getAttribute('aria-pressed'),'true');
    assert.equal(await page.locator('[data-focus-region="navigation"]').isVisible(),false); assert.deepEqual(errors,[]);
    results.push({viewport,beforeHeight:before.height,focusedHeight:focused.height,gainedHeight:focused.height-before.height,readingPositionPreserved:true,draftAndAttachmentPreserved:true,configurationPreserved:true,streamingPreserved:true,voicePreserved:true,approvalUsable:true,reloadPreserved:true});
    console.log(`PASS ${viewport.width}x${viewport.height}: gained ${focused.height-before.height}px; reading/draft/config/stream/voice/approval/reload`);
    await page.close();
  }
  await writeFile(new URL('results.json',evidence),JSON.stringify(results,null,2));
} finally { await browser.close(); }
