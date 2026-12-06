import { useEffect, useState } from 'react'
import { Activity, Clock3, Gauge, RefreshCw, ShieldCheck } from 'lucide-react'
import { DashboardLayout } from '../../layouts/DashboardLayout'
import { LoginActivityChart } from '../../components/charts/LoginActivityChart'
import { RateLimitChart } from '../../components/charts/RateLimitChart'
import { ClockDriftChart } from '../../components/charts/ClockDriftChart'
import { ReplayProtectionChart } from '../../components/charts/ReplayProtectionChart'
import { EmptyState } from '../../components/common/EmptyState'
import { ErrorMessage } from '../../components/common/ErrorMessage'
import { LoadingSpinner } from '../../components/common/LoadingSpinner'
import { securityApi } from '../../services/securityApi'
import { getApiErrorMessage, isLabResultMissing } from '../../services/apiErrors'
import type {
  ClockDriftResult,
  RateLimitResult,
  ReplayResult,
  SecurityStatistics,
} from '../../types/security.types'

function formatTimestamp(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : new Intl.DateTimeFormat('vi-VN', { dateStyle: 'medium', timeStyle: 'medium', timeZone: 'UTC' }).format(date) + ' UTC'
}

function ResultProvenance({ result }: { result: RateLimitResult | ClockDriftResult | ReplayResult }) {
  return (
    <div className="provenance-row">
      <span className={`source-pill source-${result.source}`}>{result.source === 'measured' ? 'Measured' : 'Simulation'}</span>
      <span>Run: <strong>{result.run_id}</strong></span>
      <span>Component: <strong>{result.component}</strong></span>
      <span>Commit: <code>{result.commit.slice(0, 10)}</code></span>
      <span>Thời điểm: <strong>{formatTimestamp(result.measured_at)}</strong></span>
      {result.dirty && <span className="dirty-pill">Working tree có thay đổi</span>}
    </div>
  )
}

export default function SecurityLabPage() {
  const [statistics, setStatistics] = useState<SecurityStatistics | null>(null)
  const [rateLimit, setRateLimit] = useState<RateLimitResult | null>(null)
  const [clockDrift, setClockDrift] = useState<ClockDriftResult | null>(null)
  const [replay, setReplay] = useState<ReplayResult | null>(null)
  const [loading, setLoading] = useState(true)
  const [errors, setErrors] = useState<string[]>([])

  const [refreshVersion, setRefreshVersion] = useState(0)

  useEffect(() => {
    let active = true

    async function loadData() {
      const [statsResult, rateResult, driftResult, replayResult] = await Promise.allSettled([
        securityApi.getStatistics(),
        securityApi.getRateLimitResult(),
        securityApi.getClockDriftResult(),
        securityApi.getReplayResult(),
      ])

      if (!active) return

      const nextErrors: string[] = []
      if (statsResult.status === 'fulfilled') setStatistics(statsResult.value.data)
      else { setStatistics(null); nextErrors.push(`Thống kê tài khoản: ${getApiErrorMessage(statsResult.reason)}`) }

      if (rateResult.status === 'fulfilled') setRateLimit(rateResult.value.data)
      else if (isLabResultMissing(rateResult.reason)) setRateLimit(null)
      else { setRateLimit(null); nextErrors.push(`Rate Limit: ${getApiErrorMessage(rateResult.reason)}`) }

      if (driftResult.status === 'fulfilled') setClockDrift(driftResult.value.data)
      else if (isLabResultMissing(driftResult.reason)) setClockDrift(null)
      else { setClockDrift(null); nextErrors.push(`Clock Drift: ${getApiErrorMessage(driftResult.reason)}`) }

      if (replayResult.status === 'fulfilled') setReplay(replayResult.value.data)
      else if (isLabResultMissing(replayResult.reason)) setReplay(null)
      else { setReplay(null); nextErrors.push(`Replay Protection: ${getApiErrorMessage(replayResult.reason)}`) }

      setErrors(nextErrors)
      setLoading(false)
    }

    void loadData()
    return () => { active = false }
  }, [refreshVersion])

  function refreshData() {
    setLoading(true)
    setErrors([])
    setRefreshVersion((version) => version + 1)
  }

  return (
    <DashboardLayout title="Security Lab & Charts" description="Theo dõi thống kê tài khoản và xem kết quả thí nghiệm bảo mật đã được Backend công bố.">
      <section className="lab-intro panel">
        <div className="lab-intro-icon"><Activity size={25} /></div>
        <div><h2>Security observability</h2><p>Trang này chỉ đọc dữ liệu. Frontend không chạy thí nghiệm, không tự tạo số liệu và không thay thế các cơ chế phòng thủ của Backend.</p></div>
        <button className="btn btn-secondary" type="button" onClick={refreshData} disabled={loading}><RefreshCw size={16} /> Làm mới</button>
      </section>

      {loading && <LoadingSpinner label="Đang tải dữ liệu Security Lab..." />}
      {!loading && errors.length > 0 && <div className="error-list">{errors.map((message) => <ErrorMessage key={message} message={message} />)}</div>}

      {!loading && (
        <>
          <section className="panel">
            <div className="panel-heading"><div><span className="eyebrow">ACCOUNT METRICS</span><h2>Thống kê bảo mật tài khoản</h2><p>Số liệu 7 ngày gần nhất, giới hạn theo tài khoản hiện tại.</p></div><span className="panel-heading-icon"><ShieldCheck size={22} /></span></div>
            {statistics ? <LoginActivityChart statistics={statistics} /> : <EmptyState title="Chưa tải được thống kê" description="Kiểm tra phiên đăng nhập và kết nối Backend rồi thử lại." />}
          </section>

          <section className="lab-section-grid">
            <article className="panel lab-panel">
              <div className="panel-heading"><div><span className="eyebrow">EXPERIMENT 01</span><h2><Gauge size={19} /> Rate Limiting</h2><p>So sánh kết quả trước và sau phòng thủ.</p></div></div>
              {rateLimit ? <><ResultProvenance result={rateLimit} /><RateLimitChart result={rateLimit} /></> : <EmptyState title="Chưa có kết quả Rate Limit" description="Backend chưa có artifact hợp lệ cho kịch bản này. Không có dữ liệu minh họa được tự tạo." />}
            </article>

            <article className="panel lab-panel">
              <div className="panel-heading"><div><span className="eyebrow">EXPERIMENT 02</span><h2><Clock3 size={19} /> Clock Drift</h2><p>Ảnh hưởng của độ lệch đồng hồ Client và Server.</p></div></div>
              {clockDrift ? <><ResultProvenance result={clockDrift} /><ClockDriftChart result={clockDrift} /></> : <EmptyState title="Chưa có kết quả Clock Drift" description="Backend chưa có artifact hợp lệ cho kịch bản này." />}
            </article>

            <article className="panel lab-panel">
              <div className="panel-heading"><div><span className="eyebrow">EXPERIMENT 03</span><h2><ShieldCheck size={19} /> Replay Protection</h2><p>So sánh thử nghiệm replay tuần tự và đồng thời.</p></div></div>
              {replay ? <><ResultProvenance result={replay} /><ReplayProtectionChart result={replay} /></> : <EmptyState title="Chưa có kết quả Replay" description="Backend chưa có artifact hợp lệ cho kịch bản này." />}
            </article>
          </section>
        </>
      )}
    </DashboardLayout>
  )
}
