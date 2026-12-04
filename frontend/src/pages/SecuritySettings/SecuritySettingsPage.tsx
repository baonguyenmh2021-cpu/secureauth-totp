
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  ShieldCheck,
  LockKeyhole,
  Smartphone,
  ArrowLeft,
  CheckCircle2,
  AlertCircle,
  LogOut,
  History,
} from 'lucide-react'

import { useAuth } from '../../hooks/useAuth'
import { totpApi, type TotpStatus } from '../../services/totpApi'
import '../../App.css'

export default function SecuritySettingsPage() {
  const navigate = useNavigate()
  const { user, logout } = useAuth()

  const [status, setStatus] = useState<TotpStatus | null>(null)
  const [password, setPassword] = useState('')
  const [otp, setOtp] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [showDisableForm, setShowDisableForm] = useState(false)

  async function loadStatus() {
    try {
      const response = await totpApi.getStatus()
      setStatus(response.data)
    } catch {
      setError('Không thể tải trạng thái TOTP.')
    }
  }

  useEffect(() => {
    void loadStatus()
  }, [])

  if (!user) return null

  async function handleLogout() {
    try {
      await logout()
      navigate('/login', { replace: true })
    } catch {
      setError('Không thể đăng xuất. Vui lòng thử lại.')
    }
  }

  async function handleDisable(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    setSuccess('')

    if (!/^\d{6}$/.test(otp)) {
      setError('Mã OTP phải gồm đúng 6 chữ số.')
      return
    }

    setLoading(true)

    try {
      const response = await totpApi.disable(password, otp)

      setStatus(response.data)
      setPassword('')
      setOtp('')
      setShowDisableForm(false)
      setSuccess('Đã tắt xác thực TOTP thành công.')
    } catch (err: any) {
      setError(
        err.response?.data?.message ||
        'Không thể tắt TOTP. Hãy kiểm tra mật khẩu và mã OTP.',
      )
    } finally {
      setLoading(false)
    }
  }

  const totpEnabled = status
    ? status.enabled
    : user.two_factor_enabled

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

          {error && (
            <div className="error-message" role="alert">
              {error}
            </div>
          )}

          {success && (
            <div className="user-card" role="status">
              {success}
            </div>
          )}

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
              {totpEnabled ? (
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
              <strong>Cấp xác thực:</strong>{' '}
              {status?.enabled ? 'TOTP' : user.auth_level}
            </p>

            <p className="login-description">
              Xác thực TOTP giúp tăng cường bảo vệ tài khoản bằng mã xác
              thực từ ứng dụng Authenticator.
            </p>
          </div>

          {!totpEnabled && (
            <button
              type="button"
              className="login-button"
              onClick={() => navigate('/security/setup')}
            >
              <Smartphone size={18} />
              Thiết lập TOTP
            </button>
          )}

          {totpEnabled && !showDisableForm && (
            <button
              type="button"
              className="login-button"
              onClick={() => {
                setError('')
                setSuccess('')
                setShowDisableForm(true)
              }}
            >
              <LockKeyhole size={18} />
              Tắt xác thực TOTP
            </button>
          )}

          {totpEnabled && showDisableForm && (
            <div className="user-card">
              <h3>Xác minh trước khi tắt TOTP</h3>
              <p>
                Vui lòng nhập mật khẩu và mã OTP hiện tại để xác nhận.
              </p>

              <form onSubmit={handleDisable}>
                <div className="form-group">
                  <label htmlFor="disable-password">
                    Mật khẩu tài khoản
                  </label>
                  <input
                    id="disable-password"
                    type="password"
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    required
                    autoComplete="current-password"
                    placeholder="Nhập mật khẩu"
                  />
                </div>

                <div className="form-group">
                  <label htmlFor="disable-otp">
                    Mã OTP hiện tại
                  </label>
                  <input
                    id="disable-otp"
                    type="text"
                    inputMode="numeric"
                    pattern="[0-9]{6}"
                    maxLength={6}
                    value={otp}
                    onChange={(event) =>
                      setOtp(event.target.value.replace(/\D/g, '').slice(0, 6))
                    }
                    required
                    autoComplete="one-time-code"
                    placeholder="Nhập mã 6 chữ số"
                  />
                </div>

                <button
                  type="submit"
                  className="login-button"
                  disabled={loading || otp.length !== 6 || !password}
                >
                  {loading ? 'Đang xác minh...' : 'Xác nhận tắt TOTP'}
                </button>
              </form>

              <button
                type="button"
                className="back-button"
                disabled={loading}
                onClick={() => {
                  setShowDisableForm(false)
                  setPassword('')
                  setOtp('')
                  setError('')
                }}
              >
                Hủy
              </button>
            </div>
          )}

          <button
            type="button"
            className="back-button"
            onClick={() => navigate('/security/login-history')}
          >
            <History size={17} />
            Xem lịch sử đăng nhập
          </button>

          <button
            type="button"
            className="back-button"
            onClick={() => void loadStatus()}
            disabled={loading}
          >
            Làm mới trạng thái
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
            onClick={() => void handleLogout()}
            disabled={loading}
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
