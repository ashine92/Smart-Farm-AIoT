// Real chat renderer, with delivery results from backend integration tests.
import assert from 'node:assert/strict';
import { readFile, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
const folder = new URL('../../backend/reports/irrigation-delivery/', import.meta.url);
const fixtures = await Promise.all(['complete', 'gap'].map(async name => JSON.parse(await readFile(new URL(`${name}.json`, folder)))));
const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME_PATH, args: ['--no-proxy-server'] });
const results = [];
try {
  for (const theme of ['light', 'dark']) for (const width of [1440, 390, 320]) {
    const context = await browser.newContext({ viewport: { width, height: 950 }, reducedMotion: 'reduce' });
    const page = await context.newPage(); const errors = []; let calls = 0;
    page.on('pageerror', e => errors.push(e.message));
    await page.addInitScript(({ theme, farm }) => {
      const exp = Math.floor(Date.now() / 1000) + 10800;
      localStorage.setItem('theme', theme);
      localStorage.setItem('accessToken', `test.${btoa(JSON.stringify({ type: 'access', exp, session_exp: exp }))}.test`);
      localStorage.setItem('userRole', 'ADMIN'); localStorage.setItem('farmId', farm);
      localStorage.setItem('chat_sidebar_open', 'false');
    }, { theme, farm: fixtures[0].irrigation_history.farm_id });
    await page.route('https://**/*', r => r.abort());
    await page.routeWebSocket('**/*', socket => socket.close());
    const history = [];
    await page.route('**/api/**', async route => {
      const req = route.request(), path = new URL(req.url()).pathname;
      assert.equal(path.includes('/pump'), false, 'UI analysis never requests pump control');
      if (path.endsWith('/chat/stream')) {
        const body = req.postDataJSON();
        const fixture = fixtures[Math.min(calls++, 1)];
        const owner = { session_id: body.session_id, request_id: body.request_id, assistant_message_id: `answer-${body.request_id}` };
        const trace = [{ ...owner, event_id: `${body.request_id}:response`, phase: 'response', status: 'success', stop_reason: 'ANSWER',
          presentation: { schema_version: 1, blocks: [{ type: 'irrigation_analysis', data: { ...fixture.presentation, data_mode: 'SIMULATED' } }] } }];
        history.push({ id: `user-${body.request_id}`, role: 'user', content: body.content },
          { id: owner.assistant_message_id, role: 'assistant', content: 'Phân tích lượng tưới từ fixture backend.', trace_data: trace, metrics: { request_id: body.request_id } });
        const chunks = [{ ...owner, content: 'Phân tích lượng tưới từ fixture backend.' },
          { ...owner, content: `[AGENT_TRACE]${JSON.stringify(trace)}[/AGENT_TRACE]` }];
        return route.fulfill({ contentType: 'text/event-stream', body: chunks.map(c => `data: ${JSON.stringify(c)}\n\n`).join('') + 'data: [DONE]\n\n' });
      }
      let data = {};
      if (path.endsWith('/chat/sessions')) data = req.method() === 'POST' ? { data: { id: 'delivery-ui' } } : { data: [{ id: 'delivery-ui', title: 'SIMULATED · Lượng tưới' }] };
      else if (path.endsWith('/chat/sessions/delivery-ui')) data = { data: { id: 'delivery-ui', messages: history } };
      else if (path.endsWith('/chat/actions')) data = { interactions: [] };
      else if (path.endsWith('/llm/status')) data = { provider: 'ollama', model: 'SIMULATED', available_providers: [] };
      else if (path.endsWith('/chat/tools')) data = { tools: [] };
      else if (path.endsWith('/knowledge/projects') || path.endsWith('/notifications')) data = [];
      return route.fulfill({ json: data });
    });
    await page.goto((process.env.TEST_BASE_URL || 'http://127.0.0.1:3003') + '/app/chat', { waitUntil: 'domcontentloaded' });
    const input = page.locator('textarea'); await input.waitFor();
    const send = async text => { await input.fill(text); await input.press('Enter'); };
    await send('SIMULATED · Phân tích khu zone-a với dữ liệu đầy đủ');
    const cards = page.getByRole('region', { name: 'Phân tích tưới', exact: true });
    await cards.first().waitFor();
    const complete = cards.first().getByRole('region', { name: 'Lịch sử lượng tưới' });
    await complete.waitFor();
    await complete.locator('.irrigation-delivery-day').last().locator('summary').click();
    await complete.getByText('Ước tính từ lưu lượng hiệu chuẩn', { exact: true }).waitFor();
    await input.fill('Giữ bản nháp khi xem nguồn');
    await complete.locator('.irrigation-delivery-day').last().locator('summary').click();
    assert.equal(await input.inputValue(), 'Giữ bản nháp khi xem nguồn');
    await send('SIMULATED · Phân tích khu zone-a có khoảng mất dữ liệu');
    await cards.nth(1).waitFor();
    await cards.nth(1).getByText('Chưa đủ dữ liệu', { exact: true }).waitFor();
    const partial = cards.nth(1).getByRole('region', { name: 'Lịch sử lượng tưới' });
    await partial.getByText('Giả định', { exact: false }).waitFor();
    await partial.scrollIntoViewIfNeeded();
    await page.screenshot({ path: fileURLToPath(new URL(`chat-${width}-${theme}.png`, folder)) });
    await partial.locator('.irrigation-delivery-day').last().locator('summary').click();
    await partial.locator('.irrigation-delivery-day').last().scrollIntoViewIfNeeded();
    await page.screenshot({ path: fileURLToPath(new URL(`details-${width}-${theme}.png`, folder)) });
    assert.equal(await partial.evaluate(el => el.scrollWidth > el.clientWidth), false);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
    assert.deepEqual(errors, []);
    results.push({ width, theme, calls, overflow: false, passed: true, fixture: 'backend integration outputs; not live telemetry' });
    await context.close();
  }
} finally { await browser.close(); }
await writeFile(new URL('frontend-checks.json', folder), JSON.stringify(results, null, 2));
console.log(JSON.stringify(results));
