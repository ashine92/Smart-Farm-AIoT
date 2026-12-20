import { test, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import axios, { AxiosError } from 'axios';
import api from '../src/lib/api.js';
import { getAuthSession, getAuthValue, saveAuthSession, clearAuthSession, updateSessionTokens, watchAuthSession, hasActiveSession } from '../src/lib/authSession.js';

class Storage {
  values = new Map();
  getItem(key) { return this.values.get(key) ?? null; }
  setItem(key, value) { this.values.set(key, String(value)); }
  removeItem(key) { this.values.delete(key); }
}

let now, originalNow, timers, nextId;
const token = (claims) => `header.${Buffer.from(JSON.stringify(claims)).toString('base64url')}.signature`;
function tokens(end = Math.floor(now / 1000) + 10800, accessEnd = end) {
  return { access_token: token({ type: 'access', session_exp: end, exp: accessEnd }),
    refresh_token: token({ type: 'refresh', session_exp: end, exp: end }), session_expires_at: end };
}

beforeEach(() => {
  now = 1800000000000;
  originalNow = Date.now;
  Date.now = () => now;
  globalThis.localStorage = new Storage();
  globalThis.sessionStorage = new Storage();
  globalThis.window = new EventTarget();
  window.location = { pathname: '/app/dashboard', href: '' };
  globalThis.document = new EventTarget();
  timers = new Map(); nextId = 0;
  window.setTimeout = (fn, delay) => { const id = ++nextId; timers.set(id, { fn, at: now + delay }); return id; };
  window.clearTimeout = (id) => timers.delete(id);
});
afterEach(() => { Date.now = originalNow; });

test('remembered login survives reload without extending the original three-hour session', () => {
  saveAuthSession(tokens(), { username: 'farmer', role: 'FARMER', farm_id: 'farm' });
  const end = getAuthSession().expiresAt;
  now += 2 * 60 * 60 * 1000;
  assert.equal(hasActiveSession(), true); // /login uses this to redirect to dashboard
  assert.equal(getAuthSession().expiresAt, end);
  assert.equal(localStorage.getItem('username'), 'farmer');
});

test('session storage works when remember-me is disabled', () => {
  saveAuthSession(tokens(), { username: 'farmer', role: 'FARMER' }, false);
  assert.equal(localStorage.getItem('accessToken'), null);
  assert.equal(getAuthSession().storage, sessionStorage);
});

test('session-only identity and approval token share one validated store', () => {
  const current = tokens();
  saveAuthSession(current, { username: 'test-admin', role: 'ADMIN', farm_id: 'test-farm' }, false);
  localStorage.setItem('userRole', 'FARMER');
  localStorage.setItem('farmId', 'stale-farm');
  assert.equal(getAuthValue('userRole'), 'ADMIN');
  assert.equal(getAuthValue('farmId'), 'test-farm');
  assert.equal(getAuthValue('accessToken'), current.access_token);
  assert.equal(getAuthValue('unrelatedPreference'), null);
  now += 10801 * 1000;
  assert.equal(getAuthValue('userRole'), null);
  assert.equal(getAuthValue('accessToken'), null);
});

test('an expired access token can refresh within the fixed session deadline', () => {
  const end = now / 1000 + 10800;
  saveAuthSession(tokens(end, now / 1000 + 1800));
  const oldRefresh = getAuthSession().refreshToken;
  now += 3600 * 1000;
  assert.equal(hasActiveSession(), true);
  assert.equal(updateSessionTokens(tokens(end), oldRefresh), true);
  assert.equal(getAuthSession().expiresAt, end * 1000);
});

test('refresh cannot extend the deadline or restore a logged-out session', () => {
  const initial = tokens(); saveAuthSession(initial);
  assert.equal(updateSessionTokens(tokens(initial.session_expires_at + 3600), initial.refresh_token), false);
  clearAuthSession();
  assert.equal(updateSessionTokens(initial, initial.refresh_token), false);
  assert.equal(hasActiveSession(), false);
});

test('idle session logs out at exactly three hours and removes both storage types', () => {
  saveAuthSession(tokens(), { username: 'farmer', role: 'FARMER', farm_id: 'farm' });
  sessionStorage.setItem('refreshToken', 'old-session-token');
  const changes = [];
  const dispose = watchAuthSession((session) => changes.push(!!session));
  now += 10800 * 1000;
  for (const { fn, at } of [...timers.values()]) if (at <= now) fn();
  assert.equal(hasActiveSession(), false);
  assert.equal(localStorage.getItem('farmId'), null);
  assert.equal(sessionStorage.getItem('refreshToken'), null);
  assert.deepEqual(changes, [true, false]);
  dispose();
  assert.equal(timers.size, 0);
});

test('focus rechecks expiry when a sleeping tab has delayed its timeout', () => {
  saveAuthSession(tokens());
  let active;
  const dispose = watchAuthSession((session) => { active = !!session; });
  now += 10801 * 1000;
  window.dispatchEvent(new Event('focus'));
  assert.equal(active, false);
  assert.equal(localStorage.getItem('accessToken'), null);
  dispose();
});

test('legacy or malformed tokens do not grant a login-page bypass', () => {
  localStorage.setItem('accessToken', token({ type: 'access', exp: now / 1000 + 86400 }));
  assert.equal(hasActiveSession(), false);
  localStorage.setItem('accessToken', 'bad.token');
  assert.equal(hasActiveSession(), false);
});

test('logout in another tab is reflected immediately', () => {
  saveAuthSession(tokens());
  let active;
  const dispose = watchAuthSession((session) => { active = !!session; });
  localStorage.removeItem('accessToken');
  window.dispatchEvent(new Event('storage'));
  assert.equal(active, false);
  dispose();
});

test('API expiry clears auth for SPA navigation without document reload or refresh', async () => {
  saveAuthSession(tokens());
  now += 10800 * 1000;
  const originalPost = axios.post;
  axios.post = () => { assert.fail('Expired sessions must not call refresh'); };
  try {
    await assert.rejects(api.get('/farms'), /hết hạn/);
    assert.equal(window.location.href, '');
    assert.equal(hasActiveSession(), false);
  } finally { axios.post = originalPost; }
});

test('API refresh retries a request and preserves the fixed session deadline', async () => {
  const end = now / 1000 + 10800;
  saveAuthSession(tokens(end, now / 1000 + 1800));
  now += 3600 * 1000;
  const originalPost = axios.post;
  const originalAdapter = api.defaults.adapter;
  axios.post = async () => ({ data: { data: tokens(end) } });
  api.defaults.adapter = async (config) => {
    if (!config._retry) throw new AxiosError('Unauthorized', '401', config, null, { status: 401, data: {} });
    return { status: 200, data: { data: 'ok' }, config, headers: {} };
  };
  try {
    assert.deepEqual(await api.get('/farms'), { data: 'ok' });
    assert.equal(getAuthSession().expiresAt, end * 1000);
  } finally { axios.post = originalPost; api.defaults.adapter = originalAdapter; }
});

test('a delayed API refresh cannot revive a session that expired during the request', async () => {
  const end = now / 1000 + 10800;
  saveAuthSession(tokens(end, now / 1000 + 1800));
  now += 3600 * 1000;
  const originalPost = axios.post;
  const originalAdapter = api.defaults.adapter;
  axios.post = async () => { now = end * 1000; return { data: { data: tokens(end) } }; };
  api.defaults.adapter = async (config) => { throw new AxiosError('Unauthorized', '401', config, null, { status: 401, data: {} }); };
  try {
    await assert.rejects(api.get('/farms'), /hết hạn/);
    assert.equal(hasActiveSession(), false);
    assert.equal(window.location.href, '');
  } finally { axios.post = originalPost; api.defaults.adapter = originalAdapter; }
});

test('temporary refresh outage preserves a valid session and never replays the request', async () => {
  saveAuthSession(tokens(now/1000+10800,now/1000+1800));
  now += 3600*1000;
  const post=axios.post, adapter=api.defaults.adapter;let attempts=0;
  axios.post=async()=>{throw new AxiosError('Bad gateway','502',{},null,{status:502,data:{}});};
  api.defaults.adapter=async config=>{attempts++;throw new AxiosError('Unauthorized','401',config,null,{status:401,data:{}});};
  try {
    await assert.rejects(api.get('/farms'),/Bad gateway/);
    assert.equal(attempts,1);assert.equal(hasActiveSession(),true);assert.equal(window.location.href,'');
    const dispose=watchAuthSession(()=>{});window.dispatchEvent(new Event('focus'));document.dispatchEvent(new Event('visibilitychange'));
    assert.equal(attempts,1);assert.equal(hasActiveSession(),true);dispose();
  } finally {axios.post=post;api.defaults.adapter=adapter;}
});

test('API validation failures preserve backend detail for form error handling', async () => {
  saveAuthSession(tokens(now / 1000 + 10800));
  const adapter = api.defaults.adapter;
  const data = { detail: [{ loc: ['body', 'name'], msg: 'Name is required' }] };
  api.defaults.adapter = async config => { throw new AxiosError('Validation failed', '422', config, null, { status: 422, data }); };
  try {
    await assert.rejects(api.post('/farms', {}), error => {
      assert.equal(error.response.status, 422);
      assert.deepEqual(error.response.data, data);
      assert.match(error.message, /Name is required/);
      return true;
    });
  } finally { api.defaults.adapter = adapter; }
});
