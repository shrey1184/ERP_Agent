import { useEffect, useState } from 'react'
import { api } from '../api'
import { PageHead } from '../components'

export default function Sent({ health, onReply }) {
  const [mails, setMails] = useState([])

  useEffect(() => {
    const load = () => api.outbox().then(setMails).catch(() => {})
    load()
    const t = setInterval(load, 4000)
    return () => clearInterval(t)
  }, [])

  if (health?.email_mode !== 'mock')
    return (
      <>
        <PageHead title="Sent emails" />
        <p className="empty panel">Emails are sent through your SMTP account. Find them in that mailbox’s Sent folder.</p>
      </>
    )

  return (
    <>
      <PageHead title="Sent emails" sub="What the agent has written to clients (test mode)." />
      {!mails.length && <p className="empty panel">Nothing sent yet. Emails appear here when a request needs more details.</p>}
      {[...mails].reverse().map((m) => (
        <section className="panel panel-pad" key={m.message_id}>
          <h3 className="flush">{m.subject}</h3>
          <p className="sub">To {m.to}</p>
          <pre className="mail">{m.body}</pre>
          <button className="btn" onClick={() => onReply({ sender: m.to, subject: `Re: ${m.subject}`, body: 'branch_id: BR0042' })}>
            Reply as the client
          </button>
        </section>
      ))}
    </>
  )
}
