import { PageHead } from '../components'

const rule = (f) =>
  f.enum ? `One of ${f.enum.join(', ')}` : f.pattern ? `Pattern ${f.pattern}` : f.type === 'email' ? 'Valid email' : f.type === 'date' ? 'Valid date' : f.min_len ? `At least ${f.min_len} characters` : 'Any text'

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
    </>
  )
}
