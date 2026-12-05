import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { RateLimitResult } from '../../types/security.types'

interface RateLimitChartProps {
  result: RateLimitResult
}

export function RateLimitChart({ result }: RateLimitChartProps) {
  const data = [
    { metric: 'Tổng yêu cầu', before: result.before.total, after: result.after.total },
    { metric: 'Được kiểm tra', before: result.before.checked, after: result.after.checked },
    { metric: 'Bị chặn', before: result.before.blocked, after: result.after.blocked },
    { metric: 'Được chấp nhận', before: result.before.accepted, after: result.after.accepted },
  ]

  return (
    <div className="chart-frame">
      <ResponsiveContainer width="100%" height={280}>
        <BarChart data={data} margin={{ top: 12, right: 16, left: 0, bottom: 12 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="metric" tick={{ fontSize: 11 }} />
          <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
          <Tooltip />
          <Legend />
          <Bar dataKey="before" name="Trước phòng thủ" fill="#94a3b8" radius={[5, 5, 0, 0]} />
          <Bar dataKey="after" name="Sau phòng thủ" fill="#2563eb" radius={[5, 5, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
      <div className="metric-highlight">
        <span>Độ trễ p95</span>
        <strong>{result.p95_ms === null ? 'Chưa đo' : `${result.p95_ms.toFixed(2)} ms`}</strong>
      </div>
      <p className="chart-caption">So sánh hai tập kết quả trong cùng run; không suy diễn số liệu ngoài artifact.</p>
    </div>
  )
}
