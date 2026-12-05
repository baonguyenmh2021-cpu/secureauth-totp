import axios from 'axios'
import type { AuthError } from '../types/auth.types'

export function getApiErrorMessage(
  error: unknown,
  fallback = 'Đã xảy ra lỗi. Vui lòng thử lại.',
): string {
  if (!axios.isAxiosError(error)) return fallback

  const payload = error.response?.data as Partial<AuthError> | undefined

  if (payload && typeof payload.message === 'string' && payload.message.trim()) {
    if (payload.code === 'RATE_LIMITED' && typeof payload.retry_after === 'number') {
      return `${payload.message} Thử lại sau ${payload.retry_after} giây.`
    }
    return payload.message
  }

  if (!error.response) {
    return 'Không thể kết nối đến máy chủ. Vui lòng kiểm tra Backend và thử lại.'
  }

  if (error.response.status === 503) {
    return 'Dịch vụ tạm thời chưa sẵn sàng. Vui lòng thử lại sau.'
  }

  if (error.response.status === 401) {
    return 'Phiên xác thực không còn hợp lệ. Vui lòng đăng nhập lại.'
  }

  return fallback
}

export function isUnauthorized(error: unknown): boolean {
  return axios.isAxiosError(error) && error.response?.status === 401
}

export function isLabResultMissing(error: unknown): boolean {
  return axios.isAxiosError(error)
    && error.response?.status === 404
    && (error.response.data as { code?: string } | undefined)?.code === 'LAB_RESULT_NOT_FOUND'
}
