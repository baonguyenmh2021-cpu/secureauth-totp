
import {
  createContext,
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'

import {
  authApi,
} from '../services/authApi'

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

export interface OTPChallenge {
  challengeId: string
  expiresIn: number
}

export interface AuthContextValue {
  user: AuthenticatedUser | null
  status: AuthStatus
  challenge: OTPChallenge | null

  login: (data: LoginRequest) => Promise<LoginResponse>
  register: (data: RegisterRequest) => Promise<RegisterResponse>
  verifyOTP: (otp: string) => Promise<AuthenticatedUser>
  logout: () => Promise<void>
  refreshSession: () => Promise<void>
}

export const AuthContext = createContext<
  AuthContextValue | undefined
>(undefined)

interface AuthProviderProps {
  children: ReactNode
}

export function AuthProvider({
  children,
}: AuthProviderProps) {
  const [user, setUser] = useState<AuthenticatedUser | null>(null)

  const [status, setStatus] = useState<AuthStatus>('loading')

  const [challenge, setChallenge] =
    useState<OTPChallenge | null>(null)

  // Khôi phục phiên đăng nhập từ Backend.
  const refreshSession = useCallback(async () => {
    setStatus('loading')

    try {
      const response = await authApi.getCurrentUser()

      setUser(response.data)
      setChallenge(null)
      setStatus('authenticated')
    } catch {
      setUser(null)
      setChallenge(null)
      setStatus('unauthenticated')
    }
  }, [])

  useEffect(() => {
    let active = true

    async function initializeSession() {
      try {
        const response = await authApi.getCurrentUser()

        if (!active) return

        setUser(response.data)
        setStatus('authenticated')
      } catch {
        if (!active) return

        setUser(null)
        setStatus('unauthenticated')
      }
    }

    void initializeSession()

    return () => {
      active = false
    }
  }, [])

  // Đăng nhập.
  const login = useCallback(
    async (data: LoginRequest) => {
      const response = await authApi.login(data)
      const result = response.data

      if (result.status === 'OTP_REQUIRED') {
        setUser(null)

        setChallenge({
          challengeId: result.challenge_id,
          expiresIn: result.expires_in,
        })

        setStatus('otp_required')
      } else {
        setUser(result.user)
        setChallenge(null)
        setStatus('authenticated')
      }

      return result
    },
    [],
  )

  // Đăng ký.
  const register = useCallback(
    async (data: RegisterRequest) => {
      const response = await authApi.register(data)
      return response.data
    },
    [],
  )

  // Xác thực OTP.
  const verifyOTP = useCallback(
    async (otp: string) => {
      if (!challenge) {
        throw new Error('Không tìm thấy yêu cầu xác thực OTP.')
      }

      const response = await authApi.verifyOTP({
        challenge_id: challenge.challengeId,
        otp,
      })

      setUser(response.data.user)
      setChallenge(null)
      setStatus('authenticated')

      return response.data.user
    },
    [challenge],
  )

  // Đăng xuất.
  const logout = useCallback(async () => {
    await authApi.logout()

    setUser(null)
    setChallenge(null)
    setStatus('unauthenticated')
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      status,
      challenge,
      login,
      register,
      verifyOTP,
      logout,
      refreshSession,
    }),
    [
      user,
      status,
      challenge,
      login,
      register,
      verifyOTP,
      logout,
      refreshSession,
    ],
  )

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  )
}
