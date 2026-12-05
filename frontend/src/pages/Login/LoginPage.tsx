import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { LockKeyhole, ShieldCheck } from 'lucide-react'
import { LoginForm } from '../../components/auth/LoginForm'
import { AuthLayout } from '../../layouts/AuthLayout'
import { useAuth } from '../../hooks/useAuth'
import { getApiErrorMessage } from '../../services/apiErrors'
import type { LoginRequest } from '../../types/auth.types'

export default function LoginPage() {
  const navigate = useNavigate()
  const { login, status, authError } = useAuth()
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  if (status === 'authenticated') return <Navigate to="/dashboard" replace />

  async function handleSubmit(data: LoginRequest) {
    setLoading(true)
    setError('')
    try {
      const result = await login(data)
      navigate(result.status === 'OTP_REQUIRED' ? '/verify-otp' : '/dashboard', { replace: true })
    } catch (submitError) {
      setError(getApiErrorMessage(submitError, 'Đăng nhập không thành công. Vui lòng thử lại.'))
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthLayout
      title="Chào mừng trở lại"
      description="Đăng nhập để tiếp tục đến không gian bảo mật của bạn."
      icon={<LockKeyhole size={24} />}
    >
      <LoginForm onSubmit={handleSubmit} loading={loading} error={error || authError || ''} />
      <div className="auth-security-note"><ShieldCheck size={16} /> Xác thực hai yếu tố bảo vệ tài khoản của bạn.</div>
      <p className="auth-switch">Chưa có tài khoản? <Link to="/register">Tạo tài khoản</Link></p>
    </AuthLayout>
  )
}
