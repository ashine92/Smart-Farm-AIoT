import axios from 'axios';

const api = axios.create({
  baseURL: '/api/v1',
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request Interceptor: Attach JWT Token
api.interceptors.request.use(
  (config) => {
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
      if (error.response.status === 401 && !originalRequest._retry && !isAuthEndpoint) {
        const isSession = !localStorage.getItem('accessToken') && !!sessionStorage.getItem('accessToken');
        const activeStorage = isSession ? sessionStorage : localStorage;
        const refreshToken = activeStorage.getItem('refreshToken');

        // No refresh token available → go to login
        if (!refreshToken) {
          clearAuthAndRedirect();
          return Promise.reject(error);
        }

        // If another refresh is already in progress, queue this request
        if (isRefreshing) {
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
            activeStorage.setItem('accessToken', newAccessToken);
            if (newRefreshToken) {
              activeStorage.setItem('refreshToken', newRefreshToken);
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
          clearAuthAndRedirect();
          return Promise.reject(refreshError);
        } finally {
          isRefreshing = false;
        }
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

      return Promise.reject(new Error(message));
    }
    return Promise.reject(error);
  }
);

function clearAuthAndRedirect() {
  const keys = ['accessToken', 'refreshToken', 'farmId', 'username', 'userRole'];
  keys.forEach((k) => {
    localStorage.removeItem(k);
    sessionStorage.removeItem(k);
  });
  if (window.location.pathname !== '/login') {
    window.location.href = '/login';
  }
}

export default api;
