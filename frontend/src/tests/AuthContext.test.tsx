import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { AuthProvider } from '../contexts/AuthContext'
import { useAuth } from '../hooks/useAuth'

const mocks = vi.hoisted(() => ({ getCurrentUser: vi.fn() }))

vi.mock('../services/authApi', () => ({
  authApi: {
    getCurrentUser: mocks.getCurrentUser,
    login: vi.fn(),
    register: vi.fn(),
    verifyOTP: vi.fn(),
    logout: vi.fn(),
  },
}))

function AuthStateProbe() {
  const { status, authError } = useAuth()
  return <div><span>{status}</span><span>{authError}</span></div>
}

describe('AuthContext session restoration', () => {
  beforeEach(() => {
    mocks.getCurrentUser.mockReset()
  })

  it('distinguishes an expired session from a backend outage', async () => {
    mocks.getCurrentUser.mockRejectedValue({
      isAxiosError: true,
      response: { status: 503, data: { message: 'Dịch vụ tạm thời chưa sẵn sàng.' } },
    })

    render(<AuthProvider><AuthStateProbe /></AuthProvider>)

    await waitFor(() => expect(screen.getByText('error')).toBeInTheDocument())
    expect(screen.getByText('Dịch vụ tạm thời chưa sẵn sàng.')).toBeInTheDocument()
  })

  it('marks a 401 /me response as unauthenticated', async () => {
    mocks.getCurrentUser.mockRejectedValue({
      isAxiosError: true,
      response: { status: 401, data: { code: 'UNAUTHENTICATED' } },
    })

    render(<AuthProvider><AuthStateProbe /></AuthProvider>)

    await waitFor(() => expect(screen.getByText('unauthenticated')).toBeInTheDocument())
    expect(screen.queryByText('error')).not.toBeInTheDocument()
  })
})
