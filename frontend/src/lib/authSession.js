import { clearChatWorkspaces } from './chatWorkspace.js';
const AUTH_KEYS = ['accessToken', 'refreshToken', 'farmId', 'username', 'userRole', 'sessionExpiresAt'];
const SESSION_MS = 3 * 60 * 60 * 1000;
const CHANGE_EVENT = 'auth-session-change';

export function decodeClaims(token) {
  try {
    const part = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    return JSON.parse(atob(part.padEnd(Math.ceil(part.length / 4) * 4, '=')));
  } catch {
    return null;
  }
}

export function hasStoredAuth() {
  return !!(localStorage.getItem('accessToken') || sessionStorage.getItem('accessToken'));
}

export function getAuthSession() {
  const storage = localStorage.getItem('accessToken') ? localStorage : sessionStorage;
  const accessToken = storage.getItem('accessToken');
  const access = decodeClaims(accessToken);
  const storedEnd = Number(storage.getItem('sessionExpiresAt')) || Infinity;
  const expiresAt = Math.min(Number(access?.session_exp) * 1000, storedEnd);
  if (access?.type !== 'access' || !Number.isFinite(expiresAt) || expiresAt <= Date.now()) return null;
  const refreshToken = storage.getItem('refreshToken');
  const refresh = decodeClaims(refreshToken);
  if (!(Number(access.exp) * 1000 > Date.now()) && !(
    refresh?.type === 'refresh' && Number(refresh.exp) * 1000 > Date.now()
    && refresh.session_exp === access.session_exp
  )) return null;
  return { storage, accessToken, refreshToken, expiresAt };
}

export const hasActiveSession = () => !!getAuthSession();

// Identity and interaction requests must use the same store as the active token.
// Never mix stale localStorage identity with a session-only login.
export function getAuthValue(key) {
  if (!AUTH_KEYS.includes(key)) return null;
  return getAuthSession()?.storage.getItem(key) ?? null;
}

export function clearAuthSession() {
  const hadAuth = hasStoredAuth();
  for (const storage of [localStorage, sessionStorage]) AUTH_KEYS.forEach((key) => storage.removeItem(key));
  clearChatWorkspaces(sessionStorage);
  if (hadAuth) window.dispatchEvent(new Event(CHANGE_EVENT));
}

export function saveAuthSession(tokens, user, rememberMe = true) {
  clearAuthSession();
  const storage = rememberMe ? localStorage : sessionStorage;
  const claims = decodeClaims(tokens.access_token);
  const expiresAt = Math.min(Number(claims?.session_exp) * 1000,
    Number(tokens.session_expires_at || claims?.session_exp) * 1000, Date.now() + SESSION_MS);
  if (!Number.isFinite(expiresAt) || expiresAt <= Date.now()) throw new Error('Phiên đăng nhập không hợp lệ.');
  storage.setItem('accessToken', tokens.access_token);
  storage.setItem('refreshToken', tokens.refresh_token);
  storage.setItem('sessionExpiresAt', String(expiresAt));
  if (user) {
    storage.setItem('username', user.username);
    storage.setItem('userRole', user.role);
    if (user.farm_id) storage.setItem('farmId', user.farm_id);
  }
  window.dispatchEvent(new Event(CHANGE_EVENT));
}

export function updateSessionTokens(tokens, previousRefreshToken) {
  const session = getAuthSession();
  const claims = decodeClaims(tokens.access_token);
  if (!session || session.refreshToken !== previousRefreshToken
      || claims?.session_exp !== decodeClaims(session.accessToken)?.session_exp) return false;
  session.storage.setItem('accessToken', tokens.access_token);
  if (tokens.refresh_token) session.storage.setItem('refreshToken', tokens.refresh_token);
  window.dispatchEvent(new Event(CHANGE_EVENT));
  return true;
}

export function watchAuthSession(onChange) {
  let timer;
  let checking = false;
  const check = () => {
    if (checking) return;
    checking = true;
    try {
      window.clearTimeout(timer);
      const hadAuth = hasStoredAuth();
      const session = getAuthSession();
      if (!session && hadAuth) clearAuthSession();
      if (session) timer = window.setTimeout(check, Math.max(1, session.expiresAt - Date.now()));
      onChange(session, hadAuth);
    } finally {
      checking = false;
    }
  };
  window.addEventListener(CHANGE_EVENT, check);
  window.addEventListener('storage', check);
  window.addEventListener('focus', check);
  document.addEventListener('visibilitychange', check);
  check();
  return () => {
    window.clearTimeout(timer);
    window.removeEventListener(CHANGE_EVENT, check);
    window.removeEventListener('storage', check);
    window.removeEventListener('focus', check);
    document.removeEventListener('visibilitychange', check);
  };
}
