
import { useState, type FormEvent } from 'react'
import axios from 'axios'
import {
  ShieldCheck,
  LockKeyhole,
  User,
  Eye,
  EyeOff,
  ArrowRight,
  ArrowLeft,
  Smartphone,
  LogOut,
  CheckCircle2,
} from 'lucide-react'

import {
  login,
  verifyOTP,
  type AuthUser,
  type AuthError,
} from './services/authApi'

import './App.css'

type LoginStep = 'login' | 'otp' | 'authenticated'

function App() {
  const [step, setStep] = useState<LoginStep>('login')

  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [otp, setOtp] = useState('')

  const [challengeId, setChallengeId] = useState('')
  const [expiresIn, setExpiresIn] = useState(0)

  const [user, setUser] = useState<AuthUser | null>(null)

  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [message, setMessage] = useState('')

  function getErrorMessage(error: unknown): string {
    if (axios.isAxiosError(error)) {
      const data = error.response?.data as AuthError | undefined

      if (data?.message) {
        if (data.code === 'RATE_LIMITED' && data.retry_after) {
          return `${data.message} Thử lại sau ${data.retry_after} giây.`
        }

        return data.message
      }

      if (error.code === 'ECONNABORTED') {
        return 'Yêu cầu đã hết thời gian chờ. Vui lòng thử lại.'
      }

      if (!error.response) {
        return 'Không thể kết nối đến máy chủ. Hãy kiểm tra Backend.'
      }
    }

    return 'Đã xảy ra lỗi. Vui lòng thử lại.'
  }

  async function handleLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setMessage('')
    setLoading(true)

    try {
      const result = await login(username, password)

      if (result.status === 'OTP_REQUIRED') {
        setChallengeId(result.challenge_id)
        setExpiresIn(result.expires_in)
        setStep('otp')
        setOtp('')
      } else {
        setUser(result.user)
        setStep('authenticated')
      }
    } catch (error) {
      setMessage(getErrorMessage(error))
    } finally {
      setLoading(false)
    }
  }

  async function handleVerifyOTP(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setMessage('')

    if (!/^[0-9]{6}$/.test(otp)) {
      setMessage('Vui lòng nhập đúng mã OTP gồm 6 chữ số.')
      return
    }

    setLoading(true)

    try {
      const result = await verifyOTP(challengeId, otp)
      setUser(result.user)
      setStep('authenticated')
    } catch (error) {
      setMessage(getErrorMessage(error))
      setOtp('')
    } finally {
      setLoading(false)
    }
  }

  async function handleLogout() {
    setLoading(true)
    setMessage('')

    try {
      const { logout } = await import('./services/authApi')
      await logout()

      setUser(null)
      setPassword('')
      setOtp('')
      setChallengeId('')
      setStep('login')
    } catch (error) {
      setMessage(getErrorMessage(error))
    } finally {
      setLoading(false)
    }
  }

  function backToLogin() {
    setStep('login')
    setChallengeId('')
    setOtp('')
    setMessage('')
  }

  return (
    <main className="login-page">
      <div className="background-decoration decoration-one" />
      <div className="background-decoration decoration-two" />

      <section className="login-container">
        <div className="brand">
          <div className="brand-icon">
            <ShieldCheck size={34} strokeWidth={2.2} />
          </div>

          <div className="brand-name">
            <h1>SecureAuth<span>-TOTP</span></h1>
            <p>SECURE YOUR DIGITAL IDENTITY</p>
          </div>
        </div>

        {step === 'login' && (
          <div className="login-content">
            <div className="welcome-icon">
              <LockKeyhole size={25} />
            </div>

            <h2>Chào mừng trở lại!</h2>

            <p className="login-description">
              Đăng nhập vào hệ thống xác thực hai yếu tố
            </p>

            <form onSubmit={handleLogin}>
              <div className="form-group">
                <label htmlFor="username">Tên đăng nhập</label>

                <div className="input-wrapper">
                  <User size={19} className="input-icon" />

                  <input
                    id="username"
                    type="text"
                    placeholder="Nhập tên đăng nhập"
                    value={username}
                    onChange={(event) => {
                      setUsername(event.target.value)
                      setMessage('')
                    }}
                    autoComplete="username"
                    required
                    disabled={loading}
                  />
                </div>
              </div>

              <div className="form-group">
                <label htmlFor="password">Mật khẩu</label>

                <div className="input-wrapper">
                  <LockKeyhole size={19} className="input-icon" />

                  <input
                    id="password"
                    type={showPassword ? 'text' : 'password'}
                    placeholder="Nhập mật khẩu"
                    value={password}
                    onChange={(event) => {
                      setPassword(event.target.value)
                      setMessage('')
                    }}
                    autoComplete="current-password"
                    required
                    disabled={loading}
                  />

                  <button
                    type="button"
                    className="toggle-password"
                    onClick={() => setShowPassword(!showPassword)}
                    aria-label={showPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
                  >
                    {showPassword
                      ? <EyeOff size={19} />
                      : <Eye size={19} />}
                  </button>
                </div>
              </div>

              {message && (
                <div className="form-message error-message" role="alert">
                  {message}
                </div>
              )}

              <button
                type="submit"
                className="login-button"
                disabled={loading}
              >
                {loading ? 'Đang đăng nhập...' : 'Đăng nhập'}
                {!loading && <ArrowRight size={19} />}
              </button>
            </form>

            <div className="security-note">
              <ShieldCheck size={17} />
              <span>Hệ thống được bảo vệ bằng xác thực hai yếu tố</span>
            </div>
          </div>
        )}

        {step === 'otp' && (
          <div className="login-content">
            <div className="welcome-icon">
              <Smartphone size={25} />
            </div>

            <h2>Xác thực hai yếu tố</h2>

            <p className="login-description">
              Nhập mã OTP gồm 6 chữ số từ ứng dụng xác thực của em.
            </p>

            <form onSubmit={handleVerifyOTP}>
              <div className="form-group">
                <label htmlFor="otp">Mã xác thực OTP</label>

                <div className="input-wrapper otp-wrapper">
                  <LockKeyhole size={19} className="input-icon" />

                  <input
                    id="otp"
                    type="text"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    placeholder="000000"
                    value={otp}
                    onChange={(event) => {
                      setOtp(event.target.value.replace(/[^0-9]/g, '').slice(0, 6))
                      setMessage('')
                    }}
                    maxLength={6}
                    required
                    disabled={loading}
                  />
                </div>
              </div>

              <p className="otp-expiry">
                Mã xác thực có hiệu lực trong thời gian giới hạn.
                {expiresIn > 0 && ` Thời hạn yêu cầu: ${expiresIn} giây.`}
              </p>

              {message && (
                <div className="form-message error-message" role="alert">
                  {message}
                </div>
              )}

              <button
                type="submit"
                className="login-button"
                disabled={loading || otp.length !== 6}
              >
                {loading ? 'Đang xác thực...' : 'Xác nhận OTP'}
                {!loading && <ArrowRight size={19} />}
              </button>
            </form>

            <button
              type="button"
              className="back-button"
              onClick={backToLogin}
              disabled={loading}
            >
              <ArrowLeft size={17} />
              Quay lại đăng nhập
            </button>

            <div className="security-note">
              <ShieldCheck size={17} />
              <span>Không chia sẻ mã OTP với bất kỳ ai</span>
            </div>
          </div>
        )}

        {step === 'authenticated' && user && (
          <div className="login-content authenticated-content">
            <div className="welcome-icon success-icon">
              <CheckCircle2 size={27} />
            </div>

            <h2>Đăng nhập thành công!</h2>

            <p className="login-description">
              Em đã xác thực thành công vào hệ thống SecureAuth-TOTP.
            </p>

            <div className="user-card">
              <p><strong>Tên đăng nhập:</strong> {user.username}</p>
              <p><strong>Email:</strong> {user.email}</p>
              <p><strong>Vai trò:</strong> {user.role}</p>
              <p><strong>Xác thực hai yếu tố:</strong> {user.two_factor_enabled ? 'Đã bật' : 'Chưa bật'}</p>
              <p><strong>Cấp xác thực:</strong> {user.auth_level}</p>
            </div>

            {message && (
              <div className="form-message error-message" role="alert">
                {message}
              </div>
            )}

            <button
              type="button"
              className="login-button"
              onClick={handleLogout}
              disabled={loading}
            >
              <LogOut size={18} />
              {loading ? 'Đang đăng xuất...' : 'Đăng xuất'}
            </button>
          </div>
        )}

        <footer className="login-footer">
          <p>SecureAuth-TOTP · Two-Factor Authentication</p>
          <span>© 2026 SecureAuth-TOTP</span>
        </footer>
      </section>
    </main>
  )
}

export default App
