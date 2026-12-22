import { useState } from 'react'
import { api, token } from '../api'
import { Icon } from '../components'

export default function Login({ onSignedIn }) {
  const [username, setUsername] = useState('Admin')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true); setError('')
    try {
      const r = await api.login(username, password)
      token.set(r.token)
      onSignedIn(r.user)
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <div className="login-wrap">
      <form className="panel panel-pad login" onSubmit={submit}>
        <div className="brand dark">
          <span className="brand-mark"><Icon name="mail" /></span>
          <span className="brand-text"><strong>Branch Agent</strong><small>Operations + ERP</small></span>
        </div>
        <label className="field">Username
          <input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" />
        </label>
        <label className="field">Password
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" autoFocus />
        </label>
        {error && <p className="error-line">{error}</p>}
        <button className="btn btn-primary btn-block" disabled={busy || !password}>{busy ? 'Signing in…' : 'Sign in'}</button>
      </form>
    </div>
  )
}
