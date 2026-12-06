import { act, renderHook } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { useCountdown } from '../hooks/useCountdown'

describe('useCountdown', () => {
  it('counts down to zero using the absolute deadline and cancels on unmount', () => {
    vi.useFakeTimers()
    try {
      const deadline = Date.now() + 2000
      const { result, unmount } = renderHook(() => useCountdown(deadline))
      expect(result.current).toBe(2)
      act(() => { vi.advanceTimersByTime(1000) })
      expect(result.current).toBe(1)
      act(() => { vi.advanceTimersByTime(1000) })
      expect(result.current).toBe(0)
      expect(vi.getTimerCount()).toBe(0)
      unmount()
    } finally {
      vi.useRealTimers()
    }
  })

  it('does not reuse an expired countdown for a new deadline', () => {
    vi.useFakeTimers()
    try {
      const { result, rerender, unmount } = renderHook(
        ({ expiresAt }: { expiresAt: number | null }) => useCountdown(expiresAt),
        { initialProps: { expiresAt: Date.now() - 1 } as { expiresAt: number | null } },
      )
      expect(result.current).toBe(0)
      rerender({ expiresAt: null })
      expect(result.current).toBeNull()
      rerender({ expiresAt: Date.now() + 5000 })
      expect(result.current).toBeNull()
      act(() => { vi.advanceTimersByTime(1) })
      expect(result.current).toBe(5)
      unmount()
      expect(vi.getTimerCount()).toBe(0)
    } finally {
      vi.useRealTimers()
    }
  })
})
