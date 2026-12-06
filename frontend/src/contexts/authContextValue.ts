import { createContext } from 'react'
import type {
  AuthenticatedUser,
  LoginRequest,
  LoginResponse,
  RegisterRequest,
  RegisterResponse,
} from '../types/auth.types'

export type AuthStatus =
  | 'loading'
  | 'authenticated'
  | 'unauthenticated'
  | 'otp_required'
  | 'error'

export interface OTPChallenge {
  challengeId: string
  expiresIn: number
  expiresAt: number
}

export interface AuthContextValue {
  user: AuthenticatedUser | null
  status: AuthStatus
  authError: string | null
  challenge: OTPChallenge | null
  login: (data: LoginRequest) => Promise<LoginResponse>
  register: (data: RegisterRequest) => Promise<RegisterResponse>
  verifyOTP: (otp: string) => Promise<AuthenticatedUser>
  clearChallenge: () => void
  logout: () => Promise<void>
  refreshSession: () => Promise<void>
}

export const AuthContext = createContext<AuthContextValue | undefined>(undefined)
