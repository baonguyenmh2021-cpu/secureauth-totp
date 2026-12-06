export type TotpCredentialStatus = 'DISABLED' | 'PENDING' | 'ENABLED'

export interface TotpStatus {
  status: TotpCredentialStatus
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
