import { useRef, useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { Smartphone } from 'lucide-react'
import { OTPInput } from '../../components/auth/OTPInput'
import { ErrorMessage } from '../../components/common/ErrorMessage'
import { AuthLayout } from '../../layouts/AuthLayout'
import { useAuth } from '../../hooks/useAuth'
import { useCountdown } from '../../hooks/useCountdown'
import { getApiErrorMessage } from '../../services/apiErrors'

export default function VerifyOTPPage() {
  const navigate = useNavigate()
  const { status, challenge, verifyOTP, clearChallenge } = useAuth()
  const [otp, setOtp] = useState('')
  const [loading, setLoading] = useState(false)
  const submittingRef = useRef(false)
  const [error, setError] = useState('')
  const remaining = useCountdown(challenge?.expiresAt ?? null)

  if (status === 'authenticated') return <Navigate to="/dashboard" replace />
  if (status !== 'otp_required' || !challenge) return <Navigate to="/login" replace />

  const expiresAt = challenge.expiresAt

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submittingRef.current) return
    setError('')
    if (!/^[0-9]{6}$/.test(otp)) {
      setError('Mã OTP phải gồm đúng 6 chữ số.')
      return
    }
    if (remaining === 0 || Date.now() >= expiresAt) {
      setError('Yêu cầu xác thực đã hết thời gian. Vui lòng đăng nhập lại.')
      return
    }

    submittingRef.current = true
    setLoading(true)
    try {
      await verifyOTP(otp)
      navigate('/dashboard', { replace: true })
    } catch (submitError) {
      const code = (submitError as { response?: { data?: { code?: string } } })?.response?.data?.code
      const message = getApiErrorMessage(submitError, 'Xác thực OTP không thành công.')
      setError(message)
      setOtp('')
      if (code === 'INVALID_CHALLENGE') {
        navigate('/login', { replace: true, state: { message } })
      }
    } finally {
      submittingRef.current = false
      setLoading(false)
    }
  }

  function returnToLogin() {
    clearChallenge()
    navigate('/login', { replace: true })
  }

  return (
    <AuthLayout
      title="Xác thực hai yếu tố"
      description="Nhập mã gồm 6 chữ số đang hiển thị trong ứng dụng Authenticator."
      icon={<Smartphone size={24} />}
    >
      {remaining === 0 ? (
        <div className="warning-panel">
          <strong>Yêu cầu OTP đã hết hạn</strong>
          <p>Challenge chỉ được giữ trong bộ nhớ phiên hiện tại. Hãy đăng nhập lại để nhận yêu cầu mới.</p>
          <button className="btn btn-primary btn-block" type="button" onClick={returnToLogin}>Quay lại đăng nhập</button>
        </div>
      ) : (
        <form className="auth-form" onSubmit={(event) => void handleSubmit(event)}>
          <OTPInput id="login-otp" label="Mã xác thực OTP" value={otp} onChange={(value) => { setOtp(value); setError('') }} disabled={loading} />
          <p className="countdown-note">Thời gian còn lại: <strong>{remaining ?? challenge.expiresIn} giây</strong></p>
          {error && <ErrorMessage message={error} />}
          <button className="btn btn-primary btn-block" type="submit" disabled={loading || otp.length !== 6}>
            {loading ? 'Đang xác thực...' : 'Xác nhận OTP'}
          </button>
          <button className="btn btn-ghost btn-block" type="button" onClick={returnToLogin} disabled={loading}>Hủy và quay lại đăng nhập</button>
        </form>
      )}
    </AuthLayout>
  )
}
