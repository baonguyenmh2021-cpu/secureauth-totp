import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import App from '../App'
import { AuthContext, type AuthContextValue } from '../contexts/authContextValue'

const mocks = vi.hoisted(() => ({ loadLab: vi.fn() }))
vi.mock('../pages/SecurityLab/SecurityLabPage', () => {
  mocks.loadLab()
  return { default: () => <div>Lazy Security Lab</div> }
})

function renderApp(status: AuthContextValue['status']) {
  const value: AuthContextValue = {
    user: status === 'authenticated' ? {
      id: '1', username: 'student01', email: 'student01@example.com', role: 'user',
      two_factor_enabled: true, auth_level: 'TOTP',
    } : null,
    status, authError: null, challenge: null,
    login: vi.fn(), register: vi.fn(), verifyOTP: vi.fn(), clearChallenge: vi.fn(),
    logout: vi.fn(), refreshSession: vi.fn(),
  }
  render(
    <AuthContext.Provider value={value}>
      <MemoryRouter initialEntries={['/security/lab']}><App /></MemoryRouter>
    </AuthContext.Provider>,
  )
}

describe('Security Lab lazy route', () => {
  it('loads the page only after passing the authentication guard', async () => {
    const anonymous = render(
      <AuthContext.Provider value={{
        user: null, status: 'unauthenticated', authError: null, challenge: null,
        login: vi.fn(), register: vi.fn(), verifyOTP: vi.fn(), clearChallenge: vi.fn(),
        logout: vi.fn(), refreshSession: vi.fn(),
      }}>
        <MemoryRouter initialEntries={['/security/lab']}><App /></MemoryRouter>
      </AuthContext.Provider>,
    )
    expect(await screen.findByRole('button', { name: 'Đăng nhập' })).toBeInTheDocument()
    expect(mocks.loadLab).not.toHaveBeenCalled()
    anonymous.unmount()

    renderApp('authenticated')
    expect(await screen.findByText('Lazy Security Lab')).toBeInTheDocument()
    expect(mocks.loadLab).toHaveBeenCalledTimes(1)
  })
})
