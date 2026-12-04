
import apiClient from './apiClient'

export interface LoginHistoryItem {
  id: string
  event: string
  outcome: string
  ip_address: string | null
  created_at: string
}

export interface LoginHistoryResponse {
  items: LoginHistoryItem[]
  total: number
  limit: number
  offset: number
}

export const securityApi = {
  getLoginHistory(limit = 20, offset = 0) {
    return apiClient.get<LoginHistoryResponse>(
      `/security/login-history?limit=${limit}&offset=${offset}`,
    )
  },
}
