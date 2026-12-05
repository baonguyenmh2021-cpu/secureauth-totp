import axios from 'axios'
import {
  createContext,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'

import { authApi } from '../services/authApi'
import { getApiErrorMessage, isUnauthorized } from '../services/apiErrors'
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

interface AuthProviderProps {
  children: ReactNode
}

export function AuthProvider({ children }: AuthProviderProps) {
  const [user, setUser] = useState<AuthenticatedUser | null>(null)
  const [status, setStatus] = useState<AuthStatus>('loading')
  const [authError, setAuthError] = useState<string | null>(null)
  const [challenge, setChallenge] = useState<OTPChallenge | null>(null)
  const operationRef = useRef(0)

  const applySessionFailure = useCallback((error: unknown) => {
    setUser(null)
    setChallenge(null)

    if (isUnauthorized(error)) {
      setAuthError(null)
      setStatus('unauthenticated')
      return
    }

    setAuthError(getApiErrorMessage(error, 'Không thể khôi phục phiên đăng nhập.'))
    setStatus('error')
  }, [])

  const refreshSession = useCallback(async () => {
    const operation = ++operationRef.current
    setStatus('loading')
    setAuthError(null)

    try {
      const response = await authApi.getCurrentUser()
      if (operation !== operationRef.current) return

      setUser(response.data)
      setChallenge(null)
      setAuthError(null)
      setStatus('authenticated')
    } catch (error) {
      if (operation !== operationRef.current) return
      applySessionFailure(error)
    }
  }, [applySessionFailure])

  useEffect(() => {
    let active = true
    const operation = ++operationRef.current

    async function initializeSession() {
      try {
        const response = await authApi.getCurrentUser()
        if (!active || operation !== operationRef.current) return

        setUser(response.data)
        setChallenge(null)
        setAuthError(null)
        setStatus('authenticated')
      } catch (error) {
        if (!active || operation !== operationRef.current) return
        applySessionFailure(error)
      }
    }

    void initializeSession()

    return () => {
      active = false
      if (operation === operationRef.current) operationRef.current += 1
    }
  }, [applySessionFailure])

  const login = useCallback(async (data: LoginRequest) => {
    const operation = ++operationRef.current
    setAuthError(null)

    const response = await authApi.login(data)
    if (operation !== operationRef.current) {
      throw new Error('Yêu cầu đăng nhập đã bị thay thế. Vui lòng thử lại.')
    }
    const result = response.data

    if (result.status === 'OTP_REQUIRED') {
      setUser(null)
      setChallenge({
        challengeId: result.challenge_id,
        expiresIn: result.expires_in,
        expiresAt: Date.now() + result.expires_in * 1000,
      })
      setStatus('otp_required')
    } else {
      setUser(result.user)
      setChallenge(null)
      setStatus('authenticated')
    }

    return result
  }, [])

  const register = useCallback(async (data: RegisterRequest) => {
    const response = await authApi.register(data)
    return response.data
  }, [])

  const verifyOTP = useCallback(async (otp: string) => {
    if (!challenge) {
      throw new Error('Không tìm thấy yêu cầu xác thực OTP. Vui lòng đăng nhập lại.')
    }

    const operation = ++operationRef.current

    try {
      const response = await authApi.verifyOTP({
        challenge_id: challenge.challengeId,
        otp,
      })
      if (operation !== operationRef.current) {
        throw new Error('Yêu cầu xác thực đã bị thay thế. Vui lòng đăng nhập lại.')
      }

      setUser(response.data.user)
      setChallenge(null)
      setAuthError(null)
      setStatus('authenticated')
      return response.data.user
    } catch (error) {
      if (operation !== operationRef.current) throw error
      const code = axios.isAxiosError(error)
        ? (error.response?.data as { code?: string } | undefined)?.code
        : undefined

      if (axios.isAxiosError(error) && error.response?.status === 401 && code === 'INVALID_CHALLENGE') {
        setUser(null)
        setChallenge(null)
        setStatus('unauthenticated')
      }
      throw error
    }
  }, [challenge])

  const clearChallenge = useCallback(() => {
    ++operationRef.current
    setChallenge(null)
    setUser(null)
    setAuthError(null)
    setStatus('unauthenticated')
  }, [])

  const logout = useCallback(async () => {
    ++operationRef.current
    await authApi.logout()
    setUser(null)
    setChallenge(null)
    setAuthError(null)
    setStatus('unauthenticated')
  }, [])

  const value = useMemo<AuthContextValue>(() => ({
    user,
    status,
    authError,
    challenge,
    login,
    register,
    verifyOTP,
    clearChallenge,
    logout,
    refreshSession,
  }), [
    user,
    status,
    authError,
    challenge,
    login,
    register,
    verifyOTP,
    clearChallenge,
    logout,
    refreshSession,
  ])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
