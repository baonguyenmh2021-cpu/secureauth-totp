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
  const offsets = [...new Set(result.rows.map(row => row.client_time - row.server_time))].sort((a, b) => a - b)
  const windows = [...new Set(result.rows.map(row => row.window))].sort((a, b) => a - b)
  const cells = new Map<string, { accepted: number; total: number }>()
  const byWindow = new Map<number, { accepted: number; rejected: number; total: number }>()

  for (const row of result.rows) {
    const key = `${row.window}:${row.client_time - row.server_time}`
    const cell = cells.get(key) ?? { accepted: 0, total: 0 }
    cell.total += 1
    if (row.accepted) cell.accepted += 1
    cells.set(key, cell)

    const winSummary = byWindow.get(row.window) ?? { accepted: 0, rejected: 0, total: 0 }
    winSummary.total += 1
    if (row.accepted) winSummary.accepted += 1
    else winSummary.rejected += 1
    byWindow.set(row.window, winSummary)
  }

  const comparisonData = windows.map((window) => {
    const summary = byWindow.get(window) ?? { accepted: 0, rejected: 0, total: 0 }
    const rate = summary.total > 0 ? Math.round((summary.accepted / summary.total) * 1000) / 10 : 0
    return {
      window: `W${window}`,
      accepted: summary.accepted,
      rejected: summary.rejected,
      total: summary.total,
      rate,
    }
  })

  return (
    <div className="chart-frame">
      <div style={{ overflowX: 'auto', padding: '12px 0' }}>
        <table aria-label="Kết quả Clock Drift theo cửa sổ và độ lệch" style={{ borderSpacing: 4, width: '100%', fontSize: 12, textAlign: 'center' }}>
          <thead><tr><th scope="col">Window</th>{offsets.map(offset => <th scope="col" key={offset}>{offset > 0 ? '+' : ''}{offset}s</th>)}</tr></thead>
          <tbody>{windows.map(window => <tr key={window}><th scope="row">W{window}</th>{offsets.map(offset => {
            const cell = cells.get(`${window}:${offset}`)
            const color = !cell ? '#64748b' : cell.accepted === cell.total ? '#15803d' : cell.accepted === 0 ? '#b91c1c' : '#a16207'
            return <td key={offset} style={{ background: color, color: 'white', borderRadius: 4, padding: '10px 5px' }} title={cell ? `${cell.accepted}/${cell.total} được chấp nhận` : 'Không có dữ liệu'}>{cell ? `${cell.accepted}/${cell.total}` : '—'}</td>
          })}</tr>)}</tbody>
        </table>
      </div>

      <ResponsiveContainer width="100%" height={220}>
        <BarChart data={comparisonData} margin={{ top: 8, right: 16, left: 0, bottom: 8 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="window" tick={{ fontSize: 11 }} />
          <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
          <Tooltip />
          <Legend />
          <Bar dataKey="accepted" name="Được chấp nhận" fill="#15803d" radius={[5, 5, 0, 0]} />
          <Bar dataKey="rejected" name="Bị từ chối" fill="#b91c1c" radius={[5, 5, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>

      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, fontSize: 12, marginTop: 4 }} aria-label="Tỷ lệ chấp nhận theo cửa sổ trên lưới thử">
        {comparisonData.map((item) => (
          <span key={item.window} className="metric-highlight" style={{ padding: '6px 10px' }}>
            <strong>{item.window}:</strong> {item.accepted}/{item.total} ({item.rate.toFixed(1)}%)
          </span>
        ))}
      </div>

      <p className="chart-caption">
        Heatmap theo vị trí chu kỳ (đầu/giữa/cuối/sát ranh giới) và so sánh theo cửa sổ W0/W1/W2. Mở rộng cửa sổ tăng dung sai lệch đồng hồ nhưng nới rộng tập bước OTP hợp lệ; tỷ lệ chỉ phản ánh lưới offset thử nghiệm, không suy diễn thành tỷ lệ người dùng thực tế.
      </p>
    </div>
  )
}
