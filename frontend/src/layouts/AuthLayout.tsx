import type { ReactNode } from 'react'
import { ShieldCheck } from 'lucide-react'

interface AuthLayoutProps {
  title: string
  description: string
  icon?: ReactNode
  children: ReactNode
}

export function AuthLayout({ title, description, icon, children }: AuthLayoutProps) {
  return (
    <main className="auth-page">
      <div className="auth-decoration auth-decoration-one" />
      <div className="auth-decoration auth-decoration-two" />
      <section className="auth-card" aria-labelledby="auth-page-title">
        <header className="auth-brand">
          <span className="auth-brand-icon"><ShieldCheck size={28} /></span>
          <span>
            <strong>SecureAuth<span>-TOTP</span></strong>
            <small>SECURE YOUR DIGITAL IDENTITY</small>
          </span>
        </header>

        <div className="auth-card-content">
          {icon && <div className="auth-page-icon">{icon}</div>}
          <h1 id="auth-page-title">{title}</h1>
          <p className="auth-description">{description}</p>
          {children}
        </div>

        <footer className="auth-footer">
          <strong>SecureAuth-TOTP · Two-Factor Authentication</strong>
          <span>© 2026 SecureAuth-TOTP</span>
        </footer>
      </section>
    </main>
  )
}
