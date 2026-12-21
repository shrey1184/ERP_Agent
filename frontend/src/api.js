async function req(path, options = {}) {
  const isForm = options.body instanceof FormData
  const res = await fetch(`/api${path}`, {
    ...options,
    headers: isForm ? {} : { 'Content-Type': 'application/json', ...(options.headers || {}) },
  })
  if (!res.ok) {
    const text = await res.text()
    let msg = text
    try {
      const d = JSON.parse(text).detail
      msg = typeof d === 'string' ? d : JSON.stringify(d)
    } catch { /* keep raw text */ }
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

export const api = {
  health: () => req('/health'),
  template: () => req('/template'),
  submissions: () => req('/submissions'),
  submission: (id) => req(`/submissions/${id}`),
  rerun: (id) => req(`/submissions/${id}/rerun`, { method: 'POST' }),
  poll: () => req('/poll', { method: 'POST' }),
  outbox: () => req('/outbox'),
  events: () => req('/events?limit=30'),
  inbound: (mail) => req('/inbound', { method: 'POST', body: JSON.stringify(mail) }),
  validateText: (text) => req('/validate', { method: 'POST', body: JSON.stringify({ text }) }),
  validateFile: (file) => upload('/validate/file', file),
  importFile: (file, clientEmail) => upload('/import/file', file, { client_email: clientEmail }),
}
