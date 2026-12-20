import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, writeFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { rolldown } from 'rolldown';

const entry = fileURLToPath(new URL('./__dashboard-log-render.jsx', import.meta.url)).replaceAll('\\', '/');
const component = fileURLToPath(new URL('../src/components/TelemetryLogTable.jsx', import.meta.url));
const bundle = await rolldown({ input: entry, platform: 'node', plugins: [{
  name: 'dashboard-log-render',
  resolveId(id) { if (id.replaceAll('\\', '/') === entry) return entry; },
  load(id) { if (id === entry) return `import React from 'react'; import {renderToStaticMarkup} from 'react-dom/server'; import Table from ${JSON.stringify(component)}; export const render = props => renderToStaticMarkup(<Table {...props} />);`; },
}] });
const { output } = await bundle.generate({ format: 'esm' });
const dir = await mkdtemp(join(tmpdir(), 'farm-dashboard-render-'));
const compiled = join(dir, 'render.mjs');
await writeFile(compiled, output[0].code);
const { render } = await import(pathToFileURL(compiled));
await rm(dir, { recursive: true });
await bundle.close();

test('rendered log uses black normal values, red outliers, full fields and unknown pump', () => {
  const html = render({
    items: [{ timestamp: Date.UTC(2026, 11, 19, 0, 0), station_name: 'A', temperature: 28, humidity: 95, salinity: 0.2, npk_n: 0, light: 123 }],
    sensorMeta: { sht_temp: { normal: [20, 35] }, sht_hum: { normal: [60, 85] } }, source: 'thingsboard',
  });
  assert.match(html, /text-black dark:text-slate-100[^>]*>28\.0/);
  assert.match(html, /text-red-600 dark:text-red-400[^>]*>95\.0/);
  assert.match(html, /Độ mặn/); assert.match(html, /Ánh sáng/); assert.match(html, />0<\/td>/);
  assert.match(html, /5 phút\/lần\/trạm/); assert.match(html, /Vượt ngưỡng cấu hình/);
  assert.doesNotMatch(html, />OFF<\/td>|Tối ưu \(MD2\)/);
  assert.match(html, /19\/12\/2026/);
});

test('missing, empty and disconnected data have explicit states', () => {
  assert.match(render({ items: [], sensorMeta: {}, loading: true }), /Đang tải nhật ký/);
  assert.match(render({ items: [], sensorMeta: {}, error: 'Mất kết nối' }), /role="alert"[^>]*>Mất kết nối/);
  const timestamp = Date.UTC(2026, 11, 19);
  const html = render({ items: [{ timestamp, station_name: 'A' }, { timestamp: timestamp + 600000, station_name: 'A' }], sensorMeta: {} });
  assert.match(html, /Thiếu dữ liệu cảm biến/); assert.match(html, /1 khoảng gián đoạn/);
  assert.doesNotMatch(html, /Trong ngưỡng cấu hình<\/td>/);
});
