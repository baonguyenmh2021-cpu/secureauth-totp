import apiClient from './apiClient'
import type {
  ClockDriftResult,
  RateLimitResult,
  ReplayResult,
  SecurityHistoryResponse,
  SecurityStatistics,
} from '../types/security.types'

export const securityApi = {
  getHistory(limit = 20, cursor?: string) {
    const params = new URLSearchParams({ limit: String(limit) })
    if (cursor) params.set('cursor', cursor)

    return apiClient.get<SecurityHistoryResponse>(`/security/history?${params.toString()}`)
  },

  getStatistics() {
    return apiClient.get<SecurityStatistics>('/security/statistics')
  },

  getRateLimitResult() {
    return apiClient.get<RateLimitResult>('/lab/results/rate-limit')
  },

  getClockDriftResult() {
    return apiClient.get<ClockDriftResult>('/lab/results/clock-drift')
  },

  getReplayResult() {
    return apiClient.get<ReplayResult>('/lab/results/replay')
  },
}
