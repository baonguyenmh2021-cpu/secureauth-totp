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
import type { ReplayResult } from '../../types/security.types'

interface ReplayProtectionChartProps {
  result: ReplayResult
}

export function ReplayProtectionChart({ result }: ReplayProtectionChartProps) {
  const labels = { sequential: 'Tuần tự', concurrent: 'Đồng thời' }
  const grouped = new Map<string, { scenario: string; accepted: number; rejected: number; attempts: number }>()
  for (const row of result.rows) {
    const current = grouped.get(row.case_id) ?? {
      scenario: labels[row.case_id], accepted: 0, rejected: 0, attempts: 0,
    }
    current.accepted += row.accepted
    current.rejected += row.rejected
    current.attempts += row.attempts
    grouped.set(row.case_id, current)
  }
  const data = [...grouped.values()]

  return (
    <div className="chart-frame">
      <ResponsiveContainer width="100%" height={260}>
        <BarChart data={data} margin={{ top: 12, right: 16, left: 0, bottom: 12 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="scenario" tick={{ fontSize: 11 }} />
          <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
          <Tooltip />
          <Legend />
          <Bar dataKey="accepted" name="Được chấp nhận" fill="#16a34a" radius={[5, 5, 0, 0]} />
          <Bar dataKey="rejected" name="Bị từ chối" fill="#dc2626" radius={[5, 5, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
      <p className="chart-caption">Tổng số lần thử của từng kịch bản được trả về trong artifact.</p>
    </div>
  )
}
