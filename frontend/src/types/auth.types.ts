
export interface LoginRequest {
  username: string
  password: string
}

export interface AuthenticatedUser {
  id: string
  username: string
  email: string
  role: 'user' | 'admin'
  two_factor_enabled: boolean
  auth_level: 'PASSWORD' | 'TOTP'
}

export interface AuthenticatedResponse {
  status: 'AUTHENTICATED'
  two_factor_required: false
  user: AuthenticatedUser
}

export interface OTPRequiredResponse {
  status: 'OTP_REQUIRED'
  two_factor_required: true
  challenge_id: string
  expires_in: number
}

export type LoginResponse =
  | AuthenticatedResponse
  | OTPRequiredResponse

export interface VerifyOTPRequest {
  challenge_id: string
  otp: string
}

export interface ApiError {
  code: string
  message: string
  request_id?: string
}
