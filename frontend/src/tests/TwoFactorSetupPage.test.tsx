import { beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { AuthContext, type AuthContextValue } from '../contexts/authContextValue'
import TwoFactorSetupPage from '../pages/TwoFactorSetup/TwoFactorSetupPage'

const mocks = vi.hoisted(() => ({ getStatus: vi.fn(), setup: vi.fn(), enable: vi.fn(), cancelSetup: vi.fn() }))
vi.mock('../services/totpApi', () => ({ totpApi: mocks }))

function renderPage(refreshSession = vi.fn().mockResolvedValue(undefined)) {
  const value: AuthContextValue = {
    user: { id: '1', username: 'student01', email: 'student01@example.com', role: 'user', two_factor_enabled: false, auth_level: 'PASSWORD' },
    status: 'authenticated', authError: null, challenge: null,
    login: vi.fn(), register: vi.fn(), verifyOTP: vi.fn(), clearChallenge: vi.fn(),
    logout: vi.fn(), refreshSession,
  }
  render(
    <AuthContext.Provider value={value}>
      <MemoryRouter initialEntries={['/security/setup']}>
        <Routes>
          <Route path="/security/setup" element={<TwoFactorSetupPage />} />
          <Route path="/login" element={<div>Login after TOTP activation</div>} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )
  return { refreshSession }
}

describe('TwoFactorSetupPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.getStatus.mockResolvedValue({ data: { status: 'DISABLED', enabled: false } })
    mocks.setup.mockResolvedValue({ data: {
      status: 'PENDING', qr_code: 'data:image/png;base64,synthetic-qr', algorithm: 'SHA1', digits: 6, period: 30, expires_in: 300,
    } })
    mocks.enable.mockResolvedValue({ data: { status: 'ENABLED', enabled: true, reauthentication_required: true } })
  })

  it('clears the setup flow and rechecks session after Backend enables TOTP', async () => {
    const { refreshSession } = renderPage()
    await waitFor(() => expect(screen.getByRole('button', { name: 'Tạo mã QR TOTP' })).toBeInTheDocument())

    fireEvent.change(screen.getByLabelText('Xác nhận mật khẩu tài khoản'), { target: { value: 'demo-password' } })
    fireEvent.click(screen.getByRole('button', { name: 'Tạo mã QR TOTP' }))
    expect(await screen.findByAltText('Mã QR thiết lập xác thực TOTP')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByLabelText('Nhập lại mật khẩu')).toBeEnabled())

    fireEvent.change(screen.getByLabelText('Nhập lại mật khẩu'), { target: { value: 'demo-password' } })
    fireEvent.change(screen.getByLabelText('Mã OTP từ ứng dụng Authenticator'), { target: { value: '048219' } })
    await waitFor(() => expect(screen.getByRole('button', { name: 'Xác nhận và bật TOTP' })).toBeEnabled())
    fireEvent.click(screen.getByRole('button', { name: 'Xác nhận và bật TOTP' }))

    await waitFor(() => expect(screen.getByText('Login after TOTP activation')).toBeInTheDocument())
    expect(mocks.enable).toHaveBeenCalledWith('demo-password', '048219')
    expect(refreshSession).toHaveBeenCalledTimes(1)
  })

  it('removes the QR and entered credentials when setup expires', async () => {
    vi.useFakeTimers()
    try {
      mocks.setup.mockResolvedValueOnce({ data: {
        status: 'PENDING', qr_code: 'data:image/png;base64,synthetic-qr',
        algorithm: 'SHA1', digits: 6, period: 30, expires_in: 3,
      } })
      renderPage()
      await act(async () => {})
      fireEvent.change(screen.getByLabelText('Xác nhận mật khẩu tài khoản'), { target: { value: 'demo-password' } })
      fireEvent.click(screen.getByRole('button', { name: 'Tạo mã QR TOTP' }))
      await act(async () => {})
      await act(async () => { await vi.advanceTimersByTimeAsync(1) })
      expect(screen.getByAltText('Mã QR thiết lập xác thực TOTP')).toBeInTheDocument()

      fireEvent.change(screen.getByLabelText('Nhập lại mật khẩu'), { target: { value: 'demo-password' } })
      fireEvent.change(screen.getByLabelText('Mã OTP từ ứng dụng Authenticator'), { target: { value: '048219' } })
      await act(async () => { await vi.advanceTimersByTimeAsync(3000) })

      expect(screen.queryByAltText('Mã QR thiết lập xác thực TOTP')).not.toBeInTheDocument()
      expect(screen.queryByLabelText('Mã OTP từ ứng dụng Authenticator')).not.toBeInTheDocument()
      expect(screen.getByLabelText('Xác nhận mật khẩu tài khoản')).toHaveValue('')
      expect(screen.getByText(/Mã QR thiết lập đã hết hạn/)).toBeInTheDocument()
      expect(mocks.getStatus).toHaveBeenCalledTimes(3)
      expect(mocks.enable).not.toHaveBeenCalled()
    } finally {
      cleanup()
      vi.useRealTimers()
    }
  })

  it('clears QR data on navigation away and prevents duplicate setup submissions', async () => {
    let resolveSetup!: (v: unknown) => void
    mocks.setup.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveSetup = resolve
        }),
    )

    const value: AuthContextValue = {
      user: { id: '1', username: 'student01', email: 'student01@example.com', role: 'user', two_factor_enabled: false, auth_level: 'PASSWORD' },
      status: 'authenticated', authError: null, challenge: null,
      login: vi.fn(), register: vi.fn(), verifyOTP: vi.fn(), clearChallenge: vi.fn(),
      logout: vi.fn(), refreshSession: vi.fn().mockResolvedValue(undefined),
    }

    const view = render(
      <AuthContext.Provider value={value}>
        <MemoryRouter initialEntries={['/security/setup']}>
          <Routes>
            <Route path="/security/setup" element={<TwoFactorSetupPage />} />
            <Route path="/security" element={<div>Security page</div>} />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>,
    )

    await waitFor(() => expect(screen.getByRole('button', { name: 'Tạo mã QR TOTP' })).toBeInTheDocument())
    fireEvent.change(screen.getByLabelText('Xác nhận mật khẩu tài khoản'), { target: { value: 'demo-password' } })
    const form = screen.getByRole('button', { name: 'Tạo mã QR TOTP' }).closest('form') as HTMLFormElement
    fireEvent.submit(form)
    fireEvent.submit(form)

    expect(mocks.setup).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('button', { name: 'Đang tạo thiết lập...' })).toBeDisabled()

    await act(async () => {
      resolveSetup({
        data: {
          status: 'PENDING',
          qr_code: 'data:image/png;base64,synthetic-qr',
          algorithm: 'SHA1',
          digits: 6,
          period: 30,
          expires_in: 300,
        },
      })
    })
    expect(await screen.findByAltText('Mã QR thiết lập xác thực TOTP')).toBeInTheDocument()

    view.unmount()
    expect(localStorage.length).toBe(0)
    expect(sessionStorage.length).toBe(0)
  })
})
