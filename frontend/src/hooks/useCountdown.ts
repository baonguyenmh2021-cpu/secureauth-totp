import { useEffect, useState } from 'react'

/** Countdown for display only. Backend expiry remains authoritative. */
export function useCountdown(expiresAt: number | null): number | null {
  const [remaining, setRemaining] = useState<number | null>(() => {
    if (expiresAt === null) return null
    return Math.max(0, Math.ceil((expiresAt - Date.now()) / 1000))
  })

  useEffect(() => {
    if (expiresAt === null) {
      setRemaining(null)
      return
    }

    const update = () => {
      setRemaining(Math.max(0, Math.ceil((expiresAt - Date.now()) / 1000)))
    }

    update()
    const timer = window.setInterval(update, 250)
    return () => window.clearInterval(timer)
  }, [expiresAt])

  return remaining
}
