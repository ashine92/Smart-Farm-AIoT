import test from 'node:test';
import assert from 'node:assert/strict';
import { parseSensorTime, inferSensorTemporalStatus } from '../src/lib/sensorFreshness.js';

const row = (recorded_at, query_timestamp, extra = {}) => ({
  station_name: 'DATA', temperature: 31, recorded_at, in_requested_window: true,
  provenance: { query_timestamp }, ...extra,
});

test('live dd-mm-YYYY time is read as Vietnam local time', () => {
  assert.equal(parseSensorTime('20-12-2026 23:44:34'), Date.parse('2026-12-20T16:44:34Z'));
  assert.equal(parseSensorTime('2026-12-20T16:44:34+00:00'), Date.parse('2026-12-20T16:44:34Z'));
  assert.equal(parseSensorTime('garbage'), null);
  assert.equal(parseSensorTime(null), null);
});

test('a sample 2 minutes before the query is current, with the query time kept', () => {
  const r = inferSensorTemporalStatus([row('20-12-2026 23:44:34', '2026-12-20T16:46:51+00:00')]);
  assert.equal(r.status, 'CURRENT_FRESH');
  assert.equal(r.queryTimestamp, '2026-12-20T16:46:51+00:00');
});

test('a sample older than 10 minutes stays in-window historical', () => {
  const r = inferSensorTemporalStatus([row('20-12-2026 22:00:00', '2026-12-20T16:46:51+00:00')]);
  assert.equal(r.status, 'IN_WINDOW_HISTORICAL');
});

test('no query time cannot be called current', () => {
  assert.equal(inferSensorTemporalStatus([row('20-12-2026 23:44:34', undefined)]).status, 'IN_WINDOW_HISTORICAL');
});

test('empty and out-of-window rows', () => {
  assert.equal(inferSensorTemporalStatus([]).status, 'NO_DATA');
  const r = inferSensorTemporalStatus([row('01-12-2026 10:00:00', '2026-12-20T16:46:51+00:00', { in_requested_window: false })]);
  assert.equal(r.status, 'NO_DATA_IN_WINDOW_HISTORICAL_FALLBACK');
});
