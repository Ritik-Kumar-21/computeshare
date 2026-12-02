const API_BASE = import.meta.env.VITE_API_BASE || '';

const TOKEN_STORAGE_KEY = 'computeshare_token';

export function getStoredToken() {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token) {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

let onUnauthorizedHandler = null;
export function setUnauthorizedHandler(fn) {
  onUnauthorizedHandler = fn;
}

async function request(path, options = {}) {
  const token = getStoredToken();
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  };
  if (token && !headers.Authorization) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  const contentType = res.headers.get('content-type') || '';
  const data = contentType.includes('application/json') ? await res.json() : await res.text();

  if (!res.ok) {
    if (res.status === 401 && onUnauthorizedHandler && !path.includes('/api/auth/login')) {
      onUnauthorizedHandler();
    }
    const detail =
      typeof data === 'object' && data !== null
        ? data.detail || data.message || JSON.stringify(data)
        : data || `HTTP ${res.status}`;
    throw new Error(detail);
  }

  return data;
}

export const api = {
  health: () => request('/api/health'),

  auth: {
    register: (payload) =>
      request('/api/auth/register', { method: 'POST', body: JSON.stringify(payload) }),
    login: (payload) =>
      request('/api/auth/login', { method: 'POST', body: JSON.stringify(payload) }),
    me: () => request('/api/auth/me'),
    createEnrollmentToken: () =>
      request('/api/auth/enrollment-token', { method: 'POST' }),
  },

  workers: {
    list: () => request('/api/workers'),
    get: (workerId) => request(`/api/workers/${workerId}`),
    disconnect: (workerId) =>
      request(`/api/workers/${workerId}/disconnect`, { method: 'POST' }),
  },

  tasks: {
    list: (statusFilter) =>
      request(`/api/tasks${statusFilter ? `?status_filter=${encodeURIComponent(statusFilter)}` : ''}`),
    get: (taskId) => request(`/api/tasks/${taskId}`),
    create: (payload) =>
      request('/api/tasks', { method: 'POST', body: JSON.stringify(payload) }),
    cancel: (taskId) =>
      request(`/api/tasks/${taskId}/cancel`, { method: 'POST' }),
  },

  analytics: {
    overview: () => request('/api/analytics/overview'),
    resources: () => request('/api/analytics/resources'),
    performance: () => request('/api/analytics/performance'),
    runBenchmark: (payload) =>
      request('/api/analytics/benchmark', { method: 'POST', body: JSON.stringify(payload) }),
  },

  scheduler: {
    status: () => request('/api/scheduler/status'),
    updateWeights: (payload) =>
      request('/api/scheduler/weights', { method: 'PUT', body: JSON.stringify(payload) }),
  },

  activity: {
    list: (params = {}) => {
      const qs = new URLSearchParams();
      if (params.event_type) qs.set('event_type', params.event_type);
      if (params.severity) qs.set('severity', params.severity);
      if (params.limit) qs.set('limit', String(params.limit));
      const str = qs.toString();
      return request(`/api/activity${str ? `?${str}` : ''}`);
    },
  },

  network: {
    topology: () => request('/api/network/topology'),
  },
};
