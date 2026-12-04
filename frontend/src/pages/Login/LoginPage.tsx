
import { useState, type FormEvent } from 'react'
import { AxiosError } from 'axios'
import {
  ShieldCheck,
  LockKeyhole,
  User,
  Eye,
  EyeOff,
  ArrowRight,
  KeyRound,
} from 'lucide-react'

import { authApi } from '../../services/authApi'
import type {
  ApiError,
  AuthenticatedUser,
} from '../../types/auth.types'

import styles from './LoginPage.module.css'

export default function LoginPage() {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [otp, setOtp] = useState('')
  const [challengeId, setChallengeId] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [otpMode, setOtpMode] = useState(false)
  const [user, setUser] = useState<AuthenticatedUser | null>(null)

  function getErrorMessage(err: unknown) {
    if (err instanceof AxiosError) {
      const data = err.response?.data as ApiError | undefined

      if (data?.message) return data.message

      if (err.response?.status === 503) {
        return 'Dịch vụ xác thực hiện chưa sẵn sàng. Vui lòng thử lại sau.'
      }

      if (err.response?.status === 429) {
        return 'Bạn đã thử quá nhiều lần. Vui lòng chờ trước khi thử lại.'
      }
    }

    return 'Không thể kết nối đến máy chủ. Vui lòng kiểm tra backend.'
  }

  async function handleLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    setLoading(true)

    try {
      const response = await authApi.login({
        username,
        password,
      })

      if (response.data.status === 'OTP_REQUIRED') {
        setChallengeId(response.data.challenge_id)
        setOtpMode(true)
      } else {
        setUser(response.data.user)
      }
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  async function handleVerifyOTP(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')

    if (!/^[0-9]{6}$/.test(otp)) {
      setError('Vui lòng nhập mã OTP gồm đúng 6 chữ số.')
      return
    }

    setLoading(true)

    try {
      const response = await authApi.verifyOTP({
        challenge_id: challengeId,
        otp,
      })

      setUser(response.data.user)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  if (user) {
    return (
      <main className={styles.page}>
        <section className={styles.card}>
          <div className={styles.logo}>
            <ShieldCheck size={34} />
          </div>

          <h1>Đăng nhập thành công</h1>
          <p className={styles.subtitle}>
            Xin chào, {user.username}!
          </p>

          <div className={styles.userInfo}>
            <p><strong>Email:</strong> {user.email}</p>
            <p><strong>Vai trò:</strong> {user.role}</p>
            <p>
              <strong>Xác thực hai yếu tố:</strong>{' '}
              {user.two_factor_enabled ? 'Đã bật' : 'Chưa bật'}
            </p>
          </div>

          <p className={styles.note}>
            Phiên đăng nhập đã được máy chủ xác nhận.
          </p>
        </section>
      </main>
    )
  }

  return (
    <main className={styles.page}>
      <section className={styles.card}>
        <div className={styles.logo}>
          {otpMode
            ? <KeyRound size={34} />
            : <ShieldCheck size={34} />}
        </div>

        <h1>{otpMode ? 'Xác thực OTP' : 'SecureAuth-TOTP'}</h1>

        <p className={styles.subtitle}>
          {otpMode
            ? 'Nhập mã xác thực từ ứng dụng Authenticator'
            : 'Đăng nhập vào hệ thống xác thực hai yếu tố'}
        </p>

        {error && (
          <div className={styles.error} role="alert">
            {error}
          </div>
        )}

        {!otpMode ? (
          <form onSubmit={handleLogin}>
            <label htmlFor="username">Tên đăng nhập</label>
            <div className={styles.inputWrapper}>
              <User size={19} />
              <input
                id="username"
                type="text"
                placeholder="Nhập tên đăng nhập"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                autoComplete="username"
                required
                minLength={3}
                maxLength={50}
              />
            </div>

            <label htmlFor="password">Mật khẩu</label>
            <div className={styles.inputWrapper}>
              <LockKeyhole size={19} />
              <input
                id="password"
                type={showPassword ? 'text' : 'password'}
                placeholder="Nhập mật khẩu"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="current-password"
                required
                maxLength={128}
              />
              <button
                type="button"
                className={styles.iconButton}
                onClick={() => setShowPassword(!showPassword)}
                aria-label={showPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
              >
                {showPassword
                  ? <EyeOff size={19} />
                  : <Eye size={19} />}
              </button>
            </div>

            <button
              className={styles.submitButton}
              type="submit"
              disabled={loading}
            >
              {loading ? 'Đang xử lý...' : 'Đăng nhập'}
              {!loading && <ArrowRight size={19} />}
            </button>
          </form>
        ) : (
          <form onSubmit={handleVerifyOTP}>
            <label htmlFor="otp">Mã OTP</label>
            <div className={styles.inputWrapper}>
              <KeyRound size={19} />
              <input
                id="otp"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                placeholder="000000"
                value={otp}
                onChange={(e) =>
                  setOtp(e.target.value.replace(/[^0-9]/g, '').slice(0, 6))
                }
                maxLength={6}
                required
              />
            </div>

            <button
              className={styles.submitButton}
              type="submit"
              disabled={loading || otp.length !== 6}
            >
              {loading ? 'Đang xác thực...' : 'Xác nhận OTP'}
              {!loading && <ArrowRight size={19} />}
            </button>

            <button
              type="button"
              className={styles.backButton}
              onClick={() => {
                setOtpMode(false)
                setOtp('')
                setChallengeId('')
                setError('')
              }}
            >
              Quay lại đăng nhập
            </button>
          </form>
        )}

        <footer className={styles.footer}>
          SecureAuth-TOTP · Two-Factor Authentication
        </footer>
      </section>
    </main>
  )
}
