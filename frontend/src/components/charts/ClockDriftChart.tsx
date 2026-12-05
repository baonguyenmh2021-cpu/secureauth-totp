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
import type { ClockDriftResult } from '../../types/security.types'

interface ClockDriftChartProps {
  result: ClockDriftResult
}

export function ClockDriftChart({ result }: ClockDriftChartProps) {
  const grouped = new Map<string, {
    label: string
    offset: number
    window: number
    accepted: number
    rejected: number
  }>()

  for (const row of result.rows) {
    const offset = row.client_time - row.server_time
    const key = `${row.window}:${offset}`
    const current = grouped.get(key) ?? {
      label: `W${row.window} · ${offset >= 0 ? '+' : ''}${offset}s`,
      offset,
      window: row.window,
      accepted: 0,
      rejected: 0,
    }
    if (row.accepted) current.accepted += 1
    else current.rejected += 1
    grouped.set(key, current)
  }

  const data = [...grouped.values()].sort((a, b) => a.window - b.window || a.offset - b.offset)

  return (
    <div className="chart-frame">
      <ResponsiveContainer width="100%" height={280}>
        <BarChart data={data} margin={{ top: 12, right: 16, left: 0, bottom: 30 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="label" interval={0} angle={-15} textAnchor="end" height={54} tick={{ fontSize: 10 }} />
          <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
          <Tooltip />
          <Legend />
          <Bar dataKey="accepted" name="Được chấp nhận" stackId="result" fill="#16a34a" />
          <Bar dataKey="rejected" name="Bị từ chối" stackId="result" fill="#dc2626" />
        </BarChart>
      </ResponsiveContainer>
      <p className="chart-caption">Độ lệch = thời gian Client − thời gian Server. Mỗi nhóm tách riêng cửa sổ xác thực W0, W1 hoặc W2 để không trộn các cấu hình khác nhau.</p>
    </div>
  )
}
