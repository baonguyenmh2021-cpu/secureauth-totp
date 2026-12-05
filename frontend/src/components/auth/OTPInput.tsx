interface OTPInputProps {
  id: string
  label: string
  value: string
  onChange: (value: string) => void
  disabled?: boolean
  hint?: string
}

export function OTPInput({ id, label, value, onChange, disabled = false, hint }: OTPInputProps) {
  return (
    <div className="form-field">
      <label htmlFor={id}>{label}</label>
      <input
        className="form-control otp-control"
        id={id}
        type="text"
        inputMode="numeric"
        autoComplete="one-time-code"
        pattern="[0-9]{6}"
        maxLength={6}
        value={value}
        onChange={(event) => onChange(event.target.value.replace(/[^0-9]/g, '').slice(0, 6))}
        placeholder="000000"
        required
        disabled={disabled}
        aria-describedby={hint ? `${id}-hint` : undefined}
      />
      {hint && <small className="field-hint" id={`${id}-hint`}>{hint}</small>}
    </div>
  )
}
