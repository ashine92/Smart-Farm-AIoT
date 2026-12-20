import assert from 'node:assert/strict';
import { mkdir, writeFile, readFile } from 'node:fs/promises';
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME_PATH });
const base = process.env.TEST_BASE_URL;
const farm = { id: 'a1111111-1111-4111-8111-111111111111', name: 'SIMULATED Farm', location: 'Test', area_m2: 1000 };
const user = { id: 'c1111111-1111-4111-8111-111111111111', username: 'fixture', full_name: 'SIMULATED User', role: 'FARMER', email: 'fixture@example.invalid', is_active: true };
const project = { id: 'b1111111-1111-4111-8111-111111111111', name: 'SIMULATED Knowledge', documents: [], tags: [] };
const report = { code: 'MT-01', name: 'SIMULATED Environment', category: 'ENVIRONMENT_IOT', category_label: 'Môi trường', description: 'Fixture', status: 'AVAILABLE', metrics: [], filters: [] };
const preview = { report_code: 'MT-01', report_name: report.name, farm_id: farm.id, farm_name: farm.name, from_date: '01/12/2026', to_date: '19/12/2026', status: 'AVAILABLE', summary_kpis: {}, table_headers: ['Lượng mưa'], table_rows: [{ 'Lượng mưa': 0 }] };
const results = [];
async function fixture(role = 'ADMIN') {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: 'reduce', acceptDownloads: true });
  await context.addInitScript(({ role, farm }) => {
    const exp = Math.floor(Date.now() / 1000) + 3600;
    sessionStorage.setItem('accessToken', `test.${btoa(JSON.stringify({ type: 'access', exp, session_exp: exp }))}.test`);
    localStorage.setItem('userRole', role); localStorage.setItem('farmId', farm.id); localStorage.setItem('theme', 'light');
  }, { role, farm });
  const state = { requests: [], farms: [farm], users: [user], projects: [project], assigned: [], schedules: [], notificationRead: true, rejectFarm: false, previewDelay: 0, previewStatus: 'AVAILABLE', errors: [] };
  await context.route('https://**/*', route => route.abort());
  await context.routeWebSocket('**/*', socket => socket.close());
  await context.route('**/api/**', async route => {
    const req = route.request(), url = new URL(req.url()), p = url.pathname.replace(/\/$/, ''), method = req.method();
    const body = req.postDataJSON(); state.requests.push({ path: p, method, body, query: url.search, authorization: req.headers().authorization });
    let data = {};
    if (method === 'POST' && p.endsWith('/reports/generate')) {
      if (state.previewDelay) await new Promise(resolve => setTimeout(resolve, state.previewDelay));
      data = { ...preview, status: state.previewStatus };
    } else if ((method === 'PUT' && p.endsWith('/memory/settings')) || (method === 'DELETE' && p.endsWith('/memory'))) {
      if (state.rejectMemory) return route.fulfill({ status: 503, json: { detail: 'SIMULATED memory unavailable' } });
      data = { status: 'SUCCESS' };
    } else if (method === 'POST' && p.endsWith('/reports/catalog/export')) return route.fulfill({ body: 'SIMULATED XLSX', contentType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' });
    else if (method === 'POST' && p.endsWith('/farms')) {
      if (state.rejectFarm) return route.fulfill({ status: 422, json: { detail: 'SIMULATED farm validation failure' } });
      const created = { ...body, id: 'd1111111-1111-4111-8111-111111111111' }; state.farms.push(created); data = { data: created };
    } else if (method === 'POST' && p.endsWith('/knowledge/projects')) { const created = { ...body, id: 'new-project', documents: [] }; state.projects.push(created); data = created; }
    else if (method === 'POST' && p.endsWith('/users')) { const created = { ...body, id: 'new-user', is_active: true }; state.users.push(created); data = { data: created }; }
    else if (method === 'PUT' && p.includes(`/farms/${farm.id}/users/`)) { state.assigned = [user]; data = { data: user }; }
    else if (method === 'DELETE' && p.includes(`/farms/${farm.id}/users/`)) { state.assigned = []; data = { data: true }; }
    else if (method === 'POST' && p.endsWith('/run-now')) data = { status: 'FAILED', error_detail: 'SIMULATED delivery failed' };
    else if (method === 'POST' && p.endsWith('/read')) { state.notificationRead = true; data = {}; }
    else if (method !== 'GET') return route.fulfill({ status: 409, json: { detail: 'SIMULATED isolated operation' } });
    else if (p.endsWith('/farms')) data = { data: state.farms };
    else if (p.endsWith('/available-farmers')) data = { data: state.assigned.length ? [] : [user] };
    else if (p.match(/\/farms\/[^/]+\/users$/)) data = { data: [user] };
    else if (p.endsWith('/users')) data = { items: state.users, total: state.users.length, total_pages: 1 };
    else if (p.endsWith('/devices')) data = { data: [] };
    else if (p.endsWith('/knowledge/projects')) data = state.projects;
    else if (p.endsWith(`/knowledge/projects/${project.id}`)) data = project;
    else if (p.endsWith('/notifications')) data = [{ id: 'n1', title: 'SIMULATED notification', message: 'Fixture', read_at: state.notificationRead ? '2026-12-19' : null, metadata_json: { action_url: '/app/knowledge' }, created_at: '2026-12-19' }];
    else if (p.endsWith('/unread-count')) data = { unread_count: state.notificationRead ? 0 : 1 };
    else if (p.endsWith('/reports/catalog')) data = [report];
    else if (p.endsWith('/reports/schedules')) data = state.schedules;
    else if (p.includes('/vietgap/')) data = { rows: [], forms: [], overall_compliance: null };
    else if (p.includes('/mcp/')) data = { items: [], total: 0, data: { connected: false } };
    else if (p.includes('/gmail/')) data = p.endsWith('/rules') || p.endsWith('/history') ? { data: [] } : { data: { connected: false } };
    else if (p.endsWith('/llm/status')) data = { provider: 'ollama', model: 'SIMULATED', available_providers: [] };
    else if (p.endsWith('/chat/tools')) data = { data: [] };
    await route.fulfill({ json: data });
  });
  const page = await context.newPage(); page.on('pageerror', error => state.errors.push(error.message));
  page.on('dialog', dialog => dialog.accept());
  return { context, page, state, go: path => page.goto(base + path, { waitUntil: 'networkidle' }) };
}
async function scenario(name, run, role = 'ADMIN') {
  if (process.env.APP_FLOW_CASE && !name.includes(process.env.APP_FLOW_CASE)) return;
  const f = await fixture(role);
  try { await run(f); assert.deepEqual(f.state.errors, []); results.push({ name, passed: true }); console.log('PASS', name); }
  catch (error) { results.push({ name, passed: false, error: error.message }); console.log('FAIL', name, error.message.slice(0, 220)); }
  finally { await f.context.close(); }
}
try {
  await scenario('read and unread notifications navigate; mark-read only when necessary', async ({ page, state, go }) => {
    await go('/app/notifications'); await page.getByText('SIMULATED notification', { exact: true }).click(); await page.waitForURL('**/app/knowledge');
    assert.equal(state.requests.filter(r => r.path.endsWith('/read')).length, 0);
    state.notificationRead = false; await go('/app/notifications'); await page.getByText('SIMULATED notification', { exact: true }).click(); await page.waitForURL('**/app/knowledge');
    assert.equal(state.requests.filter(r => r.path.endsWith('/read')).length, 1);
  });
  await scenario('documentation Back restores default tab; Notion guide updates URL', async ({ page, go }) => {
    await go('/app/docs'); await page.getByRole('button', { name: 'Hệ thống AI Tools', exact: true }).click(); await page.goBack();
    await page.getByRole('button', { name: 'Cẩm nang Dứa MD2 & FAO-56', exact: true }).waitFor();
    assert.match(await page.getByRole('button', { name: 'Cẩm nang Dứa MD2 & FAO-56', exact: true }).getAttribute('class'), /bg-primary /);
    await page.getByRole('button', { name: 'Kiến trúc MCP & Tích hợp', exact: true }).click(); await page.getByRole('button', { name: /Mở Cẩm nang Notion MCP/ }).click();
    assert.equal(new URL(page.url()).searchParams.get('tab'), 'notion');
  });
  await scenario('report sections preserve parent tab and Back restores VietGAP', async ({ page, go }) => {
    await go('/app/cultivation-records'); await page.getByRole('button', { name: 'Báo cáo Canh tác & Xuất file', exact: true }).click();
    await page.getByRole('button', { name: /^Gửi định kỳ/ }).click();
    const url = new URL(page.url()); assert.equal(url.searchParams.get('tab'), 'reports'); assert.equal(url.searchParams.get('section'), 'schedules');
    await page.goBack(); await page.goBack();
    await page.getByRole('button', { name: /Nhật ký VietGAP/ }).waitFor();
    assert.match(await page.getByRole('button', { name: /Nhật ký VietGAP/ }).getAttribute('class'), /bg-emerald-600/);
  });
  await scenario('catalog preview disables premature export and exports exact code, dates and session token', async ({ page, state, go }) => {
    state.previewDelay = 700; await go('/app/cultivation-records?tab=reports');
    await page.getByRole('button', { name: /Xem báo cáo|Xem trước/ }).first().click();
    assert.equal(await page.getByRole('button', { name: 'Tải Excel', exact: true }).isDisabled(), true);
    await page.getByRole('button', { name: 'Tải Excel', exact: true }).waitFor();
    await page.waitForFunction(() => [...document.querySelectorAll('button')].some(button => button.textContent.includes('Tải Excel') && !button.disabled));
    assert.equal(await page.getByRole('cell', { name: '0', exact: true }).count(), 1);
    const downloaded = page.waitForEvent('download'); await page.getByRole('button', { name: 'Tải Excel', exact: true }).click(); assert.equal((await downloaded).suggestedFilename(), 'MT-01.xlsx');
    const request = state.requests.find(r => r.path.endsWith('/reports/catalog/export'));
    const generation = state.requests.find(r => r.path.endsWith('/reports/generate'));
    assert.equal(request.body.report_code, 'MT-01'); assert.equal(request.body.from_date, generation.body.from_date); assert.equal(request.body.to_date, generation.body.to_date); assert.match(request.authorization, /^Bearer test\./);
  });
  await scenario('report notification deep link preserves code and opens matching preview', async ({ page, state, go }) => {
    await go('/app/reports?code=MT-01'); await page.getByRole('button', { name: 'Tải Excel', exact: true }).waitFor();
    assert.equal(new URL(page.url()).searchParams.get('code'), 'MT-01'); assert.ok(state.requests.some(r => r.path.endsWith('/reports/generate') && r.body.report_code === 'MT-01'));
  });
  await scenario('manager schedule recipients use farm scope; no-channel submit is blocked', async ({ page, state, go }) => {
    await go('/app/cultivation-records?tab=reports&section=schedules');
    assert.ok(state.requests.some(r => r.path.endsWith(`/farms/${farm.id}/users`))); assert.equal(state.requests.some(r => r.path === '/api/v1/users'), false);
    await page.getByRole('button', { name: /Tạo lịch|Thiết lập lịch|Thêm lịch/i }).first().click();
    await page.getByText(user.full_name, { exact: true }).click(); await page.getByRole('checkbox').first().uncheck();
    await page.locator('form button[type=submit]').click(); await page.getByText('Vui lòng chọn ít nhất một kênh nhận báo cáo', { exact: true }).waitFor();
    assert.equal(state.requests.some(r => r.method === 'POST' && r.path.endsWith('/reports/schedules')), false);
  }, 'FARM_MANAGER');
  await scenario('failed run-now never reports successful publication', async ({ page, state, go }) => {
    state.schedules = [{ id: 'schedule-1', report_code: 'MT-01', report_name: report.name, status: 'ACTIVE', recipient_ids: [user.id], channels: ['IN_APP'], frequency: 'WEEKLY', data_period: 'PREVIOUS_WEEK' }];
    await go('/app/cultivation-records?tab=reports&section=schedules'); await page.getByRole('button', { name: 'Chạy ngay', exact: true }).click();
    await page.getByText('SIMULATED delivery failed', { exact: true }).waitFor(); assert.equal(await page.getByText(/Đã hoàn thành và phát hành/).count(), 0);
  });
  await scenario('farm creation validates fields, keeps form on failure, then refreshes after success', async ({ page, state, go }) => {
    await go('/app/resources?tab=farms'); await page.getByRole('button', { name: /Thêm Nông trại/i }).first().click();
    await page.getByRole('button', { name: 'Tạo Nông trại', exact: true }).click(); await page.getByText('Tên nông trại không được để trống', { exact: true }).waitFor();
    await page.getByPlaceholder('VD: Nông trại Dứa Tiền Giang').fill('SIMULATED New Farm'); await page.getByPlaceholder('VD: Xã Tân Phước, Tiền Giang').fill('SIMULATED Location');
    state.rejectFarm = true; await page.getByRole('button', { name: 'Tạo Nông trại', exact: true }).click(); await page.getByText('SIMULATED farm validation failure', { exact: true }).waitFor();
    assert.equal(await page.getByPlaceholder('VD: Nông trại Dứa Tiền Giang').inputValue(), 'SIMULATED New Farm');
    state.rejectFarm = false; await page.getByRole('button', { name: 'Tạo Nông trại', exact: true }).click(); await page.getByPlaceholder('VD: Nông trại Dứa Tiền Giang').waitFor({ state: 'hidden' });
    await page.getByText('SIMULATED New Farm', { exact: true }).waitFor();
  });
  await scenario('knowledge project create refreshes list with returned project', async ({ page, state, go }) => {
    await go('/app/knowledge'); await page.getByRole('button', { name: 'Tạo thư mục mới', exact: true }).first().click();
    await page.getByPlaceholder('VD: Cây có múi, Thủy canh xà lách...').fill('SIMULATED New Project'); await page.getByRole('button', { name: 'Tạo thư mục', exact: true }).click();
    await page.getByText('SIMULATED New Project', { exact: true }).waitFor(); assert.equal(state.projects.at(-1).name, 'SIMULATED New Project');
  });
  await scenario('legacy analytics route opens analytics instead of monitoring', async ({ page, go }) => {
    await go('/app/analytics'); assert.equal(new URL(page.url()).searchParams.get('tab'), 'analytics');
    assert.match(await page.getByRole('button', { name: 'Phân tích dữ liệu', exact: true }).getAttribute('class'), /text-primary/);
  });
  await scenario('farmer cannot export administrative report', async ({ page, go }) => {
    await go('/app/cultivation-records?tab=reports&code=MT-01'); await page.getByRole('button', { name: 'Tải Excel', exact: true }).waitFor();
    assert.equal(await page.getByRole('button', { name: 'Tải Excel', exact: true }).isDisabled(), true);
  }, 'FARMER');
  await scenario('Google OAuth opaque state returns to Google instead of Notion', async ({ page, state, go }) => {
    await page.addInitScript(() => sessionStorage.setItem('mcp-oauth-provider:opaque-fixture-state', 'google-drive'));
    await go('/app/mcp-workspace?code=SIMULATED&state=opaque-fixture-state');
    assert.ok(state.requests.some(request => request.path === '/api/v1/mcp/google-drive/callback'));
    assert.equal(state.requests.some(request => request.path === '/api/v1/mcp/notion/callback'), false);
  });
  await scenario('Gmail callback mounts email tab and removes only OAuth parameters', async ({ page, state, go }) => {
    await go('/app/notifications?code=SIMULATED&state=opaque-fixture-state');
    assert.ok(state.requests.some(request => request.path === '/api/v1/gmail/callback'));
    assert.equal(new URL(page.url()).searchParams.get('tab'), 'email');
    assert.equal(new URL(page.url()).searchParams.has('code'), false);
  });
  await scenario('Chat RAG attachment button opens real upload form without undefined handlers', async ({ page, go }) => {
    await go('/app/chat'); await page.getByRole('button', { name: 'Tải tài liệu PDF/Docx bổ sung vào RAG', exact: true }).click();
    await page.getByText('Tải tài liệu lên', { exact: true }).waitFor();
    await page.locator('#upload-doc-form input[type=file]').setInputFiles({ name: 'SIMULATED.txt', mimeType: 'text/plain', buffer: Buffer.from('SIMULATED source') });
    await page.getByText('SIMULATED.txt', { exact: true }).first().waitFor();
    await page.getByRole('button', { name: 'Đóng cửa sổ', exact: true }).click();
  });
  await scenario('Chat settings and clear-memory never report success on API failure', async ({ page, state, go }) => {
    await go('/app/chat'); await page.getByRole('button', { name: /Cài đặt trợ lý/i }).click();
    state.rejectMemory = true; await page.getByRole('button', { name: 'Lưu cài đặt', exact: true }).click();
    await page.getByText('SIMULATED memory unavailable', { exact: true }).first().waitFor();
    assert.equal(await page.getByRole('button', { name: 'Lưu cài đặt', exact: true }).isVisible(), true);
    state.rejectMemory = false; await page.getByRole('button', { name: 'Lưu cài đặt', exact: true }).click();
    await page.getByRole('button', { name: 'Lưu cài đặt', exact: true }).waitFor({ state: 'hidden' });
    await page.getByRole('button', { name: /Cài đặt trợ lý/i }).click();
    state.rejectMemory = true; await page.getByRole('button', { name: 'Xóa bộ nhớ dài hạn', exact: true }).click();
    await page.getByText('SIMULATED memory unavailable', { exact: true }).first().waitFor();
    const deletion = state.requests.find(request => request.method === 'DELETE' && request.path.endsWith('/memory'));
    assert.equal(deletion.query, '');
    assert.equal(await page.getByText('Đã xóa bộ nhớ dài hạn của tài khoản đang đăng nhập', { exact: true }).count(), 0);
  });
} finally {
  await browser.close(); const folder = new URL('../../outputs/app-audit/', import.meta.url); await mkdir(folder, { recursive: true });
  const destination = new URL('business-flows.json', folder);
  const previous = process.env.APP_FLOW_CASE ? JSON.parse(await readFile(destination, 'utf8').catch(() => '[]')).filter(row => !results.some(result => result.name === row.name)) : [];
  await writeFile(destination, JSON.stringify([...previous, ...results], null, 2));
}
if (results.some(result => !result.passed)) process.exitCode = 1;
