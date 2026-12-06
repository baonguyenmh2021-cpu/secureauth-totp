import type { ClockDriftResult } from '../../types/security.types'

interface ClockDriftChartProps {
  result: ClockDriftResult
}

export function ClockDriftChart({ result }: ClockDriftChartProps) {
  const offsets = [...new Set(result.rows.map(row => row.client_time - row.server_time))].sort((a, b) => a - b)
  const windows = [...new Set(result.rows.map(row => row.window))].sort((a, b) => a - b)
  const cells = new Map<string, { accepted: number; total: number }>()
  for (const row of result.rows) {
    const key = `${row.window}:${row.client_time - row.server_time}`
    const cell = cells.get(key) ?? { accepted: 0, total: 0 }
    cell.total += 1
    if (row.accepted) cell.accepted += 1
    cells.set(key, cell)
  }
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
      <p className="chart-caption">Mỗi ô: số được chấp nhận / tổng số thử. Xanh: tất cả; đỏ: không có; vàng: hỗn hợp; xám: thiếu dữ liệu. Độ lệch = Client − Server.</p>
    </div>
  )
}
