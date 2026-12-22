import { useEffect, useState } from 'react'
import { api } from '../api'
import { FieldTable, PageHead } from '../components'

export default function Validate({ template, sub, go }) {
  const mode = sub === 'file' ? 'file' : 'text'
  const [text, setText] = useState('')
  const [file, setFile] = useState(null)
  const [rows, setRows] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (template && !text)
      setText(template.fields.map((f) => `${f.name}: ${f.example ?? ''}`).join('\n'))
  }, [template]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { setRows(null); setError('') }, [mode])

  const run = async () => {
    setBusy(true); setError(''); setRows(null)
    try {
      const r = mode === 'text' ? await api.validateText(text) : await api.validateFile(file)
      setRows(r.rows)
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  const bad = rows?.filter((r) => !r.valid).length ?? 0

  return (
    <>
      <PageHead title="Validate" sub="Check data against the ERP template. Nothing is saved and nobody is emailed." />

      <section className="panel panel-pad">
        <div className="chips">
          <button className={`chip ${mode === 'text' ? 'is-on' : ''}`} onClick={() => go('validate/text')}>Paste text</button>
          <button className={`chip ${mode === 'file' ? 'is-on' : ''}`} onClick={() => go('validate/file')}>Upload a file</button>
        </div>

        {mode === 'text' ? (
          <label className="field">One field per line, like <em>city: Bhopal</em>
            <textarea rows={11} value={text} onChange={(e) => setText(e.target.value)} />
          </label>
        ) : (
          <label className="drop">
            <input type="file" accept=".csv,.xlsx,.json" hidden onChange={(e) => setFile(e.target.files[0] ?? null)} />
            <strong>{file ? file.name : 'Choose a .csv, .xlsx or .json file'}</strong>
            <span className="faint">Column names must match the template</span>
          </label>
        )}

        <div className="row-gap">
          <button className="btn btn-primary" disabled={busy || (mode === 'file' && !file)} onClick={run}>
            {busy ? 'Checking…' : 'Check against template'}
          </button>
        </div>
        {error && <p className="error-line">{error}</p>}
      </section>

      {rows && template && (
        <>
          <p className={`result-line ${bad ? 'bad' : 'good'}`}>
            {bad === 0
              ? `All ${rows.length} row${rows.length === 1 ? '' : 's'} passed.`
              : `${bad} of ${rows.length} row${rows.length === 1 ? '' : 's'} need fixing.`}
          </p>
          {rows.map((r) => (
            <section className="panel panel-pad" key={r.index}>
              <h3 className="flush">
                Row {r.index}{r.data.branch_name ? `: ${r.data.branch_name}` : ''}
                <span className={`pill ${r.valid ? 'pill-ok' : 'pill-bad'} inline`}>{r.valid ? 'Passed' : `${r.issues.length} to fix`}</span>
              </h3>
              <FieldTable template={template} data={r.data} issues={r.issues} />
            </section>
          ))}
        </>
      )}
    </>
  )
}
