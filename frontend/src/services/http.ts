import axios, { AxiosError, AxiosInstance, InternalAxiosRequestConfig } from 'axios';
import { parseError } from '../utils/errorHandler';

const rawBase = (import.meta as any).env?.VITE_API_URL || '';
export const API_BASE_URL = rawBase || '/api';

/**
 * Resolve backend media URLs cleanly without hardcoding localhost:8000.
 */
export function getMediaUrl(path?: string | null): string {
  if (!path) return '';
  const trimmed = path.trim();
  if (/^(javascript|vbscript|data):/i.test(trimmed)) return '';
  if (/^https?:\/\//i.test(trimmed)) return trimmed;
  const originBase = API_BASE_URL.replace(/\/api\/?$/, '');
  const normalized = trimmed.startsWith('/') ? trimmed : `/${trimmed}`;
  return `${originBase}${normalized}`;
}

// In-memory access token (refresh token lives strictly in an HttpOnly cookie).
let inMemoryAccessToken: string | null = null;

export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token;
}

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

export const AI_REQUEST_TIMEOUT_MS = 180_000;

export const api: AxiosInstance = axios.create({
  baseURL: API_BASE_URL,
  headers: { 'Content-Type': 'application/json' },
  withCredentials: true,
  timeout: 30_000,
});

api.interceptors.request.use(async (config: InternalAxiosRequestConfig) => {
  let requestPath = config.url || '';
  try {
    requestPath = new URL(requestPath, API_BASE_URL.startsWith('http') ? API_BASE_URL : window.location.origin).pathname;
  } catch {
    // keep raw path
  }
  const isAuthEndpoint = /\/auth\/(login|register|logout|token\/refresh|password-reset)(\/|$)/i.test(requestPath);

  // Eliminate noisy 401 bursts after hard page reloads: bootstrap ONE single-flight refresh
  // BEFORE firing parallel authenticated requests when a session user marker exists in localStorage.
  if (!inMemoryAccessToken && !isAuthEndpoint && typeof window !== 'undefined' && localStorage.getItem('user')) {
    await performSingleFlightRefresh();
  }
  if (inMemoryAccessToken && config.headers) {
    config.headers.Authorization = `Bearer ${inMemoryAccessToken}`;
  }
  return config;
});

// Single-flight refresh mutex prevents parallel 401s from rotating the same cookie twice.
let refreshPromise: Promise<string | null> | null = null;

async function performSingleFlightRefresh(): Promise<string | null> {
  if (refreshPromise) return refreshPromise;

  refreshPromise = (async () => {
    try {
      const resp = await axios.post<{ access: string }>(
        `${API_BASE_URL}/auth/token/refresh/`,
        {},
        { withCredentials: true, timeout: 15_000 }
      );
      const nextAccess = resp.data?.access || null;
      setAccessToken(nextAccess);
      return nextAccess;
    } catch {
      setAccessToken(null);
      localStorage.removeItem('user');
      return null;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as (InternalAxiosRequestConfig & { _retry?: boolean }) | undefined;
    let requestPath = originalRequest?.url || '';
    try {
      requestPath = new URL(requestPath, API_BASE_URL.startsWith('http') ? API_BASE_URL : window.location.origin).pathname;
    } catch {
      // keep raw path
    }

    const isAuthEndpoint = /\/auth\/(login|register|logout|token\/refresh|password-reset)(\/|$)/i.test(requestPath);

    if (originalRequest && error.response?.status === 401 && !originalRequest._retry && !isAuthEndpoint) {
      originalRequest._retry = true;
      const newToken = await performSingleFlightRefresh();
      if (newToken) {
        if (originalRequest.headers) {
          originalRequest.headers.Authorization = `Bearer ${newToken}`;
        }
        return api(originalRequest);
      }
      if (typeof window !== 'undefined' && window.location.pathname !== '/login') {
        window.location.href = '/login';
      }
    }

    try {
      (error as any).parsed = parseError(error);
    } catch {
      // ignore
    }
    return Promise.reject(error);
  }
);

export function resetRefreshMutexForTests(): void {
  refreshPromise = null;
}

export default api;
