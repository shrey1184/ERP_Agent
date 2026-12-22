import { useEffect, useState } from 'react'
import { api } from '../api'
import { PageHead, StatusPill, downloadCsv } from '../components'

export default function Import({ template, health, draft, onDone, go, sub }) {
  const showEmail = sub === 'email'
  const [file, setFile] = useState(null)
  const [clientEmail, setClientEmail] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [created, setCreated] = useState(null)
  const [drag, setDrag] = useState(false)

  const [mail, setMail] = useState({ sender: 'ops@acme.com', subject: 'New branch', body: '' })
  const [mailMsg, setMailMsg] = useState('')

  useEffect(() => {
    if (template && !mail.body)
      setMail((m) => ({
        ...m,
        body: template.fields.filter((f) => f.name !== 'branch_id').map((f) => `${f.name}: ${f.example ?? ''}`).join('\n'),
      }))
  }, [template]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { if (draft) setMail(draft) }, [draft])

  const runImport = async () => {
    setBusy(true); setError(''); setCreated(null)
    try {
      const r = await api.importFile(file, clientEmail)
      setCreated(r.created)
      onDone()
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  const sendMail = async () => {
    setBusy(true); setMailMsg('')
    try {
      const r = await api.inbound(mail)
      setMailMsg(r.processed ? 'Email processed. Open the Inbox to see the result.' : 'That email was already processed.')
      onDone()
    } catch (e) { setMailMsg(e.message) } finally { setBusy(false) }
  }

  const sample = () =>
    downloadCsv('branches-sample.csv', template.fields.map((f) => f.name), [template.fields.map((f) => f.example ?? '')])

  const onDrop = (e) => {
    e.preventDefault(); setDrag(false)
    if (e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0])
  }

  return (
    <>
      <PageHead title={showEmail ? 'Test client email' : 'Import spreadsheet'}
        sub={showEmail ? 'Pretend to be a client and email the agent.' : 'Add branch requests yourself instead of waiting for an email.'} />

      {!showEmail && <section className="panel panel-pad">
        <h2 className="panel-title flush">Upload a spreadsheet</h2>
        <p className="sub">Each row becomes one request. Rows with problems are emailed back to the client, just like an email request.</p>

        <label className="field">Client’s email
          <input type="email" placeholder="client@company.com" value={clientEmail} onChange={(e) => setClientEmail(e.target.value)} />
        </label>

        <label className={`drop ${drag ? 'is-drag' : ''}`}
          onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)} onDrop={onDrop}>
          <input type="file" accept=".csv,.xlsx,.json" hidden onChange={(e) => setFile(e.target.files[0] ?? null)} />
          <strong>{file ? file.name : 'Choose a file or drop it here'}</strong>
          <span className="faint">.csv, .xlsx or .json, up to 200 rows</span>
        </label>

        <div className="row-gap">
          <button className="btn btn-primary" disabled={!file || !clientEmail || busy} onClick={runImport}>
            {busy ? 'Importing…' : 'Import and process'}
          </button>
          {template && <button className="btn" onClick={sample}>Download a sample CSV</button>}
        </div>
        {error && <p className="error-line">{error}</p>}

        {created && (
          <>
            <h3>{created.length} request{created.length === 1 ? '' : 's'} created</h3>
            <ul className="list">
              {created.map((s) => (
                <li key={s.id}>
                  <button className="list-row" onClick={() => go('inbox', s.id)}>
                    <span className="list-main">
                      <strong>{s.data.branch_name || s.data.branch_id || 'Unnamed branch'}</strong>
                      <span className="faint">{s.issues.length ? `${s.issues.length} issue${s.issues.length === 1 ? '' : 's'}: ${s.issues[0].message}` : 'No issues'}</span>
                    </span>
                    <StatusPill status={s.status} />
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>}

      {showEmail && health?.email_mode !== 'mock' && (
        <p className="empty panel">Test emails are only available in test mode. In live mode, send a real email to the Zoho mailbox.</p>
      )}

      {showEmail && health?.email_mode === 'mock' && (
        <section className="panel panel-pad">
          <h2 className="panel-title flush">Try a client email</h2>
          <p className="sub">Test mode only. This stands in for a client’s inbox. The example has no branch_id, so the agent will ask for it.</p>
          <div className="grid-2">
            <label className="field">From
              <input value={mail.sender} onChange={(e) => setMail({ ...mail, sender: e.target.value })} />
            </label>
            <label className="field">Subject
              <input value={mail.subject} onChange={(e) => setMail({ ...mail, subject: e.target.value })} />
            </label>
          </div>
          <label className="field">Message
            <textarea rows={9} value={mail.body} onChange={(e) => setMail({ ...mail, body: e.target.value })} />
          </label>
          <div className="row-gap">
            <button className="btn btn-primary" disabled={busy} onClick={sendMail}>Send to the agent</button>
            {mailMsg && <span className="strong">{mailMsg}</span>}
          </div>
        </section>
      )}
    </>
  )
}
