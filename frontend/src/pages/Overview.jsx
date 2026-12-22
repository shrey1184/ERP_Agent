import { PageHead, PollButton, StatusPill, fmtTime, isException } from '../components'

export default function Overview({ items, events, go, live, onDone }) {
  const count = (s) => items.filter((i) => i.status === s).length
  const attention = items.filter((i) => i.status === 'AWAITING_CLIENT' || isException(i))

  return (
    <>
      <PageHead title="Dashboard" sub="Where every branch request stands right now.">
        <PollButton live={live} onDone={onDone} />
      </PageHead>

      <div className="stats">
        <div className="stat"><span className="stat-n green">{count('UPLOADED')}</span><span>In ERP</span></div>
        <div className="stat"><span className="stat-n">{count('AWAITING_CLIENT')}</span><span>Waiting on clients</span></div>
        <div className="stat"><span className="stat-n">{items.filter(isException).length}</span><span>Need a person</span></div>
        <div className="stat"><span className="stat-n">{items.length}</span><span>All requests</span></div>
      </div>

      <div className="two-col">
        <section className="panel">
          <h2 className="panel-title">Needs attention</h2>
          {!attention.length && <p className="empty">Nothing is stuck. New requests show up here when a client needs to reply.</p>}
          <ul className="list">
            {attention.map((s) => (
              <li key={s.id}>
                <button className="list-row" onClick={() => go('inbox', s.id)}>
                  <span className="list-main">
                    <strong>{s.data.branch_name || s.data.branch_id || 'Unnamed branch'}</strong>
                    <span className="faint">
                      {s.issues[0]?.message ?? 'Waiting'}{s.issues.length > 1 ? ` and ${s.issues.length - 1} more` : ''}
                    </span>
                  </span>
                  <StatusPill status={s.status} />
                </button>
              </li>
            ))}
          </ul>
        </section>

        <section className="panel">
          <h2 className="panel-title">Recent activity</h2>
          {!events.length && <p className="empty">No activity yet.</p>}
          <ul className="feed">
            {events.map((e) => (
              <li key={e.id}>
                <span className="feed-kind">{e.kind.replaceAll('_', ' ')}</span>
                <span className="feed-detail">{e.detail}</span>
                <span className="faint">{e.branch || `REF-${e.ref}`} · {fmtTime(e.ts)}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </>
  )
}
