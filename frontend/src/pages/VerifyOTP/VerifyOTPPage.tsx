import { useEffect, useRef, useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { Smartphone } from 'lucide-react'
import { OTPInput } from '../../components/auth/OTPInput'
import { ErrorMessage } from '../../components/common/ErrorMessage'
import { AuthLayout } from '../../layouts/AuthLayout'
import { useAuth } from '../../hooks/useAuth'
import { useCountdown } from '../../hooks/useCountdown'
import {
  getApiErrorMessage,
  getRetryAfterSeconds,
  isRateLimitedError,
} from '../../services/apiErrors'

interface ScopedValue {
  challengeId: string
  value: string
}

interface RateLimitLock {
  challengeId: string
  expiresAt: number
  initialSeconds: number
}

export default function VerifyOTPPage() {
  const navigate = useNavigate()
  const { status, challenge, verifyOTP, clearChallenge } = useAuth()
  const [otpEntry, setOtpEntry] = useState<ScopedValue | null>(null)
  const [loading, setLoading] = useState(false)
  const submittingRef = useRef(false)
  const otpInputRef = useRef<HTMLInputElement | null>(null)
  const focusInputOnEnableRef = useRef(false)
  const wasLockedRef = useRef(false)
  const [errorState, setErrorState] = useState<ScopedValue | null>(null)
  const [lockState, setLockState] = useState<RateLimitLock | null>(null)

  const challengeId = challenge?.challengeId ?? null
  const activeLockState =
    challengeId !== null && lockState?.challengeId === challengeId ? lockState : null
  const remaining = useCountdown(challenge?.expiresAt ?? null)
  const lockCountdown = useCountdown(activeLockState?.expiresAt ?? null)

  const challengeRemaining =
    challenge === null ? null : (remaining ?? challenge.expiresIn)
  const isExpired = challenge !== null && challengeRemaining === 0
  const lockRemaining =
    activeLockState === null ? null : (lockCountdown ?? activeLockState.initialSeconds)
  const isLocked = !isExpired && lockRemaining !== null && lockRemaining > 0
  const isInputDisabled = loading || isLocked || isExpired

  const otp =
    !isExpired && challengeId !== null && otpEntry?.challengeId === challengeId
      ? otpEntry.value
      : ''
  const error =
    !isExpired && !isLocked && challengeId !== null && errorState?.challengeId === challengeId
      ? errorState.value
      : ''
  const isSubmitDisabled = isInputDisabled || !/^[0-9]{6}$/.test(otp)

  useEffect(() => {
    const unlockedFromLock = wasLockedRef.current && !isLocked
    wasLockedRef.current = isLocked

    if (isExpired || isInputDisabled) {
      focusInputOnEnableRef.current = false
      return
    }

    if (unlockedFromLock || focusInputOnEnableRef.current) {
      focusInputOnEnableRef.current = false
      otpInputRef.current?.focus()
    }
  }, [isLocked, isExpired, isInputDisabled])

  if (status === 'authenticated') return <Navigate to="/dashboard" replace />
  if (status !== 'otp_required' || !challenge) return <Navigate to="/login" replace />

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!challenge || submittingRef.current || isLocked || isExpired) return
    setErrorState(null)
    if (!/^[0-9]{6}$/.test(otp)) {
      setErrorState({ challengeId: challenge.challengeId, value: 'Mã OTP phải gồm đúng 6 chữ số.' })
      return
    }
    if (Date.now() >= challenge.expiresAt) {
      setOtpEntry(null)
      return
    }

    submittingRef.current = true
    setLoading(true)
    try {
      await verifyOTP(otp)
      navigate('/dashboard', { replace: true })
    } catch (submitError) {
      const code = (submitError as { response?: { data?: { code?: string } } })?.response?.data?.code
      setOtpEntry(null)

      if (code === 'INVALID_CHALLENGE') {
        const message = getApiErrorMessage(submitError, 'Yêu cầu xác thực không hợp lệ hoặc đã hết hạn.')
        navigate('/login', { replace: true, state: { message } })
        return
      }

      if (isRateLimitedError(submitError)) {
        const retryAfter = getRetryAfterSeconds(submitError)
        if (retryAfter !== null) {
          focusInputOnEnableRef.current = false
          setErrorState(null)
          setLockState({
            challengeId: challenge.challengeId,
            expiresAt: Date.now() + retryAfter * 1000,
            initialSeconds: retryAfter,
          })
        } else {
          setErrorState({
            challengeId: challenge.challengeId,
            value: getApiErrorMessage(submitError, 'Quá nhiều lần thử. Vui lòng thử lại sau.'),
          })
        }
        return
      }

      if (code === 'INVALID_OTP') {
        focusInputOnEnableRef.current = true
        setErrorState({ challengeId: challenge.challengeId, value: 'Mã OTP chưa đúng' })
        return
      }

      focusInputOnEnableRef.current = true
      setErrorState({
        challengeId: challenge.challengeId,
        value: getApiErrorMessage(submitError, 'Xác thực OTP không thành công.'),
      })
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
      <form className="auth-form" onSubmit={(event) => void handleSubmit(event)}>
        <div className="otp-field-group">
          <OTPInput
            id="login-otp"
            label="Mã xác thực OTP"
            value={otp}
            onChange={(value) => {
              setOtpEntry({ challengeId: challenge.challengeId, value })
              setErrorState(null)
            }}
            disabled={isInputDisabled}
            inputRef={otpInputRef}
            describedBy={isLocked ? 'login-otp-lock' : undefined}
          />
          {isLocked && lockRemaining !== null && (
            <div className="otp-lock-notice" id="login-otp-lock" role="alert" aria-live="polite">
              <p>
                Bạn có thể nhập lại sau <strong>{lockRemaining} giây</strong>.
              </p>
              <small className="countdown-help">
                Dòng này cho biết thời gian khóa còn lại trước khi bạn được phép nhập lại mã OTP.
              </small>
            </div>
          )}
        </div>

        {isExpired ? (
          <div className="warning-panel" role="alert">
            <strong>Yêu cầu xác thực đã hết hạn. Vui lòng đăng nhập lại.</strong>
            <p>Thời hạn của yêu cầu đăng nhập hiện tại đã kết thúc. Hãy quay lại đăng nhập để nhận yêu cầu mới.</p>
          </div>
        ) : (
          <div className="countdown-note">
            <span>
              Yêu cầu xác thực còn hiệu lực trong <strong>{challengeRemaining} giây</strong>
            </span>
            <small className="countdown-help">
              Đồng hồ này cho biết thời hạn của yêu cầu đăng nhập hiện tại trước khi hết hiệu lực.
            </small>
          </div>
        )}

        {error && <ErrorMessage message={error} />}

        <button className="btn btn-primary btn-block" type="submit" disabled={isSubmitDisabled}>
          {loading ? 'Đang xác thực...' : 'Xác nhận OTP'}
        </button>

        {isExpired ? (
          <button className="btn btn-primary btn-block" type="button" onClick={returnToLogin} disabled={loading}>
            Quay lại đăng nhập
          </button>
        ) : (
          <button className="btn btn-ghost btn-block" type="button" onClick={returnToLogin} disabled={loading}>
            Hủy và quay lại đăng nhập
          </button>
        )}
      </form>
    </AuthLayout>
  )
}
