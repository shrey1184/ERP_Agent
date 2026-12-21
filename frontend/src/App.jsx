import { useCallback, useEffect, useState } from 'react'
import { api } from './api'
import { Icon } from './components'
import Overview from './pages/Overview'
import Inbox from './pages/Inbox'
import Import from './pages/Import'
import Validate from './pages/Validate'
import Data from './pages/Data'
import Sent from './pages/Sent'
import TemplatePage from './pages/TemplatePage'
import './App.css'

const NAV = [
  ['overview', 'Overview'],
  ['inbox', 'Inbox'],
  ['import', 'Import'],
  ['validate', 'Validate'],
  ['data', 'Branch data'],
  ['sent', 'Sent emails'],
  ['template', 'Template'],
]

const pageFromHash = () => {
  const p = window.location.hash.replace('#/', '')
  return NAV.some(([id]) => id === p) ? p : 'overview'
}

export default function App() {
  const [page, setPage] = useState(pageFromHash)
  const [items, setItems] = useState([])
  const [events, setEvents] = useState([])
  const [selected, setSelected] = useState(null)
  const [template, setTemplate] = useState(null)
  const [health, setHealth] = useState(null)
  const [draft, setDraft] = useState(null)
  const [error, setError] = useState('')
  const [polling, setPolling] = useState(false)

  useEffect(() => {
    const on = () => setPage(pageFromHash())
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])

  const refresh = useCallback(async () => {
    try {
      const [s, e] = await Promise.all([api.submissions(), api.events()])
      setItems(s); setEvents(e); setError('')
    } catch (err) { setError(err.message) }
  }, [])

  useEffect(() => {
    api.template().then(setTemplate).catch(() => {})
    api.health().then(setHealth).catch(() => {})
    refresh()
    const t = setInterval(refresh, 4000)
    return () => clearInterval(t)
  }, [refresh])

  const go = (p, id) => {
    if (id != null) setSelected(id)
    window.location.hash = `#/${p}`
  }

  const checkInbox = async () => {
    setPolling(true)
    try { await api.poll(); await refresh() } catch (e) { setError(e.message) } finally { setPolling(false) }
  }

  const waiting = items.filter((s) => s.status === 'AWAITING_CLIENT').length
  const live = health && health.email_mode !== 'mock'

  return (
    <div className="shell">
      <nav className="sidebar" aria-label="Main">
        <div className="brand">
          <span className="brand-mark">B</span>
          <span>Branch Agent</span>
        </div>
        <ul className="nav">
          {NAV.map(([id, label]) => (
            <li key={id}>
              <a href={`#/${id}`} className={page === id ? 'is-active' : ''} aria-current={page === id ? 'page' : undefined}>
                <Icon name={id} />
                <span>{label}</span>
                {id === 'inbox' && waiting > 0 && <span className="nav-badge">{waiting}</span>}
              </a>
            </li>
          ))}
        </ul>
        <div className="sidebar-foot">
          {live && (
            <button className="btn btn-dark" onClick={checkInbox} disabled={polling}>
              {polling ? 'Checking…' : 'Check inbox now'}
            </button>
          )}
          {health && <p>Email: {health.email_mode}<br />ERP: {health.erp_mode}</p>}
        </div>
      </nav>

      <main className="main">
        {error && <div className="notice notice-bad">Can’t reach the backend ({error}). Start it with uvicorn on port 8000.</div>}

        {page === 'overview' && <Overview items={items} events={events} go={go} />}
        {page === 'inbox' && <Inbox items={items} selectedId={selected} onSelect={setSelected} template={template} onChanged={refresh} />}
        {page === 'import' && <Import template={template} health={health} draft={draft} onDone={refresh} go={go} />}
        {page === 'validate' && <Validate template={template} />}
        {page === 'data' && <Data items={items} go={go} />}
        {page === 'sent' && <Sent health={health} onReply={(d) => { setDraft(d); go('import') }} />}
        {page === 'template' && <TemplatePage template={template} />}
      </main>
    </div>
  )
}
