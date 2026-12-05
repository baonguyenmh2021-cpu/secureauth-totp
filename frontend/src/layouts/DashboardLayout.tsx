import { useState, type ReactNode } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import {
  Activity,
  History,
  LayoutDashboard,
  LogOut,
  Settings2,
  ShieldCheck,
} from 'lucide-react'
import { useAuth } from '../hooks/useAuth'
import { ErrorMessage } from '../components/common/ErrorMessage'

interface DashboardLayoutProps {
  title: string
  description: string
  children: ReactNode
}

const navigation = [
  { to: '/dashboard', label: 'Tổng quan', icon: LayoutDashboard, end: true },
  { to: '/security', label: 'Cài đặt bảo mật', icon: Settings2, end: true },
  { to: '/security/login-history', label: 'Lịch sử đăng nhập', icon: History, end: false },
  { to: '/security/lab', label: 'Security Lab', icon: Activity, end: false },
]

export function DashboardLayout({ title, description, children }: DashboardLayoutProps) {
  const navigate = useNavigate()
  const { user, logout } = useAuth()
  const [loggingOut, setLoggingOut] = useState(false)
  const [logoutError, setLogoutError] = useState('')

  async function handleLogout() {
    setLoggingOut(true)
    setLogoutError('')
    try {
      await logout()
      navigate('/login', { replace: true })
    } catch {
      setLogoutError('Không thể đăng xuất vì máy chủ chưa xác nhận thao tác. Vui lòng thử lại.')
    } finally {
      setLoggingOut(false)
    }
  }

  return (
    <main className="app-shell">
      <aside className="app-sidebar">
        <div className="sidebar-brand">
          <span className="sidebar-brand-icon"><ShieldCheck size={24} /></span>
          <span><strong>SecureAuth</strong><small>TOTP PLATFORM</small></span>
        </div>

        <p className="sidebar-section-label">WORKSPACE</p>
        <nav className="sidebar-nav" aria-label="Điều hướng chính">
          {navigation.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end} className={({ isActive }) => `sidebar-link${isActive ? ' is-active' : ''}`}>
              <Icon size={18} aria-hidden="true" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-account">
          <div className="account-avatar">{user?.username?.slice(0, 1).toUpperCase() ?? 'U'}</div>
          <div className="account-details">
            <strong>{user?.username ?? 'Tài khoản'}</strong>
            <span>{user?.email ?? ''}</span>
          </div>
        </div>
      </aside>

      <section className="app-main">
        <header className="app-page-header">
          <div>
            <p className="eyebrow">SECUREAUTH-TOTP / WORKSPACE</p>
            <h1>{title}</h1>
            <p className="page-description">{description}</p>
          </div>
          <div className="header-actions">
            <div className="session-chip">
              <span className="session-dot" />
              {user?.auth_level === 'TOTP' ? 'Phiên TOTP' : 'Phiên Password'}
            </div>
            <button className="header-logout" type="button" onClick={handleLogout} disabled={loggingOut}>
              <LogOut size={16} /> {loggingOut ? 'Đang thoát...' : 'Đăng xuất'}
            </button>
          </div>
        </header>

        {logoutError && <ErrorMessage message={logoutError} />}
        <div className="app-page-content">{children}</div>
      </section>
    </main>
  )
}
