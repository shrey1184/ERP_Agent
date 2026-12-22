const TOKEN_KEY = 'branch-agent-token'
export const token = {
  get: () => sessionStorage.getItem(TOKEN_KEY),
  set: (t) => sessionStorage.setItem(TOKEN_KEY, t),
  clear: () => sessionStorage.removeItem(TOKEN_KEY),
}

async function req(path, options = {}) {
  const isForm = options.body instanceof FormData
  const t = token.get()
  const res = await fetch(`/api${path}`, {
    ...options,
    headers: {
      ...(isForm ? {} : { 'Content-Type': 'application/json' }),
      ...(t ? { Authorization: `Bearer ${t}` } : {}),
      ...(options.headers || {}),
    },
  })
  if (!res.ok) {
    const text = await res.text()
    let msg = text
    try {
      const d = JSON.parse(text).detail
      msg = typeof d === 'string' ? d : JSON.stringify(d)
    } catch { /* keep raw text */ }
    if (res.status === 401 && path !== '/login') {
      token.clear()
      window.dispatchEvent(new Event('auth-expired'))
    }
    throw new Error(msg || `Request failed (${res.status})`)
  }
  return res.json()
}

const upload = (path, file, extra = {}) => {
  const f = new FormData()
  f.append('file', file)
  Object.entries(extra).forEach(([k, v]) => f.append(k, v))
  return req(path, { method: 'POST', body: f })
}

async function download(path) {
  const t = token.get()
  const res = await fetch(`/api${path}`, { headers: t ? { Authorization: `Bearer ${t}` } : {} })
  if (!res.ok) throw new Error(`Download failed (${res.status})`)
  return res.blob()
}

export const api = {
  session: () => req('/session'),
  login: (username, password) => req('/login', { method: 'POST', body: JSON.stringify({ username, password }) }),
  health: () => req('/health'),
  template: () => req('/template'),
  batchTemplate: () => req('/batch-template'),
  erpFile: (id) => download(`/batch/${id}/erp-file`),
  submissions: () => req('/submissions'),
  submission: (id) => req(`/submissions/${id}`),
  rerun: (id) => req(`/submissions/${id}/rerun`, { method: 'POST' }),
  poll: () => req('/poll', { method: 'POST' }),
  mailbox: () => req('/mailbox'),
  mailboxTest: () => req('/mailbox/test', { method: 'POST' }),
  outbox: () => req('/outbox'),
  events: () => req('/events?limit=30'),
  inbound: (mail) => req('/inbound', { method: 'POST', body: JSON.stringify(mail) }),
  validateText: (text) => req('/validate', { method: 'POST', body: JSON.stringify({ text }) }),
  validateFile: (file) => upload('/validate/file', file),
  importFile: (file, clientEmail) => upload('/import/file', file, { client_email: clientEmail }),
}
