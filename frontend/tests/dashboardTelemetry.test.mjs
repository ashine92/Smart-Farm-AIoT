import { test } from 'node:test';
import assert from 'node:assert/strict';
import { LOG_FIELDS, fieldValue, outsideRange, pumpLabel, forecastAdvice, loadHistoryWindow } from '../src/lib/dashboardTelemetry.js';

test('missing readings remain unknown; zero and numeric strings are preserved', () => {
  assert.equal(fieldValue({ soil_moisture: '0' }, LOG_FIELDS[3]), 0);
  for (const value of [null, undefined, '', 'NaN', Infinity]) assert.equal(fieldValue({ soil_temp: value }, LOG_FIELDS[2]), null);
  assert.equal(fieldValue({ temperature: 29 }, LOG_FIELDS[2]), null, 'air temperature is never soil temperature');
  assert.equal(pumpLabel(null), '--');
  assert.equal(pumpLabel('ON'), 'ON');
  assert.equal(pumpLabel(0), 'OFF');
});

test('only values outside configured inclusive boundaries warn', () => {
  for (const value of [null, '', 20, 35, '24.5']) assert.equal(outsideRange(value, [20, 35]), false);
  for (const value of [19.9, 35.1]) assert.equal(outsideRange(value, [20, 35]), true);
  assert.equal(outsideRange(500, undefined), false);
});

test('forecast advice distinguishes rain deferral, deficit and missing/offline sources', () => {
  assert.equal(forecastAdvice({ rain_mm: 10, daily_balance: 6 }, 'open-meteo').deferred, true);
  assert.match(forecastAdvice({ rain_mm: 0, daily_balance: -3 }, 'open-meteo').label, /Cân nhắc tưới/);
  assert.doesNotMatch(forecastAdvice({ rain_mm: 0, daily_balance: -3 }, 'open-meteo').label, /30 phút/);
  assert.match(forecastAdvice({ rain_mm: null, daily_balance: 0 }, 'open-meteo').label, /Chưa đủ/);
  assert.match(forecastAdvice({ rain_mm: 0, daily_balance: -3 }, 'offline-climatology').label, /Chưa đủ/);
});

test('saturated history windows load every station and deduplicate split boundaries', async () => {
  const rows = Array.from({ length: 10002 }, (_, i) => ({ timestamp: Math.floor(i / 2), tb_device_id: i % 2 ? 'b' : 'a' }));
  const fetch = async (from, to, limit) => {
    const items = rows.filter(row => row.timestamp >= from && row.timestamp <= to).sort((a, b) => b.timestamp - a.timestamp).slice(0, limit);
    return { items, log_items: items, source: 'thingsboard' };
  };
  const result = await loadHistoryWindow(fetch, 0, 5001);
  assert.equal(result.items.length, rows.length);
  assert.equal(result.log_items.length, rows.length);
  assert.equal(result.source, 'thingsboard');
});

test('abort and unsplittable overfull windows do not silently return partial logs', async () => {
  const signal = new AbortController(); signal.abort();
  await assert.rejects(loadHistoryWindow(() => assert.fail(), 0, 10, 2, signal.signal), /Aborted/);
  await assert.rejects(loadHistoryWindow(async () => ({ items: [{}, {}] }), 0, 1, 2), /Quá nhiều/);
});
