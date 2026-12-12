
import apiClient from './apiClient'

import type {
  AuthenticatedResponse,
  AuthenticatedUser,
  LoginRequest,
  LoginResponse,
  RegisterRequest,
  RegisterResponse,
  VerifyOTPRequest,
} from '../types/auth.types'

export const authApi = {
  async register(data: RegisterRequest) {
    return apiClient.post<RegisterResponse>(
      '/auth/register',
      data,
    )
  },

  async login(data: LoginRequest) {
    return apiClient.post<LoginResponse>(
      '/auth/login',
      data,
    )
  },

  async verifyOTP(data: VerifyOTPRequest) {
    return apiClient.post<AuthenticatedResponse>(
      '/auth/verify-otp',
      data,
    )
  },

  async getCurrentUser() {
    return apiClient.get<AuthenticatedUser>(
      '/auth/me',
    )
  },

  async logout() {
    return apiClient.post('/auth/logout', {})
  },
}
