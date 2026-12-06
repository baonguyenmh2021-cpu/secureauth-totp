import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { AuthContext, type AuthContextValue } from '../contexts/authContextValue'
import SecurityLabPage from '../pages/SecurityLab/SecurityLabPage'

const mocks = vi.hoisted(() => ({
  getStatistics: vi.fn(), getRateLimitResult: vi.fn(), getClockDriftResult: vi.fn(), getReplayResult: vi.fn(),
}))
vi.mock('../services/securityApi', () => ({ securityApi: mocks }))

const missingArtifact = () => Object.assign(new Error('missing'), {
  isAxiosError: true,
  response: { status: 404, data: { code: 'LAB_RESULT_NOT_FOUND', message: 'Chưa có kết quả thí nghiệm.' } },
})

function renderPage() {
  const value: AuthContextValue = {
    user: { id: '1', username: 'student01', email: 'student01@example.com', role: 'user', two_factor_enabled: true, auth_level: 'TOTP' },
    status: 'authenticated', authError: null, challenge: null,
    login: vi.fn(), register: vi.fn(), verifyOTP: vi.fn(), clearChallenge: vi.fn(),
    logout: vi.fn(), refreshSession: vi.fn(),
  }
  render(<AuthContext.Provider value={value}><MemoryRouter><SecurityLabPage /></MemoryRouter></AuthContext.Provider>)
}

describe('SecurityLabPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.getStatistics.mockResolvedValue({ data: { period_days: 7, login_success: 0, login_failed: 0, otp_failed: 0, rate_limited: 0 } })
    mocks.getRateLimitResult.mockRejectedValue(missingArtifact())
    mocks.getClockDriftResult.mockRejectedValue(missingArtifact())
    mocks.getReplayResult.mockRejectedValue(missingArtifact())
  })

  it('shows empty states when the backend has not published experiment artifacts', async () => {
    renderPage()
    await waitFor(() => expect(screen.getByText('Chưa có kết quả Rate Limit')).toBeInTheDocument())
    expect(screen.getByText('Chưa có kết quả Clock Drift')).toBeInTheDocument()
    expect(screen.getByText('Chưa có kết quả Replay')).toBeInTheDocument()
    expect(screen.queryByText(/số liệu minh họa/)).not.toBeInTheDocument()
  })
})
