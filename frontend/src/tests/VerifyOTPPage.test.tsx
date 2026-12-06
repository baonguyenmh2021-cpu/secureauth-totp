import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { AuthContext, type AuthContextValue } from '../contexts/authContextValue'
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
})
