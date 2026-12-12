import { useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { UserRoundPlus } from 'lucide-react'
import { RegisterForm } from '../../components/auth/RegisterForm'
import { AuthLayout } from '../../layouts/AuthLayout'
import { useAuth } from '../../hooks/useAuth'
import { getApiErrorMessage } from '../../services/apiErrors'
import type { RegisterRequest } from '../../types/auth.types'

export default function RegisterPage() {
  const navigate = useNavigate()
  const { register } = useAuth()
  const [loading, setLoading] = useState(false)
  const submittingRef = useRef(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState(false)

  async function handleSubmit(data: RegisterRequest) {
    if (submittingRef.current) return
    submittingRef.current = true
    setLoading(true)
    setError('')
    setSuccess(false)
    try {
      await register(data)
      setSuccess(true)
    } catch (submitError) {
      setError(getApiErrorMessage(submitError, 'Không thể tạo tài khoản. Vui lòng thử lại.'))
    } finally {
      submittingRef.current = false
      setLoading(false)
    }
  }

  return (
    <AuthLayout
      title="Tạo tài khoản"
      description="Đăng ký tài khoản SecureAuth-TOTP để bắt đầu bảo vệ danh tính số."
      icon={<UserRoundPlus size={24} />}
    >
      {success ? (
        <div className="success-panel" role="status">
          <strong>Đăng ký thành công</strong>
          <p>Tài khoản đã được tạo. Bạn có thể đăng nhập bằng tên đăng nhập và mật khẩu vừa đăng ký.</p>
          <button className="btn btn-primary btn-block" type="button" onClick={() => navigate('/login', { replace: true })}>Đi đến đăng nhập</button>
        </div>
      ) : (
        <RegisterForm onSubmit={handleSubmit} loading={loading} error={error} />
      )}
      <p className="auth-switch">Đã có tài khoản? <Link to="/login">Đăng nhập</Link></p>
    </AuthLayout>
  )
}
