import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { DataTables, PageHead, Pipeline, StatusPill, fmtTime, isException } from '../components'

const FILTERS = [
  ['all', 'All', () => true, 'Inbox', 'Every request, with what was received and what the agent did about it.'],
  ['waiting', 'Waiting on client', (s) => s.status === 'AWAITING_CLIENT', 'Waiting on clients', 'Requests where the agent has asked the client for more details.'],
  ['exceptions', 'Needs a person', isException, 'Exception desk', 'Requests the agent could not finish by itself.'],
  ['done', 'In ERP', (s) => s.status === 'UPLOADED', 'Inbox', 'Requests that are now in the ERP.'],
]

const saveErpFile = async (sub) => {
  const url = URL.createObjectURL(await api.erpFile(sub.id))
  Object.assign(document.createElement('a'), { href: url, download: `erp-${sub.ref}.xlsx` }).click()
  URL.revokeObjectURL(url)
}

function CasePanel({ id, onChanged }) {
  const [sub, setSub] = useState(null)
  const load = useCallback(() => api.submission(id).then(setSub).catch(() => {}), [id])

  useEffect(() => {
    setSub(null)
    load()
    const t = setInterval(load, 4000)
    return () => clearInterval(t)
  }, [load])

  if (!sub) return <p className="empty">Loading…</p>

  return (
    <article className="panel panel-pad">
      <header className="case-head">
        <div>
          <h2>{sub.title}</h2>
          <p className="sub">REF-{sub.ref} · {sub.client_email} · {sub.view.emails_sent} email{sub.view.emails_sent === 1 ? '' : 's'} sent to the client</p>
        </div>
        <StatusPill status={sub.status} />
      </header>

      <Pipeline status={sub.status} />

      {isException(sub) && (
        <div className="notice">
          <span>
            {sub.status === 'FAILED'
              ? 'Something went wrong while processing this request. The reason is in the activity list below. Fix it, then try again.'
              : 'The client hasn’t fixed everything after several emails. Fix the data with them, then try again.'}
          </span>
          <button className="btn" onClick={() => api.rerun(sub.id).then(() => { load(); onChanged() })}>Try again</button>
        </div>
      )}
      {sub.erp_ref && (
        <p className="ok-line">{sub.status === 'STAGED' ? 'Staged' : 'Created in the ERP'} as {sub.erp_ref}</p>
      )}
      {sub.kind === 'batch' && sub.staged && (
        <button className="btn" onClick={() => saveErpFile(sub).catch((e) => alert(e.message))}>Download ERP file</button>
      )}

      {sub.kind === 'batch' && sub.view.problems.length > 0 && (
        <>
          <h3>To fix</h3>
          <ul>{sub.view.problems.map((p) => <li key={p} className="bad-text">{p}</li>)}</ul>
        </>
      )}

      <h3>Data checked against the ERP template</h3>
      <DataTables tables={sub.view.tables} />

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

export default function Inbox({ items, selectedId, onSelect, onChanged, sub, go }) {
  const current = FILTERS.find((f) => f[0] === sub) ?? FILTERS[0]
  const shown = items.filter(current[2])

  return (
    <>
      <PageHead title={current[3]} sub={current[4]} />
      <div className="chips" role="tablist">
        {FILTERS.map(([k, label, pred]) => (
          <button key={k} className={`chip ${current[0] === k ? 'is-on' : ''}`} onClick={() => go(`inbox/${k}`)}>
            {label} <span className="chip-n">{items.filter(pred).length}</span>
          </button>
        ))}
      </div>

      <div className="split">
        <aside className="panel list-panel">
          {!shown.length && <p className="empty">No requests here.</p>}
          <ul className="list">
            {shown.map((s) => (
              <li key={s.id}>
                <button className={`list-row ${s.id === selectedId ? 'is-selected' : ''}`} onClick={() => onSelect(s.id)}>
                  <span className="list-main">
                    <strong>{s.title}</strong>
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
            ? <CasePanel id={selectedId} onChanged={onChanged} />
            : <p className="empty panel">Select a request to see its details.</p>}
        </section>
      </div>
    </>
  )
}
