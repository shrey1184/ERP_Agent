import { useState } from 'react'
import { Icon } from './components'
import { NAV } from './nav'

export default function Sidebar({ path, counts, mock, session, health, onSignOut }) {
  const [open, setOpen] = useState({})
  // A group is open if the person toggled it, otherwise if the current page is inside it.
  const isOpen = (it) => open[it.label] ?? it.children.some((c) => c.path === path)

  return (
    <nav className="sidebar" aria-label="Main">
      <div className="brand">
        <span className="brand-mark"><Icon name="mail" /></span>
        <span className="brand-text">
          <strong>Branch Agent</strong>
          <small>Operations + ERP</small>
        </span>
      </div>

      <div className="nav-scroll">
        {NAV.map((sec) => (
          <div className="nav-section" key={sec.section}>
            <h2 className="nav-label">{sec.section}</h2>
            <ul>
              {sec.items.map((it) =>
                it.children ? (
                  <li key={it.label}>
                    <button
                      className={`nav-item ${isOpen(it) ? 'is-open' : ''}`}
                      aria-expanded={isOpen(it)}
                      onClick={() => setOpen({ ...open, [it.label]: !isOpen(it) })}
                    >
                      <Icon name={it.icon} />
                      <span>{it.label}</span>
                      <Icon name="chevron" className="chevron" />
                    </button>
                    {isOpen(it) && (
                      <ul className="nav-sub">
                        {it.children.filter((c) => !c.mockOnly || mock).map((c) => (
                          <li key={c.path}>
                            <a href={`#/${c.path}`} className={`nav-item ${path === c.path ? 'is-active' : ''}`}
                              aria-current={path === c.path ? 'page' : undefined}>
                              <Icon name={c.icon} />
                              <span>{c.label}</span>
                            </a>
                          </li>
                        ))}
                      </ul>
                    )}
                  </li>
                ) : (
                  <li key={it.path}>
                    <a href={`#/${it.path}`} className={`nav-item ${path === it.path ? 'is-active' : ''}`}
                      aria-current={path === it.path ? 'page' : undefined}>
                      <Icon name={it.icon} />
                      <span>{it.label}</span>
                      {it.badge && counts[it.badge] > 0 && <span className="nav-badge">{counts[it.badge]}</span>}
                    </a>
                  </li>
                ),
              )}
            </ul>
          </div>
        ))}
      </div>

      <div className="sidebar-foot">
        {health && <p className="modes">Email: {health.email_mode} · ERP: {health.erp_mode}</p>}
        <strong className="user">{session.user || 'Operator'}</strong>
        {session.auth_required
          ? <button className="btn btn-dark btn-block" onClick={onSignOut}>Sign out</button>
          : <span className="modes">Login is off. Set DASHBOARD_PASSWORD in .env to turn it on.</span>}
      </div>
    </nav>
  )
}
