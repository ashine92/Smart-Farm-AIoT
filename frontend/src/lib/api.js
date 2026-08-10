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
    const token = localStorage.getItem('accessToken');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// Response Interceptor: Global Error Handling
api.interceptors.response.use(
  (response) => {
    return response.data; // FastAPI often returns { data: ..., message: ... } based on ApiResponse schema
  },
  (error) => {
    if (error.response) {
      // Handle 401 Unauthorized globally
      if (error.response.status === 401) {
        localStorage.removeItem('accessToken');
        localStorage.removeItem('farmId');
        localStorage.removeItem('username');
        // Redirect to login if not already there
        if (window.location.pathname !== '/login') {
          window.location.href = '/login';
        }
      }
      
      // Extract detail error message from FastAPI if present
      let message = error.message;
      if (error.response.data?.detail) {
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

export default api;
