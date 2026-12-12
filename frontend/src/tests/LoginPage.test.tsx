import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { AuthContext, type AuthContextValue } from '../contexts/authContextValue'
import LoginPage from '../pages/Login/LoginPage'

function renderLogin(login: AuthContextValue['login']) {
  const value: AuthContextValue = {
    user: null, status: 'unauthenticated', authError: null, challenge: null,
    login, register: vi.fn(), verifyOTP: vi.fn(), clearChallenge: vi.fn(),
    logout: vi.fn(), refreshSession: vi.fn(),
  }
  render(
    <AuthContext.Provider value={value}>
      <MemoryRouter initialEntries={['/login']}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/verify-otp" element={<div>OTP verification route</div>} />
          <Route path="/dashboard" element={<div>Dashboard route</div>} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

describe('LoginPage', () => {
  it('routes to OTP verification when the API returns OTP_REQUIRED', async () => {
    const login = vi.fn().mockResolvedValue({
      status: 'OTP_REQUIRED', two_factor_required: true, challenge_id: 'opaque-challenge', expires_in: 120,
    })
    renderLogin(login)

    fireEvent.change(screen.getByLabelText('Tên đăng nhập'), { target: { value: 'student01' } })
    fireEvent.change(screen.getByLabelText('Mật khẩu'), { target: { value: 'a-long-demo-password' } })
    fireEvent.click(screen.getByRole('button', { name: 'Đăng nhập' }))

    await waitFor(() => expect(screen.getByText('OTP verification route')).toBeInTheDocument())
    expect(login).toHaveBeenCalledWith({ username: 'student01', password: 'a-long-demo-password' })
  })

  it('displays backend retry_after seconds on HTTP 429 and header fallback', async () => {
    const login = vi
      .fn()
      .mockRejectedValueOnce({
        isAxiosError: true,
        response: {
          status: 429,
          data: {
            code: 'RATE_LIMITED',
            message: 'Quá nhiều lần thử thất bại.',
            retry_after: 42,
          },
        },
      })
      .mockRejectedValueOnce({
        isAxiosError: true,
        response: {
          status: 429,
          headers: { 'retry-after': '17' },
          data: {},
        },
      })

    renderLogin(login)
    fireEvent.change(screen.getByLabelText('Tên đăng nhập'), { target: { value: 'student01' } })
    fireEvent.change(screen.getByLabelText('Mật khẩu'), { target: { value: 'a-long-demo-password' } })
    fireEvent.click(screen.getByRole('button', { name: 'Đăng nhập' }))

    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent('Quá nhiều lần thử thất bại. Thử lại sau 42 giây.'),
    )

    fireEvent.click(screen.getByRole('button', { name: 'Đăng nhập' }))
    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent('Quá nhiều yêu cầu xác thực. Vui lòng thử lại sau 17 giây.'),
    )
  })

  it('displays localized network error and prevents duplicate rapid submissions', async () => {
    let resolveLogin!: () => void
    const pending = new Promise<never>((_, reject) => {
      resolveLogin = () => reject({ isAxiosError: true })
    })
    const login = vi.fn().mockReturnValue(pending)
    renderLogin(login)

    fireEvent.change(screen.getByLabelText('Tên đăng nhập'), { target: { value: 'student01' } })
    fireEvent.change(screen.getByLabelText('Mật khẩu'), { target: { value: 'a-long-demo-password' } })

    const form = screen.getByRole('button', { name: 'Đăng nhập' }).closest('form') as HTMLFormElement
    fireEvent.submit(form)
    fireEvent.submit(form)

    expect(login).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('button', { name: 'Đang đăng nhập...' })).toBeDisabled()

    resolveLogin()
    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent('Không thể kết nối đến máy chủ. Vui lòng kiểm tra Backend và thử lại.'),
    )
  })
})
