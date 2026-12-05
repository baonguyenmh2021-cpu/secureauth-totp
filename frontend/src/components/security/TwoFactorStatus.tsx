import { CheckCircle2, CircleHelp, Clock3, ShieldAlert } from 'lucide-react'
import type { TotpStatus } from '../../types/totp.types'
import { LoadingSpinner } from '../common/LoadingSpinner'

interface TwoFactorStatusProps {
  status: TotpStatus | null
  loading: boolean
}

export function TwoFactorStatus({ status, loading }: TwoFactorStatusProps) {
  if (loading) return <LoadingSpinner label="Đang tải trạng thái TOTP..." />
  if (!status) {
    return (
      <div className="status-row status-unknown">
        <CircleHelp size={20} />
        <span><strong>Chưa xác định</strong><small>Không thể xác nhận trạng thái từ Backend.</small></span>
      </div>
    )
  }

  const variants = {
    ENABLED: { icon: CheckCircle2, title: 'Đã bật', detail: 'Tài khoản yêu cầu Password và OTP khi đăng nhập.', className: 'status-enabled' },
    PENDING: { icon: Clock3, title: 'Đang chờ thiết lập', detail: 'Thiết lập chưa được xác nhận bằng OTP.', className: 'status-pending' },
    DISABLED: { icon: ShieldAlert, title: 'Chưa bật', detail: 'Tài khoản hiện chưa sử dụng xác thực TOTP.', className: 'status-disabled' },
  } as const
  const view = variants[status.status]
  const Icon = view.icon

  return (
    <div className={`status-row ${view.className}`}>
      <Icon size={20} />
      <span><strong>{view.title}</strong><small>{view.detail}</small></span>
    </div>
  )
}
