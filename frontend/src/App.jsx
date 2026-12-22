import { useCallback, useEffect, useState } from 'react'
import { api, token } from './api'
import { RouteContext, isException } from './components'
import { locate, parseHash } from './nav'
import Sidebar from './Sidebar'
import Overview from './pages/Overview'
import Inbox from './pages/Inbox'
import Import from './pages/Import'
import Validate from './pages/Validate'
import Data from './pages/Data'
import Sent from './pages/Sent'
import TemplatePage from './pages/TemplatePage'
import Mailbox from './pages/Mailbox'
import Login from './pages/Login'
import './App.css'

export default function App() {
  const [route, setRoute] = useState(() => parseHash(window.location.hash))
  const [session, setSession] = useState(null)       // null while loading
  const [items, setItems] = useState([])
  const [events, setEvents] = useState([])
  const [selected, setSelected] = useState(null)
  const [template, setTemplate] = useState(null)
  const [health, setHealth] = useState(null)
  const [draft, setDraft] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    const on = () => setRoute(parseHash(window.location.hash))
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])

  // Who is signed in? (If the backend is down we still render, with the error banner.)
  useEffect(() => {
    api.session().then(setSession).catch((e) => {
      setError(e.message)
      setSession({ auth_required: false, authenticated: true, user: 'Operator' })
    })
    const expired = () => setSession((s) => (s ? { ...s, authenticated: false } : s))
    window.addEventListener('auth-expired', expired)
    return () => window.removeEventListener('auth-expired', expired)
  }, [])

  const ready = !!session && (!session.auth_required || session.authenticated)

  const refresh = useCallback(async () => {
    try {
      const [s, e] = await Promise.all([api.submissions(), api.events()])
      setItems(s); setEvents(e); setError('')
    } catch (err) { if (!/sign in/i.test(err.message)) setError(err.message) }
  }, [])

  useEffect(() => {
    if (!ready) return undefined
    api.template().then(setTemplate).catch(() => {})
    api.health().then(setHealth).catch(() => {})
    refresh()
    const t = setInterval(refresh, 4000)
    return () => clearInterval(t)
  }, [ready, refresh])

  const go = (path, id) => {
    if (id != null) setSelected(id)
    window.location.hash = `#/${path}`
  }

  const signOut = () => {
    token.clear()
    setSession((s) => ({ ...s, authenticated: false, user: null }))
  }

  if (!session) return null
  if (!ready) return <Login onSignedIn={(user) => setSession({ ...session, authenticated: true, user })} />

  const counts = {
    waiting: items.filter((s) => s.status === 'AWAITING_CLIENT').length,
    exceptions: items.filter(isException).length,
  }
  const mock = health?.email_mode === 'mock'
  const live = health?.email_mode === 'live'
  const { page, sub } = route

  return (
    <div className="shell">
      <Sidebar path={route.path} counts={counts} mock={mock} session={session} health={health} onSignOut={signOut} />

      <main className="main">
        <RouteContext.Provider value={{ eyebrow: locate(route.path).section }}>
          <div className="content">
            {error && <div className="notice notice-bad">Can’t reach the backend ({error}). Start it with uvicorn on port 8000.</div>}

            {page === 'overview' && <Overview items={items} events={events} go={go} live={live} onDone={refresh} />}
            {page === 'inbox' && <Inbox items={items} selectedId={selected} onSelect={setSelected} template={template} onChanged={refresh} sub={sub} go={go} />}
            {page === 'import' && <Import template={template} health={health} draft={draft} onDone={refresh} go={go} sub={sub} />}
            {page === 'validate' && <Validate template={template} sub={sub} go={go} />}
            {page === 'data' && <Data items={items} go={go} sub={sub} />}
            {page === 'sent' && <Sent health={health} onReply={(d) => { setDraft(d); go('import/email') }} />}
            {page === 'template' && <TemplatePage template={template} />}
            {page === 'mailbox' && <Mailbox onDone={refresh} />}
          </div>
        </RouteContext.Provider>
      </main>
    </div>
  )
}
