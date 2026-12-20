// This marker only routes the callback. The backend still validates OAuth state.
const key = state => `mcp-oauth-provider:${state}`;
export function rememberMcpOAuthProvider(authorization, provider, storage = sessionStorage) {
  let state = authorization?.state;
  if (!state && authorization?.authorization_url) {
    try { state = new URL(authorization.authorization_url).searchParams.get('state'); } catch { return; }
  }
  if (state && ['google-drive', 'notion'].includes(provider)) storage.setItem(key(state), provider);
}
export function consumeMcpOAuthProvider(state, storage = sessionStorage) {
  const provider = storage.getItem(key(state));
  storage.removeItem(key(state));
  return ['google-drive', 'notion'].includes(provider) ? provider : null;
}
