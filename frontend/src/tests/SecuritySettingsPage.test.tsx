import { beforeEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { AuthContext, type AuthContextValue } from '../contexts/authContextValue'
import SecuritySettingsPage from '../pages/SecuritySettings/SecuritySettingsPage'

const mocks = vi.hoisted(() => ({
  getStatus: vi.fn(),
  disable: vi.fn(),
}))

vi.mock('../services/totpApi', () => ({ totpApi: mocks }))

function renderSecuritySettings(refreshSession = vi.fn().mockResolvedValue(undefined)) {
  const value: AuthContextValue = {
    user: {
      id: '1',
      username: 'student01',
      email: 'student01@example.com',
      role: 'user',
      two_factor_enabled: true,
      auth_level: 'TOTP',
    },
    status: 'authenticated',
    authError: null,
    challenge: null,
    login: vi.fn(),
    register: vi.fn(),
    verifyOTP: vi.fn(),
    clearChallenge: vi.fn(),
    logout: vi.fn(),
    refreshSession,
  }

  render(
    <AuthContext.Provider value={value}>
      <MemoryRouter initialEntries={['/security']}>
        <Routes>
          <Route path="/security" element={<SecuritySettingsPage />} />
          <Route path="/login" element={<div>Login after disabling TOTP</div>} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )

  return { refreshSession }
}

describe('SecuritySettingsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.getStatus.mockResolvedValue({ data: { status: 'ENABLED', enabled: true } })
  })

  it('refreshes revoked session and redirects to login after disabling 2FA', async () => {
    mocks.disable.mockResolvedValueOnce({
      data: { status: 'DISABLED', enabled: false, reauthentication_required: true },
    })

    const { refreshSession } = renderSecuritySettings()
    await waitFor(() => expect(screen.getByRole('button', { name: 'Tắt TOTP' })).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: 'Tắt TOTP' }))
    fireEvent.click(screen.getByRole('button', { name: 'Tiếp tục' }))

    fireEvent.change(screen.getByLabelText('Mật khẩu tài khoản'), { target: { value: 'demo-password' } })
    fireEvent.change(screen.getByLabelText('Mã OTP hiện tại'), { target: { value: '654321' } })
    fireEvent.click(screen.getByRole('button', { name: 'Xác nhận tắt TOTP' }))

    await waitFor(() => expect(screen.getByText('Login after disabling TOTP')).toBeInTheDocument())
    expect(mocks.disable).toHaveBeenCalledWith('demo-password', '654321')
    expect(refreshSession).toHaveBeenCalledTimes(1)
  })

  it('prevents duplicate disable submissions and surfaces HTTP 429 retry_after', async () => {
    let rejectDisable!: (err: unknown) => void
    mocks.disable.mockImplementationOnce(
      () =>
        new Promise((_, reject) => {
          rejectDisable = reject
        }),
    )

    renderSecuritySettings()
    await waitFor(() => expect(screen.getByRole('button', { name: 'Tắt TOTP' })).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: 'Tắt TOTP' }))
    fireEvent.click(screen.getByRole('button', { name: 'Tiếp tục' }))

    fireEvent.change(screen.getByLabelText('Mật khẩu tài khoản'), { target: { value: 'demo-password' } })
    fireEvent.change(screen.getByLabelText('Mã OTP hiện tại'), { target: { value: '654321' } })

    const form = screen.getByRole('button', { name: 'Xác nhận tắt TOTP' }).closest('form') as HTMLFormElement
    fireEvent.submit(form)
    fireEvent.submit(form)
    expect(mocks.disable).toHaveBeenCalledTimes(1)

    await act(async () => {
      rejectDisable({
        isAxiosError: true,
        response: {
          status: 429,
          data: { code: 'RATE_LIMITED', message: 'Thử quá nhiều lần.', retry_after: 55 },
        },
      })
    })
    expect(screen.getByRole('alert')).toHaveTextContent('Thử quá nhiều lần. Thử lại sau 55 giây.')
  })
})
