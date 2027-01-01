/** Backend contracts only. Tokens stay in memory; no browser credentials are seeded. */
export function validateApiBase(value = '/api') {
  if (typeof value !== 'string' || value.includes('\\') || [...value].some(char => char.charCodeAt(0) <= 32 || char.charCodeAt(0) === 127)) throw new Error('Invalid API base.');
  const base = value.replace(/\/$/, '');
  if (/^\/(?!\/)[^?#]*$/.test(base)) return base;
  const url = new URL(base);
  if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password || url.search || url.hash) {
    throw new Error('API base must be a relative path or HTTP(S) URL without credentials.');
  }
  return base;
}

export function safeEventUrl(value) {
  try {
    if (typeof value !== 'string' || [...value].some(char => char.charCodeAt(0) <= 32 || char.charCodeAt(0) === 127)) return null;
    const url = new URL(value);
    return ['http:', 'https:'].includes(url.protocol) && !url.username && !url.password ? url.href : null;
  } catch { return null; }
}

export function createApiClient(base, fetchImpl = (...args) => fetch(...args)) {
  base = validateApiBase(base);
  let token = null;
  let user = null;
  let version = 0;
  let expiryTimer;
  const listeners = new Set();
  const notify = () => listeners.forEach(listener => listener(user));
  function clearSession() {
    version++;
    token = null;
    user = null;
    clearTimeout(expiryTimer);
    notify();
  }
  async function request(path, { method = 'GET', body, signal, authenticated = true } = {}) {
    const requestToken = authenticated ? token : null;
    const headers = { Accept: 'application/json' };
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    if (requestToken) headers.Authorization = `Bearer ${requestToken}`;
    let response;
    try {
      response = await fetchImpl(`${base}${path}`, {
        method, headers, signal, ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
      });
    } catch (error) {
      if (error.name === 'AbortError') throw error;
      throw new Error('Cannot reach the API. Please try again.');
    }
    let data;
    try { data = await response.json(); } catch { throw new Error('The API returned an unreadable response.'); }
    if (data === null) throw new Error('The API returned a null response.');
    if (!response.ok) {
      if (response.status === 401 && requestToken && requestToken === token) clearSession();
      const message = data.message || (typeof data.detail === 'string' ? data.detail : 'Request failed.');
      const error = new Error(message);
      error.status = response.status;
      error.code = data.code;
      error.requestId = data.request_id;
      throw error;
    }
    return data;
  }
  async function login(email, password) {
    clearSession();
    const loginVersion = version;
    const result = await request('/auth/login', { method: 'POST', body: { email: email.trim(), password }, authenticated: false });
    if (loginVersion !== version) throw new Error('Sign-in was cancelled.');
    if (typeof result.access_token !== 'string' || result.token_type !== 'bearer') throw new Error('Invalid sign-in response.');
    token = result.access_token;
    try {
      const profile = await request('/auth/me');
      if (loginVersion !== version) throw new Error('Sign-in was cancelled.');
      user = profile;
      // JWT expiry only schedules local cleanup; roles and access always come from the backend.
      const payload = JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')));
      const remaining = payload.exp * 1000 - Date.now();
      if (!Number.isFinite(remaining) || remaining <= 0) throw new Error('Session expired. Please sign in again.');
      expiryTimer = setTimeout(clearSession, Math.min(remaining, 2_147_483_647));
      expiryTimer.unref?.();
      notify();
      return { user };
    } catch (error) {
      if (loginVersion === version) clearSession();
      throw error;
    }
  }

  async function logout() {
    try {
      if (token) await request('/auth/logout', { method: 'POST' });
    } finally { clearSession(); }
  }
  function investorFilterQuery(filters = {}) {
    const params = new URLSearchParams();
    for (const key of ['industry', 'country', 'stage', 'portfolio']) {
      const value = filters?.[key];
      if (typeof value === 'string' && value.trim()) params.set(key, value.trim());
    }
    const query = params.toString();
    return query ? `?${query}` : '';
  }
  async function download(path, { signal } = {}) {
    const headers = { Accept: 'text/csv, application/json' };
    if (token) headers.Authorization = `Bearer ${token}`;
    let response;
    try {
      response = await fetchImpl(`${base}${path}`, { method: 'GET', headers, signal });
    } catch (error) {
      if (error.name === 'AbortError') throw error;
      throw new Error('Cannot reach the API. Please try again.');
    }
    if (!response.ok) {
      let data = {};
      try { data = await response.json(); } catch { /* retain the HTTP status message */ }
      const error = new Error(data.message || data.detail || (response.status === 403
        ? 'You do not have permission to export contacts.'
        : response.status === 500
          ? 'The server could not export contacts. Please try again later.'
          : 'Contact export failed.'));
      error.status = response.status;
      error.code = data.code;
      error.requestId = data.request_id;
      throw error;
    }
    return response.blob();
  }

  return {
    request, download, login, logout, clearSession,
    async updateProfile(name) {
      const updateVersion = version;
      const profile = await request('/account/profile', { method: 'PUT', body: { name: name.trim() } });
      if (updateVersion !== version || !token || !user) throw new Error('Profile update session ended. Sign in again.');
      if (profile.id !== user.id || typeof profile.name !== 'string') throw new Error('Invalid profile response.');
      user = profile;
      notify();
      return profile;
    },
    subscribe(listener) { listeners.add(listener); listener(user); return () => listeners.delete(listener); },
    async register({ name, email, password }) {
      await request('/auth/register', { method: 'POST', authenticated: false, body: { name: name.trim(), email: email.trim(), password } });
      return login(email, password);
    },
    forgotPassword(email) {
      return request('/auth/password-reset/request', {
        method: 'POST', authenticated: false, body: { email: email.trim() },
      });
    },
    confirmPasswordReset(email, code, newPassword) {
      return request('/auth/password-reset/confirm', {
        method: 'POST', authenticated: false,
        body: { email: email.trim(), code: code.trim(), new_password: newPassword },
      });
    },
    async events({ page = 1, pageSize = 12, q, location, mode, organizationId, state, institutionId, startFrom, startTo, deadlineFrom, deadlineTo, sort, period } = {}, signal) {
      if (!Number.isInteger(page) || page < 1 || page > 2_147_483_647) throw new Error('Invalid event page.');
      if (!Number.isInteger(pageSize) || pageSize < 1 || pageSize > 100) throw new Error('Invalid event page size.');
      const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
      if (q?.trim()) params.set('q', q.trim());
      if (location?.trim()) params.set('location', location.trim());
      if (mode?.trim()) params.set('mode', mode.trim());
      if (state?.trim()) params.set('state', state.trim());
      if (institutionId) params.set('institution_id', String(institutionId));
      if (organizationId) params.set('organization_id', String(organizationId));
      if (startFrom) params.set('start_from', startFrom);
      if (startTo) params.set('start_to', startTo);
      if (deadlineFrom) params.set('deadline_from', deadlineFrom);
      if (deadlineTo) params.set('deadline_to', deadlineTo);
      if (sort) params.set('sort', sort);
      if (period) params.set('period', period);
      if (!params.has('sort')) params.set('sort', 'latest');
      const result = await request(`/events/?${params}`, { signal, authenticated: false });
      if (!Array.isArray(result.data) || !Number.isInteger(result.total) || !Number.isInteger(result.page)) {
        throw new Error('Invalid event page response.');
      }
      return result;
    },
    async event(id, signal) {
      if (!/^\d+$/.test(String(id)) || Number(id) < 1 || Number(id) > 2_147_483_647) throw new Error('Invalid event ID.');
      const result = await request(`/events/${id}`, { signal, authenticated: false });
      return result.data;
    },

    async jobs(filters = {}, signal) {
      const params = new URLSearchParams({
        page: String(filters.page || 1),
        page_size: String(filters.pageSize || 12),
      });
      if (filters.role?.trim()) params.set('role', filters.role.trim());
      if (filters.location?.trim()) params.set('location', filters.location.trim());
      if (filters.remoteMode) params.set('remote_mode', filters.remoteMode);
      if (filters.skills?.length) params.set('skills', filters.skills.join(','));
      if (filters.experience) params.set('experience', filters.experience);
      if (filters.postedWithinDays) params.set('posted_within_days', String(filters.postedWithinDays));
      if (filters.employer?.trim()) params.set('employer', filters.employer.trim());

      const result = await request(`/jobs?${params}`, { signal, authenticated: false });
      if (!Array.isArray(result.data) || !Number.isInteger(result.total) ||
          !Number.isInteger(result.page)) {
        throw new Error('Invalid jobs page response.');
      }
      return result;
    },
    async internships(filters = {}, signal) {
      const params = new URLSearchParams({
        page: String(filters.page || 1),
        page_size: String(filters.pageSize || 12),
      });
      if (filters.role?.trim()) params.set('role', filters.role.trim());
      if (filters.location?.trim()) params.set('location', filters.location.trim());
      if (filters.remoteMode) params.set('remote_mode', filters.remoteMode);
      if (filters.skills?.length) params.set('skills', filters.skills.join(','));
      if (filters.experience) params.set('experience', filters.experience);
      if (filters.postedWithinDays) params.set('posted_within_days', String(filters.postedWithinDays));
      if (filters.employer?.trim()) params.set('employer', filters.employer.trim());

      const result = await request(`/internships?${params}`, { signal, authenticated: false });
      if (!Array.isArray(result.data) || !Number.isInteger(result.total) ||
          !Number.isInteger(result.page)) {
        throw new Error('Invalid internships page response.');
      }
      return result;
    },
        async institutions(state, search, signal, page = 1, pageSize = 100, district = '', university = '', type = '') { const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) }); if (state) params.set('state', state); if (district) params.set('district', district); if (university) params.set('university', university);if (type) params.set('institution_type', type);  if (search?.trim()) params.set('q', search.trim()); return request(`/institutions?${params}`, { signal, authenticated: false }); },
    async institutionFilters(state, signal) { const params = new URLSearchParams(); if (state) params.set('state', state); return request(`/institutions/facets?${params}`, { signal, authenticated: false }); },
    async discoveryCoverage(signal) { return request('/admin/discovery/coverage', { signal }); },
    async discoveryRuns(signal) { return (await request('/admin/discovery/runs', { signal })).data; },
    async organizations(signal) { return (await request('/organizations/', { signal, authenticated: false })).data; },
    async investors(filters, signal) {
      const result = await request(`/investors${investorFilterQuery(filters)}`, { signal, authenticated: false });
      if (!Array.isArray(result?.data)) throw new Error('Invalid investor list response.');
      return result.data;
    },
    async investor(id, filters, signal) {
      if (!/^\d+$/.test(String(id)) || Number(id) < 1 || Number(id) > 2_147_483_647) throw new Error('Invalid investor ID.');
      const result = await request(`/investors/${id}${investorFilterQuery(filters)}`, { signal, authenticated: false });
      if (!result?.data || typeof result.data !== 'object' || Array.isArray(result.data)) {
        throw new Error('Invalid investor response.');
      }
      return result.data;
    },
    async eventDiscovery(id, signal) {
      if (!/^\d+$/.test(String(id)) || Number(id) < 1 || Number(id) > 2_147_483_647) throw new Error('Invalid event ID.');
      return (await request(`/events/${id}/discovery`, { signal, authenticated: false })).data;
    },
        reportListing(payload) { return request('/api/v1/issue-reports/', { method: 'POST', body: payload }); },
    async saved(signal) { return (await request('/account/saved', { signal })).data; },
    async save(id, saved) { return request(`/account/saved/${id}`, { method: saved ? 'DELETE' : 'PUT' }); },
    preferences(signal) { return request('/account/preferences', { signal }); },
    async notifications(signal) { return (await request('/notifications/', { signal })).data; },
    readNotification(id) { return request(`/notifications/${encodeURIComponent(id)}/read`, { method: 'PUT' }); },
    updatePreferences(body) { return request('/account/preferences', { method: 'PUT', body }); },
    async predictions(signal) { return (await request('/predictions/catalog', { signal, authenticated: false })).data; },
    async predictionReadiness(signal) { return (await request('/predictions/readiness', { signal, authenticated: false })).data; },
    async analytics(signal) {
      const result = await request('/analytics/summary', { signal, authenticated: false });
      if (!result || typeof result.hackathons_total !== 'number' || !result.freshness || typeof result.freshness !== 'object') {
        throw new Error('Invalid analytics summary response.');
      }
      return result;
    },
    async admin(signal) {
      const [stats, users, organizations] = await Promise.all([
        request('/admin/stats', { signal }), request('/admin/users', { signal }), request('/admin/organizations', { signal }),
      ]);
      return { stats, users: users.data, organizations: organizations.data };
    },
  };
}

export const api = createApiClient(import.meta.env?.VITE_API_BASE_URL || '/api');
