import axios from 'axios'
import type { AuthError } from '../types/auth.types'

function readHeader(headers: unknown, name: string): unknown {
  if (!headers || typeof headers !== 'object') return undefined
  const maybeGet = (headers as { get?: (key: string) => unknown }).get
  if (typeof maybeGet === 'function') {
    const value = maybeGet.call(headers, name)
    if (value !== undefined && value !== null) return value
  }
  const map = headers as Record<string, unknown>
  return map[name.toLowerCase()] ?? map[name]
}

function parseRetryAfter(response: { headers?: unknown; data?: unknown }): number | null {
  const payload = response.data as Partial<AuthError> | undefined
  if (typeof payload?.retry_after === 'number' && Number.isFinite(payload.retry_after) && payload.retry_after > 0) {
    return Math.ceil(payload.retry_after)
  }
  const rawHeader = readHeader(response.headers, 'Retry-After')
  if (typeof rawHeader === 'string' && /^\d+$/.test(rawHeader.trim())) {
    const parsed = Number(rawHeader.trim())
    return parsed > 0 ? parsed : null
  }
  if (typeof rawHeader === 'number' && Number.isFinite(rawHeader) && rawHeader > 0) {
    return Math.ceil(rawHeader)
  }
  return null
}

export function isRateLimitedError(error: unknown): boolean {
  if (!axios.isAxiosError(error)) return false
  const payload = error.response?.data as Partial<AuthError> | undefined
  return error.response?.status === 429 || payload?.code === 'RATE_LIMITED'
}

export function getRetryAfterSeconds(error: unknown): number | null {
  if (!axios.isAxiosError(error) || !error.response) return null
  return parseRetryAfter(error.response)
}

export function getApiErrorMessage(
  error: unknown,
  fallback = 'Đã xảy ra lỗi. Vui lòng thử lại.',
): string {
  if (!axios.isAxiosError(error)) return fallback

  const payload = error.response?.data as Partial<AuthError> | undefined
  const retryAfter = error.response ? parseRetryAfter(error.response) : null

  if (payload && typeof payload.message === 'string' && payload.message.trim()) {
    if ((payload.code === 'RATE_LIMITED' || error.response?.status === 429) && retryAfter !== null) {
      return `${payload.message} Thử lại sau ${retryAfter} giây.`
    }
    return payload.message
  }

  if (!error.response) {
    return 'Không thể kết nối đến máy chủ. Vui lòng kiểm tra Backend và thử lại.'
  }

  if (error.response.status === 429) {
    return retryAfter !== null
      ? `Quá nhiều yêu cầu xác thực. Vui lòng thử lại sau ${retryAfter} giây.`
      : 'Quá nhiều yêu cầu xác thực. Vui lòng thử lại sau ít phút.'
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
