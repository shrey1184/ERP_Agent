// Sidebar structure. A section groups items; an item is either a link (path) or an expandable group (children).
export const NAV = [
  {
    section: 'Work queue',
    items: [
      { label: 'Inbox', icon: 'inbox', path: 'inbox/all' },
      { label: 'Waiting on clients', icon: 'clock', path: 'inbox/waiting', badge: 'waiting' },
      { label: 'Exception desk', icon: 'alert', path: 'inbox/exceptions', badge: 'exceptions' },
    ],
  },
  {
    section: 'Modules',
    items: [
      {
        label: 'Import', icon: 'import',
        children: [
          { label: 'Upload spreadsheet', icon: 'file', path: 'import/file' },
          { label: 'Test client email', icon: 'mail', path: 'import/email', mockOnly: true },
        ],
      },
      {
        label: 'Validate', icon: 'validate',
        children: [
          { label: 'Paste text', icon: 'edit', path: 'validate/text' },
          { label: 'Upload file', icon: 'file', path: 'validate/file' },
        ],
      },
      {
        label: 'Branch data', icon: 'data',
        children: [
          { label: 'All records', icon: 'list', path: 'data/all' },
          { label: 'In ERP', icon: 'check', path: 'data/uploaded' },
          { label: 'Waiting on client', icon: 'clock', path: 'data/waiting' },
          { label: 'Needs a person', icon: 'alert', path: 'data/exceptions' },
        ],
      },
    ],
  },
  {
    section: 'Pipeline',
    items: [
      { label: 'Dashboard', icon: 'overview', path: 'overview' },
      { label: 'ERP template', icon: 'template', path: 'template' },
      {
        label: 'Email ingestion', icon: 'mail',
        children: [
          { label: 'Mailbox', icon: 'server', path: 'mailbox' },
          { label: 'Sent emails', icon: 'sent', path: 'sent' },
        ],
      },
    ],
  },
]

const DEFAULT_SUB = { inbox: 'all', import: 'file', validate: 'text', data: 'all' }
const PAGES = ['overview', 'inbox', 'import', 'validate', 'data', 'sent', 'template', 'mailbox']

/** "#/data/uploaded" -> { page: 'data', sub: 'uploaded', path: 'data/uploaded' } */
export function parseHash(hash) {
  const [rawPage = '', rawSub = ''] = hash.replace(/^#\/?/, '').split('/')
  const page = PAGES.includes(rawPage) ? rawPage : 'overview'
  const def = DEFAULT_SUB[page]
  const sub = def ? rawSub || def : ''
  return { page, sub, path: def ? `${page}/${sub}` : page }
}

export function locate(path) {
  for (const sec of NAV)
    for (const it of sec.items) {
      if (it.path === path) return { section: sec.section }
      if ((it.children ?? []).some((c) => c.path === path)) return { section: sec.section }
    }
  return { section: 'Workspace' }
}
