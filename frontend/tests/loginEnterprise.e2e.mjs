import assert from 'node:assert/strict';
import { mkdir, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
const report = new URL('../../backend/reports/login-enterprise/', import.meta.url);
await mkdir(report, { recursive: true });
const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME_PATH, args: ['--no-proxy-server'] });
const base = process.env.TEST_BASE_URL || 'http://127.0.0.1:3002';
const before = process.env.LOGIN_BEFORE === '1';
const results = [];
try {
  for (const theme of process.env.LOGIN_AUTH_ONLY === '1' ? [] : before ? ['light'] : ['light', 'dark']) {
    for (const width of before ? [1440, 390] : [1440, 1280, 390, 320]) {
      const height = width === 1280 ? 720 : width === 390 ? 844 : width === 320 ? 568 : 900;
      const context = await browser.newContext({ viewport: { width, height }, reducedMotion: 'reduce' });
      await context.addInitScript(t => localStorage.setItem('theme', t), theme);
      const page = await context.newPage();
      await page.route('https://**/*', r => r.abort());
      await page.route('**/api/**', r => r.fulfill({ json: { enabled: false, client_id: '' } }));
      await page.goto(base + '/login', { waitUntil: 'domcontentloaded' });
      await page.locator('input[name="identifier"]').waitFor();
      await page.screenshot({ path: fileURLToPath(new URL(`${before ? 'before' : 'after'}-${width}-${theme}.png`, report)), fullPage: true });
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
      if (!before) {
        const submit = page.getByRole('button', { name: 'Đăng nhập', exact: true });
        const rect = await submit.boundingBox();
        assert.ok(rect.y + rect.height <= height, 'primary action visible without scrolling');
        if (process.env.LOGIN_PRODUCTION === '1') assert.equal(await page.locator('.login-demo').count(), 0);
        await page.getByLabel('Tên đăng nhập hoặc email').fill('test-farmer');
        await page.getByLabel('Mật khẩu', { exact: true }).fill('test-password');
        await page.getByRole('button', { name: 'Hiện mật khẩu', exact: true }).click();
        assert.equal(await page.locator('[name="password"]').getAttribute('type'), 'text');
        await page.getByRole('button', { name: 'Ẩn mật khẩu', exact: true }).click();
        await page.getByRole('button', { name: 'Quên mật khẩu?' }).click();
        await page.getByRole('dialog').waitFor();
        await page.keyboard.press('Escape');
        await page.getByRole('dialog').waitFor({ state: 'hidden' });
        // A smaller visual space models keyboard/reflow constraints; content must remain scrollable.
        await page.setViewportSize({ width: Math.min(width, 640), height: 400 });
        await submit.scrollIntoViewIfNeeded();
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
        const visible = await submit.boundingBox();
        assert.ok(visible.y >= 0 && visible.y + visible.height <= 400);
      }
      results.push({ theme, width, passed: true });
      await context.close();
    }
  }
  if (!before) {
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, reducedMotion: 'reduce' });
    const page = await context.newPage();
    let mode = 'invalid', requests = 0, release;
    const calls = [];
    const tokenData = () => {
      const exp = Math.floor(Date.now() / 1000) + 10800;
      const jwt = type => `test.${Buffer.from(JSON.stringify({ type, exp, session_exp: exp })).toString('base64url')}.test`;
      return { data: { access_token: jwt('access'), refresh_token: jwt('refresh'), session_expires_at: exp, user: { username: 'test-farmer', role: 'FARMER' } } };
    };
    await page.route('https://**/*', r => r.abort());
    await page.route('**/api/**', async r => {
      const path = new URL(r.request().url()).pathname;
      if (path.endsWith('/google-config')) return r.fulfill({ json: { enabled: false } });
      if (path.endsWith('/login')) {
        requests++;
        assert.deepEqual(r.request().postDataJSON(), { username: 'test-farmer', password: 'test-password' });
        if (mode === 'pending') await new Promise(resolve => { release = resolve; });
        if (mode === 'network') return r.abort('failed');
        if (mode === 'success') return r.fulfill({ json: tokenData() });
        return r.fulfill({ status: mode === 'service' ? 503 : mode === 'rate' ? 429 : 401, json: { detail: 'PRIVATE TECHNICAL DETAIL must not appear' } });
      }
      if (r.request().method() === 'POST') calls.push(path);
      if (path.endsWith('/forgot-password')) return r.fulfill({ json: { message: 'Mã xác thực đã được gửi.' } });
      if (path.endsWith('/verify-reset-otp')) return r.fulfill({ json: { reset_token: 'isolated-test-token' } });
      return r.fulfill({ json: { data: [], message: 'Đặt lại mật khẩu thành công.' } });
    });
    const open = async () => {
      await page.goto(base + '/login', { waitUntil: 'domcontentloaded' });
      await page.getByLabel('Tên đăng nhập hoặc email').fill('test-farmer');
      await page.getByLabel('Mật khẩu', { exact: true }).fill('test-password');
    };
    await page.goto(base + '/login');
    await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click();
    assert.equal(requests, 0, 'required fields block empty submission');
    await page.evaluate(() => {
      document.documentElement.style.zoom = '2';
      document.querySelector('.login-form-panel header > p:last-child').textContent = 'Tiếp tục quản lý dữ liệu nông trại và hoạt động canh tác của bạn trong cùng một không gian làm việc.';
    });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false, '200% CSS zoom and long copy reflow');
    await page.getByRole('button', { name: 'Đăng nhập', exact: true }).scrollIntoViewIfNeeded();
    await page.screenshot({ path: fileURLToPath(new URL('zoom-200-long-copy.png', report)), fullPage: true });
    await open();
    for (const [next, expected] of [['invalid', 'Thông tin đăng nhập'], ['service', 'tạm thời không sẵn sàng'], ['network', 'Không thể kết nối'], ['rate', 'quá nhiều lần']]) {
      mode = next;
      await page.getByLabel('Mật khẩu', { exact: true }).press('Enter');
      await page.getByRole('status').filter({ hasText: expected }).waitFor();
      assert.equal(await page.getByLabel('Mật khẩu', { exact: true }).inputValue(), 'test-password');
      assert.equal(await page.getByText('PRIVATE TECHNICAL DETAIL', { exact: false }).count(), 0);
      await page.screenshot({ path: fileURLToPath(new URL(`state-${next}.png`, report)) });
    }
    mode = 'pending';
    const count = requests;
    await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click();
    await page.getByRole('button', { name: 'Đang xử lý…' }).waitFor();
    await page.locator('form').first().evaluate(form => { form.requestSubmit(); form.requestSubmit(); });
    while (!release) await new Promise(resolve => setTimeout(resolve, 10));
    assert.equal(requests, count + 1, 'no duplicate request during submission');
    await page.screenshot({ path: fileURLToPath(new URL('state-loading.png', report)) });
    mode = 'invalid'; release();
    await page.getByRole('button', { name: 'Đăng nhập', exact: true }).waitFor();
    await page.getByRole('button', { name: 'Quên mật khẩu?' }).click();
    await page.getByLabel('Email đăng ký').fill('test@example.invalid');
    await page.getByRole('button', { name: 'Gửi mã xác thực' }).click();
    await page.getByLabel('Chữ số OTP 1', { exact: true }).fill('123456');
    await page.getByLabel('Mật khẩu mới', { exact: true }).fill('new-test-password');
    await page.getByLabel('Xác nhận mật khẩu mới', { exact: true }).fill('new-test-password');
    await page.getByRole('button', { name: 'Xác nhận đổi mật khẩu' }).click();
    try { await page.getByRole('dialog').waitFor({ state: 'hidden' }); }
    catch (error) {
      await page.screenshot({ path: fileURLToPath(new URL('recovery-failure.png', report)) });
      console.log({ recoveryCalls: calls, alerts: await page.getByRole('alert').allTextContents() });
      throw error;
    }
    assert.deepEqual(calls, ['/api/v1/auth/forgot-password', '/api/v1/auth/verify-reset-otp', '/api/v1/auth/reset-password']);
    for (const remember of [false, true]) {
      await open();
      await page.getByLabel('Ghi nhớ đăng nhập').setChecked(remember);
      mode = 'success';
      await page.getByLabel('Mật khẩu', { exact: true }).press('Enter');
      await page.waitForURL('**/app/dashboard');
      const stored = await page.evaluate(() => ({ local: !!localStorage.getItem('accessToken'), session: !!sessionStorage.getItem('accessToken') }));
      assert.deepEqual(stored, { local: remember, session: !remember });
      await page.goto(base + '/login');
      await page.waitForURL('**/app/dashboard');
      await page.evaluate(() => { localStorage.clear(); sessionStorage.clear(); });
    }
    // A stub verifies client wiring only; it does not prove live Google OAuth.
    await page.unroute('**/api/**');
    await page.route('**/api/**', r => {
      if (r.request().url().endsWith('/google-login')) assert.deepEqual(r.request().postDataJSON(), { credential: 'TEST_ONLY_GOOGLE_TOKEN' });
      return r.fulfill({ json: r.request().url().endsWith('/google-config') ? { enabled: true, client_id: 'TEST_ONLY_CLIENT' } : tokenData() });
    });
    await open();
    await page.getByText('Dịch vụ Google chưa sẵn sàng.', { exact: false }).waitFor();
    assert.equal(await page.getByRole('button', { name: 'Tiếp tục với Google' }).isDisabled(), true);
    await page.addInitScript(() => { window.google = { accounts: { oauth2: { initTokenClient: options => ({ requestAccessToken: request => { window.testGoogleConfig = { clientId: options.client_id, scope: options.scope, prompt: request.prompt }; if (window.cancelGoogle) options.error_callback(); else options.callback({ access_token: 'TEST_ONLY_GOOGLE_TOKEN' }); } }) } } }; });
    await open();
    await page.evaluate(() => { window.cancelGoogle = true; });
    await page.getByRole('button', { name: 'Tiếp tục với Google' }).click();
    await page.getByRole('status').filter({ hasText: 'Không thể mở cửa sổ' }).waitFor();
    assert.equal(await page.getByRole('button', { name: 'Tiếp tục với Google' }).isEnabled(), true);
    assert.deepEqual(await page.evaluate(() => window.testGoogleConfig), { clientId: 'TEST_ONLY_CLIENT', scope: 'openid email profile', prompt: 'select_account' });
    await page.evaluate(() => { window.cancelGoogle = false; });
    await page.getByRole('button', { name: 'Tiếp tục với Google' }).click();
    await page.waitForURL('**/app/dashboard');
    results.push({ authentication: 'isolated API fixtures', passed: true, production: process.env.LOGIN_PRODUCTION === '1', checks: ['required', 'invalid', '503', 'network', '429', 'Enter', 'duplicate guard', 'OTP recovery', 'remember local/session', 'redirect', 'Google unavailable / cancellation / wiring stub only', '200% CSS zoom and long copy', 'short viewport scroll'] });
    await context.close();
  }
} finally { await browser.close(); }
await writeFile(new URL(before ? 'before-checks.json' : 'checks.json', report), JSON.stringify(results, null, 2));
console.log(JSON.stringify(results));
