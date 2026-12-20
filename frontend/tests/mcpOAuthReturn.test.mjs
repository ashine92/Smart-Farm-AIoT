import { test } from 'node:test';
import assert from 'node:assert/strict';
import { rememberMcpOAuthProvider, consumeMcpOAuthProvider } from '../src/lib/mcpOAuthReturn.js';
test('opaque Google state routes to Google, independent of legacy prefixes; markers are consumed once', () => {
  const map = new Map(); const storage = { setItem: (key, value) => map.set(key, value), getItem: key => map.get(key), removeItem: key => map.delete(key) };
  rememberMcpOAuthProvider({ state: 'opaque-a' }, 'google-drive', storage);
  rememberMcpOAuthProvider({ authorization_url: 'https://oauth.example.invalid/?state=opaque-b' }, 'notion', storage);
  assert.equal(consumeMcpOAuthProvider('other', storage), null);
  assert.equal(consumeMcpOAuthProvider('opaque-a', storage), 'google-drive');
  assert.equal(consumeMcpOAuthProvider('opaque-a', storage), null);
  assert.equal(consumeMcpOAuthProvider('opaque-b', storage), 'notion');
});
