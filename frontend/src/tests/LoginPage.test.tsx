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
})
