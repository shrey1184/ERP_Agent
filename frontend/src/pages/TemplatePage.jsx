import { useEffect, useState } from 'react'
import { api } from '../api'
import { DataTables, PageHead } from '../components'

const rule = (f) =>
  f.enum ? `One of ${f.enum.join(', ')}` : f.pattern ? `Pattern ${f.pattern}` : f.type === 'email' ? 'Valid email' : f.type === 'date' ? 'Valid date' : f.min_len ? `At least ${f.min_len} characters` : 'Any text'

const table = (title, columns, rows) => ({ title, columns, rows, bad: [] })

function EmployeeTemplate() {
  const [spec, setSpec] = useState(null)
  useEffect(() => { api.batchTemplate().then(setSpec).catch(() => {}) }, [])
  if (!spec) return null
  const headers = Object.keys(Object.assign({}, ...spec.fields)).filter((k) => k !== '_row')
  const tables = [
    table('Field rules', headers, spec.fields.map((f) => headers.map((h) => f[h] ?? ''))),
    table('Output columns', ['Column'], spec.columns.map((c) => [c])),
    ...Object.entries(spec.lists).map(([name, rows]) => {
      const cols = Object.keys(rows[0] ?? {}).filter((k) => k !== '_row')
      return table(name, cols, rows.map((r) => cols.map((c) => r[c])))
    }),
  ]
  return (
    <section className="panel panel-pad">
      <h2 className="panel-title flush">Employee batch template</h2>
      <p className="sub">Read from erp_template1.xlsx on the backend.</p>
      <DataTables tables={tables} />
    </section>
  )
}

export default function TemplatePage({ template }) {
  if (!template) return <p className="empty">Loading…</p>
  return (
    <>
      <PageHead title="Template" sub={`The ERP rules every request is checked against (${template.name}, version ${template.version}).`} />
      <div className="panel scroll-x">
        <table className="table table-wide">
          <thead>
            <tr><th>Field</th><th>Required</th><th>Rule</th><th>Example</th><th>Also accepted as a column name</th></tr>
          </thead>
          <tbody>
            {template.fields.map((f) => (
              <tr key={f.name}>
                <td><span className="strong">{f.label}</span><br /><span className="faint">{f.name}</span></td>
                <td>{f.required ? 'Yes' : 'No'}</td>
                <td>{rule(f)}</td>
                <td>{f.example}</td>
                <td>{(f.aliases ?? []).join(', ') || <span className="faint">–</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="sub">To change the rules, edit <strong>backend/app/templates/branch_template.json</strong>. This page, the validator and the client emails all update from it.</p>
      <EmployeeTemplate />
    </>
  )
}
