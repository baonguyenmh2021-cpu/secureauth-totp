import { describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { AuthContext, type AuthContextValue } from '../contexts/authContextValue'
import { AuthProvider } from '../contexts/AuthContext'
import { authApi } from '../services/authApi'
import LoginPage from '../pages/Login/LoginPage'
import VerifyOTPPage from '../pages/VerifyOTP/VerifyOTPPage'

function buildContextValue(overrides: Partial<AuthContextValue> = {}): AuthContextValue {
  return {
    user: null,
    status: 'otp_required',
    authError: null,
    challenge: { challengeId: 'opaque-challenge', expiresIn: 120, expiresAt: Date.now() + 120_000 },
    login: vi.fn(),
    register: vi.fn(),
    verifyOTP: vi.fn(),
    clearChallenge: vi.fn(),
    logout: vi.fn(),
    refreshSession: vi.fn(),
    ...overrides,
  }
}

describe('VerifyOTPPage', () => {
  it('preserves leading zeroes and submits the OTP as a string', async () => {
    const verifyOTP = vi.fn().mockResolvedValue({
      id: '1', username: 'student01', email: 'student01@example.com', role: 'user',
      two_factor_enabled: true, auth_level: 'TOTP',
    })
    const value = buildContextValue({ verifyOTP })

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

  it('clears OTP, reports "Mã OTP chưa đúng", and keeps input enabled and focused when retries remain', async () => {
    const verifyOTP = vi
      .fn()
      .mockRejectedValueOnce({
        isAxiosError: true,
        response: {
          status: 401,
          data: { code: 'INVALID_OTP', message: 'Mã xác thực không hợp lệ.' },
        },
      })
      .mockResolvedValueOnce({
        id: '1', username: 'student01', email: 'student01@example.com', role: 'user',
        two_factor_enabled: true, auth_level: 'TOTP',
      })
    const value = buildContextValue({ verifyOTP })

    render(
      <AuthContext.Provider value={value}>
        <MemoryRouter initialEntries={['/verify-otp']}>
          <Routes>
            <Route path="/verify-otp" element={<VerifyOTPPage />} />
            <Route path="/dashboard" element={<div>Dashboard after retry</div>} />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>,
    )

    const otpInput = screen.getByLabelText('Mã xác thực OTP')
    const submitButton = screen.getByRole('button', { name: 'Xác nhận OTP' })

    fireEvent.change(otpInput, { target: { value: '111111' } })
    fireEvent.click(submitButton)

    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Mã OTP chưa đúng'))
    expect(otpInput).toHaveValue('')
    expect(otpInput).toBeEnabled()
    expect(otpInput).toHaveFocus()
    expect(submitButton).toBeDisabled()

    fireEvent.change(otpInput, { target: { value: '048219' } })
    expect(submitButton).toBeEnabled()
    fireEvent.click(submitButton)

    await waitFor(() => expect(screen.getByText('Dashboard after retry')).toBeInTheDocument())
    expect(verifyOTP).toHaveBeenNthCalledWith(2, '048219')
  })

  it('preserves the error message when INVALID_CHALLENGE redirects to login', async () => {
    const verifyOTP = vi.fn().mockRejectedValue({
      isAxiosError: true,
      response: {
        status: 401,
        data: { code: 'INVALID_CHALLENGE', message: 'Yêu cầu xác thực không hợp lệ hoặc đã hết hạn.' },
      },
    })
    const value = buildContextValue({ verifyOTP })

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

  it('locks input and button on 429, shows both clocks, counts down live, and unlocks with focus at 0', async () => {
    vi.useFakeTimers()
    try {
      let resolveOtp!: () => void
      const verifyOTP = vi.fn().mockImplementation(
        () =>
          new Promise((_, reject) => {
            resolveOtp = () =>
              reject({
                isAxiosError: true,
                response: {
                  status: 429,
                  data: {
                    code: 'RATE_LIMITED',
                    message: 'Quá nhiều lần thử. Vui lòng thử lại sau.',
                    retry_after: 5,
                  },
                },
              })
          }),
      )
      const value = buildContextValue({
        challenge: { challengeId: 'opaque-challenge', expiresIn: 120, expiresAt: Date.now() + 120_000 },
        verifyOTP,
      })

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

      const otpInput = screen.getByLabelText('Mã xác thực OTP')
      const submitButton = screen.getByRole('button', { name: 'Xác nhận OTP' })
      expect(screen.getByText(/Yêu cầu xác thực còn hiệu lực trong/)).toHaveTextContent(
        'Yêu cầu xác thực còn hiệu lực trong 120 giây',
      )
      expect(
        screen.queryByText('Đồng hồ này cho biết thời hạn của yêu cầu đăng nhập hiện tại trước khi hết hiệu lực.'),
      ).not.toBeInTheDocument()

      fireEvent.change(otpInput, { target: { value: '123456' } })
      const form = submitButton.closest('form') as HTMLFormElement
      fireEvent.submit(form)
      fireEvent.submit(form)
      expect(verifyOTP).toHaveBeenCalledTimes(1)

      await act(async () => {
        resolveOtp()
      })

      expect(otpInput).toHaveValue('')
      expect(otpInput).toBeDisabled()
      expect(submitButton).toBeDisabled()
      expect(screen.getByText(/Bạn có thể nhập lại sau/)).toHaveTextContent('Bạn có thể nhập lại sau 5 giây.')
      expect(
        screen.queryByText('Dòng này cho biết thời gian khóa còn lại trước khi bạn được phép nhập lại mã OTP.'),
      ).not.toBeInTheDocument()

      await act(async () => {
        await vi.advanceTimersByTimeAsync(2_000)
      })
      expect(screen.getByText(/Bạn có thể nhập lại sau/)).toHaveTextContent('Bạn có thể nhập lại sau 3 giây.')
      expect(screen.getByText(/Yêu cầu xác thực còn hiệu lực trong/)).toHaveTextContent(
        'Yêu cầu xác thực còn hiệu lực trong 118 giây',
      )
      fireEvent.submit(form)
      expect(verifyOTP).toHaveBeenCalledTimes(1)

      await act(async () => {
        await vi.advanceTimersByTimeAsync(3_000)
      })
      expect(screen.queryByText(/Bạn có thể nhập lại sau/)).not.toBeInTheDocument()
      expect(otpInput).toBeEnabled()
      expect(otpInput).toHaveFocus()
      expect(submitButton).toBeDisabled()

      fireEvent.change(otpInput, { target: { value: '12345' } })
      expect(submitButton).toBeDisabled()

      fireEvent.change(otpInput, { target: { value: '654321' } })
      expect(submitButton).toBeEnabled()
    } finally {
      cleanup()
      vi.useRealTimers()
    }
  })

  it('keeps OTP input and button locked and shows expired notice when challenge expires during cooldown', async () => {
    vi.useFakeTimers()
    try {
      const verifyOTP = vi.fn().mockRejectedValue({
        isAxiosError: true,
        response: {
          status: 429,
          data: { code: 'RATE_LIMITED', message: 'Quá nhiều lần thử.', retry_after: 30 },
        },
      })
      const clearChallenge = vi.fn()
      const value = buildContextValue({
        challenge: { challengeId: 'opaque-challenge', expiresIn: 4, expiresAt: Date.now() + 4_000 },
        verifyOTP,
        clearChallenge,
      })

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

      const otpInput = screen.getByLabelText('Mã xác thực OTP')
      const submitButton = screen.getByRole('button', { name: 'Xác nhận OTP' })

      fireEvent.change(otpInput, { target: { value: '123456' } })
      await act(async () => {
        fireEvent.submit(submitButton.closest('form') as HTMLFormElement)
      })
      expect(otpInput).toBeDisabled()
      expect(submitButton).toBeDisabled()
      expect(screen.getByText(/Bạn có thể nhập lại sau/)).toHaveTextContent('Bạn có thể nhập lại sau 30 giây.')

      await act(async () => {
        await vi.advanceTimersByTimeAsync(4_500)
      })

      expect(screen.getByLabelText('Mã xác thực OTP')).toBeDisabled()
      expect(screen.getByRole('button', { name: 'Xác nhận OTP' })).toBeDisabled()
      expect(screen.queryByText(/Bạn có thể nhập lại sau/)).not.toBeInTheDocument()
      expect(screen.getByRole('alert')).toHaveTextContent('Yêu cầu xác thực đã hết hạn. Vui lòng đăng nhập lại.')

      fireEvent.click(screen.getByRole('button', { name: 'Quay lại đăng nhập' }))
      expect(clearChallenge).toHaveBeenCalledTimes(1)
      expect(screen.getByText('Login route')).toBeInTheDocument()
    } finally {
      cleanup()
      vi.useRealTimers()
    }
  })

  it('re-locks using Retry-After header when backend enforces remaining cooldown on a new challenge', async () => {
    vi.useFakeTimers()
    try {
      const verifyOTP = vi.fn().mockRejectedValue({
        isAxiosError: true,
        response: {
          status: 429,
          headers: { 'retry-after': '18' },
          data: { code: 'RATE_LIMITED', message: 'Quá nhiều lần thử. Vui lòng thử lại sau.' },
        },
      })
      const value = buildContextValue({
        challenge: { challengeId: 'new-challenge-after-relogin', expiresIn: 120, expiresAt: Date.now() + 120_000 },
        verifyOTP,
      })

      render(
        <AuthContext.Provider value={value}>
          <MemoryRouter initialEntries={['/verify-otp']}>
            <Routes>
              <Route path="/verify-otp" element={<VerifyOTPPage />} />
            </Routes>
          </MemoryRouter>
        </AuthContext.Provider>,
      )

      const otpInput = screen.getByLabelText('Mã xác thực OTP')
      fireEvent.change(otpInput, { target: { value: '123456' } })
      await act(async () => {
        fireEvent.submit(screen.getByRole('button', { name: 'Xác nhận OTP' }).closest('form') as HTMLFormElement)
      })

      expect(otpInput).toBeDisabled()
      expect(otpInput).toHaveValue('')
      expect(screen.getByRole('button', { name: 'Xác nhận OTP' })).toBeDisabled()
      expect(screen.getByText(/Bạn có thể nhập lại sau/)).toHaveTextContent('Bạn có thể nhập lại sau 18 giây.')
    } finally {
      cleanup()
      vi.useRealTimers()
    }
  })
})
