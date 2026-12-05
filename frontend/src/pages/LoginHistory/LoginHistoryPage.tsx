import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowLeft, RefreshCw, ShieldCheck, Clock3 } from 'lucide-react'
import { securityApi, type LoginHistoryItem } from '../../services/securityApi'
import '../../App.css'

function formatDate(value: string) {
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleString('vi-VN')
}

export default function LoginHistoryPage() {
  const navigate = useNavigate()
  const [items, setItems] = useState<LoginHistoryItem[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  async function loadHistory() {
    setLoading(true)
    setError('')

    try {
      const response = await securityApi.getLoginHistory(50, 0)
      setItems(response.data.items)
      setTotal(response.data.total)
    } catch {
      setError('Không thể tải lịch sử đăng nhập. Vui lòng thử lại.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadHistory()
  }, [])

  return (
    <main className="login-page">
      <section className="login-container">
        <div className="brand">
          <div className="brand-icon">
            <ShieldCheck size={34} />
          </div>
          <div className="brand-name">
            <h1>SecureAuth<span>-TOTP</span></h1>
            <p>ACCOUNT SECURITY</p>
          </div>
        </div>

        <div className="login-content">
          <div className="welcome-icon">
            <Clock3 size={25} />
          </div>

          <h2>Lịch sử đăng nhập</h2>
          <p className="login-description">
            Các sự kiện xác thực được ghi nhận cho tài khoản của bạn.
          </p>

          <div className="user-card">
            <p><strong>Tổng số sự kiện:</strong> {total}</p>

            {loading && <p>Đang tải dữ liệu...</p>}

            {error && (
              <p className="error-message" role="alert">{error}</p>
            )}

            {!loading && !error && items.length === 0 && (
              <p>Chưa có lịch sử đăng nhập.</p>
            )}

            {!loading && items.map((item) => (
              <article
                key={item.id}
                style={{
                  padding: '12px 0',
                  borderTop: '1px solid #e2e8f0',
                }}
              >
                <p>
                  <strong>{item.event}</strong> · {item.outcome}
                </p>
                <p>Địa chỉ IP: {item.ip_address || 'Không có dữ liệu'}</p>
                <p>{formatDate(item.created_at)}</p>
              </article>
            ))}
          </div>

          <button
            type="button"
            className="login-button"
            onClick={() => void loadHistory()}
            disabled={loading}
          >
            <RefreshCw size={17} />
            {loading ? 'Đang tải...' : 'Làm mới'}
          </button>

          <button
            type="button"
            className="back-button"
            onClick={() => navigate('/security')}
          >
            <ArrowLeft size={17} />
            Quay lại cài đặt bảo mật
          </button>
        </div>

        <footer className="login-footer">
          <p>SecureAuth-TOTP · Two-Factor Authentication</p>
          <span>© 2026 SecureAuth-TOTP</span>
        </footer>
      </section>
    </main>
  )
}
