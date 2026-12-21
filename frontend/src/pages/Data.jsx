import { useState } from 'react'
import { PageHead, StatusPill, downloadCsv } from '../components'

const COLS = [
  ['branch_id', 'Branch ID'], ['branch_name', 'Name'], ['branch_type', 'Type'], ['city', 'City'],
  ['state', 'State'], ['pincode', 'PIN'], ['contact_email', 'Email'], ['contact_phone', 'Phone'], ['opening_date', 'Opens'],
]
const FILTERS = [['ALL', 'All'], ['UPLOADED', 'In ERP'], ['STAGED', 'Staged'], ['AWAITING_CLIENT', 'Waiting on client'], ['ESCALATED', 'Needs a person']]

export default function Data({ items, go }) {
  const [filter, setFilter] = useState('ALL')
  const shown = filter === 'ALL' ? items : items.filter((i) => i.status === filter)
  const n = (k) => (k === 'ALL' ? items.length : items.filter((i) => i.status === k).length)

  const exportCsv = () =>
    downloadCsv('branches.csv', [...COLS.map((c) => c[1]), 'Status', 'Client'],
      shown.map((s) => [...COLS.map(([k]) => s.data[k] ?? ''), s.status, s.client_email]))

  return (
    <>
      <PageHead title="Branch data" sub="Every branch record the agent has received, as a table.">
        <button className="btn" disabled={!shown.length} onClick={exportCsv}>Export CSV</button>
      </PageHead>

      <div className="chips">
        {FILTERS.map(([k, label]) => (
          <button key={k} className={`chip ${filter === k ? 'is-on' : ''}`} onClick={() => setFilter(k)}>
            {label} <span className="chip-n">{n(k)}</span>
          </button>
        ))}
      </div>

      <div className="panel scroll-x">
        {!shown.length ? <p className="empty">No records in this view.</p> : (
          <table className="table table-wide">
            <thead>
              <tr>{COLS.map(([, l]) => <th key={l}>{l}</th>)}<th>Status</th><th>Client</th></tr>
            </thead>
            <tbody>
              {shown.map((s) => (
                <tr key={s.id} className="clickable" onClick={() => go('inbox', s.id)}>
                  {COLS.map(([k]) => <td key={k} className={k === 'branch_id' ? 'strong' : ''}>{s.data[k] || <span className="faint">–</span>}</td>)}
                  <td><StatusPill status={s.status} /></td>
                  <td>{s.client_email}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  )
}
