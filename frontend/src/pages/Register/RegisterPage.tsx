
import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import axios from 'axios'
import { ShieldCheck, User, Mail, LockKeyhole, ArrowRight } from 'lucide-react'

import { useAuth } from '../../hooks/useAuth'
import type { AuthError } from '../../types/auth.types'

import '../../App.css'

export default function RegisterPage() {
  const navigate = useNavigate()
  const { register } = useAuth()

  const [username, setUsername] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [message, setMessage] = useState('')
  const [success, setSuccess] = useState('')

  function getErrorMessage(error: unknown) {
    if (axios.isAxiosError(error)) {
      const data = error.response?.data as AuthError | undefined
      if (data?.message) return data.message
      if (!error.response) return 'Không thể kết nối đến máy chủ Backend.'
    }
    return 'Đã xảy ra lỗi. Vui lòng thử lại.'
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setMessage('')
    setSuccess('')

    if (username.trim().length < 3 || username.trim().length > 50) {
      setMessage('Tên đăng nhập phải có từ 3 đến 50 ký tự.')
      return
    }

    if (password.length < 15 || password.length > 128) {
      setMessage('Mật khẩu phải có từ 15 đến 128 ký tự.')
      return
    }

    setLoading(true)

    try {
      await register({
        username: username.trim(),
        email: email.trim(),
        password,
      })

      setSuccess('Đăng ký thành công! Bạn có thể đăng nhập.')
      setPassword('')
    } catch (error) {
      setMessage(getErrorMessage(error))
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="login-page">
      <div className="background-decoration decoration-one" />
      <div className="background-decoration decoration-two" />

      <section className="login-container">
        <div className="brand">
          <div className="brand-icon"><ShieldCheck size={34} /></div>
          <div className="brand-name">
            <h1>SecureAuth<span>-TOTP</span></h1>
            <p>SECURE YOUR DIGITAL IDENTITY</p>
          </div>
        </div>

        <div className="login-content">
          <div className="welcome-icon"><User size={25} /></div>
          <h2>Tạo tài khoản</h2>
          <p className="login-description">
            Đăng ký tài khoản SecureAuth-TOTP.
          </p>

          <form onSubmit={handleSubmit}>
            <div className="form-group">
              <label htmlFor="register-username">Tên đăng nhập</label>
              <div className="input-wrapper">
                <User size={19} className="input-icon" />
                <input
                  id="register-username"
                  value={username}
                  onChange={(event) => setUsername(event.target.value)}
                  placeholder="Nhập tên đăng nhập"
                  autoComplete="username"
                  minLength={3}
                  maxLength={50}
                  required
                  disabled={loading}
                />
              </div>
            </div>

            <div className="form-group">
              <label htmlFor="register-email">Email</label>
              <div className="input-wrapper">
                <Mail size={19} className="input-icon" />
                <input
                  id="register-email"
                  type="email"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder="example@email.com"
                  autoComplete="email"
                  required
                  disabled={loading}
                />
              </div>
            </div>

            <div className="form-group">
              <label htmlFor="register-password">Mật khẩu</label>
              <div className="input-wrapper">
                <LockKeyhole size={19} className="input-icon" />
                <input
                  id="register-password"
                  type="password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  placeholder="Mật khẩu (15-128 ký tự)"
                  autoComplete="new-password"
                  minLength={15}
                  maxLength={128}
                  required
                  disabled={loading}
                />
              </div>
              <small className="input-hint">
                Mật khẩu phải có từ 15 đến 128 ký tự.
              </small>
            </div>

            {message && (
              <div className="form-message error-message" role="alert">
                {message}
              </div>
            )}

            {success && (
              <div className="form-message" role="status">
                {success}
              </div>
            )}

            <button className="login-button" type="submit" disabled={loading}>
              {loading ? 'Đang tạo tài khoản...' : 'Đăng ký'}
              {!loading && <ArrowRight size={19} />}
            </button>
          </form>

          <div className="auth-switch">
            Đã có tài khoản?{' '}
            <button type="button" onClick={() => navigate('/login')}>
              Đăng nhập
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
