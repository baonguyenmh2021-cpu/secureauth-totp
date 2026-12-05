import { Link, Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { LoadingSpinner } from '../components/common/LoadingSpinner'

export default function ProtectedRoute() {
  const { status, authError, refreshSession } = useAuth()
  const location = useLocation()

  if (status === 'loading') {
    return <LoadingSpinner label="Đang kiểm tra phiên đăng nhập..." fullScreen />
  }

  if (status === 'error') {
    return (
      <main className="route-recovery">
        <section className="route-recovery-card">
          <h1>Chưa thể xác minh phiên đăng nhập</h1>
          <p>Hệ thống không xác nhận được trạng thái phiên. Trang được bảo vệ sẽ không hiển thị cho đến khi kiểm tra thành công.</p>
          <ErrorMessage message={authError ?? 'Dịch vụ xác thực tạm thời không khả dụng.'} />
          <button className="btn btn-primary" type="button" onClick={() => void refreshSession()}>
            Thử kiểm tra lại
          </button>
          <Link className="text-link" to="/login">Chuyển đến đăng nhập</Link>
        </section>
      </main>
    )
  }

  if (status !== 'authenticated') {
    return <Navigate to="/login" replace state={{ from: location }} />
  }

  return <Outlet />
}
