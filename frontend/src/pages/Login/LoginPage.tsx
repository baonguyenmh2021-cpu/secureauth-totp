
import { useState, type FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import axios from 'axios'
import {
  ShieldCheck,
  LockKeyhole,
  User,
  Eye,
  EyeOff,
  ArrowRight,
} from 'lucide-react'

import { useAuth } from '../../hooks/useAuth'
import type { AuthError } from '../../types/auth.types'

import '../../App.css'

export default function LoginPage() {
  const navigate = useNavigate()
  const { login, status } = useAuth()

  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [message, setMessage] = useState('')

  function getErrorMessage(error: unknown) {
    if (axios.isAxiosError(error)) {
      const data = error.response?.data as AuthError | undefined

      if (data?.message) {
        if (data.code === 'RATE_LIMITED' && data.retry_after) {
          return `${data.message} Thử lại sau ${data.retry_after} giây.`
        }

        return data.message
      }

      if (!error.response) {
        return 'Không thể kết nối đến máy chủ. Vui lòng kiểm tra Backend.'
      }
    }

    return 'Đã xảy ra lỗi. Vui lòng thử lại.'
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setMessage('')
    setLoading(true)

    try {
      const result = await login({ username, password })

      if (result.status === 'OTP_REQUIRED') {
        navigate('/verify-otp')
      } else {
        navigate('/dashboard', { replace: true })
      }
    } catch (error) {
      setMessage(getErrorMessage(error))
    } finally {
      setLoading(false)
    }
  }

  if (status === 'authenticated') {
  return <Navigate to="/dashboard" replace />
}

  return (
    <main className="login-page">
      <div className="background-decoration decoration-one" />
      <div className="background-decoration decoration-two" />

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
            <LockKeyhole size={25} />
          </div>

          <h2>Chào mừng trở lại!</h2>
          <p className="login-description">
            Đăng nhập vào hệ thống xác thực hai yếu tố.
          </p>

          <form onSubmit={handleSubmit}>
            <div className="form-group">
              <label htmlFor="username">Tên đăng nhập</label>
              <div className="input-wrapper">
                <User size={19} className="input-icon" />
                <input
                  id="username"
                  type="text"
                  placeholder="Nhập tên đăng nhập"
                  value={username}
                  onChange={(event) => setUsername(event.target.value)}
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
                  onChange={(event) => setPassword(event.target.value)}
                  autoComplete="current-password"
                  required
                  disabled={loading}
                />
                <button
                  type="button"
                  className="toggle-password"
                  onClick={() => setShowPassword((value) => !value)}
                  aria-label={showPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
                >
                  {showPassword ? <EyeOff size={19} /> : <Eye size={19} />}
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
            <span>Hệ thống được bảo vệ bằng xác thực hai yếu tố.</span>
          </div>

          <div className="auth-switch">
            Chưa có tài khoản?{' '}
            <button type="button" onClick={() => navigate('/register')}>
              Đăng ký ngay
            </button>
          </div>
        </div>

        <footer className="login-footer">
          <p>SecureAuth-TOTP · Two-Factor Authentication</p>
          <span>© 2026 SecureAuth-TOTP</span>
        </footer>
      </section>
    </main>
  )
}
