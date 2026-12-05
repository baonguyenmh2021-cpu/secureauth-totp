import { useState, type FormEvent } from 'react'
import { ArrowRight, UserRound } from 'lucide-react'
import type { LoginRequest } from '../../types/auth.types'
import { PasswordInput } from './PasswordInput'
import { ErrorMessage } from '../common/ErrorMessage'

interface LoginFormProps {
  onSubmit: (data: LoginRequest) => Promise<void>
  loading: boolean
  error: string
}

export function LoginForm({ onSubmit, loading, error }: LoginFormProps) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    await onSubmit({ username: username.trim(), password })
  }

  return (
    <form className="auth-form" onSubmit={(event) => void handleSubmit(event)}>
      <div className="form-field">
        <label htmlFor="login-username">Tên đăng nhập</label>
        <div className="input-shell">
          <UserRound size={17} aria-hidden="true" />
          <input
            id="login-username"
            type="text"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            placeholder="Nhập tên đăng nhập"
            autoComplete="username"
            maxLength={50}
            required
            disabled={loading}
          />
        </div>
      </div>

      <PasswordInput
        id="login-password"
        label="Mật khẩu"
        value={password}
        onChange={setPassword}
        disabled={loading}
      />

      {error && <ErrorMessage message={error} />}

      <button className="btn btn-primary btn-block" type="submit" disabled={loading || !username.trim() || !password}>
        {loading ? 'Đang đăng nhập...' : 'Đăng nhập'}
        {!loading && <ArrowRight size={18} />}
      </button>
    </form>
  )
}
