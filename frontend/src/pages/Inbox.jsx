import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { FieldTable, PageHead, Pipeline, StatusPill, fmtTime } from '../components'

const FILTERS = [
  ['ALL', 'All'],
  ['AWAITING_CLIENT', 'Waiting on client'],
  ['ESCALATED', 'Needs a person'],
  ['UPLOADED', 'In ERP'],
]

function CasePanel({ id, template, onChanged }) {
  const [sub, setSub] = useState(null)
  const load = useCallback(() => api.submission(id).then(setSub).catch(() => {}), [id])

  useEffect(() => {
    setSub(null)
    load()
    const t = setInterval(load, 4000)
    return () => clearInterval(t)
  }, [load])

  if (!sub || !template) return <p className="empty">Loading…</p>

  return (
    <article className="panel panel-pad">
      <header className="case-head">
        <div>
          <h2>{sub.data.branch_name || 'Unnamed branch'}</h2>
          <p className="sub">REF-{sub.ref} · {sub.client_email} · {sub.rounds} email{sub.rounds === 1 ? '' : 's'} sent to the client</p>
        </div>
        <StatusPill status={sub.status} />
      </header>

      <Pipeline status={sub.status} />

      {sub.status === 'ESCALATED' && (
        <div className="notice">
          <span>The client hasn’t fixed everything after several emails. Fix the data with them, then try again.</span>
          <button className="btn" onClick={() => api.rerun(sub.id).then(() => { load(); onChanged() })}>Try again</button>
        </div>
      )}
      {sub.erp_ref && <p className="ok-line">Created in the ERP as {sub.erp_ref}</p>}

      <h3>Data checked against the ERP template</h3>
      <FieldTable template={template} data={sub.data} issues={sub.issues} />

      <h3>What the agent did</h3>
      <ul className="timeline">
        {sub.events.map((e) => (
          <li key={e.id}>
            <time>{fmtTime(e.ts)}</time>
            <span className="strong cap">{e.kind.replaceAll('_', ' ')}</span>
            <span>{e.detail}</span>
          </li>
        ))}
      </ul>
    </article>
  )
}

export default function Inbox({ items, selectedId, onSelect, template, onChanged }) {
  const [filter, setFilter] = useState('ALL')
  const shown = filter === 'ALL' ? items : items.filter((i) => i.status === filter)
  const n = (k) => (k === 'ALL' ? items.length : items.filter((i) => i.status === k).length)

  return (
    <>
      <PageHead title="Inbox" sub="Every branch request, with what was received and what the agent did about it." />
      <div className="chips" role="tablist">
        {FILTERS.map(([k, label]) => (
          <button key={k} className={`chip ${filter === k ? 'is-on' : ''}`} onClick={() => setFilter(k)}>
            {label} <span className="chip-n">{n(k)}</span>
          </button>
        ))}
      </div>

      <div className="split">
        <aside className="panel list-panel">
          {!shown.length && <p className="empty">No requests here. Use Import to add some.</p>}
          <ul className="list">
            {shown.map((s) => (
              <li key={s.id}>
                <button className={`list-row ${s.id === selectedId ? 'is-selected' : ''}`} onClick={() => onSelect(s.id)}>
                  <span className="list-main">
                    <strong>{s.data.branch_name || s.data.branch_id || 'Unnamed branch'}</strong>
                    <span className="faint">{s.client_email}</span>
                  </span>
                  <StatusPill status={s.status} />
                </button>
              </li>
            ))}
          </ul>
        </aside>
        <section>
          {selectedId
            ? <CasePanel id={selectedId} template={template} onChanged={onChanged} />
            : <p className="empty panel">Select a request to see its details.</p>}
        </section>
      </div>
    </>
  )
}
