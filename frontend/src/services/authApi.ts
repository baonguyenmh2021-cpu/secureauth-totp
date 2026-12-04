
import apiClient from './apiClient'

import type {
  AuthError,
  AuthenticatedResponse,
  AuthenticatedUser,
  LoginRequest,
  LoginResponse,
  RegisterRequest,
  RegisterResponse,
  VerifyOTPRequest,
} from '../types/auth.types'

export type {
  AuthError,
  AuthUser,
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

// Các hàm tương thích với App.tsx hiện tại.

export async function register(
  username: string,
  email: string,
  password: string,
) {
  const response = await authApi.register({
    username,
    email,
    password,
  })

  return response.data
}

export async function login(
  username: string,
  password: string,
) {
  const response = await authApi.login({
    username,
    password,
  })

  return response.data
}

export async function verifyOTP(
  challengeId: string,
  otp: string,
) {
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
