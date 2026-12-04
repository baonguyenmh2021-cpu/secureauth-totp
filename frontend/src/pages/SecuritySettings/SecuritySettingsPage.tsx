
import { useNavigate } from 'react-router-dom'
import {
  ShieldCheck,
  LockKeyhole,
  Smartphone,
  ArrowLeft,
  CheckCircle2,
  AlertCircle,
  LogOut,
} from 'lucide-react'

import { useAuth } from '../../hooks/useAuth'
import '../../App.css'

export default function SecuritySettingsPage() {
  const navigate = useNavigate()
  const { user, logout } = useAuth()

  if (!user) return null

  async function handleLogout() {
    try {
      await logout()
      navigate('/login', { replace: true })
    } catch {
      // Không thay đổi trạng thái giao diện nếu Backend từ chối đăng xuất.
    }
  }

  return (
    <main className="login-page">
      <section className="login-container">
        <div className="brand">
          <div className="brand-icon">
            <ShieldCheck size={34} />
          </div>
          <div className="brand-name">
            <h1>SecureAuth<span>-TOTP</span></h1>
            <p>SECURITY SETTINGS</p>
          </div>
        </div>

        <div className="login-content">
          <div className="welcome-icon">
            <LockKeyhole size={25} />
          </div>

          <h2>Cài đặt bảo mật</h2>
          <p className="login-description">
            Quản lý thông tin và trạng thái bảo mật tài khoản.
          </p>

          <div className="user-card">
            <p><strong>Tài khoản:</strong> {user.username}</p>
            <p><strong>Email:</strong> {user.email}</p>
            <p><strong>Vai trò:</strong> {user.role}</p>
          </div>

          <div className="user-card">
            <h3>
              <Smartphone size={18} /> Xác thực hai yếu tố (TOTP)
            </h3>

            <p>
              <strong>Trạng thái:</strong>{' '}
              {user.two_factor_enabled ? (
                <span>
                  <CheckCircle2 size={16} /> Đã bật
                </span>
              ) : (
                <span>
                  <AlertCircle size={16} /> Chưa bật
                </span>
              )}
            </p>

            <p>
              <strong>Cấp xác thực:</strong> {user.auth_level}
            </p>

            <p className="login-description">
              Xác thực TOTP giúp tăng cường bảo vệ tài khoản bằng mã xác
              thực từ ứng dụng Authenticator.
            </p>
          </div>

          <button
            type="button"
            className="login-button"
            onClick={() => navigate('/security/setup')}
          >
            <Smartphone size={18} />
            Thiết lập TOTP
          </button>

          <button
            type="button"
            className="back-button"
            onClick={() => navigate('/dashboard')}
          >
            <ArrowLeft size={17} />
            Quay lại Dashboard
          </button>

          <button
            type="button"
            className="back-button"
            onClick={handleLogout}
          >
            <LogOut size={17} />
            Đăng xuất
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
