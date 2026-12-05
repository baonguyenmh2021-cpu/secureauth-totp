export type SecurityOutcome = 'SUCCESS' | 'FAILED' | 'BLOCKED' | 'INFO'

export interface SecurityHistoryItem {
  event_type: string
  created_at: string
  outcome: SecurityOutcome
  reason: string | null
}

export interface SecurityHistoryResponse {
  items: SecurityHistoryItem[]
  next_cursor: string | null
}

export interface SecurityStatistics {
  period_days: 7
  login_success: number
  login_failed: number
  otp_failed: number
  rate_limited: number
}

export interface LabProfile {
  algorithm: 'SHA1'
  digits: 6
  period: 30
  t0: 0
  window: number
}

export interface LabPolicy {
  account_failures: 5
  ip_failures: 30
  window_seconds: 60
  block_seconds: 60
}

export interface LabConfig {
  profile: LabProfile
  iterations: number
  policy: LabPolicy
}

export interface LabResultMetadata {
  source: 'simulation' | 'measured'
  run_id: string
  commit: string
  config: LabConfig
  measured_at: string
  component: 'simulation' | 'core_totp' | 'rate_limiter' | 'two_factor_service' | 'auth_http'
  dirty: boolean
  patch_sha256: string | null
}

export interface GuessingCounts {
  total: number
  checked: number
  blocked: number
  accepted: number
}

export interface RateLimitResult extends LabResultMetadata {
  before: GuessingCounts
  after: GuessingCounts
  p95_ms: number | null
}

export interface ClockDriftRow {
  server_time: number
  client_time: number
  window: number
  matched_step: number | null
  accepted: boolean
}

export interface ClockDriftResult extends LabResultMetadata {
  rows: ClockDriftRow[]
}

export interface ReplayRow {
  case_id: 'sequential' | 'concurrent'
  attempts: number
  accepted: number
  rejected: number
}

export interface ReplayResult extends LabResultMetadata {
  rows: ReplayRow[]
}

export interface LabNotFoundResponse {
  code: 'LAB_RESULT_NOT_FOUND'
  message: string
  request_id: string
}
