import { Link } from 'react-router-dom'
import { ArrowUpRight, Fingerprint, History, ShieldCheck, UserRound } from 'lucide-react'
import { DashboardLayout } from '../../layouts/DashboardLayout'
import { useAuth } from '../../hooks/useAuth'

export default function DashboardPage() {
  const { user } = useAuth()
  if (!user) return null

  return (
    <DashboardLayout title="Tổng quan" description="Theo dõi trạng thái tài khoản và các tính năng bảo mật.">
      <section className="welcome-panel">
        <div>
          <span className="eyebrow">WELCOME BACK</span>
          <h2>Xin chào, {user.username}</h2>
          <p>Quản lý xác thực hai yếu tố và theo dõi hoạt động bảo mật của tài khoản tại đây.</p>
        </div>
        <span className="welcome-shield"><ShieldCheck size={34} /></span>
      </section>

      <section className="summary-grid" aria-label="Thông tin tài khoản">
        <article className="summary-card">
          <span className="summary-icon"><UserRound size={19} /></span>
          <span className="summary-label">Tài khoản</span>
          <strong>{user.username}</strong>
          <small>{user.email}</small>
        </article>
        <article className="summary-card">
          <span className="summary-icon"><ShieldCheck size={19} /></span>
          <span className="summary-label">Xác thực hai yếu tố</span>
          <strong>{user.two_factor_enabled ? 'Đã bật' : 'Chưa bật'}</strong>
          <small>{user.two_factor_enabled ? 'TOTP đang được yêu cầu khi đăng nhập' : 'Nên thiết lập TOTP để tăng bảo vệ'}</small>
        </article>
        <article className="summary-card">
          <span className="summary-icon"><Fingerprint size={19} /></span>
          <span className="summary-label">Cấp xác thực phiên</span>
          <strong>{user.auth_level}</strong>
          <small>Vai trò: {user.role}</small>
        </article>
      </section>

      <section className="section-block">
        <div className="section-title-row"><div><h2>Truy cập nhanh</h2><p>Các khu vực quản lý bảo mật chính.</p></div></div>
        <div className="quick-link-grid">
          <Link className="quick-link-card" to="/security">
            <span className="quick-link-icon"><ShieldCheck size={20} /></span>
            <span><strong>Cài đặt bảo mật</strong><small>Thiết lập, kiểm tra hoặc tắt TOTP.</small></span>
            <ArrowUpRight size={18} />
          </Link>
          <Link className="quick-link-card" to="/security/login-history">
            <span className="quick-link-icon"><History size={20} /></span>
            <span><strong>Lịch sử đăng nhập</strong><small>Xem sự kiện bảo mật của tài khoản.</small></span>
            <ArrowUpRight size={18} />
          </Link>
          <Link className="quick-link-card" to="/security/lab">
            <span className="quick-link-icon"><Fingerprint size={20} /></span>
            <span><strong>Security Lab</strong><small>Xem kết quả thí nghiệm bảo mật.</small></span>
            <ArrowUpRight size={18} />
          </Link>
        </div>
      </section>
    </DashboardLayout>
  )
}
