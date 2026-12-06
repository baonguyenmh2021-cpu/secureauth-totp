import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { AuthContext, type AuthContextValue } from '../contexts/authContextValue'
import RegisterPage from '../pages/Register/RegisterPage'

describe('RegisterPage', () => {
  it('validates the username format before calling the API', async () => {
    const register = vi.fn()
    const value: AuthContextValue = {
      user: null, status: 'unauthenticated', authError: null, challenge: null,
      login: vi.fn(), register, verifyOTP: vi.fn(), clearChallenge: vi.fn(),
      logout: vi.fn(), refreshSession: vi.fn(),
    }

    render(<AuthContext.Provider value={value}><MemoryRouter><RegisterPage /></MemoryRouter></AuthContext.Provider>)
    fireEvent.change(screen.getByLabelText('Tên đăng nhập'), { target: { value: 'tên đăng nhập' } })
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'student@example.com' } })
    fireEvent.change(screen.getByLabelText('Mật khẩu'), { target: { value: 'long-enough-demo-password' } })
    fireEvent.click(screen.getByRole('button', { name: 'Đăng ký' }))

    expect(await screen.findByText(/Tên đăng nhập phải gồm 3–50 ký tự ASCII/)).toBeInTheDocument()
    expect(register).not.toHaveBeenCalled()
  })

  it('shows success only after the registration API resolves', async () => {
    const register = vi.fn().mockResolvedValue({ id: '2', username: 'student02', email: 'student02@example.com' })
    const value: AuthContextValue = {
      user: null, status: 'unauthenticated', authError: null, challenge: null,
      login: vi.fn(), register, verifyOTP: vi.fn(), clearChallenge: vi.fn(),
      logout: vi.fn(), refreshSession: vi.fn(),
    }

    render(<AuthContext.Provider value={value}><MemoryRouter><RegisterPage /></MemoryRouter></AuthContext.Provider>)
    fireEvent.change(screen.getByLabelText('Tên đăng nhập'), { target: { value: 'student02' } })
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'student02@example.com' } })
    fireEvent.change(screen.getByLabelText('Mật khẩu'), { target: { value: 'long-enough-demo-password' } })
    fireEvent.click(screen.getByRole('button', { name: 'Đăng ký' }))

    await waitFor(() => expect(screen.getByText('Đăng ký thành công')).toBeInTheDocument())
    expect(register).toHaveBeenCalledTimes(1)
  })
})
