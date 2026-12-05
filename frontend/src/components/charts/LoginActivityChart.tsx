import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { SecurityStatistics } from '../../types/security.types'

interface LoginActivityChartProps {
  statistics: SecurityStatistics
}

export function LoginActivityChart({ statistics }: LoginActivityChartProps) {
  const data = [
    { label: 'Đăng nhập thành công', value: statistics.login_success },
    { label: 'Đăng nhập thất bại', value: statistics.login_failed },
    { label: 'OTP thất bại', value: statistics.otp_failed },
    { label: 'Bị giới hạn', value: statistics.rate_limited },
  ]

  return (
    <div className="chart-frame">
      <ResponsiveContainer width="100%" height={280}>
        <BarChart data={data} margin={{ top: 12, right: 12, left: 0, bottom: 44 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="label" interval={0} angle={-15} textAnchor="end" height={62} tick={{ fontSize: 11 }} />
          <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
          <Tooltip formatter={(value) => [value, 'Số lượt']} />
          <Bar dataKey="value" name="Số lượt" fill="#2563eb" radius={[6, 6, 0, 0]} maxBarSize={52} />
        </BarChart>
      </ResponsiveContainer>
      <p className="chart-caption">Tổng hợp theo tài khoản trong {statistics.period_days} ngày gần nhất. Dữ liệu do Backend cung cấp.</p>
    </div>
  )
}
