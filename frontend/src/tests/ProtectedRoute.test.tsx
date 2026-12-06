import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { AuthContext, type AuthContextValue } from '../contexts/authContextValue'
import ProtectedRoute from '../routes/ProtectedRoute'

function makeValue(status: AuthContextValue['status']): AuthContextValue {
  return {
    user: status === 'authenticated' ? {
      id: '1', username: 'student01', email: 'student01@example.com', role: 'user',
      two_factor_enabled: false, auth_level: 'PASSWORD',
    } : null,
    status,
    authError: status === 'error' ? 'Backend đang tạm thời không khả dụng.' : null,
    challenge: null,
    login: vi.fn(), register: vi.fn(), verifyOTP: vi.fn(), clearChallenge: vi.fn(),
    logout: vi.fn(), refreshSession: vi.fn().mockResolvedValue(undefined),
  }
}

function renderProtected(status: AuthContextValue['status']) {
  const value = makeValue(status)
  render(
    <AuthContext.Provider value={value}>
      <MemoryRouter initialEntries={['/dashboard']}>
        <Routes>
          <Route element={<ProtectedRoute />}>
            <Route path="/dashboard" element={<div>Private dashboard</div>} />
          </Route>
          <Route path="/login" element={<div>Login screen</div>} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )
  return value
}

describe('ProtectedRoute', () => {
  it('renders protected content only for an authenticated session', () => {
    renderProtected('authenticated')
    expect(screen.getByText('Private dashboard')).toBeInTheDocument()
  })

  it('redirects an anonymous visitor to login', () => {
    renderProtected('unauthenticated')
    expect(screen.getByText('Login screen')).toBeInTheDocument()
  })

  it('offers retry instead of treating a 503 as logout', () => {
    const value = renderProtected('error')
    expect(screen.getByText('Chưa thể xác minh phiên đăng nhập')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Thử kiểm tra lại' }))
    expect(value.refreshSession).toHaveBeenCalledTimes(1)
  })
})
