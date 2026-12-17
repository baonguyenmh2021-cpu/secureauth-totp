import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { KeyRound, RefreshCw, ShieldCheck } from 'lucide-react'
import { PasswordInput } from '../../components/auth/PasswordInput'
import { OTPInput } from '../../components/auth/OTPInput'
import { EmptyState } from '../../components/common/EmptyState'
import { ErrorMessage } from '../../components/common/ErrorMessage'
import { QRCodeDisplay } from '../../components/security/QRCodeDisplay'
import { TwoFactorStatus } from '../../components/security/TwoFactorStatus'
import { DashboardLayout } from '../../layouts/DashboardLayout'
import { useAuth } from '../../hooks/useAuth'
import { useCountdown } from '../../hooks/useCountdown'
import { getApiErrorMessage } from '../../services/apiErrors'
import { totpApi } from '../../services/totpApi'
import type { TotpSetupResponse, TotpStatus } from '../../types/totp.types'

export default function TwoFactorSetupPage() {
  const navigate = useNavigate()
  const { refreshSession } = useAuth()
  const [status, setStatus] = useState<TotpStatus | null>(null)
  const [statusLoading, setStatusLoading] = useState(true)
  const [password, setPassword] = useState('')
  const [otp, setOtp] = useState('')
  const [setup, setSetup] = useState<TotpSetupResponse | null>(null)
  const [expiresAt, setExpiresAt] = useState<number | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const remaining = useCountdown(expiresAt)

  const statusRequest = useRef(0)
  const actionSubmittingRef = useRef(false)

  const loadStatus = useCallback(() => {
    const request = ++statusRequest.current
    return totpApi.getStatus().then(
      (response) => {
        if (request !== statusRequest.current) return
        setStatus(response.data)
      },
      (loadError: unknown) => {
        if (request !== statusRequest.current) return
        setStatus(null)
        setError(getApiErrorMessage(loadError, 'Không thể tải trạng thái TOTP.'))
      },
    ).finally(() => {
      if (request === statusRequest.current) setStatusLoading(false)
    })
  }, [])

  useEffect(() => {
    void loadStatus()
    return () => { statusRequest.current += 1 }
  }, [loadStatus])

  const refreshStatus = useCallback(async () => {
    setStatusLoading(true)
    await loadStatus()
  }, [loadStatus])

  useEffect(() => {
    return () => {
      setSetup(null)
      setExpiresAt(null)
      setPassword('')
      setOtp('')
    }
  }, [])

  useEffect(() => {
    if (expiresAt === null) return

    const timer = window.setTimeout(() => {
      setSetup(null)
      setExpiresAt(null)
      setPassword('')
      setOtp('')
      setError('Mã QR thiết lập đã hết hạn. Hãy hủy trạng thái chờ nếu cần và tạo một thiết lập mới.')
      void refreshStatus()
    }, Math.max(0, expiresAt - Date.now()))

    return () => window.clearTimeout(timer)
  }, [expiresAt, refreshStatus])

  async function handleSetup(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (actionSubmittingRef.current) return
    actionSubmittingRef.current = true
    setError('')
    setSuccess('')
    setLoading(true)
    try {
      const response = await totpApi.setup(password)
      setSetup(response.data)
      setExpiresAt(Date.now() + response.data.expires_in * 1000)
      setPassword('')
      setOtp('')
      await refreshStatus()
    } catch (setupError) {
      setError(getApiErrorMessage(setupError, 'Không thể tạo thiết lập TOTP.'))
    } finally {
      actionSubmittingRef.current = false
      setLoading(false)
    }
  }

  async function handleEnable(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (actionSubmittingRef.current) return
    setError('')
    setSuccess('')
    if (expiresAt === null || Date.now() >= expiresAt) {
      setError('Mã QR thiết lập đã hết hạn. Hãy tạo một thiết lập mới.')
      return
    }
    if (!/^[0-9]{6}$/.test(otp)) {
      setError('Mã OTP phải gồm đúng 6 chữ số.')
      return
    }

    actionSubmittingRef.current = true
    setLoading(true)
    try {
      await totpApi.enable(password, otp)
      setSetup(null)
      setExpiresAt(null)
      setPassword('')
      setOtp('')
      // Successful enable revokes existing sessions; do not keep stale UI auth state.
      await refreshSession()
      navigate('/login', { replace: true })
    } catch (enableError) {
      setError(getApiErrorMessage(enableError, 'Không thể xác nhận TOTP. Kiểm tra mật khẩu và mã OTP.'))
    } finally {
      actionSubmittingRef.current = false
      setLoading(false)
    }
  }

  async function handleCancel() {
    if (actionSubmittingRef.current) return
    actionSubmittingRef.current = true
    setError('')
    setSuccess('')
    setLoading(true)
    try {
      await totpApi.cancelSetup()
      setSetup(null)
      setExpiresAt(null)
      setPassword('')
      setOtp('')
      await refreshStatus()
      setSuccess('Đã hủy thiết lập TOTP đang chờ.')
    } catch (cancelError) {
      setError(getApiErrorMessage(cancelError, 'Không thể hủy thiết lập TOTP.'))
    } finally {
      actionSubmittingRef.current = false
      setLoading(false)
    }
  }

  return (
    <DashboardLayout title="Thiết lập TOTP" description="Liên kết ứng dụng Authenticator với tài khoản của bạn.">
      <div className="content-grid content-grid-narrow">
        <section className="panel">
          <div className="panel-heading"><div><span className="eyebrow">TWO-FACTOR AUTHENTICATION</span><h2>Trạng thái xác thực</h2><p>Backend là nguồn xác nhận trạng thái Credential.</p></div><span className="panel-heading-icon"><ShieldCheck size={22} /></span></div>
          <TwoFactorStatus status={status} loading={statusLoading} />
          {error && <ErrorMessage message={error} />}
          {success && <div className="success-panel" role="status">{success}</div>}

          {status?.status === 'ENABLED' && !setup && (
            <EmptyState title="TOTP đã được bật" description="Tài khoản đang sử dụng xác thực hai yếu tố. Bạn có thể quay lại cài đặt bảo mật." action={<button className="btn btn-primary" type="button" onClick={() => navigate('/security')}>Quay lại cài đặt</button>} />
          )}

          {status?.status === 'PENDING' && !setup && (
            <EmptyState title="Đang có thiết lập TOTP chờ xác nhận" description="QR chỉ được trả về một lần và không được lưu lại sau khi tải lại trang. Bạn có thể hủy thiết lập đang chờ rồi tạo mã QR mới." action={<button className="btn btn-secondary" type="button" onClick={() => void handleCancel()} disabled={loading}>{loading ? 'Đang hủy...' : 'Hủy thiết lập đang chờ'}</button>} />
          )}

          {status?.status === 'DISABLED' && !setup && (
            <form className="stack-form" onSubmit={(event) => void handleSetup(event)}>
              <PasswordInput id="totp-setup-password" label="Xác nhận mật khẩu tài khoản" value={password} onChange={setPassword} disabled={loading} />
              <button className="btn btn-primary" type="submit" disabled={loading || !password}>{loading ? 'Đang tạo thiết lập...' : 'Tạo mã QR TOTP'}</button>
            </form>
          )}

          {setup && remaining !== null && remaining > 0 && (
            <div className="setup-flow">
              <QRCodeDisplay dataUrl={setup.qr_code} expiresIn={remaining} />
              <div className="totp-profile-grid">
                <div><span>Thuật toán</span><strong>{setup.algorithm}</strong></div>
                <div><span>Số chữ số</span><strong>{setup.digits}</strong></div>
                <div><span>Chu kỳ</span><strong>{setup.period} giây</strong></div>
              </div>
              <form className="stack-form" onSubmit={(event) => void handleEnable(event)}>
                <PasswordInput id="totp-enable-password" label="Nhập lại mật khẩu" value={password} onChange={setPassword} disabled={loading} />
                <OTPInput id="totp-enable-code" label="Mã OTP từ ứng dụng Authenticator" value={otp} onChange={setOtp} disabled={loading} />
                <button className="btn btn-primary btn-block" type="submit" disabled={loading || otp.length !== 6 || !password}>{loading ? 'Đang xác nhận...' : 'Xác nhận và bật TOTP'}</button>
                <button className="btn btn-ghost btn-block" type="button" onClick={() => void handleCancel()} disabled={loading}>Hủy thiết lập</button>
              </form>
            </div>
          )}

          <div className="panel-actions"><button className="btn btn-secondary" type="button" onClick={() => void refreshStatus()} disabled={statusLoading || loading}><RefreshCw size={16} /> Làm mới</button><button className="btn btn-ghost" type="button" onClick={() => navigate('/security')}>Quay lại bảo mật</button></div>
        </section>

        <section className="panel info-panel">
          <div className="section-heading"><span className="section-icon"><KeyRound size={19} /></span><div><h3>Hướng dẫn thiết lập</h3><p>Thực hiện theo đúng thứ tự để tránh mất quyền truy cập.</p></div></div>
          <ol>
            <li>Mở ứng dụng Authenticator trên điện thoại.</li>
            <li>Quét mã QR đang hiển thị trên màn hình.</li>
            <li>Nhập lại mật khẩu tài khoản và mã OTP 6 chữ số mới nhất.</li>
            <li>Sau khi bật thành công, hệ thống thu hồi phiên hiện tại và yêu cầu đăng nhập lại.</li>
          </ol>
        </section>
      </div>
    </DashboardLayout>
  )
}
