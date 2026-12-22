import { createContext, useContext, useState } from 'react'
import { api } from './api'

const ICONS = {
  alert: <><path d="M12 9v4" /><path d="M12 17h.01" /><path d="M10.3 3.9L2.4 18a2 2 0 0 0 1.7 3h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z" /></>,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  mail: <><rect x="3" y="5" width="18" height="14" rx="2" /><path d="M3 7l9 6 9-6" /></>,
  file: <><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" /><path d="M14 3v5h5" /></>,
  edit: <><path d="M12 20h9" /><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z" /></>,
  list: <path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01" />,
  check: <path d="M20 6L9 17l-5-5" />,
  server: <><rect x="3" y="4" width="18" height="7" rx="2" /><rect x="3" y="13" width="18" height="7" rx="2" /><path d="M7 8h.01M7 17h.01" /></>,
  chevron: <path d="M9 6l6 6-6 6" />,
  overview: <><rect x="3" y="3" width="7" height="7" rx="1.5" /><rect x="14" y="3" width="7" height="7" rx="1.5" /><rect x="3" y="14" width="7" height="7" rx="1.5" /><rect x="14" y="14" width="7" height="7" rx="1.5" /></>,
  inbox: <><path d="M22 12h-6l-2 3h-4l-2-3H2" /><path d="M5.5 5h13L22 12v6a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-6z" /></>,
  import: <><path d="M12 16V4" /><path d="M7 9l5-5 5 5" /><path d="M4 20h16" /></>,
  validate: <><circle cx="12" cy="12" r="9" /><path d="M8 12.5l3 3 5-6" /></>,
  data: <><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M3 10h18M9 4v16" /></>,
  sent: <><path d="M22 2L11 13" /><path d="M22 2l-7 20-4-9-9-4z" /></>,
  template: <><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" /><path d="M14 3v5h5M9 13h6M9 17h6" /></>,
}

export function Icon({ name, className = '' }) {
  return (
    <svg className={`icon ${className}`} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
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
  MERGED: { label: 'Merged', tone: 'neutral' },
}

export function StatusPill({ status }) {
  const s = STATUS[status] ?? { label: status, tone: 'neutral' }
  return <span className={`pill pill-${s.tone}`}>{s.label}</span>
}

const STEPS = ['Received', 'Validated', 'Staged', 'Uploaded']

function position(status) {
  if (status === 'UPLOADED') return { at: 4, blocked: false }
  if (status === 'STAGED') return { at: 3, blocked: false }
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

export const RouteContext = createContext({ eyebrow: '' })

export function PageHead({ title, sub, children }) {
  const { eyebrow } = useContext(RouteContext)
  return (
    <header className="page-head">
      <div>
        {eyebrow && <p className="eyebrow">{eyebrow}</p>}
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

/** Draws whatever tables the backend sends; the columns come from the templates. */
export function DataTables({ tables }) {
  return tables.map((t) => {
    const bad = new Set(t.bad.map(([r, c]) => `${r}:${c}`))
    const badRows = new Set(t.bad.map(([r]) => r))
    return (
      <div key={t.title}>
        {tables.length > 1 && <h3>{t.title}</h3>}
        <div className="table-scroll">
          <table className="table">
            <thead><tr>{t.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
            <tbody>
              {t.rows.map((row, r) => (
                <tr key={r} className={badRows.has(r) ? 'row-flag' : ''}>
                  {row.map((value, c) => (
                    <td key={c} className={bad.has(`${r}:${c}`) ? 'cell-bad' : ''}>
                      {value === '' || value === '-' ? <span className="faint">–</span> : value}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    )
  })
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

export const isException = (s) => ['ESCALATED', 'FAILED'].includes(s.status)

/** "Check inbox now" with its own result message. Only shown when a real mailbox is connected. */
export function PollButton({ live, onDone }) {
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  if (!live) return null
  const run = async () => {
    setBusy(true); setMsg('')
    try {
      const r = await api.poll()
      setMsg(`${r.fetched} new email${r.fetched === 1 ? '' : 's'} processed`)
      onDone?.()
    } catch (e) { setMsg(e.message) } finally { setBusy(false) }
  }
  return (
    <span className="poll">
      <button className="btn btn-primary" disabled={busy} onClick={run}>{busy ? 'Checking…' : 'Check inbox now'}</button>
      {msg && <span className="strong">{msg}</span>}
    </span>
  )
}
