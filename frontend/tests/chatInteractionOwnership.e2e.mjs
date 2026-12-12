import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { mkdir, writeFile, unlink } from 'node:fs/promises';
import { execFileSync } from 'node:child_process';
import { randomUUID } from 'node:crypto';
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
const base = process.env.TEST_BASE_URL || 'http://127.0.0.1:3000';
const before = process.argv.includes('--before');
const evidence = new URL(process.env.UI_EVIDENCE_DIR || '../../backend/reports/chat-action-ownership/', import.meta.url);
await mkdir(evidence, { recursive: true });
let beforeFile;
if (before) {
  beforeFile = new URL(`../src/pages/__ChatBeforeOwnership_${randomUUID()}.jsx`, import.meta.url);
  const source = execFileSync('git', ['show', 'HEAD:frontend/src/pages/Chat.jsx'], { encoding: 'utf8' });
  await writeFile(beforeFile, source);
}
const browser = await chromium.launch({ headless: true, ...(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {}) });
const outcomes = [];
try {
 for (const width of before ? [1440] : [1440, 390]) {
  const context=await browser.newContext({viewport:{width,height:1050},reducedMotion:'reduce'});
  const page = await context.newPage();
  page.setDefaultTimeout(20000);
  const errors = [], writes = [], releases = new Map();
  let documentNavigations=0,chatRequests=0;
  page.on('framenavigated',frame=>{if(frame===page.mainFrame())documentNavigations++;});
  page.on('pageerror', e => errors.push(e.message));
  await page.addInitScript(() => {
    const exp = Math.floor(Date.now()/1000)+10800;
    localStorage.setItem('accessToken', `test.${btoa(JSON.stringify({type:'access',exp,session_exp:exp}))}.test`);
    localStorage.setItem('userRole','ADMIN'); localStorage.setItem('farmId','farm-a');
    localStorage.setItem('chat_sidebar_open',String(innerWidth>1024));
  });
  await page.route('https://**/*', route => route.abort());
  if (before) await page.route('**/src/pages/Chat.jsx*', async route => {
    const url = new URL(route.request().url()); url.pathname = `/src/pages/${beforeFile.pathname.split('/').at(-1)}`;
    await route.fulfill({ response: await route.fetch({ url: url.href }) });
  });
  const histories = { s1: [], s2: [] }, actions = new Map();
  let restart = false;
  const hold = name => new Promise(resolve => releases.set(name, resolve));
  await page.route('**/api/v1/**', async route => {
    const url = new URL(route.request().url()), path = url.pathname;
    let data = {};
    if (path.endsWith('/chat/stream')) {
      chatRequests++;
      assert.equal(route.request().postDataJSON().selected_device_id, undefined, 'Action selection must not leak an implicit device hint into another turn');
      const request = route.request().postDataJSON(), text = request.content;
      const owner = { session_id: request.session_id, request_id: request.request_id, assistant_message_id: `assistant-${request.request_id}` };
      const history = histories[request.session_id];
      history.push({id:`user-${request.request_id}`,role:'user',content:text});
      const isAction = text.startsWith('GPS ') || text.startsWith('Chọn ');
      const interaction = isAction ? { ...owner, kind:text.startsWith('Chọn ')?'selection':'approval', field:'device_id',
        action_id:`action-${request.request_id}`,status:text==='GPS expired'?'EXPIRED':'PENDING',
        title:text, farm_id:'farm-a', farm_name:'Vườn mô phỏng',
        choices:[{id:'device-fixture',label:'Bơm mô phỏng'}], confirm_label:'Xác nhận mô phỏng',
        proposed_coordinates:{latitude:0,longitude:106}, expires_at:new Date(Date.now()+300000).toISOString() } : null;
      if(interaction) actions.set(interaction.action_id, interaction);
      const content = `Giải thích ${text}`;
      history.push({id:owner.assistant_message_id,role:'assistant',content,
        metrics:{request_id:request.request_id,interaction_pending:!!interaction,interactions:interaction?[{...interaction}]:[]}});
      if(text==='B đang stream') await hold('stream-B');
      const events = [{...owner,content}, ...(interaction?[{...owner,interaction},{...owner,interaction}]:[])];
      await route.fulfill({contentType:'text/event-stream',body:events.map(event=>`data: ${JSON.stringify(event)}\n\n`).join('')+'data: [DONE]\n\n'});
      return;
    }
    if(path.includes('/chat/actions/')) {
      const body = route.request().postDataJSON(), item = actions.get(body.action_id);
      writes.push({url:path,body});
      assert.ok(item && body.session_id===item.session_id);
      if(['GPS A','GPS draft','GPS late','GPS scroll'].includes(item.title)) await hold(item.title);
      const rejected=path.endsWith('/reject');
      const status = rejected?'DECLINED':item.title==='GPS cancelled'?'CANCELLED':item.title==='GPS error'?'FAILED':item.title==='GPS accepted'?'APPROVED':'EXECUTED';
      const message=`Kết quả ${item.title}: ${status} (mô phỏng)`;
      item.status=status;
      for(const row of histories[item.session_id]) if(row.id===item.assistant_message_id) {
        row.metrics.interactions=row.metrics.interactions.map(action=>action.action_id===item.action_id?{...item}:action);
        row.metrics.continuations=[{action_id:item.action_id,message}];
      }
      await route.fulfill({status:status==='FAILED'?503:200,json:{...item,status,message,action:{...item}}}); return;
    }
    if(path.endsWith('/chat/actions')) data={interactions:restart?[]:[...actions.values()].filter(item=>item.session_id===url.searchParams.get('session_id'))};
    else if(path.endsWith('/chat/sessions')) data=route.request().method()==='POST'?{data:{id:'s1'}}:{data:[{id:'s1',title:'Phiên một'},{id:'s2',title:'Phiên hai'}]};
    else if(path.endsWith('/chat/sessions/s1')||path.endsWith('/chat/sessions/s2')) {
      const session=path.split('/').at(-1);
      const rows=structuredClone(histories[session]);
      if(restart) for(const row of rows) for(const item of row.metrics?.interactions||[]) if(item.status==='PENDING') {
        item.status='EXPIRED';item.resumable=false;item.message='Yêu cầu không còn khả năng tiếp tục an toàn.';
      }
      data={data:{id:session,messages:rows}};
    } else if(path.endsWith('/llm/status')) data={provider:'ollama',model:'simulator',available_providers:[]};
    else if(path.endsWith('/chat/tools')) data={tools:[]};
    else if(path.endsWith('/knowledge/projects')||path.endsWith('/notifications')) data=[];
    await route.fulfill({json:data});
  });
  await page.goto(`${base}/app/chat`,{waitUntil:'domcontentloaded',timeout:60000});
  const input=page.locator('textarea'); await input.waitFor();
  const navigate = async title => {
    const show = page.getByRole('button',{name:'Mở rộng thanh lịch sử',exact:true});
    if(await show.isVisible()) await show.click();
    await page.getByText(title,{exact:true}).first().click();
  };
  const send=async text=>{await input.fill(text);await input.press('Enter');await page.waitForFunction(()=>!document.querySelector('textarea')?.disabled);await page.getByText(`Giải thích ${text}`,{exact:true}).waitFor();};
  const card=title=>page.getByRole('region',{name:title,exact:true});
  const ownerId=async locator=>locator.evaluate(el=>el.closest('[data-chat-message-id]')?.getAttribute('data-chat-message-id')||null);
  await send('GPS A'); const a=card('GPS A'); await a.waitFor();
  assert.equal(await a.count(),1);
  const originalOwner=await ownerId(a);
  if(!before) assert.ok(originalOwner);
  await a.getByRole('button',{name:'Xác nhận mô phỏng'}).evaluate(button=>{button.click();button.click();});
  await a.getByText('Đang xử lý…',{exact:true}).waitFor();
  if(before) {
    releases.get('GPS A')();
    await a.getByText('Kết quả GPS A:',{exact:false}).waitFor();
    await send('B hoàn tất');
    assert.equal(await ownerId(a),null,'Baseline must reproduce global unowned card');
    const geometry=await a.evaluate(el=>({cardTop:el.getBoundingClientRect().top, parent:el.parentElement.className}));
    await page.screenshot({path:fileURLToPath(new URL('before-approve-then-B.png',evidence)),fullPage:true});
    outcomes.push({mode:'before',width,cardOwner:null,geometry,writes:writes.length});
    await page.close(); continue;
  }
  await input.fill('B đang stream');
  await Promise.all([page.waitForRequest(request=>request.url().endsWith('/chat/stream')&&request.postDataJSON().content==='B đang stream'), input.press('Enter')]);
  releases.get('GPS A')();
  try { await a.getByText('Kết quả GPS A:',{exact:false}).waitFor(); }
  catch (error) { console.log('CARD DEBUG:', await a.innerHTML()); throw error; }
  assert.equal(await input.isDisabled(),true,'A callback must not stop B streaming');
  if(process.env.TEST_VISIBILITY==='1') {
    const before={navigations:documentNavigations,requests:chatRequests};
    const other=await page.context().newPage();await other.goto('about:blank');await other.bringToFront();
    await new Promise(resolve=>setTimeout(resolve,1500));await page.bringToFront();await other.close();
    assert.equal(documentNavigations,before.navigations,'tab focus must not navigate the chat document');
    assert.equal(chatRequests,before.requests,'visibility must not replay the agent request');
    assert.equal(await input.isDisabled(),true,'agent B must remain active after tab focus');
  }
  assert.equal(await ownerId(a),originalOwner);
  assert.equal(writes.filter(write=>write.body.action_id===awaitActionId(actions,'GPS A')).length,1);
  releases.get('stream-B')(); await page.waitForFunction(()=>!document.querySelector('textarea')?.disabled);
  await page.getByText('Giải thích B đang stream',{exact:true}).waitFor();
  const order=await page.locator('[data-chat-message-id]').evaluateAll(elements=>elements.map(el=>el.getAttribute('data-chat-message-id')));
  assert.equal(await a.count(),1);
  await a.scrollIntoViewIfNeeded();
  await page.waitForTimeout(400);
  await page.screenshot({path:fileURLToPath(new URL(`after-approve-then-B-${width}.png`,evidence)),fullPage:true});
  // Late/replayed pending snapshots cannot reopen A or move it under B.
  const actionA=[...actions.values()].find(item=>item.title==='GPS A');
  await page.evaluate(item=>{window.dispatchEvent(new CustomEvent('chat_interaction',{detail:{...item,status:'PENDING'}}));},actionA);
  assert.equal(await a.getByRole('button').count(),0);
  assert.deepEqual(await page.locator('[data-chat-message-id]').evaluateAll(elements=>elements.map(el=>el.getAttribute('data-chat-message-id'))),order);
  await send('GPS draft'); const draftCard=card('GPS draft');
  await draftCard.getByRole('button',{name:'Xác nhận mô phỏng'}).click();
  await input.fill('Bản nháp phải được giữ nguyên');
  await page.locator('#chat-image-file-input').setInputFiles({name:'fixture.png',mimeType:'image/png',buffer:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScLbtAAAAABJRU5ErkJggg==','base64')});
  releases.get('GPS draft')(); await draftCard.getByText('Kết quả GPS draft:',{exact:false}).waitFor();
  assert.equal(await input.inputValue(),'Bản nháp phải được giữ nguyên');
  assert.equal(await page.locator('#chat-image-file-input').evaluate(el=>el.files[0]?.name),'fixture.png');
  await input.fill(''); await page.locator('#chat-image-file-input').setInputFiles([]);
  for(const title of ['GPS reject','GPS cancelled','GPS error','GPS accepted','GPS expired','Chọn bơm']) {
    await send(title); const current=card(title); await current.waitFor();
    const id=await ownerId(current); assert.ok(id);
    if(title==='GPS expired') {assert.equal(await current.getByRole('button').count(),0);continue;}
    if(title==='Chọn bơm') await current.getByRole('combobox').selectOption('device-fixture');
    await current.getByRole('button',{name:title==='GPS reject'?'Từ chối':'Xác nhận mô phỏng',exact:true}).click();
    await current.getByText(`Kết quả ${title}:`,{exact:false}).waitFor();
    assert.equal(await ownerId(current),id);
    assert.equal(await a.getAttribute('data-action-status'),'EXECUTED');
    if(title==='GPS accepted') assert.equal(await current.getAttribute('data-action-status'),'APPROVED');
  }
  // Updating an older card while reading above never forces a jump to bottom.
  await send('GPS scroll'); const scrollCard=card('GPS scroll');
  await scrollCard.getByRole('button',{name:'Xác nhận mô phỏng'}).click();
  const scroll=page.locator('[data-chat-messages]');
  await scroll.evaluate(el=>{el.scrollTop=0;el.dispatchEvent(new Event('scroll',{bubbles:true}));});
  const oldTop=await scroll.evaluate(el=>el.scrollTop);
  releases.get('GPS scroll')(); await scrollCard.getByText('Kết quả GPS scroll:',{exact:false}).waitFor();
  await page.waitForTimeout(150);
  assert.ok(Math.abs(await scroll.evaluate(el=>el.scrollTop)-oldTop)<=1,'Old action update forced reader to bottom');
  await send('GPS late'); const late=card('GPS late'); await late.getByRole('button',{name:'Xác nhận mô phỏng'}).click();
  await scroll.evaluate(el=>{el.scrollTop=0;el.dispatchEvent(new Event('scroll',{bubbles:true}));});
  const scrollTop=await scroll.evaluate(el=>el.scrollTop);
  const focus=page.getByRole('button',{name:'Tập trung hội thoại',exact:true});
  await focus.click();
  assert.equal(await page.getByRole('button',{name:'Hiện thanh công cụ',exact:true}).getAttribute('aria-pressed'),'true');
  // Navigate with approval in flight. Only stored history may expose its result on return.
  await page.getByRole('button',{name:'Hiện thanh công cụ',exact:true}).click();
  const openHistory=page.getByRole('button',{name:'Mở rộng thanh lịch sử',exact:true});
  if(await openHistory.isVisible()) await openHistory.click();
  await navigate('Phiên hai');
  releases.get('GPS late')(); await new Promise(resolve=>setTimeout(resolve,300));
  assert.equal(await card('GPS late').count(),0);
  await input.fill('Bản nháp phiên hai');
  await page.evaluate(item=>window.dispatchEvent(new CustomEvent('chat_interaction',{detail:item})),actionA);
  assert.equal(await card('GPS A').count(),0);
  assert.equal(await input.inputValue(),'Bản nháp phiên hai');
  await navigate('Phiên một');
  try { await card('GPS late').getByText('Kết quả GPS late:',{exact:false}).waitFor(); }
  catch(error) {
    const item=[...actions.values()].find(item=>item.title==='GPS late');
    console.log('RESTORE FIXTURE:', JSON.stringify(histories.s1.find(row=>row.id===item.assistant_message_id)));
    console.log('RESTORE CARD:',await card('GPS late').count(),await card('GPS late').allTextContents());
    await page.screenshot({path:fileURLToPath(new URL(`restore-failure-${width}.png`,evidence)),fullPage:true});
    throw error;
  }
  assert.ok(await ownerId(card('GPS late')));
  await input.fill(''); await send('GPS pending reload');
  restart=true;
  await page.reload({waitUntil:'domcontentloaded'});
  const show=page.getByRole('button',{name:'Mở rộng thanh lịch sử',exact:true});if(await show.isVisible()) await show.click();
  await navigate('Phiên một');
  await card('GPS pending reload').waitFor();
  assert.equal(await card('GPS pending reload').getAttribute('data-action-status'),'EXPIRED');
  assert.equal(await card('GPS pending reload').getByRole('button').count(),0);
  assert.equal(await card('GPS A').getAttribute('data-action-status'),'EXECUTED');
  assert.equal(await ownerId(card('GPS A')),originalOwner);
  assert.ok(await input.evaluate(el=>el.getBoundingClientRect().bottom<=innerHeight));
  assert.deepEqual(errors,[]);
  await page.screenshot({path:fileURLToPath(new URL(`restored-${width}.png`,evidence)),fullPage:true});
  outcomes.push({mode:'after',width,originalOwner,order,lateSessionIsolated:true,reloadExpired:true,
    writes:writes.length,scrollTopBeforeNavigation:scrollTop,errors});
  await writeFile(new URL('after.json',evidence),JSON.stringify(outcomes,null,2));
  console.log(`PASS ${width}: in-place ownership, A/B streaming, replay, double click, draft/file, terminal states, session switch, reload`);
  await page.close();
 }
 await writeFile(new URL(before?'before.json':'after.json',evidence),JSON.stringify(outcomes,null,2));
} finally {
 await browser.close();
 if(beforeFile) await unlink(beforeFile);
}
function awaitActionId(actions,title){return [...actions.values()].find(item=>item.title===title).action_id;}
