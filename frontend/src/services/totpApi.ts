
import apiClient from './apiClient'

export interface TotpStatus {
  status: 'DISABLED' | 'PENDING' | 'ENABLED'
  enabled: boolean
}

export interface TotpSetupResponse {
  status: 'PENDING'
  qr_code: string
  algorithm: 'SHA1'
  digits: 6
  period: 30
  expires_in: number
}

export interface TotpLifecycleResponse extends TotpStatus {
  reauthentication_required: boolean
}

export const totpApi = {
  async getStatus() {
    return apiClient.get<TotpStatus>('/2fa/status')
  },

  async setup(password: string) {
    return apiClient.post<TotpSetupResponse>('/2fa/setup', {
      password,
    })
  },

  async cancelSetup() {
    return apiClient.post<TotpLifecycleResponse>(
      '/2fa/cancel-setup',
      {},
    )
  },

  async enable(password: string, otp: string) {
    return apiClient.post<TotpLifecycleResponse>(
      '/2fa/enable',
      { password, otp },
    )
  },

  async disable(password: string, otp: string) {
    return apiClient.post<TotpLifecycleResponse>(
      '/2fa/disable',
      { password, otp },
    )
  },
}
