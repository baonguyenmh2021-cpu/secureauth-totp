import { useEffect, useState } from 'react'
import { ArrowLeft, ArrowRight, RefreshCw } from 'lucide-react'
import { DashboardLayout } from '../../layouts/DashboardLayout'
import { SecurityEventTable } from '../../components/security/SecurityEventTable'
import { EmptyState } from '../../components/common/EmptyState'
import { ErrorMessage } from '../../components/common/ErrorMessage'
import { LoadingSpinner } from '../../components/common/LoadingSpinner'
import { securityApi } from '../../services/securityApi'
import { getApiErrorMessage } from '../../services/apiErrors'
import type { SecurityHistoryItem } from '../../types/security.types'

export default function LoginHistoryPage() {
  const [items, setItems] = useState<SecurityHistoryItem[]>([])
  const [nextCursor, setNextCursor] = useState<string | null>(null)
  const [cursor, setCursor] = useState<string | undefined>(undefined)
  const [previousCursors, setPreviousCursors] = useState<Array<string | undefined>>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const [refreshVersion, setRefreshVersion] = useState(0)

  useEffect(() => {
    let active = true

    async function loadHistory() {
      try {
        const response = await securityApi.getHistory(20, cursor)
        if (!active) return
        setItems(response.data.items)
        setNextCursor(response.data.next_cursor)
      } catch (loadError) {
        if (!active) return
        setItems([])
        setNextCursor(null)
        setError(getApiErrorMessage(loadError, 'Không thể tải lịch sử đăng nhập.'))
      } finally {
        if (active) setLoading(false)
      }
    }

    void loadHistory()
    return () => { active = false }
  }, [cursor, refreshVersion])

  function beginLoading() {
    setLoading(true)
    setError('')
  }

  function goNext() {
    if (!nextCursor) return
    beginLoading()
    setPreviousCursors((current) => [...current, cursor])
    setCursor(nextCursor)
    setRefreshVersion((version) => version + 1)
  }

  function goPrevious() {
    if (previousCursors.length === 0) return
    beginLoading()
    const previous = previousCursors[previousCursors.length - 1]
    setPreviousCursors((current) => current.slice(0, -1))
    setCursor(previous)
    setRefreshVersion((version) => version + 1)
  }

  function refreshFirstPage() {
    beginLoading()
    setPreviousCursors([])
    setCursor(undefined)
    setRefreshVersion((version) => version + 1)
  }

  return (
    <DashboardLayout title="Lịch sử đăng nhập" description="Các sự kiện xác thực được ghi nhận cho phiên và tài khoản hiện tại.">
      <section className="panel">
        <div className="panel-heading"><div><span className="eyebrow">SECURITY EVENTS</span><h2>Sự kiện gần đây</h2><p>Danh sách được phân trang bằng cursor do Backend cấp; không hiển thị IP hoặc định danh nội bộ.</p></div><button className="btn btn-secondary" type="button" onClick={refreshFirstPage} disabled={loading}><RefreshCw size={16} /> Làm mới</button></div>
        {loading ? <LoadingSpinner label="Đang tải lịch sử bảo mật..." /> : error ? <ErrorMessage message={error} /> : items.length === 0 ? <EmptyState title="Chưa có sự kiện đăng nhập" description="Khi có hoạt động xác thực, các sự kiện phù hợp sẽ xuất hiện tại đây." /> : <SecurityEventTable items={items} />}
        <div className="pagination-row">
          <span>Hiển thị {items.length} sự kiện trong trang hiện tại</span>
          <div className="pagination-actions">
            <button className="btn btn-secondary" type="button" onClick={goPrevious} disabled={loading || previousCursors.length === 0}><ArrowLeft size={16} /> Trang trước</button>
            <button className="btn btn-primary" type="button" onClick={goNext} disabled={loading || !nextCursor}>Trang tiếp <ArrowRight size={16} /></button>
          </div>
        </div>
      </section>
    </DashboardLayout>
  )
}
