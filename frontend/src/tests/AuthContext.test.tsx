import { beforeEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { AuthProvider } from '../contexts/AuthContext'
import { useAuth } from '../hooks/useAuth'

const mocks = vi.hoisted(() => ({
  getCurrentUser: vi.fn(),
  login: vi.fn(),
  register: vi.fn(),
  verifyOTP: vi.fn(),
  logout: vi.fn(),
}))

vi.mock('../services/authApi', () => ({
  authApi: {
    getCurrentUser: mocks.getCurrentUser,
    login: mocks.login,
    register: mocks.register,
    verifyOTP: mocks.verifyOTP,
    logout: mocks.logout,
  },
}))

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason?: unknown) => void
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

function AuthStateProbe() {
  const { status, authError, user, challenge, login, logout, refreshSession } = useAuth()
  return (
    <div>
      <span data-testid="status">{status}</span>
      <span data-testid="user">{user?.username ?? ''}</span>
      <span data-testid="challenge">{challenge?.challengeId ?? ''}</span>
      <span data-testid="error">{authError ?? ''}</span>
      <button type="button" onClick={() => void login({ username: 'student01', password: 'demo-password-15+' })}>
        Login
      </button>
      <button type="button" onClick={() => void logout()}>
        Logout
      </button>
      <button type="button" onClick={() => void refreshSession()}>
        Refresh
      </button>
    </div>
  )
}

