
import apiClient from './apiClient'

export interface AuthUser {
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
  user: AuthUser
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

export interface AuthError {
  code: string
  message: string
  request_id?: string
  retry_after?: number
}

export interface LoginRequest {
  username: string
  password: string
}

export interface VerifyOTPRequest {
  challenge_id: string
  otp: string
}

export const authApi = {
  async login(data: LoginRequest) {
    return apiClient.post<LoginResponse>('/auth/login', data)
  },

  async verifyOTP(data: VerifyOTPRequest) {
    return apiClient.post<AuthenticatedResponse>(
      '/auth/verify-otp',
      data,
    )
  },

  async getCurrentUser() {
    return apiClient.get<AuthUser>('/auth/me')
  },

  async logout() {
    return apiClient.post('/auth/logout', {})
  },
}

// Tương thích với App.tsx đang sử dụng các hàm riêng lẻ.
export async function login(username: string, password: string) {
  const response = await authApi.login({ username, password })
  return response.data
}

export async function verifyOTP(challengeId: string, otp: string) {
  const response = await authApi.verifyOTP({
    challenge_id: challengeId,
    otp,
  })
  return response.data
}

export async function getCurrentUser() {
  const response = await authApi.getCurrentUser()
  return response.data
}

export async function logout() {
  await authApi.logout()
}
