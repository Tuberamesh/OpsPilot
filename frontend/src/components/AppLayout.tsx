import {
  Activity,
  BookOpenText,
  FileText,
  LayoutDashboard,
  Settings,
} from 'lucide-react'
import { useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'
import { BackendStatus } from './BackendStatus'

const baseNavigation = [
  { label: 'Overview', to: '/', icon: LayoutDashboard, end: true },
  { label: 'Investigations', to: '/investigations', icon: Activity },
  { label: 'Knowledge Base', to: '/knowledge', icon: BookOpenText },
  { label: 'Reports', to: '/reports', icon: FileText },
]

function currentPage(
  pathname: string,
  navigation: typeof baseNavigation,
): string {
  const active = navigation.find(
    (item) => item.to === pathname || pathname.startsWith(`${item.to}/`),
  )
  if (active) return active.label
  if (pathname === '/incidents/new') return 'New incident'
  if (pathname.startsWith('/incidents/')) return 'Incident details'
  return 'Overview'
}

export function AppLayout() {
  const { pathname } = useLocation()
  const { user, logout } = useAuth()
  const [logoutError, setLogoutError] = useState<string | null>(null)
  const navigation = [
    ...baseNavigation,
    ...(user?.role === 'admin'
      ? [{ label: 'User access', to: '/admin/users', icon: Settings }]
      : []),
  ]
  const page = currentPage(pathname, navigation)

  async function handleLogout() {
    setLogoutError(null)
    try {
      await logout()
    } catch {
      setLogoutError('Could not end the session. Check your connection and try again.')
    }
  }

  return (
    <div className="app-shell min-h-screen">
      <aside className="sidebar">
        <Link className="brand" to="/" aria-label="OpsPilot overview">
          <span className="brand__mark" aria-hidden="true">
            O
          </span>
          <span className="brand__name">OpsPilot</span>
        </Link>

        <div className="workspace-label">WORKSPACE</div>
        <nav className="sidebar-nav" aria-label="Primary navigation">
          {navigation.map(({ label, to, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              aria-label={label}
              className={({ isActive }) =>
                `sidebar-link${isActive ? ' sidebar-link--active' : ''}`
              }
            >
              <Icon size={18} strokeWidth={1.8} aria-hidden="true" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div className="sidebar-footer__mark">OP</div>
          <div>
            <div className="sidebar-footer__title">{user?.email}</div>
            <div className="sidebar-footer__detail">{user?.role}</div>
            {logoutError && <p className="form-error" role="alert">{logoutError}</p>}
            <button className="sidebar-logout" type="button" onClick={() => void handleLogout()}>
              Sign out
            </button>
          </div>
        </div>
      </aside>

      <div className="main-column">
        <header className="topbar">
          <div className="breadcrumbs" aria-label="Breadcrumb">
            <span>Workspace</span>
            <span className="breadcrumbs__separator" aria-hidden="true">
              /
            </span>
            <span className="breadcrumbs__current">{page}</span>
          </div>
          <BackendStatus />
        </header>
        <main className="page-content">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
