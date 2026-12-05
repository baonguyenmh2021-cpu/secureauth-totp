interface LoadingSpinnerProps {
  label?: string
  fullScreen?: boolean
}

export function LoadingSpinner({ label = 'Đang tải dữ liệu...', fullScreen = false }: LoadingSpinnerProps) {
  return (
    <div className={`loading-state${fullScreen ? ' loading-state-full' : ''}`} role="status" aria-live="polite">
      <span className="loading-spinner" aria-hidden="true" />
      <span>{label}</span>
    </div>
  )
}
