import apiClient from './apiClient'
import type {
  TotpLifecycleResponse,
  TotpSetupResponse,
  TotpStatus,
} from '../types/totp.types'

export type { TotpLifecycleResponse, TotpSetupResponse, TotpStatus } from '../types/totp.types'

export const totpApi = {
  getStatus() {
    return apiClient.get<TotpStatus>('/2fa/status')
  },

  setup(password: string) {
    return apiClient.post<TotpSetupResponse>('/2fa/setup', { password })
  },

  cancelSetup() {
    return apiClient.post<TotpLifecycleResponse>('/2fa/cancel-setup', {})
  },

  enable(password: string, otp: string) {
    return apiClient.post<TotpLifecycleResponse>('/2fa/enable', { password, otp })
  },

  disable(password: string, otp: string) {
    return apiClient.post<TotpLifecycleResponse>('/2fa/disable', { password, otp })
  },
}
