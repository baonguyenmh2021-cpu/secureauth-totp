
import { useState, type FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import axios from 'axios'
import { ShieldCheck, Smartphone, LockKeyhole, ArrowRight } from 'lucide-react'

import { useAuth } from '../../hooks/useAuth'
import type { AuthError } from '../../types/auth.types'

import '../../App.css'

export default function VerifyOTPPage() {
  const navigate = useNavigate()
  const { status, challenge, verifyOTP } = useAuth()

  const [otp, setOtp] = useState('')
  const [loading, setLoading] = useState(false)
  const [message, setMessage] = useState('')

  if (status === 'authenticated') {
    return <Navigate to="/dashboard" replace />
  }

  if (status !== 'otp_required' || !challenge) {
    return <Navigate to="/login" replace />
  }

  function getErrorMessage(error: unknown) {
    if (axios.isAxiosError(error)) {
      const data = error.response?.data as AuthError | undefined
      if (data?.message) return data.message
      if (!error.response) return 'Không thể kết nối đến máy chủ Backend.'
    }
    return 'Xác thực thất bại. Vui lòng thử lại.'
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setMessage('')

    if (!/^[0-9]{6}$/.test(otp)) {
      setMessage('Vui lòng nhập mã OTP gồm đúng 6 chữ số.')
      return
    }

    setLoading(true)

    try {
      await verifyOTP(otp)
      navigate('/dashboard', { replace: true })
    } catch (error) {
      setMessage(getErrorMessage(error))
      setOtp('')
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
          <div className="welcome-icon"><Smartphone size={25} /></div>
          <h2>Xác thực hai yếu tố</h2>
          <p className="login-description">
            Nhập mã OTP gồm 6 chữ số từ ứng dụng xác thực của bạn.
          </p>

          <form onSubmit={handleSubmit}>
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
              Thời gian hiệu lực: {challenge.expiresIn} giây.
            </p>

            {message && (
              <div className="form-message error-message" role="alert">
                {message}
              </div>
            )}

            <button className="login-button" type="submit" disabled={loading}>
              {loading ? 'Đang xác thực...' : 'Xác nhận OTP'}
              {!loading && <ArrowRight size={19} />}
            </button>
          </form>

          <div className="auth-switch">
            <button
              type="button"
              onClick={() => navigate('/login')}
              disabled={loading}
            >
              Quay lại đăng nhập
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
