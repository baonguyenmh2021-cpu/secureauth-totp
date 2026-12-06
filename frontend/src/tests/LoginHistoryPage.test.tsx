import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { AuthContext, type AuthContextValue } from '../contexts/authContextValue'
import LoginHistoryPage from '../pages/LoginHistory/LoginHistoryPage'

const mocks = vi.hoisted(() => ({ getHistory: vi.fn() }))
vi.mock('../services/securityApi', () => ({ securityApi: { getHistory: mocks.getHistory } }))

function renderPage() {
  const value: AuthContextValue = {
    user: { id: '1', username: 'student01', email: 'student01@example.com', role: 'user', two_factor_enabled: false, auth_level: 'PASSWORD' },
    status: 'authenticated', authError: null, challenge: null,
    login: vi.fn(), register: vi.fn(), verifyOTP: vi.fn(), clearChallenge: vi.fn(),
    logout: vi.fn(), refreshSession: vi.fn(),
  }
  render(<AuthContext.Provider value={value}><MemoryRouter><LoginHistoryPage /></MemoryRouter></AuthContext.Provider>)
}

describe('LoginHistoryPage API contract', () => {
  beforeEach(() => {
    mocks.getHistory.mockReset()
  })

  it('renders event_type/reason and consumes cursor pagination fields', async () => {
    mocks.getHistory.mockResolvedValue({ data: {
      items: [{ event_type: 'LOGIN_SUCCESS', outcome: 'SUCCESS', reason: null, created_at: '2026-12-05T08:00:00Z' }],
      next_cursor: 'opaque-next-cursor',
    } })
    renderPage()

    await waitFor(() => expect(screen.getByText('LOGIN_SUCCESS')).toBeInTheDocument())
    expect(screen.getByText('Thành công')).toBeInTheDocument()
    expect(mocks.getHistory).toHaveBeenCalledWith(20, undefined)
    expect(screen.getByRole('button', { name: /Trang tiếp/ })).toBeEnabled()
  })

  it('loads next and previous cursors and refreshes the first page', async () => {
    mocks.getHistory
      .mockResolvedValueOnce({ data: { items: [], next_cursor: 'next-cursor' } })
      .mockResolvedValueOnce({ data: { items: [], next_cursor: null } })
      .mockResolvedValueOnce({ data: { items: [], next_cursor: 'next-cursor' } })
      .mockResolvedValueOnce({ data: { items: [], next_cursor: null } })
    renderPage()

    const next = screen.getByRole('button', { name: /Trang tiếp/ })
    const previous = screen.getByRole('button', { name: /Trang trước/ })
    const refresh = screen.getByRole('button', { name: /Làm mới/ })
    await waitFor(() => expect(next).toBeEnabled())

    fireEvent.click(next)
    await waitFor(() => expect(previous).toBeEnabled())
    expect(mocks.getHistory).toHaveBeenNthCalledWith(2, 20, 'next-cursor')
    expect(next).toBeDisabled()

    fireEvent.click(previous)
    await waitFor(() => expect(next).toBeEnabled())
    expect(mocks.getHistory).toHaveBeenNthCalledWith(3, 20, undefined)
    expect(previous).toBeDisabled()

    fireEvent.click(refresh)
    await waitFor(() => expect(refresh).toBeEnabled())
    expect(mocks.getHistory).toHaveBeenNthCalledWith(4, 20, undefined)
    expect(next).toBeDisabled()
  })
})
