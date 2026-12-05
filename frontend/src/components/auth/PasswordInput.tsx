import { useState } from 'react'
import { Eye, EyeOff, LockKeyhole } from 'lucide-react'

interface PasswordInputProps {
  id: string
  label: string
  value: string
  onChange: (value: string) => void
  placeholder?: string
  autoComplete?: string
  minLength?: number
  maxLength?: number
  required?: boolean
  disabled?: boolean
  hint?: string
}

export function PasswordInput({
  id,
  label,
  value,
  onChange,
  placeholder = 'Nhập mật khẩu',
  autoComplete = 'current-password',
  minLength,
  maxLength,
  required = true,
  disabled = false,
  hint,
}: PasswordInputProps) {
  const [visible, setVisible] = useState(false)

  return (
    <div className="form-field">
      <label htmlFor={id}>{label}</label>
      <div className="input-shell">
        <LockKeyhole size={17} aria-hidden="true" />
        <input
          id={id}
          type={visible ? 'text' : 'password'}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          placeholder={placeholder}
          autoComplete={autoComplete}
          minLength={minLength}
          maxLength={maxLength}
          required={required}
          disabled={disabled}
        />
        <button
          className="input-action"
          type="button"
          onClick={() => setVisible((current) => !current)}
          aria-label={visible ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
          aria-pressed={visible}
          disabled={disabled}
        >
          {visible ? <EyeOff size={17} /> : <Eye size={17} />}
        </button>
      </div>
      {hint && <small className="field-hint">{hint}</small>}
    </div>
  )
}
