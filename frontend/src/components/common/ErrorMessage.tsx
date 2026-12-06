interface ErrorMessageProps {
  message: string
  title?: string
}

export function ErrorMessage({ message, title }: ErrorMessageProps) {
  return (
    <div className="alert alert-error" role="alert">
      {title && <strong>{title}</strong>}
      <span>{message}</span>
    </div>
  )
}