describe('AuthContext session restoration', () => {
  beforeEach(() => {
    localStorage.clear()
    sessionStorage.clear()
    mocks.getCurrentUser.mockReset()
    mocks.login.mockReset()
    mocks.register.mockReset()
    mocks.verifyOTP.mockReset()
    mocks.logout.mockReset()
  })

  it('distinguishes an expired session from a backend outage', async () => {
    mocks.getCurrentUser.mockRejectedValue({
      isAxiosError: true,
      response: { status: 503, data: { message: 'Dịch vụ tạm thời chưa sẵn sàng.' } },
    })

    render(<AuthProvider><AuthStateProbe /></AuthProvider>)

    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('error'))
    expect(screen.getByTestId('error')).toHaveTextContent('Dịch vụ tạm thời chưa sẵn sàng.')
  })

  it('marks a 401 /me response as unauthenticated', async () => {
    mocks.getCurrentUser.mockRejectedValue({
      isAxiosError: true,
      response: { status: 401, data: { code: 'UNAUTHENTICATED' } },
    })

    render(<AuthProvider><AuthStateProbe /></AuthProvider>)

    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('unauthenticated'))
    expect(screen.getByTestId('status')).not.toHaveTextContent('error')
  })

  it('discards a stale /me response that resolves after a newer login and stores nothing in Web Storage', async () => {
    const initialMe = deferred<{ data: unknown }>()
    mocks.getCurrentUser.mockReturnValueOnce(initialMe.promise)
    mocks.login.mockResolvedValueOnce({
      data: {
        status: 'OTP_REQUIRED',
        two_factor_required: true,
        challenge_id: 'opaque-challenge-new',
        expires_in: 120,
      },
    })

    render(<AuthProvider><AuthStateProbe /></AuthProvider>)
    fireEvent.click(screen.getByRole('button', { name: 'Login' }))

    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('otp_required'))
    expect(screen.getByTestId('challenge')).toHaveTextContent('opaque-challenge-new')

    await act(async () => {
      initialMe.resolve({
        data: {
          id: 'old',
          username: 'stale-user',
          email: 'stale@example.com',
          role: 'user',
          two_factor_enabled: false,
          auth_level: 'PASSWORD',
        },
      })
    })

    expect(screen.getByTestId('status')).toHaveTextContent('otp_required')
    expect(screen.getByTestId('user')).toHaveTextContent('')
    expect(screen.getByTestId('challenge')).toHaveTextContent('opaque-challenge-new')
    expect(localStorage.length).toBe(0)
    expect(sessionStorage.length).toBe(0)
  })

  it('serializes logout behind an in-flight refreshSession without restoring stale auth state', async () => {
    const refreshMe = deferred<{ data: unknown }>()
    const callOrder: string[] = []
    mocks.getCurrentUser
      .mockResolvedValueOnce({
        data: {
          id: '1',
          username: 'student01',
          email: 'student01@example.com',
          role: 'user',
          two_factor_enabled: false,
          auth_level: 'PASSWORD',
        },
      })
      .mockImplementationOnce(() => {
        callOrder.push('refresh-start')
        return refreshMe.promise
      })
    mocks.logout.mockImplementationOnce(async () => {
      callOrder.push('logout-http')
      return { data: { message: 'logged out' } }
    })

    render(<AuthProvider><AuthStateProbe /></AuthProvider>)
    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('authenticated'))

    fireEvent.click(screen.getByRole('button', { name: 'Refresh' }))
    await waitFor(() => expect(mocks.getCurrentUser).toHaveBeenCalledTimes(2))

    // Logout triggered while refreshSession HTTP call is still in-flight:
    fireEvent.click(screen.getByRole('button', { name: 'Logout' }))
    expect(mocks.logout).not.toHaveBeenCalled()

    await act(async () => {
      refreshMe.resolve({
        data: {
          id: '1',
          username: 'student01',
          email: 'student01@example.com',
          role: 'user',
          two_factor_enabled: false,
          auth_level: 'PASSWORD',
        },
      })
    })

    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('unauthenticated'))
    expect(callOrder).toEqual(['refresh-start', 'logout-http'])
    expect(screen.getByTestId('user')).toHaveTextContent('')
  })

  it('serializes concurrent login followed by logout in deterministic HTTP order', async () => {
    mocks.getCurrentUser.mockRejectedValueOnce({
      isAxiosError: true,
      response: { status: 401, data: { code: 'UNAUTHENTICATED' } },
    })

    const loginDeferred = deferred<{ data: unknown }>()
    const events: string[] = []
    let observedPromise: Promise<unknown> | null = null

    function ConcurrentHarness() {
      const auth = useAuth()
      return (
        <div>
          <span data-testid="concurrent-status">{auth.status}</span>
          <button
            type="button"
            onClick={() => {
              events.push('dispatch-login')
              observedPromise = auth
                .login({ username: 'student01', password: 'demo-password-15+' })
                .catch((err: unknown) => err)
            }}
          >
            StartLogin
          </button>
          <button
            type="button"
            onClick={() => {
              events.push('dispatch-logout')
              void auth.logout()
            }}
          >
            TriggerLogout
          </button>
        </div>
      )
    }

    mocks.login.mockImplementationOnce(() => {
      events.push('login-http')
      return loginDeferred.promise
    })
    mocks.logout.mockImplementationOnce(async () => {
      events.push('logout-http')
      return { data: { message: 'ok' } }
    })

    render(<AuthProvider><ConcurrentHarness /></AuthProvider>)
    await waitFor(() => expect(screen.getByTestId('concurrent-status')).toHaveTextContent('unauthenticated'))

    fireEvent.click(screen.getByRole('button', { name: 'StartLogin' }))
    await waitFor(() => expect(mocks.login).toHaveBeenCalledTimes(1))

    fireEvent.click(screen.getByRole('button', { name: 'TriggerLogout' }))
    expect(mocks.logout).not.toHaveBeenCalled()

    await act(async () => {
      loginDeferred.resolve({
        data: {
          status: 'AUTHENTICATED',
          two_factor_required: false,
          user: {
            id: '1',
            username: 'student01',
            email: 'student01@example.com',
            role: 'user',
            two_factor_enabled: false,
            auth_level: 'PASSWORD',
          },
        },
      })
    })

    await waitFor(() => expect(mocks.logout).toHaveBeenCalledTimes(1))
    await waitFor(() => expect(screen.getByTestId('concurrent-status')).toHaveTextContent('unauthenticated'))
    expect(events).toEqual(['dispatch-login', 'login-http', 'dispatch-logout', 'logout-http'])
    await expect(observedPromise).resolves.toBeInstanceOf(Error)
  })
})
