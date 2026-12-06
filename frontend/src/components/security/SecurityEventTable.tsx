import type { SecurityHistoryItem } from '../../types/security.types'

interface SecurityEventTableProps {
  items: SecurityHistoryItem[]
}

function formatDate(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? value
    : new Intl.DateTimeFormat('vi-VN', { dateStyle: 'medium', timeStyle: 'medium' }).format(date)
}

const outcomeLabels = {
  SUCCESS: 'Thành công',
  FAILED: 'Thất bại',
  BLOCKED: 'Bị chặn',
  INFO: 'Thông tin',
} as const

export function SecurityEventTable({ items }: SecurityEventTableProps) {
  if (items.length === 0) return null

  return (
    <div className="table-wrap">
      <table className="data-table">
        <thead>
          <tr><th>Sự kiện</th><th>Kết quả</th><th>Chi tiết</th><th>Thời gian</th></tr>
        </thead>
        <tbody>
          {items.map((item, index) => (
            <tr key={`${item.created_at}-${item.event_type}-${index}`}>
              <td><strong>{item.event_type}</strong></td>
              <td><span className={`outcome-pill outcome-${item.outcome.toLowerCase()}`}>{outcomeLabels[item.outcome]}</span></td>
              <td>{item.reason ?? '—'}</td>
              <td>{formatDate(item.created_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
