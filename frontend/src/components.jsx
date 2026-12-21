const ICONS = {
  overview: <><rect x="3" y="3" width="7" height="7" rx="1.5" /><rect x="14" y="3" width="7" height="7" rx="1.5" /><rect x="3" y="14" width="7" height="7" rx="1.5" /><rect x="14" y="14" width="7" height="7" rx="1.5" /></>,
  inbox: <><path d="M22 12h-6l-2 3h-4l-2-3H2" /><path d="M5.5 5h13L22 12v6a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-6z" /></>,
  import: <><path d="M12 16V4" /><path d="M7 9l5-5 5 5" /><path d="M4 20h16" /></>,
  validate: <><circle cx="12" cy="12" r="9" /><path d="M8 12.5l3 3 5-6" /></>,
  data: <><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M3 10h18M9 4v16" /></>,
  sent: <><path d="M22 2L11 13" /><path d="M22 2l-7 20-4-9-9-4z" /></>,
  template: <><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" /><path d="M14 3v5h5M9 13h6M9 17h6" /></>,
}

export function Icon({ name }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {ICONS[name]}
    </svg>
  )
}

export const STATUS = {
  RECEIVED: { label: 'Received', tone: 'neutral' },
  AWAITING_CLIENT: { label: 'Waiting on client', tone: 'wait' },
  STAGED: { label: 'Staged', tone: 'neutral' },
  UPLOADED: { label: 'In ERP', tone: 'ok' },
  ESCALATED: { label: 'Needs a person', tone: 'bad' },
  FAILED: { label: 'Failed', tone: 'bad' },
}

export function StatusPill({ status }) {
  const s = STATUS[status] ?? { label: status, tone: 'neutral' }
  return <span className={`pill pill-${s.tone}`}>{s.label}</span>
}

const STEPS = ['Received', 'Validated', 'Staged', 'Uploaded']

function position(status) {
  if (status === 'UPLOADED') return { at: 4, blocked: false }
  if (status === 'STAGED') return { at: 2, blocked: false }
  return { at: 1, blocked: ['AWAITING_CLIENT', 'ESCALATED', 'FAILED'].includes(status) }
}

export function Pipeline({ status }) {
  const { at, blocked } = position(status)
  return (
    <ol className="pipeline" aria-label="Progress">
      {STEPS.map((name, i) => {
        const state = i < at ? 'done' : i === at ? (blocked ? 'blocked' : 'active') : 'todo'
        return (
          <li key={name} className={`step step-${state}`}>
            <span className="step-dot" />
            <span className="step-name">{name}</span>
          </li>
        )
      })}
    </ol>
  )
}

export function PageHead({ title, sub, children }) {
  return (
    <header className="page-head">
      <div>
        <h1>{title}</h1>
        {sub && <p className="sub">{sub}</p>}
      </div>
      {children && <div className="page-actions">{children}</div>}
    </header>
  )
}

export const fmtTime = (ts) =>
  new Date(ts).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

/** Field-by-field result of checking data against the ERP template. */
export function FieldTable({ template, data, issues }) {
  const byField = Object.fromEntries(issues.map((i) => [i.field, i]))
  return (
    <table className="table">
      <thead>
        <tr><th>Field</th><th>Value received</th><th>Result</th></tr>
      </thead>
      <tbody>
        {template.fields.map((f) => {
          const issue = byField[f.name]
          const value = data[f.name]
          return (
            <tr key={f.name} className={issue ? 'row-bad' : ''}>
              <td className="strong">{f.label}{f.required ? '' : ' (optional)'}</td>
              <td>{value || <span className="faint">–</span>}</td>
              <td>{issue ? issue.message : value ? 'OK' : <span className="faint">Not provided</span>}</td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

export function csvEscape(v) {
  const s = String(v ?? '')
  return /[",\n]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s
}

export function downloadCsv(filename, header, rows) {
  const text = [header, ...rows].map((r) => r.map(csvEscape).join(',')).join('\n')
  const url = URL.createObjectURL(new Blob([text], { type: 'text/csv' }))
  const a = Object.assign(document.createElement('a'), { href: url, download: filename })
  a.click()
  URL.revokeObjectURL(url)
}
