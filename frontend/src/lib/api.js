import axios from 'axios';
import { clearAuthSession, getAuthSession, hasStoredAuth, updateSessionTokens } from './authSession.js';

const api = axios.create({
  baseURL: '/api/v1',
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request Interceptor: Attach JWT Token
api.interceptors.request.use(
  (config) => {
    if (!config.url?.includes('/auth/') && hasStoredAuth() && !getAuthSession()) {
      clearAuthAndRedirect();
      return Promise.reject(new Error('Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.'));
    }
    const token = localStorage.getItem('accessToken') || sessionStorage.getItem('accessToken');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// ---------------------------------------------------------------------------
// Token Refresh Logic
// ---------------------------------------------------------------------------
let isRefreshing = false;
let failedQueue = [];

const processQueue = (error, token = null) => {
  failedQueue.forEach(({ resolve, reject }) => {
    if (error) {
      reject(error);
    } else {
      resolve(token);
    }
  });
  failedQueue = [];
};

// Response Interceptor: Auto-refresh on 401, global error handling
api.interceptors.response.use(
  (response) => {
    return response.data; // FastAPI often returns { data: ..., message: ... } based on ApiResponse schema
  },
  async (error) => {
    const originalRequest = error.config;

    if (error.response) {
      const isAuthEndpoint = originalRequest?.url?.includes('/auth/login') ||
                             originalRequest?.url?.includes('/auth/register') ||
                             originalRequest?.url?.includes('/auth/refresh');

      // Handle 401 Unauthorized: try to refresh before logging out (skip for auth endpoints)
      if (error.response.status === 401 && originalRequest && !originalRequest._retry && !isAuthEndpoint) {
        const session = getAuthSession();
        const refreshToken = session?.refreshToken;

        // No refresh token available → go to login
        if (!refreshToken) {
          clearAuthAndRedirect();
          return Promise.reject(error);
        }

        // If another refresh is already in progress, queue this request
        if (isRefreshing) {
          originalRequest._retry = true;
          return new Promise((resolve, reject) => {
            failedQueue.push({ resolve, reject });
          }).then((newToken) => {
            originalRequest.headers.Authorization = `Bearer ${newToken}`;
            return api(originalRequest);
          });
        }

        originalRequest._retry = true;
        isRefreshing = true;

        try {
          // Call refresh endpoint directly with axios to avoid interceptor loop
          const res = await axios.post('/api/v1/auth/refresh', {
            refresh_token: refreshToken,
          });

          const newAccessToken = res.data?.data?.access_token || res.data?.access_token;
          const newRefreshToken = res.data?.data?.refresh_token || res.data?.refresh_token;

          if (newAccessToken) {
            if (!updateSessionTokens({ access_token: newAccessToken, refresh_token: newRefreshToken }, refreshToken)) {
              const expiredError = new Error('Phiên đăng nhập đã hết hạn hoặc đã thay đổi.');
              processQueue(expiredError);
              if (!getAuthSession()) clearAuthAndRedirect();
              return Promise.reject(expiredError);
            }

            // Retry all queued requests with the new token
            processQueue(null, newAccessToken);

            // Retry the original request
            originalRequest.headers.Authorization = `Bearer ${newAccessToken}`;
            return api(originalRequest);
          } else {
            processQueue(new Error('Refresh failed'));
            clearAuthAndRedirect();
          }
        } catch (refreshError) {
          processQueue(refreshError);
          const rejected = [401,403].includes(refreshError.response?.status);
          if (!getAuthSession() || (rejected && getAuthSession().refreshToken === refreshToken)) clearAuthAndRedirect();
          return Promise.reject(refreshError);
        } finally {
          isRefreshing = false;
        }
      }

      if (error.response.status === 401 && originalRequest?._retry && !isAuthEndpoint) {
        clearAuthAndRedirect();
      }

      // Extract detail error message from FastAPI if present
      let message = error.message;
      if (error.response.status === 413 && !error.response.data?.detail) {
        message = 'Dung lượng tệp tải lên vượt quá giới hạn cho phép (tối đa 500 MB).';
      } else if (error.response.data?.detail) {
        if (Array.isArray(error.response.data.detail)) {
          // Pydantic validation error array
          message = error.response.data.detail.map(err => `${err.loc.join('.')}: ${err.msg}`).join(', ');
        } else {
          message = error.response.data.detail;
        }
      } else if (error.response.data?.message) {
        message = error.response.data.message;
      }

      const normalizedError = new Error(message);
      // Login distinguishes unavailable services from rejected credentials.
      normalizedError.response = { status: error.response.status, data: error.response.data };
      normalizedError.code = error.code;
      return Promise.reject(normalizedError);
    }
    return Promise.reject(error);
  }
);

function clearAuthAndRedirect() {
  clearAuthSession();
  // SessionLifecycle owns SPA navigation. No document reload on background fetch.
}

export default api;
