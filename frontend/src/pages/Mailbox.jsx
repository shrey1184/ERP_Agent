import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { PageHead, PollButton, fmtTime } from '../components'

export default function Mailbox({ onDone }) {
  const [info, setInfo] = useState(null)
  const [test, setTest] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const load = useCallback(() => api.mailbox().then(setInfo).catch((e) => setError(e.message)), [])
  useEffect(() => { load() }, [load])

  const runTest = async () => {
    setBusy(true); setTest(null)
    try { setTest((await api.mailboxTest()).results) } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  if (!info) return <>{error ? <p className="error-line">{error}</p> : <p className="empty">Loading…</p>}</>
  const live = info.email_mode === 'live'
  const missing = info.checks.filter((c) => !c.ok && c.key !== 'EMAIL_MODE').length
  const allowed = [...info.allowed_senders, ...info.allowed_domains.map((d) => `@${d}`)]

  return (
    <>
      <PageHead title="Mailbox" sub="The mailbox the agent reads client emails from and replies with.">
        <PollButton live={live} onDone={() => { load(); onDone() }} />
      </PageHead>

      {!live && (
        <div className="notice">
          <span>Email is in test mode, so no real mailbox is used. Set <strong>EMAIL_MODE=live</strong> in .env and restart the backend to connect Zoho.</span>
        </div>
      )}

      <section className="panel panel-pad">
        <h2 className="panel-title flush">Connection</h2>
        <dl className="facts">
          <dt>Mode</dt><dd>{info.email_mode}</dd>
          <dt>Reads mail from</dt><dd>{info.imap_host || '–'}{info.imap_user ? ` as ${info.imap_user}` : ''}</dd>
          <dt>Sends mail through</dt><dd>{info.smtp_host || '–'}</dd>
          <dt>Sent from</dt><dd>{info.from_address || '–'}</dd>
          <dt>Only reads mail from</dt><dd>{allowed.length ? allowed.join(', ') : <span className="bad-text">Nobody yet. Set an allow-list</span>}</dd>
          <dt>Automatic check</dt><dd>{info.poll_enabled ? `Every ${info.poll_interval_seconds} seconds` : 'Off. Use “Check inbox now”'}</dd>
          <dt>Last check</dt>
          <dd>
            {info.last_poll.at
              ? <>{fmtTime(info.last_poll.at)}: {info.last_poll.error ? <span className="bad-text">{info.last_poll.error}</span> : `${info.last_poll.fetched} email(s) processed`}</>
              : 'Not checked since the backend started'}
          </dd>
        </dl>
      </section>

      <section className="panel panel-pad">
        <h2 className="panel-title flush">What your .env needs</h2>
        <p className="sub">{live ? (missing ? `${missing} setting${missing === 1 ? '' : 's'} still missing.` : 'Everything is filled in.') : 'These matter once EMAIL_MODE=live.'} Passwords are never shown here.</p>
        <table className="table">
          <thead><tr><th>Setting</th><th>Status</th><th>Note</th></tr></thead>
          <tbody>
            {info.checks.map((c) => (
              <tr key={c.key} className={!c.ok && live ? 'row-bad' : ''}>
                <td className="strong">{c.key}</td>
                <td>{c.ok ? 'Set' : 'Missing'}</td>
                <td>{c.note}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="panel panel-pad">
        <h2 className="panel-title flush">Test the connection</h2>
        <p className="sub">Logs in to Zoho for reading and for sending. It doesn’t read or send any email.</p>
        <div className="row-gap">
          <button className="btn" disabled={busy} onClick={runTest}>{busy ? 'Testing…' : 'Test connection'}</button>
        </div>
        {error && <p className="error-line">{error}</p>}
        {test && (
          <ul className="results">
            {test.map((r) => (
              <li key={r.name} className={r.ok ? 'ok' : 'fail'}>
                <span className={`pill ${r.ok ? 'pill-ok' : 'pill-bad'}`}>{r.ok ? 'OK' : 'Problem'}</span>
                <span><strong>{r.name}</strong><br />{r.detail}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  )
}
