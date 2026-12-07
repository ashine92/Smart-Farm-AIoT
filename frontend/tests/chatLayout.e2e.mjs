import assert from 'node:assert/strict';

// Run against a local Vite server. API fixtures keep this independent of the LLM.
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
const browser = await chromium.launch({
  headless: true,
  ...(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {}),
});
const baseURL = process.env.TEST_BASE_URL || 'http://127.0.0.1:3001';
try {
  for (const viewport of [{ width: 1440, height: 900 }, { width: 1024, height: 768 }, { width: 390, height: 844 }]) {
    const page = await browser.newPage({ viewport, reducedMotion: 'reduce' });
    await page.route('https://**/*', route => route.abort());
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.addInitScript(() => {
      const expiry = Math.floor(Date.now() / 1000) + 10800;
      const token = `test.${btoa(JSON.stringify({ type: 'access', exp: expiry, session_exp: expiry }))}.test`;
      localStorage.setItem('accessToken', token);
      localStorage.setItem('userRole', 'ADMIN');
      localStorage.setItem('chat_sidebar_open', String(window.innerWidth > 1024));
    });
    let turns = 0;
    const answer = 'Đây là câu trả lời kiểm tra bố cục khi hội thoại kéo dài. '.repeat(70);
    const table = '\n\n| Trạm cảm biến | Độ ẩm đất | Nhiệt độ | Trạng thái |\n|---|---|---|---|\n' + '| SENSOR_2 | 55% | 28°C | Online |\n'.repeat(8);
    const sensorTrace = [{ tool: 'database.query_sensors', status: 'success', sensor_ledger: {
      title: 'Số liệu kiểm tra SENSOR_2', overall_temporal_status: 'NO_DATA',
      primary_rows: [], secondary_stale_rows: [], requested_metrics: ['soil_moisture'],
    } }];
    const history = [];
    await page.route('**/api/v1/**', async route => {
      const pathname = new URL(route.request().url()).pathname;
      let body = {};
      if (pathname.endsWith('/chat/stream')) {
        turns++;
        const content = answer + table;
        const trace = turns % 2 ? sensorTrace : [];
        history.push({ role: 'user', content: route.request().postDataJSON().message }, { role: 'assistant', content, trace_data: trace });
        const chunks = [content, `\n[AGENT_TRACE]${JSON.stringify(trace)}[/AGENT_TRACE]\n`];
        const failure = turns === 6 ? `data: ${JSON.stringify({ error: 'Không thể lưu câu trả lời vào lịch sử hội thoại. Vui lòng thử lại.' })}\n\n` : '';
        await route.fulfill({ contentType: 'text/event-stream', body: chunks.map(content => `data: ${JSON.stringify({ content })}\n\n`).join('') + failure + 'data: [DONE]\n\n' });
        return;
      }
      if (pathname.endsWith('/chat/sessions')) body = route.request().method() === 'POST'
        ? { data: { id: 'layout-session' } }
        : { data: [{ id: 'layout-session', title: 'Hội thoại kiểm tra' }] };
      else if (pathname.endsWith('/chat/sessions/layout-session')) body = { data: { messages: history } };
      else if (pathname.endsWith('/llm/status')) body = { provider: 'ollama', model: 'test', available_providers: [] };
      else if (pathname.endsWith('/knowledge/projects') || pathname.endsWith('/notifications')) body = [];
      else if (pathname.endsWith('/chat/tools')) body = { tools: [] };
      await route.fulfill({ json: body });
    });
    await page.goto(`${baseURL}/app/chat`, { waitUntil: 'domcontentloaded' });
    const input = page.locator('textarea');
    await input.waitFor();
    const checkLayout = async label => {
      // Allow the scroll animation and message entrance animation to settle.
      await page.waitForTimeout(750);
      const geometry = await input.evaluate(el => {
        const main = document.querySelector('main');
        const header = main.previousElementSibling.getBoundingClientRect();
        const input = el.getBoundingClientRect();
        const messages = [...main.querySelectorAll('div')].find(div => div.classList.contains('overflow-y-auto') && div.classList.contains('scroll-smooth'));
        return {
          headerTop: header.top, headerBottom: header.bottom,
          inputTop: input.top, inputBottom: input.bottom,
          mainScrollTop: main.scrollTop, mainHeight: main.clientHeight, mainScrollHeight: main.scrollHeight,
          messageHeight: messages?.clientHeight, messageScrollHeight: messages?.scrollHeight,
          messageBottomGap: messages && messages.scrollHeight - messages.clientHeight - messages.scrollTop,
          documentScroll: document.scrollingElement.scrollTop,
        };
      });
      assert.ok(geometry.headerTop >= -1, `${label}: header moved: ${JSON.stringify(geometry)}`);
      assert.ok(geometry.inputTop >= geometry.headerBottom && geometry.inputBottom <= viewport.height, `${label}: input outside viewport: ${JSON.stringify(geometry)}`);
      assert.equal(geometry.mainScrollTop, 0, `${label}: outer page scrolled: ${JSON.stringify(geometry)}`);
      assert.ok(geometry.mainScrollHeight <= geometry.mainHeight + 1, `${label}: outer page overflowed: ${JSON.stringify(geometry)}`);
      assert.equal(geometry.documentScroll, 0);
      assert.ok(geometry.messageHeight > 100, `${label}: messages collapsed`);
      if (turns) assert.ok(geometry.messageBottomGap < 30, `${label}: latest message not visible: ${JSON.stringify(geometry)}`);
    };
    await checkLayout('initial');
    for (let i = 1; i <= 5; i++) {
      await input.fill(`Câu hỏi kiểm tra ${i}`);
      await Promise.all([
        page.waitForResponse(response => response.url().endsWith('/chat/stream')),
        input.press('Enter'),
      ]);
      await page.waitForFunction(() => !document.querySelector('textarea')?.disabled);
      await page.getByText('Hoàn thành phản hồi', { exact: false }).last().waitFor();
      const panel = page.getByRole('complementary', { name: 'Artifact Panel bảng số liệu cảm biến' });
      if (i % 2) {
        await page.locator('.ag-ledger').last().waitFor();
        assert.equal(await panel.count(), 0, 'Sensor ledger must not auto-open a duplicate table panel');
      } else {
        await panel.waitFor();
        const inputWidth = await input.evaluate(el => el.getBoundingClientRect().width);
        assert.ok(inputWidth > 80, `Artifact panel collapsed the composer to ${inputWidth}px`);
        await panel.getByRole('button', { name: 'Đóng Artifact Panel', exact: true }).click();
        await panel.waitFor({ state: 'detached' });
      }
      await checkLayout(`turn ${i}`);
    }
    assert.equal(turns, 5);
    if (viewport.width > 1024) {
      await page.reload({ waitUntil: 'domcontentloaded' });
      await input.waitFor();
      const showHistory = page.getByRole('button', { name: 'Mở rộng thanh lịch sử' });
      if (await showHistory.isVisible()) await showHistory.click();
      await page.getByText('Hội thoại kiểm tra', { exact: true }).click();
      await page.getByText('Câu hỏi kiểm tra 5', { exact: true }).waitFor();
      assert.equal(await page.locator('.ag-ledger').count(), 3, 'Sensor replies must render after reload');
      assert.equal(await page.getByText('Farm AI Agent', { exact: true }).count(), 5, 'All five assistant replies must survive reload');
      await checkLayout('restored conversation');
    }
    if (viewport.width === 1440) {
      await input.fill('Kiểm tra khi không lưu được');
      await Promise.all([
        page.waitForResponse(response => response.url().endsWith('/chat/stream')),
        input.press('Enter'),
      ]);
      await page.getByText('Không thể lưu câu trả lời vào lịch sử hội thoại. Vui lòng thử lại.', { exact: true }).waitFor();
      await page.waitForFunction(() => !document.querySelector('textarea')?.disabled);
      assert.equal(await page.getByText('Farm AI Agent', { exact: true }).count(), 6, 'A save failure must not duplicate the streamed reply');
    }
    assert.deepEqual(errors, []);
    console.log(`PASS ${viewport.width}x${viewport.height}: five turns, contained scrolling${viewport.width > 1024 ? ', restored conversation' : ''}`);
    await page.close();
  }
} finally {
  await browser.close();
}
