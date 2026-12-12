import { describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { AuthContext, type AuthContextValue } from '../contexts/authContextValue'
import { AuthProvider } from '../contexts/AuthContext'
import { authApi } from '../services/authApi'
import LoginPage from '../pages/Login/LoginPage'
import VerifyOTPPage from '../pages/VerifyOTP/VerifyOTPPage'

describe('VerifyOTPPage', () => {
  it('preserves leading zeroes and submits the OTP as a string', async () => {
    const verifyOTP = vi.fn().mockResolvedValue({
      id: '1', username: 'student01', email: 'student01@example.com', role: 'user',
      two_factor_enabled: true, auth_level: 'TOTP',
    })
    const value: AuthContextValue = {
      user: null, status: 'otp_required', authError: null,
      challenge: { challengeId: 'opaque-challenge', expiresIn: 120, expiresAt: Date.now() + 120_000 },
      login: vi.fn(), register: vi.fn(), verifyOTP, clearChallenge: vi.fn(),
      logout: vi.fn(), refreshSession: vi.fn(),
    }

    render(
      <AuthContext.Provider value={value}>
        <MemoryRouter initialEntries={['/verify-otp']}>
          <Routes>
            <Route path="/verify-otp" element={<VerifyOTPPage />} />
            <Route path="/dashboard" element={<div>Dashboard after OTP</div>} />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>,
    )

    fireEvent.change(screen.getByLabelText('Mã xác thực OTP'), { target: { value: '048219' } })
    fireEvent.click(screen.getByRole('button', { name: 'Xác nhận OTP' }))

    await waitFor(() => expect(screen.getByText('Dashboard after OTP')).toBeInTheDocument())
    expect(verifyOTP).toHaveBeenCalledWith('048219')
  })

  it('preserves the error message when INVALID_CHALLENGE redirects to login', async () => {
    const verifyOTP = vi.fn().mockRejectedValue({
      isAxiosError: true,
      response: {
        status: 401,
        data: { code: 'INVALID_CHALLENGE', message: 'Yêu cầu xác thực không hợp lệ hoặc đã hết hạn.' },
      },
    })
    const value: AuthContextValue = {
      user: null, status: 'otp_required', authError: null,
      challenge: { challengeId: 'opaque-challenge', expiresIn: 120, expiresAt: Date.now() + 120_000 },
      login: vi.fn(), register: vi.fn(), verifyOTP, clearChallenge: vi.fn(),
      logout: vi.fn(), refreshSession: vi.fn(),
    }

    render(
      <AuthContext.Provider value={value}>
        <MemoryRouter initialEntries={['/verify-otp']}>
          <Routes>
            <Route path="/verify-otp" element={<VerifyOTPPage />} />
            <Route path="/login" element={<LoginPage />} />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>,
    )

    fireEvent.change(screen.getByLabelText('Mã xác thực OTP'), { target: { value: '048219' } })
    fireEvent.click(screen.getByRole('button', { name: 'Xác nhận OTP' }))

    await waitFor(() => expect(screen.getByRole('heading', { name: 'Chào mừng trở lại' })).toBeInTheDocument())
    expect(screen.getByRole('alert')).toHaveTextContent('Yêu cầu xác thực không hợp lệ hoặc đã hết hạn.')
  })

  it('redirects to login on browser page refresh when challenge is absent from memory', async () => {
    const spy = vi.spyOn(authApi, 'getCurrentUser').mockRejectedValueOnce({
      isAxiosError: true,
      response: { status: 401, data: { code: 'UNAUTHENTICATED' } },
    })
    try {
      render(
        <AuthProvider>
          <MemoryRouter initialEntries={['/verify-otp']}>
            <Routes>
              <Route path="/verify-otp" element={<VerifyOTPPage />} />
              <Route path="/login" element={<div>Login after refresh</div>} />
            </Routes>
          </MemoryRouter>
        </AuthProvider>,
      )

      await waitFor(() => expect(screen.getByText('Login after refresh')).toBeInTheDocument())
      expect(sessionStorage.length).toBe(0)
      expect(localStorage.length).toBe(0)
    } finally {
      spy.mockRestore()
    }
  })

  it('blocks duplicate rapid submissions and shows expired panel when challenge countdown reaches zero', async () => {
    vi.useFakeTimers()
    try {
      let resolveOtp!: () => void
      const verifyOTP = vi.fn().mockImplementation(
        () =>
          new Promise((_, reject) => {
            resolveOtp = () =>
              reject({
                isAxiosError: true,
                response: { status: 429, data: { code: 'RATE_LIMITED', message: 'Thử sai quá nhiều lần.', retry_after: 30 } },
              })
          }),
      )
      const clearChallenge = vi.fn()
      const value: AuthContextValue = {
        user: null,
        status: 'otp_required',
        authError: null,
        challenge: { challengeId: 'opaque-challenge', expiresIn: 4, expiresAt: Date.now() + 4_000 },
        login: vi.fn(),
        register: vi.fn(),
        verifyOTP,
        clearChallenge,
        logout: vi.fn(),
        refreshSession: vi.fn(),
      }

      render(
        <AuthContext.Provider value={value}>
          <MemoryRouter initialEntries={['/verify-otp']}>
            <Routes>
              <Route path="/verify-otp" element={<VerifyOTPPage />} />
              <Route path="/login" element={<div>Login route</div>} />
            </Routes>
          </MemoryRouter>
        </AuthContext.Provider>,
      )

      fireEvent.change(screen.getByLabelText('Mã xác thực OTP'), { target: { value: '123456' } })
      const form = screen.getByRole('button', { name: 'Xác nhận OTP' }).closest('form') as HTMLFormElement
      fireEvent.submit(form)
      fireEvent.submit(form)
      expect(verifyOTP).toHaveBeenCalledTimes(1)

      await act(async () => {
        resolveOtp()
      })
      expect(screen.getByRole('alert')).toHaveTextContent('Thử sai quá nhiều lần. Thử lại sau 30 giây.')

      await act(async () => {
        await vi.advanceTimersByTimeAsync(4_500)
      })
      expect(screen.getByText('Yêu cầu OTP đã hết hạn')).toBeInTheDocument()
      fireEvent.click(screen.getByRole('button', { name: 'Quay lại đăng nhập' }))
      expect(clearChallenge).toHaveBeenCalledTimes(1)
    } finally {
      cleanup()
      vi.useRealTimers()
    }
  })
})
