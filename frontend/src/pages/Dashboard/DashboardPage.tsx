
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  ShieldCheck,
  User,
  LockKeyhole,
  LogOut,
  Settings,
} from 'lucide-react'

import { useAuth } from '../../hooks/useAuth'
import '../../App.css'

export default function DashboardPage() {
  const navigate = useNavigate()
  const { user, logout } = useAuth()
  const [loading, setLoading] = useState(false)
  const [message, setMessage] = useState('')

  async function handleLogout() {
    setLoading(true)
    setMessage('')

    try {
      await logout()
      navigate('/login', { replace: true })
    } catch {
      setMessage('Không thể đăng xuất. Vui lòng thử lại.')
    } finally {
      setLoading(false)
    }
  }

  if (!user) return null

  return (
    <main className="login-page">
      <section className="login-container">
        <div className="brand">
          <div className="brand-icon">
            <ShieldCheck size={34} />
          </div>
          <div className="brand-name">
            <h1>SecureAuth<span>-TOTP</span></h1>
            <p>SECURE YOUR DIGITAL IDENTITY</p>
          </div>
        </div>

        <div className="login-content">
          <div className="welcome-icon">
            <ShieldCheck size={25} />
          </div>

          <h2>Dashboard</h2>
          <p className="login-description">
            Chào mừng bạn đến với hệ thống SecureAuth-TOTP.
          </p>

          <div className="user-card">
            <p>
              <User size={16} /> <strong>Tên đăng nhập:</strong> {user.username}
            </p>
            <p>
              <strong>Email:</strong> {user.email}
            </p>
            <p>
              <strong>Vai trò:</strong> {user.role}
            </p>
            <p>
              <strong>Xác thực hai yếu tố:</strong>{' '}
              {user.two_factor_enabled ? 'Đã bật' : 'Chưa bật'}
            </p>
            <p>
              <LockKeyhole size={16} /> <strong>Cấp xác thực:</strong>{' '}
              {user.auth_level}
            </p>
          </div>

          <button
            type="button"
            className="login-button"
            onClick={() => navigate('/security')}
          >
            <Settings size={18} />
            Cài đặt bảo mật
          </button>

          {message && (
            <div className="form-message error-message" role="alert">
              {message}
            </div>
          )}

          <button
            type="button"
            className="back-button"
            onClick={handleLogout}
            disabled={loading}
          >
            <LogOut size={18} />
            {loading ? 'Đang đăng xuất...' : 'Đăng xuất'}
          </button>
        </div>

        <footer className="login-footer">
          <p>SecureAuth-TOTP · Two-Factor Authentication</p>
          <span>© 2026 SecureAuth-TOTP</span>
        </footer>
      </section>
    </main>
  )
}
