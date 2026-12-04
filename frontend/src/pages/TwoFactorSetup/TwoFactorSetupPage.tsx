
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  ShieldCheck,
  Smartphone,
  ArrowLeft,
  QrCode,
  RefreshCw,
} from 'lucide-react'

import {
  totpApi,
  type TotpStatus,
  type TotpSetupResponse,
} from '../../services/totpApi'
import '../../App.css'

export default function TwoFactorSetupPage() {
  const navigate = useNavigate()

  const [status, setStatus] = useState<TotpStatus | null>(null)
  const [password, setPassword] = useState('')
  const [otp, setOtp] = useState('')
  const [setup, setSetup] = useState<TotpSetupResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  async function loadStatus() {
    try {
      const response = await totpApi.getStatus()
      setStatus(response.data)
    } catch {
      setError('Không thể tải trạng thái TOTP. Vui lòng thử lại.')
    }
  }

  useEffect(() => {
    void loadStatus()
  }, [])

  async function handleSetup(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    setSuccess('')
    setLoading(true)

    try {
      const response = await totpApi.setup(password)
      setSetup(response.data)
      setPassword('')
      setOtp('')
      await loadStatus()
    } catch (err: any) {
      setError(
        err.response?.data?.message || 'Không thể tạo thiết lập TOTP.',
      )
    } finally {
      setLoading(false)
    }
  }

  async function handleEnable(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    setSuccess('')

    if (!/^\d{6}$/.test(otp)) {
      setError('Mã OTP phải gồm đúng 6 chữ số.')
      return
    }

    setLoading(true)

    try {
      await totpApi.enable(password, otp)
      setSetup(null)
      setPassword('')
      setOtp('')
      setSuccess('Đã bật xác thực hai yếu tố TOTP thành công.')
      await loadStatus()
    } catch (err: any) {
      setError(
        err.response?.data?.message ||
        'Không thể xác nhận TOTP. Hãy kiểm tra mật khẩu và mã OTP.',
      )
    } finally {
      setLoading(false)
    }
  }

  async function handleCancel() {
    setError('')
    setSuccess('')
    setLoading(true)

    try {
      await totpApi.cancelSetup()
      setSetup(null)
      setPassword('')
      setOtp('')
      await loadStatus()
    } catch (err: any) {
      setError(
        err.response?.data?.message || 'Không thể hủy thiết lập TOTP.',
      )
    } finally {
      setLoading(false)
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
            <p>TWO-FACTOR AUTHENTICATION</p>
          </div>
        </div>

        <div className="login-content">
          <div className="welcome-icon">
            <Smartphone size={25} />
          </div>

          <h2>Thiết lập xác thực TOTP</h2>
          <p className="login-description">
            Tăng cường bảo vệ tài khoản bằng ứng dụng Authenticator.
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
            <h3>Trạng thái xác thực</h3>
            <p>
              {status
                ? `Trạng thái: ${status.status}`
                : 'Đang tải trạng thái...'}
            </p>
          </div>

          {!setup && status?.status !== 'ENABLED' && (
            <form onSubmit={handleSetup}>
              <div className="form-group">
                <label htmlFor="totp-password">
                  Nhập mật khẩu để xác nhận danh tính
                </label>
                <input
                  id="totp-password"
                  type="password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  required
                  autoComplete="current-password"
                  placeholder="Mật khẩu tài khoản"
                />
              </div>

              <button
                type="submit"
                className="login-button"
                disabled={loading}
              >
                {loading ? 'Đang tạo...' : 'Tạo mã QR TOTP'}
              </button>
            </form>
          )}

          {setup && (
            <div className="user-card">
              <h3>
                <QrCode size={18} /> Quét mã QR
              </h3>

              <p>
                Sử dụng ứng dụng Authenticator để quét mã QR bên dưới.
              </p>

              <img
                src={setup.qr_code}
                alt="Mã QR thiết lập TOTP"
                style={{
                  display: 'block',
                  width: '220px',
                  maxWidth: '100%',
                  margin: '20px auto',
                }}
              />

              <p>Thuật toán: {setup.algorithm}</p>
              <p>Số chữ số: {setup.digits}</p>
              <p>Chu kỳ: {setup.period} giây</p>
              <p>Thời hạn thiết lập: {setup.expires_in} giây</p>

              <p className="login-description">
                Không chia sẻ mã QR này với người khác.
              </p>

              <form onSubmit={handleEnable}>
                <div className="form-group">
                  <label htmlFor="enable-password">
                    Nhập lại mật khẩu tài khoản
                  </label>
                  <input
                    id="enable-password"
                    type="password"
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    required
                    autoComplete="current-password"
                    placeholder="Mật khẩu tài khoản"
                  />
                </div>

                <div className="form-group">
                  <label htmlFor="totp-code">
                    Mã xác thực 6 chữ số từ ứng dụng
                  </label>
                  <input
                    id="totp-code"
                    type="text"
                    inputMode="numeric"
                    pattern="[0-9]{6}"
                    maxLength={6}
                    value={otp}
                    onChange={(event) =>
                      setOtp(event.target.value.replace(/\D/g, '').slice(0, 6))
                    }
                    required
                    placeholder="Nhập mã OTP"
                    autoComplete="one-time-code"
                  />
                </div>

                <button
                  type="submit"
                  className="login-button"
                  disabled={loading || otp.length !== 6 || !password}
                >
                  {loading ? 'Đang xác nhận...' : 'Xác nhận và bật TOTP'}
                </button>
              </form>

              <button
                type="button"
                className="back-button"
                onClick={() => void handleCancel()}
                disabled={loading}
              >
                Hủy thiết lập
              </button>
            </div>
          )}

          {status?.status === 'ENABLED' && (
            <div className="user-card">
              <h3>TOTP đã được bật</h3>
              <p>Tài khoản hiện đang sử dụng xác thực hai yếu tố.</p>
            </div>
          )}

          <button
            type="button"
            className="back-button"
            onClick={() => navigate('/security')}
          >
            <ArrowLeft size={17} />
            Quay lại cài đặt bảo mật
          </button>

          <button
            type="button"
            className="back-button"
            onClick={() => {
              setError('')
              void loadStatus()
            }}
            disabled={loading}
          >
            <RefreshCw size={17} />
            Làm mới trạng thái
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
