const BASE = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '')

export class ApiError extends Error {
  constructor(message, status) { super(message); this.status = status }
}

let token = null
export const setToken = (t) => { token = t }

async function request(path, { method = 'GET', body, signal, auth = true } = {}) {
  let res
  try {
    const headers = {}
    if (body) headers['Content-Type'] = 'application/json'
    if (token) headers.Authorization = `Bearer ${token}`
    res = await fetch(`${BASE}${path}`, { method, signal, headers, body: body ? JSON.stringify(body) : undefined })
  } catch (e) {
    if (e.name === 'AbortError') throw e
    throw new ApiError(`Cannot reach the API at ${BASE}. Start the backend with "uvicorn app.main:app --port 8000".`, 0)
  }
  if (res.status === 401 && auth && token) window.dispatchEvent(new Event('sp:unauthorized'))  // expired or revoked session
  if (!res.ok) {
    let detail = res.statusText
    try {
      const j = await res.json()
      detail = Array.isArray(j.detail) ? j.detail.map((d) => `${(d.loc || []).slice(1).join('.')}: ${d.msg}`).join('; ') : j.detail || detail
    } catch { /* keep statusText */ }
    throw new ApiError(detail, res.status)
  }
  return res.json()
}

export const api = {
  base: BASE,
  assistant: (message, focus, next_input) => request('/api/v1/assistant', { method: 'POST', body: { message, focus, next_input } }),
  signup: (b) => request('/api/v1/auth/signup', { method: 'POST', body: b, auth: false }),
  login: (b) => request('/api/v1/auth/login', { method: 'POST', body: b, auth: false }),
  me: () => request('/api/v1/auth/me'),
  roleRequests: (status = 'pending') => request(`/api/v1/admin/role-requests?status=${status}`),
  approveRole: (id) => request(`/api/v1/admin/role-requests/${encodeURIComponent(id)}/approve`, { method: 'POST' }),
  rejectRole: (id) => request(`/api/v1/admin/role-requests/${encodeURIComponent(id)}/reject`, { method: 'POST' }),
  health: () => request('/api/v1/health'),
  analyze: (b, signal) => request('/api/v1/tickets/analyze', { method: 'POST', body: b, signal }),
  createTicket: (b) => request('/api/v1/tickets', { method: 'POST', body: b }),
  listTickets: (params = {}) => {
    const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString()
    return request(`/api/v1/tickets${q ? `?${q}` : ''}`)
  },
  getTicket: (id) => request(`/api/v1/tickets/${encodeURIComponent(id)}`),
  setStatus: (id, status, note) => request(`/api/v1/tickets/${encodeURIComponent(id)}/status`, { method: 'PATCH', body: { status, note } }),
  articles: () => request('/api/v1/knowledge/articles'),
  search: (query, top_k = 3) => request('/api/v1/knowledge/search', { method: 'POST', body: { query, top_k } }),
  ragResolve: (b) => request('/api/v1/rag/resolve', { method: 'POST', body: b }),
  agentRuns: (limit = 60) => request(`/api/v1/agents/runs?limit=${limit}`),
  addComment: (id, b) => request(`/api/v1/tickets/${encodeURIComponent(id)}/comments`, { method: 'POST', body: b }),
  assign: (id, assignee_id) => request(`/api/v1/tickets/${encodeURIComponent(id)}/assign`, { method: 'POST', body: { assignee_id } }),
  feedback: (id, b) => request(`/api/v1/tickets/${encodeURIComponent(id)}/feedback`, { method: 'POST', body: b }),
  reopen: (id, reason) => request(`/api/v1/tickets/${encodeURIComponent(id)}/reopen`, { method: 'POST', body: { reason } }),
  reviewSuggestion: (id, decision) => request(`/api/v1/tickets/${encodeURIComponent(id)}/suggestion/review`, { method: 'POST', body: { decision } }),
  staff: () => request('/api/v1/staff'),
  notifications: () => request('/api/v1/me/notifications'),
  readNotifications: () => request('/api/v1/me/notifications/read', { method: 'POST' }),
  readNotification: (id) => request(`/api/v1/me/notifications/${encodeURIComponent(id)}/read`, { method: 'POST' }),
  sweep: () => request('/api/v1/tracking/sweep', { method: 'POST' }),
  integrations: () => request('/api/v1/integrations'),
  checkIntegrations: () => request('/api/v1/integrations/check', { method: 'POST' }),
  retryIntegrations: () => request('/api/v1/integrations/retry', { method: 'POST' }),
  pollInbox: () => request('/api/v1/inbox/poll', { method: 'POST' }),
  analytics: () => request('/api/v1/analytics/summary'),
  reportSummary: (days) => request(`/api/v1/reports/summary?days=${days}`),
  reportSend: (days) => request(`/api/v1/reports/send?days=${days}`, { method: 'POST' }),
  reportHistory: () => request('/api/v1/reports/history'),
  // --- accounts
  forgotPassword: (email) => request('/api/v1/auth/forgot-password', { method: 'POST', body: { email }, auth: false }),
  resetPassword: (token, password) => request('/api/v1/auth/reset-password', { method: 'POST', body: { token, password }, auth: false }),
  verifyEmail: (token) => request('/api/v1/auth/verify-email', { method: 'POST', body: { token }, auth: false }),
  resendVerification: (email) => request('/api/v1/auth/resend-verification', { method: 'POST', body: { email }, auth: false }),
  adminUsers: () => request('/api/v1/admin/users'),
  removeUser: (id, email) => request(`/api/v1/admin/users/${encodeURIComponent(id)}/remove`, { method: 'POST', body: { email, permanent: true } }),
  resetLink: (id) => request(`/api/v1/admin/users/${encodeURIComponent(id)}/reset-link`, { method: 'POST' }),
  markVerified: (id) => request(`/api/v1/admin/users/${encodeURIComponent(id)}/verify`, { method: 'POST' }),
  // --- ticket extras
  similar: (subject, description) => request('/api/v1/tickets/similar', { method: 'POST', body: { subject, description } }),
  uploadAttachment: (id, filename, data_b64) => request(`/api/v1/tickets/${encodeURIComponent(id)}/attachments`, { method: 'POST', body: { filename, data_b64 } }),
  getAttachment: (id, aid) => request(`/api/v1/tickets/${encodeURIComponent(id)}/attachments/${encodeURIComponent(aid)}`),
  deleteAttachment: (id, aid) => request(`/api/v1/tickets/${encodeURIComponent(id)}/attachments/${encodeURIComponent(aid)}`, { method: 'DELETE' }),
  draftReply: (id) => request(`/api/v1/tickets/${encodeURIComponent(id)}/draft-reply`, { method: 'POST' }),
  articleDraft: (id) => request(`/api/v1/tickets/${encodeURIComponent(id)}/article-draft`, { method: 'POST' }),
  // --- knowledge-base articles from solved tickets
  kbArticles: (status = 'pending') => request(`/api/v1/articles?status=${status}`),
  kbSubmit: (b) => request('/api/v1/articles', { method: 'POST', body: b }),
  kbPublish: (id, note) => request(`/api/v1/articles/${encodeURIComponent(id)}/publish`, { method: 'POST', body: { note } }),
  kbReject: (id, note) => request(`/api/v1/articles/${encodeURIComponent(id)}/reject`, { method: 'POST', body: { note } }),
  // --- major incidents
  incidents: () => request('/api/v1/incidents'),
  incident: (id) => request(`/api/v1/incidents/${encodeURIComponent(id)}`),
  createIncident: (b) => request('/api/v1/incidents', { method: 'POST', body: b }),
  incidentSuggestions: (id) => request(`/api/v1/incidents/${encodeURIComponent(id)}/suggestions`),
  incidentAdd: (id, ticket_id) => request(`/api/v1/incidents/${encodeURIComponent(id)}/tickets`, { method: 'POST', body: { ticket_id } }),
  incidentRemove: (id, tid) => request(`/api/v1/incidents/${encodeURIComponent(id)}/tickets/${encodeURIComponent(tid)}`, { method: 'DELETE' }),
  incidentUpdate: (id, body) => request(`/api/v1/incidents/${encodeURIComponent(id)}/updates`, { method: 'POST', body: { body } }),
  incidentResolve: (id, body) => request(`/api/v1/incidents/${encodeURIComponent(id)}/resolve`, { method: 'POST', body: { body } }),
  // --- audit log (admin)
  audit: (params = {}) => {
    const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '' && v != null)).toString()
    return request(`/api/v1/audit${q ? `?${q}` : ''}`)
  },
  auditCsv: async (params = {}) => {
    const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString()
    const res = await fetch(`${BASE}/api/v1/audit/export.csv${q ? `?${q}` : ''}`, { headers: { Authorization: `Bearer ${token}` } })
    if (!res.ok) throw new ApiError('Could not export the audit log.', res.status)
    return res.blob()
  },
}
