import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { KeyRound, ShieldCheck } from 'lucide-react'
import { PasswordInput } from '../../components/auth/PasswordInput'
import { OTPInput } from '../../components/auth/OTPInput'
import { ConfirmDialog } from '../../components/common/ConfirmDialog'
import { ErrorMessage } from '../../components/common/ErrorMessage'
import { TwoFactorStatus } from '../../components/security/TwoFactorStatus'
import { DashboardLayout } from '../../layouts/DashboardLayout'
import { useAuth } from '../../hooks/useAuth'
import { getApiErrorMessage } from '../../services/apiErrors'
import { totpApi } from '../../services/totpApi'
import type { TotpStatus } from '../../types/totp.types'

export default function SecuritySettingsPage() {
  const navigate = useNavigate()
  const { refreshSession } = useAuth()
  const [status, setStatus] = useState<TotpStatus | null>(null)
  const [statusLoading, setStatusLoading] = useState(true)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [showDisableConfirm, setShowDisableConfirm] = useState(false)
  const [showDisableForm, setShowDisableForm] = useState(false)
  const [password, setPassword] = useState('')
  const [otp, setOtp] = useState('')
  const actionSubmittingRef = useRef(false)

  const [refreshVersion, setRefreshVersion] = useState(0)

  useEffect(() => {
    let active = true

    async function loadStatus() {
      try {
        const response = await totpApi.getStatus()
        if (!active) return
        setStatus(response.data)
      } catch (loadError) {
        if (!active) return
        setStatus(null)
        setError(getApiErrorMessage(loadError, 'Không thể tải trạng thái TOTP.'))
      } finally {
        if (active) setStatusLoading(false)
      }
    }

    void loadStatus()
    return () => { active = false }
  }, [refreshVersion])

  function refreshStatus() {
    setStatusLoading(true)
    setError('')
    setRefreshVersion((version) => version + 1)
  }

  async function handleDisable(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (actionSubmittingRef.current) return
    setError('')
    if (!/^[0-9]{6}$/.test(otp)) {
      setError('Mã OTP phải gồm đúng 6 chữ số.')
      return
    }

    actionSubmittingRef.current = true
    setLoading(true)
    try {
      await totpApi.disable(password, otp)
      setPassword('')
      setOtp('')
      setShowDisableForm(false)
      setShowDisableConfirm(false)
      // Backend revokes all sessions and clears this response cookie on success.
      await refreshSession()
      navigate('/login', { replace: true })
    } catch (disableError) {
      setError(getApiErrorMessage(disableError, 'Không thể tắt TOTP. Vui lòng kiểm tra mật khẩu và mã OTP.'))
    } finally {
      actionSubmittingRef.current = false
      setLoading(false)
    }
  }

  return (
    <DashboardLayout title="Cài đặt bảo mật" description="Quản lý trạng thái xác thực hai yếu tố của tài khoản.">
      <div className="content-grid content-grid-narrow">
        <section className="panel">
          <div className="panel-heading">
            <div><span className="eyebrow">ACCOUNT SECURITY</span><h2>Trạng thái TOTP</h2><p>Trạng thái được đọc trực tiếp từ Backend.</p></div>
            <span className="panel-heading-icon"><ShieldCheck size={22} /></span>
          </div>
          <TwoFactorStatus status={status} loading={statusLoading} />
          {error && <ErrorMessage message={error} />}
          <div className="panel-actions">
            <button className="btn btn-secondary" type="button" onClick={refreshStatus} disabled={statusLoading || loading}>Làm mới trạng thái</button>
            {status?.status === 'DISABLED' && (
              <button className="btn btn-primary" type="button" onClick={() => navigate('/security/setup')}>Thiết lập TOTP</button>
            )}
            {status?.status === 'PENDING' && (
              <button className="btn btn-primary" type="button" onClick={() => navigate('/security/setup')}>Xử lý thiết lập đang chờ</button>
            )}
            {status?.status === 'ENABLED' && !showDisableForm && (
              <button className="btn btn-danger" type="button" onClick={() => setShowDisableConfirm(true)}>Tắt TOTP</button>
            )}
          </div>
        </section>

        {status?.status === 'ENABLED' && showDisableForm && (
          <section className="panel">
            <div className="panel-heading"><div><span className="eyebrow">RE-AUTHENTICATION</span><h2>Xác minh trước khi tắt TOTP</h2><p>Nhập mật khẩu và mã OTP mới nhất từ ứng dụng Authenticator.</p></div><span className="panel-heading-icon"><KeyRound size={22} /></span></div>
            <form className="stack-form" onSubmit={(event) => void handleDisable(event)}>
              <PasswordInput id="disable-password" label="Mật khẩu tài khoản" value={password} onChange={setPassword} disabled={loading} />
              <OTPInput id="disable-otp" label="Mã OTP hiện tại" value={otp} onChange={setOtp} disabled={loading} />
              <div className="panel-actions">
                <button className="btn btn-secondary" type="button" onClick={() => { setShowDisableForm(false); setPassword(''); setOtp(''); setError('') }} disabled={loading}>Hủy</button>
                <button className="btn btn-danger" type="submit" disabled={loading || otp.length !== 6 || !password}>{loading ? 'Đang xác minh...' : 'Xác nhận tắt TOTP'}</button>
              </div>
            </form>
          </section>
        )}

        <section className="panel info-panel">
          <h2>Lưu ý bảo mật</h2>
          <ul>
            <li>Secret và mã QR chỉ được hiển thị trong quy trình thiết lập, không lưu trong trình duyệt.</li>
            <li>Khi bật hoặc tắt TOTP, Backend thu hồi các phiên đăng nhập hiện có theo chính sách.</li>
            <li>Sau khi thay đổi trạng thái, bạn cần đăng nhập lại để tạo phiên mới.</li>
          </ul>
        </section>
      </div>

      <ConfirmDialog
        open={showDisableConfirm}
        title="Tắt xác thực TOTP?"
        message="Thao tác này làm giảm mức bảo vệ tài khoản và Backend sẽ thu hồi các phiên đăng nhập hiện có. Bạn sẽ cần đăng nhập lại sau khi hoàn tất."
        confirmLabel="Tiếp tục"
        onCancel={() => setShowDisableConfirm(false)}
        onConfirm={() => { setShowDisableConfirm(false); setShowDisableForm(true); setError('') }}
      />
    </DashboardLayout>
  )
}
