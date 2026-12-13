import assert from 'node:assert/strict';
import { readFile, mkdir, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
const before = process.argv.includes('--before');
const fixture = JSON.parse(await readFile(new URL('../../backend/tests/fixtures/irrigation_analysis.json', import.meta.url)));
const projected = before ? null : JSON.parse(await readFile(new URL('../../backend/reports/irrigation-chat-ui/presentation_fixture.json', import.meta.url)));
const evidence = new URL('../../backend/reports/irrigation-chat-ui/', import.meta.url);
await mkdir(evidence, { recursive: true });
const base = process.env.TEST_BASE_URL || 'http://127.0.0.1:3001';
const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME_PATH });
const outcomes = [];
try {
 for (const width of [1440, 390]) {
  const context = await browser.newContext({ viewport: { width, height: 1000 }, reducedMotion: 'reduce' });
  const page = await context.newPage(); const errors = []; let executions = 0; let releaseFailure;
  page.on('pageerror', e => errors.push(e.message));
  await page.addInitScript(() => {
    const exp = Math.floor(Date.now()/1000)+10800;
    localStorage.setItem('accessToken', `test.${btoa(JSON.stringify({type:'access',exp,session_exp:exp}))}.test`);
    localStorage.setItem('userRole','ADMIN'); localStorage.setItem('farmId','simulated-farm-irrigation');
    localStorage.setItem('chat_sidebar_open','false');
  });
  await page.route('https://**/*', route => route.abort());
  const history = []; let pendingSelection; let selections=0;
  await page.route('**/api/v1/**', async route => {
    const path = new URL(route.request().url()).pathname; let data = {};
    if (path.endsWith('/chat/stream')) {
      executions++;
      const req = route.request().postDataJSON();
      const failed=req.content.includes('SIMULATED — Lỗi');
      if(failed)await new Promise(resolve=>{releaseFailure=resolve;});
      const owner = {session_id:req.session_id,request_id:req.request_id,assistant_message_id:`assistant-${req.request_id}`};
      if(req.content.includes('SIMULATED — Chọn trang trại')) {
        const interaction={...owner,action_id:`selection-${req.request_id}`,kind:'selection',field:'farm_id',status:'PENDING',title:'Chọn trang trại mô phỏng',choices:[{id:fixture.farm_id,label:fixture.farm_name}]};
        pendingSelection=interaction;
        const trace=[{...owner,phase:'response',event_id:`${req.request_id}:paused`,status:'paused',stop_reason:'WAITING_USER'}];
        const content='Vui lòng chọn trang trại để phân tích tưới.';
        history.push({id:`user-${req.request_id}`,role:'user',content:req.content},{id:owner.assistant_message_id,role:'assistant',content,trace_data:trace,metrics:{request_id:req.request_id,interactions:[interaction]}});
        await route.fulfill({contentType:'text/event-stream',body:[{...owner,content,interaction},{...owner,content:`[AGENT_TRACE]${JSON.stringify(trace)}[/AGENT_TRACE]`}].map(e=>`data: ${JSON.stringify(e)}\n\n`).join('')+'data: [DONE]\n\n'});return;
      }
      const result = structuredClone(fixture);
      if (executions===2) Object.assign(result.recommendation, {decision_status:'IRRIGATION_RECOMMENDED',root_zone_depletion_mm:23.41,
        irrigation_quantity:{volume_m3:0,duration_minutes:null,duration_calculation_note:'Chưa có lưu lượng bơm.'}});
      const r = result.recommendation;
      const content = failed?'Không lấy được dữ liệu thời tiết trong thời hạn. Chưa hoàn tất phân tích tưới.':`Phân tích tưới ngày ${result.target_date} — ${result.farm_name}.\n\nGợi ý từ mô hình: ${executions===1?'chưa cần tưới':'nên tưới'}.\n\nTheo mô hình: ${r.rationale_vi} (Dr = ${r.root_zone_depletion_mm} mm; RAW = ${r.readily_available_water_mm} mm; Ks = ${r.water_stress_coefficient_ks}).\n\nLượng nước: mô hình chưa đề xuất cho kết quả này.\n\nThời gian tưới: mô hình chưa đề xuất cho kết quả này.\n\nThông số mô hình chưa được hiệu chuẩn đầy đủ tại trang trại. Cần đối chiếu số đo và kiểm tra thực địa trước khi tưới.\n\nMô hình đang dùng các giả định về đất hoặc cây trồng; kết quả chỉ có giá trị tham khảo trong các giả định đó.\n\nCông cụ có cảnh báo về chất lượng hoặc giới hạn dữ liệu. Chưa nên coi đây là kết luận chắc chắn về tình trạng thực tế.\n\nKết quả hỗ trợ quyết định từ mô hình; chưa phải lệnh bật bơm.`;
      const trace=[{...owner,event_id:`${req.request_id}:exec`,phase:'execution',tool:'irrigation.analyze_need',tool_call_id:`tc-${req.request_id}`,status:'returned',duration_ms:142,output_data:result},
        {...owner,event_id:`${req.request_id}:response`,phase:'response',status:'success',stop_reason:'ANSWER',turn_duration_ms:824}];
      if(!before) {
        const view=structuredClone(projected);
        if(executions===2) {view.recommendation=result.recommendation;view.quantity_availability={volume:'available',duration:'unavailable',reason:'Chưa có lưu lượng bơm.'};}
        if(failed) {
          Object.keys(view).forEach(key=>delete view[key]);
          Object.assign(view,{schema_version:1,analysis_status:'error',data_mode:'SIMULATED',farm_name:result.farm_name,target_date:result.target_date,timezone:result.timezone,recommendation:{},error_message:'Không lấy được dữ liệu thời tiết trong thời hạn.'});
          trace[0].status='error';trace[0].output_data={status:'error',message:view.error_message};trace[1].status='error';trace[1].stop_reason='TIMEOUT';
        }
        trace[1].presentation={schema_version:1,blocks:[{type:'irrigation_analysis',data:view}]};
      }
      // Real Chat streaming/parser/history path; only transport/data are simulated.
      history.push({id:`user-${req.request_id}`,role:'user',content:req.content},{id:owner.assistant_message_id,role:'assistant',content,trace_data:trace,metrics:{request_id:req.request_id}});
      const events=[{...owner,content},...trace.map(trace_event=>({...owner,trace_event})),{...owner,content:`[AGENT_TRACE]${JSON.stringify(trace)}[/AGENT_TRACE]`}];
      await route.fulfill({contentType:'text/event-stream',body:events.map(e=>`data: ${JSON.stringify(e)}\n\n`).join('')+'data: [DONE]\n\n'}); return;
    }
    if(path.endsWith('/chat/actions/select')) {
      selections++;
      const req=route.request().postDataJSON();assert.equal(req.choice_id,fixture.farm_id);assert.equal(req.action_id,pendingSelection.action_id);
      const owner=pendingSelection;
      const trace=[...history.find(row=>row.id===owner.assistant_message_id).trace_data,{request_id:owner.request_id,event_id:`${owner.request_id}:resumed`,phase:'response',status:'success',stop_reason:'ANSWER',presentation:{schema_version:1,blocks:[{type:'irrigation_analysis',data:projected}]}}];
      const payload={message:'Kết quả phân tích tưới sau lựa chọn (SIMULATED).',trace,status:'EXECUTED',action:{...owner,status:'EXECUTED'},metrics:{request_id:owner.request_id,stop_reason:'ANSWER',interaction_pending:false}};
      const row=history.find(row=>row.id===owner.assistant_message_id);row.trace_data=trace;row.metrics={...row.metrics,interactions:[payload.action],continuations:[{action_id:owner.action_id,...payload}]};
      await route.fulfill({json:payload});return;
    }
    if(path.endsWith('/chat/sessions')) data=route.request().method()==='POST'?{data:{id:'irrigation-ui'}}:{data:[{id:'irrigation-ui',title:'Tưới mô phỏng'}]};
    else if(path.endsWith('/chat/sessions/irrigation-ui')) data={data:{id:'irrigation-ui',messages:history}};
    else if(path.endsWith('/chat/actions')) data={interactions:[]};
    else if(path.endsWith('/llm/status')) data={provider:'ollama',model:'SIMULATED UI',available_providers:[]};
    else if(path.endsWith('/chat/tools')) data={tools:[]};
    else if(path.endsWith('/knowledge/projects')||path.endsWith('/notifications')) data=[];
    await route.fulfill({json:data});
  });
  await page.goto(`${base}/app/chat`,{waitUntil:'domcontentloaded',timeout:60000});
  const input=page.locator('textarea'); await input.waitFor();
  const send=async text=>{await input.fill(text);await input.press('Enter');await page.waitForFunction(()=>!document.querySelector('textarea')?.disabled);};
  await send('SIMULATED — Hôm nay trang trại có cần tưới không?');
  if(before) await page.getByText('Phân tích tưới ngày',{exact:false}).first().waitFor();
  if(!before) {
    const card=page.getByRole('region',{name:'Phân tích tưới',exact:true}); await card.waitFor();
    assert.equal(await card.count(),1);
    await card.getByText('5,87',{exact:true}).waitFor();
    assert.equal(await card.getByText('Tham số đất/cây chưa được hiệu chuẩn đầy đủ.',{exact:true}).count(),1);
    assert.equal(await page.getByText('Quá trình suy luận Agentic RAG',{exact:true}).count(),0);
    assert.equal(await card.getByRole('button').count(),0);
  }
  await page.locator('[data-chat-message-id]').last().evaluate(el=>{
    const scroll=el.closest('[data-chat-messages]');
    scroll.scrollTop+=el.getBoundingClientRect().top-scroll.getBoundingClientRect().top-10;
  });
  await page.waitForTimeout(350);
  await page.screenshot({path:fileURLToPath(new URL(`${before?'before':'after'}-${width}.png`,evidence)),fullPage:true});
  if(!before) {
    const owner=await page.getByRole('region',{name:'Phân tích tưới',exact:true}).evaluate(el=>el.closest('[data-chat-message-id]').dataset.chatMessageId);
    await page.getByRole('button',{name:'Tập trung hội thoại',exact:true}).click();
    await page.screenshot({path:fileURLToPath(new URL(`after-focus-${width}.png`,evidence)),fullPage:true});
    await send('SIMULATED — Phân tích lượt thứ hai, giữ số 0 và thiếu lưu lượng.');
    const cards=page.getByRole('region',{name:'Phân tích tưới',exact:true}); await cards.nth(1).waitFor();
    assert.equal(await cards.count(),2); assert.equal(await cards.first().evaluate(el=>el.closest('[data-chat-message-id]').dataset.chatMessageId),owner);
    await cards.first().getByText('5,87',{exact:true}).waitFor(); await cards.nth(1).getByText('23,41',{exact:true}).waitFor();
    await cards.nth(1).getByText('0 m³',{exact:true}).waitFor(); await cards.nth(1).getByText('Chưa có lưu lượng bơm.',{exact:true}).waitFor();
    await input.fill('Bản nháp được giữ khi mở chi tiết');
    await cards.first().evaluate(el=>{const scroll=el.closest('[data-chat-messages]');scroll.scrollTop+=el.getBoundingClientRect().top-scroll.getBoundingClientRect().top-10;});
    await page.waitForTimeout(100);
    const details=cards.first().getByText('Xem căn cứ và dữ liệu đầu vào',{exact:true});
    await details.focus();await page.keyboard.press('Enter');
    await page.waitForTimeout(100);
    // Focusing a below-viewport summary may scroll it into view; the component
    // itself must not jump to the conversation bottom on the resulting resize.
    assert.ok(await page.locator('[data-chat-messages]').evaluate(el=>el.scrollTop)<await page.locator('[data-chat-messages]').evaluate(el=>el.scrollHeight-el.clientHeight)-20);
    assert.equal(await input.inputValue(),'Bản nháp được giữ khi mở chi tiết'); assert.equal(executions,2);
    const overflow=await cards.evaluateAll(els=>els.some(el=>el.scrollWidth>el.clientWidth+1)); assert.equal(overflow,false);
    await page.screenshot({path:fileURLToPath(new URL(`after-two-turns-${width}.png`,evidence)),fullPage:true});
    await page.reload({waitUntil:'domcontentloaded'});
    const showHistory=page.getByRole('button',{name:'Mở rộng thanh lịch sử',exact:true});
    if(await showHistory.isVisible())await showHistory.click();
    await page.getByText('Tưới mô phỏng',{exact:true}).first().click();
    await page.getByRole('region',{name:'Phân tích tưới',exact:true}).nth(1).waitFor(); assert.equal(executions,2);
    await input.fill('SIMULATED — Lỗi dịch vụ thời tiết');
    await Promise.all([page.waitForRequest(req=>req.url().endsWith('/chat/stream')),input.press('Enter')]);
    await page.getByText('Đang gửi yêu cầu…',{exact:true}).waitFor();
    assert.equal(await input.isDisabled(),true);
    assert.equal(await page.getByRole('region',{name:'Phân tích tưới',exact:true}).count(),2,'No old result is reused as the new result while waiting');
    releaseFailure();await page.waitForFunction(()=>!document.querySelector('textarea')?.disabled);
    await page.locator('.chat-processing-progress.is-error').getByText('Hết thời gian xử lý',{exact:true}).waitFor();
    const failureCard=page.getByRole('region',{name:'Phân tích tưới',exact:true}).nth(2);
    await failureCard.getByText('Lỗi phân tích',{exact:true}).waitFor();
    assert.equal(await failureCard.locator('.irrigation-metrics').count(),0);
    await page.screenshot({path:fileURLToPath(new URL(`after-timeout-${width}.png`,evidence)),fullPage:true});
    await send('SIMULATED — Chọn trang trại trước khi phân tích');
    const selection=page.getByRole('region',{name:'Chọn trang trại mô phỏng',exact:true});await selection.waitFor();
    assert.equal(await page.getByRole('region',{name:'Phân tích tưới',exact:true}).count(),3);
    const selectionOwner=await selection.evaluate(el=>el.closest('[data-chat-message-id]').dataset.chatMessageId);
    await selection.getByRole('combobox').selectOption(fixture.farm_id);await selection.getByRole('button',{name:'Xác nhận',exact:true}).click();
    await selection.getByText('Đã chọn đối tượng',{exact:true}).waitFor();
    const resumed=page.locator(`[data-chat-message-id="${selectionOwner}"]`);
    await resumed.getByRole('region',{name:'Phân tích tưới',exact:true}).waitFor();
    assert.equal(await resumed.getByRole('region',{name:'Phân tích tưới',exact:true}).count(),1);
    assert.equal(await resumed.locator('[data-action-result]').count(),0,'Full presentation is rendered once in owner, not repeated as continuation prose');
    assert.equal(selections,1);
    await page.reload({waitUntil:'domcontentloaded'});
    const historyToggle=page.getByRole('button',{name:'Mở rộng thanh lịch sử',exact:true});if(await historyToggle.isVisible())await historyToggle.click();
    await page.getByText('Tưới mô phỏng',{exact:true}).first().click();
    await page.locator(`[data-chat-message-id="${selectionOwner}"]`).getByRole('region',{name:'Phân tích tưới',exact:true}).waitFor();
    assert.equal(await page.locator(`[data-chat-message-id="${selectionOwner}"]`).locator('[data-action-result]').count(),0);
  }
  assert.deepEqual(errors,[]); outcomes.push({mode:before?'before':'after',width,simulated:true,chatRequests:executions,selections,errors,
    turns:history.filter(row=>row.role==='assistant').map(row=>({assistant_message_id:row.id,request_id:row.metrics.request_id,trace:row.trace_data}))});
  await context.close();
 }
} finally {await browser.close();await writeFile(new URL(before?'before.json':'after.json',evidence),JSON.stringify(outcomes,null,2));}
console.log(JSON.stringify(outcomes.map(({turns,...summary})=>summary)));
