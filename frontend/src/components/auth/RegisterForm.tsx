import { useState, type FormEvent } from 'react'
import { ArrowRight, Mail, UserRound } from 'lucide-react'
import type { RegisterRequest } from '../../types/auth.types'
import { PasswordInput } from './PasswordInput'
import { ErrorMessage } from '../common/ErrorMessage'

interface RegisterFormProps {
  onSubmit: (data: RegisterRequest) => Promise<void>
  loading: boolean
  error: string
}

export function RegisterForm({ onSubmit, loading, error }: RegisterFormProps) {
  const [username, setUsername] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [validationError, setValidationError] = useState('')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setValidationError('')

    const normalizedUsername = username.trim()
    const normalizedEmail = email.trim()

    if (!/^[A-Za-z0-9_]{3,50}$/.test(normalizedUsername)) {
      setValidationError('Tên đăng nhập phải gồm 3–50 ký tự ASCII: chữ, số hoặc dấu gạch dưới.')
      return
    }

    if (normalizedEmail.length > 254) {
      setValidationError('Email không được vượt quá 254 ký tự.')
      return
    }

    const passwordLength = Array.from(password).length
    if (passwordLength < 15 || passwordLength > 128) {
      setValidationError('Mật khẩu phải có từ 15 đến 128 ký tự.')
      return
    }

    await onSubmit({ username: normalizedUsername, email: normalizedEmail, password })
  }

  return (
    <form className="auth-form" onSubmit={(event) => void handleSubmit(event)}>
      <div className="form-field">
        <label htmlFor="register-username">Tên đăng nhập</label>
        <div className="input-shell">
          <UserRound size={17} aria-hidden="true" />
          <input
            id="register-username"
            type="text"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            placeholder="Ví dụ: student_01"
            autoComplete="username"
            minLength={3}
            maxLength={50}
            required
            disabled={loading}
          />
        </div>
      </div>

      <div className="form-field">
        <label htmlFor="register-email">Email</label>
        <div className="input-shell">
          <Mail size={17} aria-hidden="true" />
          <input
            id="register-email"
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="example@email.com"
            autoComplete="email"
            maxLength={254}
            required
            disabled={loading}
          />
        </div>
      </div>

      <PasswordInput
        id="register-password"
        label="Mật khẩu"
        value={password}
        onChange={setPassword}
        autoComplete="new-password"
        minLength={15}
        hint="15–128 ký tự. Mật khẩu được giữ nguyên, không tự động cắt khoảng trắng."
        disabled={loading}
      />

      {validationError && <ErrorMessage message={validationError} />}
      {error && <ErrorMessage message={error} />}

      <button className="btn btn-primary btn-block" type="submit" disabled={loading}>
        {loading ? 'Đang tạo tài khoản...' : 'Đăng ký'}
        {!loading && <ArrowRight size={18} />}
      </button>
    </form>
  )
}
