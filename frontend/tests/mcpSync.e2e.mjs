import assert from 'node:assert/strict';
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
const browser = await chromium.launch({ headless: true, ...(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {}) });
const base = process.env.TEST_BASE_URL || 'http://127.0.0.1:3002';
try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  await context.addInitScript(() => {
    const exp = Math.floor(Date.now() / 1000) + 10000;
    localStorage.setItem('accessToken', `test.${btoa(JSON.stringify({ type: 'access', exp, session_exp: exp }))}.test`);
    localStorage.setItem('userRole', 'ADMIN');
  });
  const tools = Array.from({ length: 106 }, (_, i) => ({
    id: `tool-${i}`, name: `test.tool_${String(i).padStart(3, '0')}`, description: 'Test tool',
    input_schema: {}, enabled: true, source_type: i < 26 || i >= 100 ? 'INTERNAL' : 'EXTERNAL',
    agent_available: i < 26 || i >= 100, user_role: 'ADMIN', role_label: 'Quản trị viên',
  }));
  const errors = [];
  const history = [];
  let nextPageLoaded = false;
  await context.route('https://**/*', route => route.abort());
  await context.route('**/api/v1/**', async route => {
    const url = new URL(route.request().url());
    const path = url.pathname;
    let body = {};
    if (path.endsWith('/mcp/tools')) {
      const page = Number(url.searchParams.get('page'));
      if (page === 2) nextPageLoaded = true;
      body = { items: tools.slice((page - 1) * 100, page * 100), total: 106, total_pages: 2 };
    } else if (/\/mcp\/tools\/tool-\d+$/.test(path)) {
      const tool = tools.find(t => path.endsWith(`/${t.id}`));
      Object.assign(tool, route.request().postDataJSON());
      body = { data: tool };
    } else if (path.endsWith('/chat/tools')) body = { data: tools.filter(t => t.agent_available && t.enabled) };
    else if (path.endsWith('/mcp/executions')) {
      const status = url.searchParams.get('status');
      const rows = history.filter(row => !status || row.status === status);
      body = { items: rows, total: rows.length, total_pages: 1 };
    } else if (path.endsWith('/mcp/servers')) body = { items: [] };
    else if (path.endsWith('/chat/sessions')) body = { data: [] };
    else if (path.endsWith('/knowledge/projects') || path.endsWith('/notifications')) body = [];
    else if (path.endsWith('/llm/status')) body = { provider: 'ollama', model: 'test' };
    await route.fulfill({ json: body });
  });
  const chat = await context.newPage();
  const mcp = await context.newPage();
  for (const page of [chat, mcp]) page.on('pageerror', error => errors.push(error.message));
  await chat.goto(`${base}/app/chat`, { waitUntil: 'domcontentloaded' });
  await chat.getByRole('button', { name: /Công cụ MCP: Tự động \(32 khả dụng\)/ }).click();
  const inspector = chat.getByRole('region', { name: 'Danh sách công cụ MCP khả dụng theo vai trò đăng nhập' });
  const selectedTool = inspector.getByRole('button').filter({ hasText: 'test.tool_100' });
  await selectedTool.click();
  assert.equal(await selectedTool.getAttribute('aria-pressed'), 'true');
  await mcp.goto(`${base}/app/mcp-workspace`, { waitUntil: 'domcontentloaded' });
  await mcp.getByRole('button', { name: 'Công cụ (106)', exact: true }).click();
  await mcp.getByRole('button', { name: 'Nội bộ (32)', exact: true }).click();
  assert.ok(nextPageLoaded, 'Management must request the second page');
  const row = mcp.getByRole('row').filter({ hasText: 'test.tool_100' });
  await row.getByRole('button', { name: 'Tắt', exact: true }).click();
  await chat.bringToFront();
  await chat.getByText(/đã ẩn khỏi Trợ lý AI: test.tool_100/).waitFor();
  await chat.getByRole('button', { name: /Công cụ MCP: Tự động \(31 khả dụng\)/ }).waitFor();
  assert.equal(await inspector.getByRole('button').filter({ hasText: 'test.tool_100' }).count(), 0);
  await row.getByRole('button', { name: 'Bật', exact: true }).click();
  await chat.bringToFront();
  await chat.getByText(/Công cụ đã khả dụng trong Trợ lý AI: test.tool_100/).waitFor();
  await inspector.getByRole('button').filter({ hasText: 'test.tool_100' }).waitFor();
  await mcp.bringToFront();
  await mcp.getByRole('button', { name: /Nhật ký Thực thi/ }).click();
  await mcp.getByRole('button', { name: 'Bảng Audit', exact: true }).click();
  for (const [i, status] of ['SUCCESS', 'FAILED', 'TIMEOUT'].entries()) history.push({
    id: `exec-${i}`, execution_id: `exec-${i}`, tool_name: 'test.tool_100', status,
    started_at: Date.now() / 1000, completed_at: Date.now() / 1000, duration_ms: 12,
  });
  for (const status of ['Thành công', 'Thất bại', 'Quá thời gian']) await mcp.getByRole('cell', { name: status, exact: true }).waitFor();
  await mcp.locator('select').selectOption('TIMEOUT');
  await mcp.getByRole('cell', { name: 'Thành công', exact: true }).waitFor({ state: 'detached' });
  await mcp.getByRole('cell', { name: 'Quá thời gian', exact: true }).waitFor();
  assert.deepEqual(errors, []);
  console.log('PASS: all 106 tools loaded, 32 internal tools, cross-tab disable/enable notifications, unpinning, automatic audit refresh and status filtering');
} finally {
  await browser.close();
}
