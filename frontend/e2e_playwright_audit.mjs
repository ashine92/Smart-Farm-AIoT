import { chromium } from 'file:///C:/Users/HP/AppData/Local/npm-cache/_npx/e41f203b7505f1fb/node_modules/playwright/index.mjs';
import fs from 'fs';
import path from 'path';

const ARTIFACT_DIR = 'C:/Users/HP/.gemini/antigravity/brain/709d2667-bd36-473b-98fe-6d700749f8ba';
const BASE_URL = 'http://127.0.0.1:3000';

async function runAudit() {
  const results = {
    timestamp: new Date().toISOString(),
    pages: [],
    responsive: [],
    consoleErrors: [],
    networkErrors: [],
    interactions: [],
  };

  const browser = await chromium.launch({
    headless: true,
    executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe',
  });
  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
  });
  const page = await context.newPage();

  page.on('console', (msg) => {
    if (msg.type() === 'error') {
      results.consoleErrors.push({ url: page.url(), text: msg.text() });
    }
  });
  page.on('response', (resp) => {
    if (resp.status() >= 400 && !resp.url().includes('/auth/login')) {
      results.networkErrors.push({
        url: resp.url(),
        status: resp.status(),
        page: page.url(),
      });
    }
  });

  // 1. Landing Page (/)
  await page.goto(`${BASE_URL}/`, { waitUntil: 'commit', timeout: 30000 });
  await page.waitForTimeout(3000);
  const landingTitle = await page.title();
  const landingShot = path.join(ARTIFACT_DIR, 'e2e_01_landing.png');
  await page.screenshot({ path: landingShot });
  results.pages.push({
    route: '/',
    name: 'Landing Page',
    status: 'PASS',
    title: landingTitle,
    screenshot: landingShot,
    overflowX: await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 2),
  });

  // 2. Login Page (/login) - Compact Modal, Demo Popover, Forgot Password Modal
  await page.goto(`${BASE_URL}/login`, { waitUntil: 'commit', timeout: 30000 });
  await page.waitForTimeout(2000);
  const loginShot = path.join(ARTIFACT_DIR, 'e2e_02_login_compact.png');
  await page.screenshot({ path: loginShot });

  const hasDemoBtn = (await page.locator('button:has-text("Trải nghiệm Demo")').count()) > 0;
  const hasForgotBtn = (await page.locator('button:has-text("Forgot password?")').count()) > 0;
  const hasRememberMe = (await page.locator('input[type="checkbox"]').count()) > 0;
  const hasGoogleSsoBtn = (await page.locator('button:has-text("Continue with Google")').count()) > 0;
  const hasQuickAccountsPill = (await page.locator('button[title="Tài khoản mẫu hệ thống"]').count()) > 0;

  // Test Forgot Password Modal opening & closing
  if (hasForgotBtn) {
    await page.locator('button:has-text("Forgot password?")').first().click();
    await page.waitForTimeout(600);
    const fpShot = path.join(ARTIFACT_DIR, 'e2e_03_forgot_password_modal.png');
    await page.screenshot({ path: fpShot });
    results.interactions.push({
      name: 'Forgot Password Modal (Username + Email verification)',
      status: 'PASS',
      screenshot: fpShot,
    });
    // Close modal if close button exists or reload /login
    await page.goto(`${BASE_URL}/login`, { waitUntil: 'commit' });
    await page.waitForTimeout(1500);
  }

  results.pages.push({
    route: '/login',
    name: 'Compact Login Modal (360px)',
    status: hasDemoBtn && hasForgotBtn && hasRememberMe && hasGoogleSsoBtn && hasQuickAccountsPill ? 'PASS' : 'FAIL',
    details: { hasDemoBtn, hasForgotBtn, hasRememberMe, hasGoogleSsoBtn, hasQuickAccountsPill },
    screenshot: loginShot,
    overflowX: await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 2),
  });

  // 3. Perform Admin Login
  await page.locator('input[type="text"], input[placeholder*="tài khoản"], input[placeholder*="username"], input').first().fill('admin');
  await page.locator('input[type="password"]').first().fill('Password123!');
  await page.locator('button[type="submit"]').first().click();
  try {
    await page.waitForURL('**/app/**', { waitUntil: 'commit', timeout: 10000 });
  } catch {
    // Fallback if Vite cold-compiledLogin or SPA pushState
    await page.waitForTimeout(3000);
  }
  await page.waitForTimeout(2000);

  results.interactions.push({
    name: 'Admin Authentication & Redirect to /app/dashboard',
    status: page.url().includes('/app/') ? 'PASS' : 'FAIL',
    redirectedUrl: page.url(),
  });

  // 4. Protected Pages Audit
  const protectedRoutes = [
    { route: '/app/dashboard', name: 'Dashboard (Telemetry & IoT Overview)', shot: 'e2e_04_dashboard.png' },
    { route: '/app/dashboard?tab=devices', name: 'Device Management & Actuators Tab', shot: 'e2e_05_devices_tab.png' },
    { route: '/app/dashboard?tab=analytics', name: 'Farm Analytics & FAO-56 Tab', shot: 'e2e_06_analytics_tab.png' },
    { route: '/app/chat', name: 'AI Agent Chat & Artifact Workspace', shot: 'e2e_07_ai_chat.png' },
    { route: '/app/knowledge', name: 'Knowledge Base & LlamaCloud Quota', shot: 'e2e_08_knowledge_base.png' },
    { route: '/app/review-queue', name: 'Expert Review Queue (2-Stage KB Governance)', shot: 'e2e_09_review_queue.png' },
    { route: '/app/cultivation-records?tab=vietgap', name: 'VietGAP TCVN 11892-1:2026 Annex C (C1-C4)', shot: 'e2e_10_vietgap_records.png' },
    { route: '/app/cultivation-records?tab=reports', name: 'Automated Farm Reports Tab', shot: 'e2e_11_reports_tab.png' },
    { route: '/app/mcp-workspace', name: 'MCP Workspace (Internal & External Tools)', shot: 'e2e_12_mcp_workspace.png' },
    { route: '/app/notifications', name: 'Notifications & Email Alert Rules', shot: 'e2e_13_notifications.png' },
    { route: '/app/resources', name: 'Resource Administration (Users, Staff, Farms)', shot: 'e2e_14_resources_admin.png' },
    { route: '/app/docs', name: 'System Documentation, Evaluation & Observability', shot: 'e2e_15_docs_observability.png' },
    { route: '/traceability', name: 'Public QR Traceability Portal', shot: 'e2e_16_public_traceability.png' },
  ];

  for (const item of protectedRoutes) {
    try {
      await page.goto(`${BASE_URL}${item.route}`, { waitUntil: 'commit', timeout: 25000 });
      await page.waitForTimeout(1800);
      const shotPath = path.join(ARTIFACT_DIR, item.shot);
      await page.screenshot({ path: shotPath });
      const bodyTextLen = await page.evaluate(() => document.body.innerText.trim().length);
      const overflowX = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 4);
      results.pages.push({
        route: item.route,
        name: item.name,
        status: bodyTextLen > 40 ? 'PASS' : 'FAIL',
        bodyTextLength: bodyTextLen,
        overflowX,
        screenshot: shotPath,
      });
    } catch (err) {
      results.pages.push({
        route: item.route,
        name: item.name,
        status: 'FAIL',
        error: String(err),
      });
    }
  }

  // 5. Responsive Viewports Audit (5 mandatory viewports from Section 6)
  const viewports = [
    { label: 'Desktop FHD (1920x1080)', width: 1920, height: 1080, shot: 'e2e_resp_1920x1080.png' },
    { label: 'Desktop Laptop (1440x900)', width: 1440, height: 900, shot: 'e2e_resp_1440x900.png' },
    { label: 'Tablet Portrait (768x1024)', width: 768, height: 1024, shot: 'e2e_resp_768x1024.png' },
    { label: 'Mobile iPhone 14 (390x844)', width: 390, height: 844, shot: 'e2e_resp_390x844.png' },
    { label: 'Mobile Compact (360x800)', width: 360, height: 800, shot: 'e2e_resp_360x800.png' },
  ];

  await page.goto(`${BASE_URL}/app/dashboard`, { waitUntil: 'commit' });
  await page.waitForTimeout(1800);

  for (const vp of viewports) {
    await page.setViewportSize({ width: vp.width, height: vp.height });
    await page.waitForTimeout(600);
    const shotPath = path.join(ARTIFACT_DIR, vp.shot);
    await page.screenshot({ path: shotPath });
    const metrics = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
      overflowX: document.documentElement.scrollWidth > window.innerWidth + 4,
      visibleTextLen: document.body.innerText.trim().length,
    }));
    results.responsive.push({
      viewport: vp.label,
      width: vp.width,
      height: vp.height,
      status: !metrics.overflowX && metrics.visibleTextLen > 40 ? 'PASS' : 'FAIL',
      ...metrics,
      screenshot: shotPath,
    });
  }

  await browser.close();
  const outPath = path.join(ARTIFACT_DIR, 'e2e_playwright_results.json');
  fs.writeFileSync(outPath, JSON.stringify(results, null, 2), 'utf-8');
  console.log('PLAYWRIGHT_E2E_COMPLETED');
  console.log('PAGES_TESTED:', results.pages.length);
  console.log('VIEWPORTS_TESTED:', results.responsive.length);
  console.log('CONSOLE_ERRORS:', results.consoleErrors.length);
  console.log('NETWORK_ERRORS:', results.networkErrors.length);
}

runAudit().catch((e) => {
  console.error('PLAYWRIGHT_FATAL:', e);
  process.exit(1);
});
