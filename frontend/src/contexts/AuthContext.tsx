import axios from 'axios'
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'

import { AuthContext, type AuthContextValue, type AuthStatus, type OTPChallenge } from './authContextValue'
import { authApi } from '../services/authApi'
import { getApiErrorMessage, isUnauthorized } from '../services/apiErrors'
import type {
  AuthenticatedUser,
  LoginRequest,
  RegisterRequest,
} from '../types/auth.types'

interface AuthProviderProps {
  children: ReactNode
}

export function AuthProvider({ children }: AuthProviderProps) {
  const [user, setUser] = useState<AuthenticatedUser | null>(null)
  const [status, setStatus] = useState<AuthStatus>('loading')
  const [authError, setAuthError] = useState<string | null>(null)
  const [challenge, setChallenge] = useState<OTPChallenge | null>(null)
  const operationRef = useRef(0)
  const authQueueRef = useRef<Promise<void>>(Promise.resolve())

  const enqueueAuth = useCallback(<T,>(task: () => Promise<T>): Promise<T> => {
    const next = authQueueRef.current.then(task, task)
    authQueueRef.current = next.then(() => undefined, () => undefined)
    return next
  }, [])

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

  const applySessionSuccess = useCallback((userData: AuthenticatedUser) => {
    setUser(userData)
    setChallenge(null)
    setAuthError(null)
    setStatus('authenticated')
  }, [])

  const refreshSession = useCallback(() => {
    const operation = ++operationRef.current
    setStatus('loading')
    setAuthError(null)

    return enqueueAuth(async () => {
      if (operation !== operationRef.current) return
      try {
        const response = await authApi.getCurrentUser()
        if (operation !== operationRef.current) return

        applySessionSuccess(response.data)
      } catch (error) {
        if (operation !== operationRef.current) return
        applySessionFailure(error)
      }
    })
  }, [applySessionFailure, applySessionSuccess, enqueueAuth])

  useEffect(() => {
    let active = true
    const operation = ++operationRef.current

    async function initializeSession() {
      try {
        const response = await authApi.getCurrentUser()
        if (!active || operation !== operationRef.current) return

        applySessionSuccess(response.data)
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
  }, [applySessionFailure, applySessionSuccess])

  const login = useCallback((data: LoginRequest) => {
    const operation = ++operationRef.current
    setAuthError(null)

    return enqueueAuth(async () => {
      if (operation !== operationRef.current) {
        throw new Error('Yêu cầu đăng nhập đã bị thay thế. Vui lòng thử lại.')
      }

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
        applySessionSuccess(result.user)
      }

      return result
    })
  }, [applySessionSuccess, enqueueAuth])

  const register = useCallback(async (data: RegisterRequest) => {
    const response = await authApi.register(data)
    return response.data
  }, [])

  const verifyOTP = useCallback(async (otp: string) => {
    if (!challenge) {
      throw new Error('Không tìm thấy yêu cầu xác thực OTP. Vui lòng đăng nhập lại.')
    }

    const currentChallengeId = challenge.challengeId
    const operation = ++operationRef.current

    return enqueueAuth(async () => {
      if (operation !== operationRef.current) {
        throw new Error('Yêu cầu xác thực đã bị thay thế. Vui lòng đăng nhập lại.')
      }

      try {
        const response = await authApi.verifyOTP({
          challenge_id: currentChallengeId,
          otp,
        })
        if (operation !== operationRef.current) {
          throw new Error('Yêu cầu xác thực đã bị thay thế. Vui lòng đăng nhập lại.')
        }

        applySessionSuccess(response.data.user)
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
    })
  }, [applySessionSuccess, challenge, enqueueAuth])

  const clearChallenge = useCallback(() => {
    ++operationRef.current
    setChallenge(null)
    setUser(null)
    setAuthError(null)
    setStatus('unauthenticated')
  }, [])

  const logout = useCallback(() => {
    const operation = ++operationRef.current
    return enqueueAuth(async () => {
      if (operation !== operationRef.current) return
      try {
        await authApi.logout()
      } catch (error) {
        if (!isUnauthorized(error)) throw error
      }
      if (operation !== operationRef.current) return
      setUser(null)
      setChallenge(null)
      setAuthError(null)
      setStatus('unauthenticated')
    })
  }, [enqueueAuth])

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
