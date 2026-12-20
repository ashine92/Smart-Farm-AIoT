import { mkdir, writeFile, readFile } from 'node:fs/promises';
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME_PATH });
const base = process.env.TEST_BASE_URL;
const farm = { id: 'a1111111-1111-4111-8111-111111111111', name: 'SIMULATED Farm', location: 'Test', latitude: 10.8, longitude: 106.7, area_m2: 1000 };
const user = { id: 'c1111111-1111-4111-8111-111111111111', username: 'fixture', full_name: 'SIMULATED User', role: 'FARMER', email: 'fixture@example.invalid', is_active: true };
const project = { id: 'b1111111-1111-4111-8111-111111111111', name: 'SIMULATED Knowledge', documents: [], tags: [], description: 'Fixture' };
const catalog = [{ code: 'MT-01', name: 'SIMULATED Environment', category: 'ENVIRONMENT', category_label: 'Môi trường', description: 'Fixture', status: 'AVAILABLE', metrics: [], filters: [] }];
const paths = [
  '/app/chat', '/app/dashboard', '/app/dashboard?tab=devices', '/app/dashboard?tab=analytics', '/app/resources?tab=users', '/app/resources?tab=staff', '/app/resources?tab=farms',
  '/app/knowledge', `/app/knowledge/${project.id}`, '/app/review-queue', '/app/cultivation-records', '/app/cultivation-records?tab=reports',
  '/app/notifications', '/app/notifications?tab=email', '/app/notifications?tab=settings', '/app/notifications?tab=broadcast',
  '/app/docs', '/app/docs?tab=evaluation', '/app/docs?tab=observability', '/app/mcp-workspace', '/app/mcp-connect/google-drive', '/app/mcp-connect/notion',
];
const results = [];
const selectedPaths = process.env.APP_AUDIT_PATHS?.split('|');
try {
  for (const path of paths.filter(path => !selectedPaths || selectedPaths.includes(path))) {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: 'reduce' });
    await context.addInitScript(({ farm, role }) => {
      localStorage.clear(); sessionStorage.clear();
      const exp = Math.floor(Date.now() / 1000) + 3600;
      sessionStorage.setItem('accessToken', `test.${btoa(JSON.stringify({ type: 'access', exp, session_exp: exp }))}.test`);
      localStorage.setItem('userRole', role); localStorage.setItem('farmId', farm.id); localStorage.setItem('theme', 'light');
    }, { farm, role: path.includes('review-queue') ? 'AGRICULTURAL_EXPERT' : 'ADMIN' });
    await context.route('https://**/*', route => route.abort());
    const requests = [];
    await context.route('**/api/**', async route => {
      const request = route.request(), p = new URL(request.url()).pathname.replace(/\/$/, ''), method = request.method();
      requests.push({ path: p, method });
      let data = {};
      if (!['GET', 'HEAD'].includes(method)) return route.fulfill({ status: 409, json: { detail: 'SIMULATED: action isolated; no real data changed' } });
      if (p.endsWith('/farms')) data = { data: [farm] };
      else if (p.endsWith('/available-farmers')) data = { data: [user] };
      else if (p.match(/\/farms\/[^/]+\/users$/)) data = { data: [user] };
      else if (p.endsWith('/users')) data = { items: [user], total: 1, total_pages: 1 };
      else if (p.endsWith('/devices')) data = { data: [] };
      else if (p.endsWith('/knowledge/projects')) data = [project];
      else if (p.endsWith(`/knowledge/projects/${project.id}`)) data = project;
      else if (p.endsWith('/knowledge/review-queue')) data = [];
      else if (p.endsWith('/notifications')) data = [{ id: 'n1', title: 'SIMULATED read notification', message: 'Fixture', read_at: '2026-12-19', metadata_json: { action_url: '/app/knowledge' }, created_at: '2026-12-19' }];
      else if (p.endsWith('/unread-count')) data = { unread_count: 0 };
      else if (p.endsWith('/notifications/admin/broadcasts')) data = [];
      else if (p.includes('/chat/sessions')) data = { data: [] };
      else if (p.endsWith('/chat/tools')) data = { data: [] };
      else if (p.endsWith('/llm/status')) data = { provider: 'ollama', model: 'SIMULATED', available_providers: [] };
      else if (p.endsWith('/reports/catalog')) data = catalog;
      else if (p.endsWith('/reports/schedules')) data = [];
      else if (p.includes('/vietgap/')) data = { rows: [], forms: [], overall_compliance: null };
      else if (p.endsWith('/mcp/servers') || p.endsWith('/mcp/tools') || p.endsWith('/mcp/executions')) data = { items: [], total: 0 };
      else if (p.endsWith('/mcp/google-drive/tools')) data = [];
      else if (p.includes('/gmail/')) data = p.endsWith('/rules') || p.endsWith('/history') ? { data: [] } : { data: { connected: false } };
      else if (p.includes('/mcp/')) data = { data: { connected: false } };
      await route.fulfill({ json: data });
    });
    await context.routeWebSocket('**/*', socket => socket.close());
    const page = await context.newPage(), errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('dialog', dialog => dialog.dismiss());
    await page.goto(base + path, { waitUntil: 'networkidle' });
    const scope = page.locator('.agri-content');
    const buttons = await scope.locator('button').evaluateAll(nodes => nodes.map((button, index) => ({ index, label: button.getAttribute('aria-label') || button.getAttribute('title') || button.textContent.trim(), disabled: button.disabled, visible: !!button.getClientRects().length })));
    const clicks = [];
    for (const button of buttons.filter(item => item.visible && !item.disabled)) {
      if (page.url() !== base + path || clicks.length) await page.goto(base + path, { waitUntil: 'networkidle' });
      const before = errors.length, requestStart = requests.length;
      try {
        const occurrence = buttons.slice(0, button.index).filter(item => item.label === button.label).length;
        const matches = await scope.locator('button').evaluateAll((nodes, label) => nodes.map((node, index) => ({ index, label: node.getAttribute('aria-label') || node.getAttribute('title') || node.textContent.trim() })).filter(node => node.label === label).map(node => node.index), button.label);
        if (matches[occurrence] == null) throw new Error(`Button unavailable after reset: ${button.label}`);
        await scope.locator('button').nth(matches[occurrence]).click({ timeout: 2500 });
        await page.waitForTimeout(120);
        clicks.push({ label: button.label, errors: errors.slice(before), requests: requests.slice(requestStart).filter(request => request.method !== 'GET'), url: page.url().replace(base, '') });
      } catch (error) { clicks.push({ label: button.label, click_error: error.message.split('\n')[0] }); }
    }
    results.push({ path, buttonCount: buttons.length, tested: clicks.length, errors, clicks });
    console.log(`AUDIT ${path}: ${clicks.length} buttons, ${errors.length} runtime errors`);
    if (errors.length) console.log(JSON.stringify(errors));
    await context.close();
  }
} finally {
  await browser.close();
  const folder = new URL('../../outputs/app-audit/', import.meta.url); await mkdir(folder, { recursive: true });
  const destination = new URL('buttons.json', folder);
  const previous = selectedPaths ? JSON.parse(await readFile(destination, 'utf8').catch(() => '[]')).filter(row => !selectedPaths.includes(row.path)) : [];
  await writeFile(destination, JSON.stringify([...previous, ...results], null, 2));
}
if (results.some(result => result.errors.length)) process.exitCode = 1;
