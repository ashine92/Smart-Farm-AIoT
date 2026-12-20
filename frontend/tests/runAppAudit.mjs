import { createServer, preview } from 'vite';
import { pathToFileURL, fileURLToPath } from 'node:url';
const production = process.env.UI_PRODUCTION === '1';
const server = production
  ? await preview({ preview: { host: '127.0.0.1', port: 0 } })
  : await createServer({ server: { host: '127.0.0.1', port: 0, strictPort: false } });
if (!production) await server.listen();
process.env.TEST_BASE_URL = server.resolvedUrls.local[0].replace(/\/$/, '');
process.env.PLAYWRIGHT_MODULE ||= pathToFileURL(fileURLToPath(new URL('../../outputs/app-audit-runner/node_modules/playwright/index.mjs', import.meta.url))).href;
process.env.CHROME_PATH ||= 'C:/Program Files/Google/Chrome/Application/chrome.exe';
try {
  for (const test of process.argv.slice(2)) await import(new URL(test, import.meta.url));
} finally {
  if (production) await new Promise(resolve => server.httpServer.close(resolve));
  else await server.close();
}
