import { Link } from 'react-router-dom'
import { ArrowLeft, ShieldAlert } from 'lucide-react'
import { useAuth } from '../../hooks/useAuth'

export default function NotFoundPage() {
  const { status } = useAuth()
  const destination = status === 'authenticated' ? '/dashboard' : '/login'

  return (
    <main className="not-found-page">
      <section className="not-found-card">
        <span className="not-found-icon"><ShieldAlert size={28} /></span>
        <p className="eyebrow">SECUREAUTH-TOTP</p>
        <h1>404</h1>
        <h2>Không tìm thấy trang</h2>
        <p>Đường dẫn bạn truy cập không tồn tại hoặc đã được thay đổi.</p>
        <Link className="btn btn-primary" to={destination}><ArrowLeft size={17} /> Quay lại hệ thống</Link>
      </section>
    </main>
  )
}
