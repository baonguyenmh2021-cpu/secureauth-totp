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

  it('renders multi-position Clock Drift heatmap and per-window acceptance summary from artifact', async () => {
    mocks.getClockDriftResult.mockResolvedValue({
      data: {
        source: 'measured',
        run_id: 'run-drift-test',
        commit: '71250b4abc',
        measured_at: '2026-12-12T00:00:00Z',
        component: 'core_totp',
        dirty: false,
        patch_sha256: null,
        config: {
          profile: { algorithm: 'SHA1', digits: 6, period: 30, t0: 0, window: 2 },
          iterations: 6,
          policy: { account_failures: 5, ip_failures: 30, window_seconds: 60, block_seconds: 60 },
        },
        rows: [
          { server_time: 1800000000, client_time: 1800000000, window: 0, matched_step: 60000000, accepted: true },
          { server_time: 1800000000, client_time: 1800000015, window: 0, matched_step: 60000000, accepted: true },
          { server_time: 1800000029, client_time: 1800000044, window: 0, matched_step: null, accepted: false },
          { server_time: 1800000000, client_time: 1800000000, window: 1, matched_step: 60000000, accepted: true },
          { server_time: 1800000029, client_time: 1800000044, window: 1, matched_step: 60000001, accepted: true },
        ],
      },
    })

    renderPage()
    await waitFor(() => expect(screen.getByLabelText('Kết quả Clock Drift theo cửa sổ và độ lệch')).toBeInTheDocument())
    expect(screen.getByText('1/2')).toBeInTheDocument()
    const summary = screen.getByLabelText('Tỷ lệ chấp nhận theo cửa sổ trên lưới thử')
    expect(summary).toHaveTextContent('W0: 2/3 (66.7%)')
    expect(summary).toHaveTextContent('W1: 2/2 (100.0%)')
  })
})
